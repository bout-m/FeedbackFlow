"""Modèle SQLAlchemy : ANALYSE_SENTIMENT."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db


class AnalyseSentiment(db.Model):
    """Résultat d'analyse de sentiment NLP (avec possibilité de correction RH)."""

    __tablename__ = "analyse_sentiment"

    id_analyse = db.Column(db.Integer, primary_key=True)
    sentiment_detecte = db.Column(
        db.String(20), nullable=False
    )  # POSITIF, NEUTRE, NEGATIF
    score_confiance = db.Column(db.Float, nullable=False, default=0.5)
    sentiment_corrige = db.Column(db.String(20), nullable=True)
    modele = db.Column(db.String(150), nullable=False)
    date_analyse = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    id_suggestion = db.Column(
        db.Integer, db.ForeignKey("suggestion.id_suggestion"), nullable=False, index=True
    )
    id_correcteur = db.Column(
        db.Integer, db.ForeignKey("utilisateur.id_utilisateur"), nullable=True
    )

    __table_args__ = (
        db.CheckConstraint(
            "sentiment_detecte IN ('POSITIF', 'NEUTRE', 'NEGATIF')",
            name="ck_sentiment_detecte",
        ),
        db.CheckConstraint(
            "sentiment_corrige IS NULL OR sentiment_corrige IN ('POSITIF', 'NEUTRE', 'NEGATIF')",
            name="ck_sentiment_corrige",
        ),
        db.CheckConstraint(
            "score_confiance >= 0.0 AND score_confiance <= 1.0",
            name="ck_score_confiance_range",
        ),
    )

    suggestion = db.relationship("Suggestion", back_populates="analyses_sentiment")
    correcteur = db.relationship(
        "Utilisateur",
        back_populates="corrections_sentiment",
        foreign_keys=[id_correcteur],
    )

    @property
    def sentiment_effectif(self) -> str:
        return self.sentiment_corrige or self.sentiment_detecte

    def est_faible_confiance(self, seuil: float = 0.65) -> bool:
        return self.score_confiance < seuil and self.sentiment_corrige is None

    def __repr__(self) -> str:
        return f"<AnalyseSentiment s={self.id_suggestion} {self.sentiment_effectif} ({self.score_confiance:.2f})>"
