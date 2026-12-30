"""Script d'initialisation propre de la base de données SQLite FeedbackFlow."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.extensions import db


def init_database(reset: bool = False) -> None:
    app = create_app("development")
    with app.app_context():
        if reset:
            db.drop_all()
            print("Tables existantes supprimées.")
        db.create_all()
        print("Schéma relationnel (10 tables) initialisé avec succès.")


if __name__ == "__main__":
    reset_flag = "--reset" in sys.argv
    init_database(reset=reset_flag)
