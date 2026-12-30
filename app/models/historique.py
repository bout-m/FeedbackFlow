"""Modèle SQLAlchemy : HISTORIQUE_STATUT."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db


class HistoriqueStatut(db.Model):
    """Traçabilité de chaque changement de statut d'une suggestion."""

    __tablename__ = "historique_statut"

    id_historique = db.Column(db.Integer, primary_key=True)
    ancien_statut = db.Column(db.String(20), nullable=True)
    nouveau_statut = db.Column(db.String(20), nullable=False)
    date_changement = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, index=True
    )
    commentaire = db.Column(db.Text, nullable=True)

    id_suggestion = db.Column(
        db.Integer, db.ForeignKey("suggestion.id_suggestion"), nullable=False, index=True
    )
    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("utilisateur.id_utilisateur"), nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "nouveau_statut IN ('RECU', 'ETUDIE', 'RETENU', 'REALISE')",
            name="ck_historique_nouveau_statut",
        ),
        db.CheckConstraint(
            "ancien_statut IS NULL OR ancien_statut IN ('RECU', 'ETUDIE', 'RETENU', 'REALISE')",
            name="ck_historique_ancien_statut",
        ),
    )

    suggestion = db.relationship("Suggestion", back_populates="historique_statuts")
    utilisateur = db.relationship("Utilisateur", back_populates="historiques")

    def __repr__(self) -> str:
        return f"<HistoriqueStatut s={self.id_suggestion} {self.ancien_statut}->{self.nouveau_statut}>"
