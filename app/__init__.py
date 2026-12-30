"""Factory de l'application Flask FeedbackFlow."""
from __future__ import annotations

from flask import Flask, render_template
from flask_login import current_user

from config import CONFIG_MAP, INSTANCE_DIR, load_runtime_settings
from app.extensions import csrf, db, login_manager


def create_app(config_name: str = "development", config_overrides: dict | None = None) -> Flask:
    """Crée et configure une instance de l'application FeedbackFlow."""
    app = Flask(__name__, instance_path=str(INSTANCE_DIR))
    cfg_cls = CONFIG_MAP.get(config_name, CONFIG_MAP["development"])
    app.config.from_object(cfg_cls)
    if config_overrides:
        app.config.update(config_overrides)

    if not app.config.get("TESTING"):
        INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

    # Initialiser les extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Importer les modèles pour enregistrer le schéma SQLAlchemy
    from app import models  # noqa: F401
    from app.models.notification import Notification
    from app.models.utilisateur import Utilisateur

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return db.session.get(Utilisateur, int(user_id))
        except (TypeError, ValueError):
            return None

    # Enregistrer les blueprints
    from app.routes.auth import auth_bp
    from app.routes.employe import employe_bp
    from app.routes.suggestions import suggestions_bp
    from app.routes.votes import votes_bp
    from app.routes.groupes import groupes_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.admin import admin_bp
    from app.routes.rapports import rapports_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(employe_bp)
    app.register_blueprint(suggestions_bp)
    app.register_blueprint(votes_bp)
    app.register_blueprint(groupes_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(rapports_bp)

    # Filtres Jinja2 et processeurs de contexte
    from app.utils.helpers import (
        PRIORITY_COLORS,
        PRIORITY_LABELS,
        SENTIMENT_COLORS,
        SENTIMENT_LABELS,
        STATUT_BADGES,
        STATUT_LABELS,
        format_date_fr,
        format_relative_fr,
    )

    app.jinja_env.filters["date_fr"] = format_date_fr
    app.jinja_env.filters["relative_fr"] = format_relative_fr

    @app.context_processor
    def inject_globals():
        unread_count = 0
        recent_notifs = []
        if current_user.is_authenticated:
            unread_count = Notification.query.filter_by(
                id_utilisateur=current_user.id_utilisateur, lu=False
            ).count()
            recent_notifs = (
                Notification.query.filter_by(id_utilisateur=current_user.id_utilisateur)
                .order_by(Notification.date_creation.desc())
                .limit(5)
                .all()
            )
        settings = load_runtime_settings(app)
        return {
            "STATUT_LABELS": STATUT_LABELS,
            "STATUT_BADGES": STATUT_BADGES,
            "SENTIMENT_LABELS": SENTIMENT_LABELS,
            "SENTIMENT_COLORS": SENTIMENT_COLORS,
            "PRIORITY_LABELS": PRIORITY_LABELS,
            "PRIORITY_COLORS": PRIORITY_COLORS,
            "unread_notifications_count": unread_count,
            "recent_notifications": recent_notifs,
            "app_settings": settings,
            "anonymize_employees": bool(settings.get("anonymize_employees", False)),
            "app_name": app.config.get("APP_NAME", "FeedbackFlow"),
        }

    # Pages d'erreur personnalisées
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    # Créer les tables manquantes si nécessaire (en dev)
    with app.app_context():
        db.create_all()

    return app
