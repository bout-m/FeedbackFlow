"""Modèle SQLAlchemy : JOURNAL_ACTION."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db


class JournalAction(db.Model):
    """Journal d'audit des opérations sensibles de l'application."""

    __tablename__ = "journal_action"

    id_action = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(100), nullable=False, index=True)
    entite = db.Column(db.String(50), nullable=False, index=True)
    id_entite = db.Column(db.Integer, nullable=True)
    details = db.Column(db.Text, nullable=True)
    date_action = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, index=True
    )
    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("utilisateur.id_utilisateur"), nullable=True
    )

    utilisateur = db.relationship("Utilisateur", back_populates="actions_journal")

    def __repr__(self) -> str:
        return f"<JournalAction {self.action} {self.entite}:{self.id_entite}>"
