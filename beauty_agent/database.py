"""Accès aux données : types de peau, problèmes, ingrédients, produits et conseils."""

import json
import sqlite3
import zlib
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from .config import DatabaseConfig

DATA_DIR = Path(__file__).parent / "data"
TABLES = (
    "care_tips",
    "product_skin_problems",
    "product_skin_types",
    "product_ingredients",
    "products",
    "ingredients",
    "skin_problems",
    "skin_types",
)


def _files_version() -> int:
    """Change dès que le schéma ou le catalogue de démonstration est modifié."""
    content = b"".join((DATA_DIR / name).read_bytes() for name in ("schema.sql", "demo_data.json"))
    return zlib.crc32(content.replace(b"\r\n", b"\n")) & 0x7FFFFFFF


class BeautyDatabase:
    """Base MySQL ou SQLite. Une connexion est ouverte puis fermée à chaque opération."""

    def __init__(self, config: DatabaseConfig | None = None, auto_init: bool = True):
        self.config = config or DatabaseConfig()
        if auto_init and self.config.engine == "sqlite" and self._catalogue_version() != _files_version():
            self.initialize(reset=True)

    # ------------------------------------------------------------------ connexion

    @contextmanager
    def _connection(self) -> Iterator:
        c = self.config
        if c.engine == "mysql":
            import mysql.connector

            conn = mysql.connector.connect(
                host=c.host, port=c.port, database=c.name, user=c.user, password=c.password, charset="utf8mb4"
            )
        else:
            conn = sqlite3.connect(c.sqlite_path)
            conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _sql(self, query: str) -> str:
        return query.replace("%s", "?") if self.config.engine == "sqlite" else query

    def _query(self, query: str, params: tuple = ()) -> list[dict]:
        with self._connection() as conn, closing(conn.cursor()) as cur:
            cur.execute(self._sql(query), params)
            columns = [column[0] for column in cur.description]
            return [dict(zip(columns, row, strict=True)) for row in cur.fetchall()]

    # ------------------------------------------------------------------ initialisation

    def _catalogue_version(self) -> int:
        """Version du catalogue chargé dans SQLite (0 pour une base neuve)."""
        return self._query("PRAGMA user_version")[0]["user_version"]

    def is_initialized(self) -> bool:
        if self.config.engine == "sqlite":
            return bool(self._query("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'care_tips'"))
        return bool(self._query("SHOW TABLES LIKE 'care_tips'"))

    def initialize(self, reset: bool = False) -> None:
        """Crée les tables et charge le catalogue de démonstration. `reset` supprime d'abord les tables."""
        schema = (DATA_DIR / "schema.sql").read_text(encoding="utf-8")
        data = json.loads((DATA_DIR / "demo_data.json").read_text(encoding="utf-8"))
        if self.config.engine == "sqlite":
            schema = schema.replace("AUTO_INCREMENT PRIMARY KEY", "PRIMARY KEY AUTOINCREMENT")
        schema = "\n".join(line for line in schema.splitlines() if not line.startswith("--"))

        with self._connection() as conn, closing(conn.cursor()) as cur:
            if reset:
                for table in TABLES:
                    cur.execute(f"DROP TABLE IF EXISTS {table}")
            for statement in filter(None, (part.strip() for part in schema.split(";"))):
                cur.execute(statement)
            self._load_demo_data(cur, data)
            if self.config.engine == "sqlite":
                cur.execute(f"PRAGMA user_version = {_files_version()}")

    def _load_demo_data(self, cur, data: dict) -> None:
        def insert(table: str, row: dict) -> int:
            columns, marks = ", ".join(row), ", ".join(["%s"] * len(row))
            cur.execute(self._sql(f"INSERT INTO {table} ({columns}) VALUES ({marks})"), tuple(row.values()))
            return cur.lastrowid

        types = {row["name"]: insert("skin_types", row) for row in data["skin_types"]}
        problems = {row["name"]: insert("skin_problems", row) for row in data["skin_problems"]}
        ingredients = {row["name"]: insert("ingredients", row) for row in data["ingredients"]}
        links = (
            ("ingredients", "product_ingredients", "ingredient_id", ingredients),
            ("skin_types", "product_skin_types", "skin_type_id", types),
            ("skin_problems", "product_skin_problems", "skin_problem_id", problems),
        )
        link_keys = {key for key, *_ in links}
        for product in data["products"]:
            product_id = insert("products", {k: v for k, v in product.items() if k not in link_keys})
            for key, table, column, ids in links:
                for name in product[key]:
                    insert(table, {"product_id": product_id, column: ids[name]})
        for tip in data["care_tips"]:
            row = {
                "title": tip["title"],
                "content": tip["content"],
                "skin_type_id": types.get(tip.get("skin_type")),
                "skin_problem_id": problems.get(tip.get("skin_problem")),
            }
            insert("care_tips", row)

    # ------------------------------------------------------------------ lecture

    def get_skin_types(self) -> list[dict]:
        return self._query("SELECT id, name, characteristics FROM skin_types ORDER BY name")

    def get_skin_problems(self) -> list[dict]:
        return self._query("SELECT id, name, description, causes FROM skin_problems ORDER BY name")

    def get_products(self) -> list[dict]:
        """Tous les produits, avec leurs ingrédients, types de peau et problèmes ciblés."""
        products = self._query(
            "SELECT id, name, brand, category, description, price, bio_certified FROM products ORDER BY name"
        )
        ingredients = self._query(
            "SELECT pi.product_id, i.name, i.benefits, i.potential_risks FROM product_ingredients pi "
            "JOIN ingredients i ON i.id = pi.ingredient_id ORDER BY i.name"
        )
        types = self._query(
            "SELECT pst.product_id, st.name FROM product_skin_types pst "
            "JOIN skin_types st ON st.id = pst.skin_type_id ORDER BY st.name"
        )
        problems = self._query(
            "SELECT psp.product_id, sp.name FROM product_skin_problems psp "
            "JOIN skin_problems sp ON sp.id = psp.skin_problem_id ORDER BY sp.name"
        )
        for product in products:
            own = product["id"]
            product["price"] = float(product["price"])
            product["bio_certified"] = bool(product["bio_certified"])
            product["ingredients"] = [i for i in ingredients if i["product_id"] == own]
            product["skin_types"] = [t["name"] for t in types if t["product_id"] == own]
            product["skin_problems"] = [p["name"] for p in problems if p["product_id"] == own]
        return products

    def get_care_tips(self, skin_type: str | None, skin_problems: list[str]) -> list[dict]:
        """Conseils liés au type de peau ou à l'un des problèmes."""
        names = [skin_type or "", *skin_problems]
        marks = ", ".join(["%s"] * len(names))
        return self._query(
            "SELECT c.title, c.content FROM care_tips c "
            "LEFT JOIN skin_types st ON st.id = c.skin_type_id "
            "LEFT JOIN skin_problems sp ON sp.id = c.skin_problem_id "
            f"WHERE st.name IN ({marks}) OR sp.name IN ({marks}) ORDER BY c.id",
            (*names, *names),
        )
