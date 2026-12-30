"""Script de sauvegarde horodatée de la base SQLite FeedbackFlow."""
from __future__ import annotations

import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import BACKUPS_DIR, INSTANCE_DIR


def backup_database() -> Path:
    db_file = INSTANCE_DIR / "feedbackflow.db"
    if not db_file.exists():
        raise FileNotFoundError(
            f"Base introuvable : {db_file}. Exécutez d'abord scripts/init_db.py."
        )
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    dest = BACKUPS_DIR / f"feedbackflow_backup_{stamp}.db"
    shutil.copy2(db_file, dest)
    print(f"Sauvegarde créée avec succès : {dest}")
    return dest


if __name__ == "__main__":
    backup_database()
