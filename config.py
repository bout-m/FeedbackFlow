"""Configuration centralisée de l'application FeedbackFlow."""
from __future__ import annotations

import json
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
DATA_DIR = BASE_DIR / "data"
BACKUPS_DIR = BASE_DIR / "backups"
SETTINGS_FILE = INSTANCE_DIR / "settings.json"

load_dotenv(BASE_DIR / ".env")


class Config:
    """Configuration de base."""

    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "feedbackflow-dev-secret-key-indigo-2026-change-in-prod"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{(INSTANCE_DIR / 'feedbackflow.db').as_posix()}"
    )
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 Mo pour l'import CSV

    # Pagination
    ITEMS_PER_PAGE = 12

    # Paramètres NLP & métier par défaut
    USE_TRANSFORMERS = os.environ.get("USE_TRANSFORMERS", "0") == "1"
    TRANSFORMERS_MODEL = os.environ.get(
        "TRANSFORMERS_MODEL", "cmarkea/distilcamembert-base-sentiment"
    )
    USE_SPACY = os.environ.get("USE_SPACY", "1") == "1"

    DEFAULT_SETTINGS = {
        "priority_weight_votes": float(os.environ.get("PRIORITY_WEIGHT_VOTES", 0.50)),
        "priority_weight_age": float(os.environ.get("PRIORITY_WEIGHT_AGE", 0.30)),
        "priority_weight_freq": float(os.environ.get("PRIORITY_WEIGHT_FREQ", 0.20)),
        "clustering_threshold": float(os.environ.get("CLUSTERING_THRESHOLD", 0.50)),
        "sentiment_low_confidence": float(os.environ.get("SENTIMENT_LOW_CONFIDENCE", 0.65)),
        "anonymize_employees": os.environ.get("ANONYMIZE_EMPLOYEES", "0") == "1",
    }

    # Identité visuelle
    APP_NAME = "FeedbackFlow"
    APP_SUBTITLE = "Système intelligent de gestion et d'analyse des suggestions internes"


class DevelopmentConfig(Config):
    """Configuration de développement."""

    DEBUG = True


class TestingConfig(Config):
    """Configuration dédiée aux tests automatisés."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    DEBUG = False


class ProductionConfig(Config):
    """Configuration de production."""

    DEBUG = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def load_runtime_settings(app=None) -> dict:
    """Charge les paramètres dynamiques persistés par les RH (poids, seuils, anonymat)."""
    defaults = dict(Config.DEFAULT_SETTINGS)
    settings_path = SETTINGS_FILE
    if app is not None and app.config.get("TESTING"):
        return dict(app.config.get("RUNTIME_SETTINGS", defaults))
    if settings_path.exists():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
            for key, default_val in defaults.items():
                if key in data:
                    defaults[key] = data[key]
        except Exception:
            pass
    return defaults


def save_runtime_settings(new_settings: dict, app=None) -> dict:
    """Sauvegarde les paramètres dynamiques modifiés par l'administrateur RH."""
    current = load_runtime_settings(app)
    for key in Config.DEFAULT_SETTINGS:
        if key in new_settings:
            current[key] = new_settings[key]
    if app is not None and app.config.get("TESTING"):
        app.config["RUNTIME_SETTINGS"] = current
        return current
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(
        json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return current
