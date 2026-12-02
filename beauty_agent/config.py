"""Configuration lue dans les variables d'environnement (ou le fichier .env). Aucun secret dans le code."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


@dataclass(frozen=True)
class DatabaseConfig:
    """Connexion à la base : SQLite par défaut (aucune installation), MySQL si DB_ENGINE=mysql."""

    engine: str = field(default_factory=lambda: _env("DB_ENGINE", "sqlite").lower())
    sqlite_path: Path = field(default_factory=lambda: Path(_env("SQLITE_PATH", str(ROOT / "beauty.db"))))
    host: str = field(default_factory=lambda: _env("DB_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(_env("DB_PORT", "3306")))
    name: str = field(default_factory=lambda: _env("DB_NAME", "beauty_db"))
    user: str = field(default_factory=lambda: _env("DB_USER", "beauty_agent"))
    password: str = field(default_factory=lambda: _env("DB_PASSWORD"), repr=False)

    def __post_init__(self) -> None:
        if self.engine not in ("sqlite", "mysql"):
            raise ValueError(f"DB_ENGINE doit valoir « sqlite » ou « mysql », pas « {self.engine} ».")


def google_api_key() -> str:
    return _env("GOOGLE_API_KEY")


def gemini_model() -> str:
    return _env("GEMINI_MODEL", "gemini-2.5-flash")
