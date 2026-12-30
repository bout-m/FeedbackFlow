"""Modèle SQLAlchemy : GROUPE."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db


class Groupe(db.Model):
    """Groupe de suggestions similaires (automatique ou manuel)."""

    __tablename__ = "groupe"

    id_groupe = db.Column(db.Integer, primary_key=True)
    nom_groupe = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    date_creation = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    type_creation = db.Column(
        db.String(20), nullable=False, default="AUTO"
    )  # 'AUTO' ou 'MANUEL'
    actif = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (
        db.CheckConstraint(
            "type_creation IN ('AUTO', 'MANUEL')", name="ck_groupe_type_creation"
        ),
    )

    suggestions = db.relationship("Suggestion", back_populates="groupe", lazy="dynamic")

    @property
    def nb_suggestions(self) -> int:
        return self.suggestions.filter_by(archive=False).count()

    @property
    def est_verrouille(self) -> bool:
        """Indique si le groupe contient des suggestions verrouillées manuellement."""
        return self.type_creation == "MANUEL" or self.suggestions.filter_by(
            groupe_verrouille=True, archive=False
        ).count() > 0

    def to_dict(self) -> dict:
        return {
            "id_groupe": self.id_groupe,
            "nom_groupe": self.nom_groupe,
            "description": self.description,
            "date_creation": self.date_creation.isoformat() if self.date_creation else None,
            "type_creation": self.type_creation,
            "actif": self.actif,
            "nb_suggestions": self.nb_suggestions,
            "est_verrouille": self.est_verrouille,
        }

    def __repr__(self) -> str:
        return f"<Groupe {self.id_groupe} '{self.nom_groupe}' ({self.type_creation})>"
