"""Modèle SQLAlchemy : NOTIFICATION."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db


class Notification(db.Model):
    """Notification interne envoyée aux employés et responsables RH."""

    __tablename__ = "notification"

    id_notification = db.Column(db.Integer, primary_key=True)
    titre = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    lu = db.Column(db.Boolean, nullable=False, default=False, index=True)
    date_creation = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("utilisateur.id_utilisateur"), nullable=False, index=True
    )
    id_suggestion = db.Column(
        db.Integer, db.ForeignKey("suggestion.id_suggestion"), nullable=True
    )

    utilisateur = db.relationship("Utilisateur", back_populates="notifications")
    suggestion = db.relationship("Suggestion", back_populates="notifications")

    def __repr__(self) -> str:
        return f"<Notification #{self.id_notification} u={self.id_utilisateur} lu={self.lu}>"
