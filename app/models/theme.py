"""Modèle SQLAlchemy : THEME."""
from __future__ import annotations

from app.extensions import db


class Theme(db.Model):
    """Catégorie thématique des suggestions internes."""

    __tablename__ = "theme"

    id_theme = db.Column(db.Integer, primary_key=True)
    nom_theme = db.Column(db.String(100), unique=True, nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    couleur = db.Column(db.String(7), nullable=False, default="#4F46E5")
    icone = db.Column(db.String(50), nullable=False, default="bi-tag")
    actif = db.Column(db.Boolean, nullable=False, default=True)

    suggestions = db.relationship("Suggestion", back_populates="theme", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id_theme": self.id_theme,
            "nom_theme": self.nom_theme,
            "description": self.description,
            "couleur": self.couleur,
            "icone": self.icone,
            "actif": self.actif,
        }

    def __repr__(self) -> str:
        return f"<Theme {self.nom_theme}>"
