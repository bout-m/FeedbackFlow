"""Modèle SQLAlchemy : VOTE."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db


class Vote(db.Model):
    """Vote unique d'un employé pour une suggestion."""

    __tablename__ = "vote"

    id_vote = db.Column(db.Integer, primary_key=True)
    date_vote = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("utilisateur.id_utilisateur"), nullable=False, index=True
    )
    id_suggestion = db.Column(
        db.Integer, db.ForeignKey("suggestion.id_suggestion"), nullable=False, index=True
    )

    __table_args__ = (
        db.UniqueConstraint(
            "id_utilisateur", "id_suggestion", name="uq_vote_utilisateur_suggestion"
        ),
    )

    utilisateur = db.relationship("Utilisateur", back_populates="votes")
    suggestion = db.relationship("Suggestion", back_populates="votes")

    def __repr__(self) -> str:
        return f"<Vote user={self.id_utilisateur} suggestion={self.id_suggestion}>"
