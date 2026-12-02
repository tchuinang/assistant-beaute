"""Crée la base et charge le catalogue de démonstration : python -m beauty_agent.init_db [--reset]"""

import argparse

from .database import BeautyDatabase


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialise la base de l'assistant beauté.")
    parser.add_argument("--reset", action="store_true", help="supprime les tables existantes avant de les recréer")
    args = parser.parse_args()

    db = BeautyDatabase(auto_init=False)
    if args.reset or not db.is_initialized():
        db.initialize(reset=args.reset)
    else:
        print("La base existe déjà. Ajoutez --reset pour la recréer (les données seront effacées).")
    print(f"Base {db.config.engine} prête : {len(db.get_products())} produits de démonstration.")


if __name__ == "__main__":
    main()
