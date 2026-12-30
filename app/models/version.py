"""Modèle SQLAlchemy : VERSION_SUGGESTION."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db


class VersionSuggestion(db.Model):
    """Archive des versions précédentes lors de la modification d'une suggestion."""

    __tablename__ = "version_suggestion"

    id_version = db.Column(db.Integer, primary_key=True)
    ancien_titre = db.Column(db.String(150), nullable=False)
    ancien_texte = db.Column(db.Text, nullable=False)
    date_modification = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    id_suggestion = db.Column(
        db.Integer, db.ForeignKey("suggestion.id_suggestion"), nullable=False, index=True
    )
    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("utilisateur.id_utilisateur"), nullable=False
    )

    suggestion = db.relationship("Suggestion", back_populates="versions")
    utilisateur = db.relationship("Utilisateur", back_populates="versions_modifiees")

    def __repr__(self) -> str:
        return f"<VersionSuggestion #{self.id_version} s={self.id_suggestion}>"
