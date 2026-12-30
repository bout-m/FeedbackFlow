"""Modèle SQLAlchemy : SUGGESTION."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db


class Suggestion(db.Model):
    """Suggestion d'amélioration interne.

    Remarque d'architecture :
    - `texte_original` est strictement immuable après création.
    - Le nombre de votes et le score de priorité ne sont JAMAIS stockés ici :
      ils sont calculés dynamiquement à partir des tables VOTE et SUGGESTION.
    """

    __tablename__ = "suggestion"

    id_suggestion = db.Column(db.Integer, primary_key=True)
    titre = db.Column(db.String(150), nullable=False)
    texte_original = db.Column(db.Text, nullable=False)
    texte_actuel = db.Column(db.Text, nullable=False)
    texte_nettoye = db.Column(db.Text, nullable=True)
    date_creation = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, index=True
    )
    statut = db.Column(
        db.String(20), nullable=False, default="RECU", index=True
    )  # RECU, ETUDIE, RETENU, REALISE
    date_realisation = db.Column(db.DateTime, nullable=True)
    archive = db.Column(db.Boolean, nullable=False, default=False, index=True)
    groupe_verrouille = db.Column(db.Boolean, nullable=False, default=False)

    # Clés étrangères
    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("utilisateur.id_utilisateur"), nullable=False, index=True
    )
    id_theme = db.Column(
        db.Integer, db.ForeignKey("theme.id_theme"), nullable=False, index=True
    )
    id_groupe = db.Column(
        db.Integer, db.ForeignKey("groupe.id_groupe"), nullable=True, index=True
    )

    __table_args__ = (
        db.CheckConstraint(
            "statut IN ('RECU', 'ETUDIE', 'RETENU', 'REALISE')",
            name="ck_suggestion_statut",
        ),
    )

    # Relations
    auteur = db.relationship("Utilisateur", back_populates="suggestions")
    theme = db.relationship("Theme", back_populates="suggestions")
    groupe = db.relationship("Groupe", back_populates="suggestions")
    votes = db.relationship(
        "Vote",
        back_populates="suggestion",
        cascade="all, delete-orphan",
        lazy="dynamic",
    )
    analyses_sentiment = db.relationship(
        "AnalyseSentiment",
        back_populates="suggestion",
        cascade="all, delete-orphan",
        order_by="desc(AnalyseSentiment.date_analyse), desc(AnalyseSentiment.id_analyse)",
        lazy="dynamic",
    )
    historique_statuts = db.relationship(
        "HistoriqueStatut",
        back_populates="suggestion",
        cascade="all, delete-orphan",
        order_by="asc(HistoriqueStatut.date_changement), asc(HistoriqueStatut.id_historique)",
        lazy="dynamic",
    )
    notifications = db.relationship(
        "Notification",
        back_populates="suggestion",
        cascade="all, delete-orphan",
        lazy="dynamic",
    )
    versions = db.relationship(
        "VersionSuggestion",
        back_populates="suggestion",
        cascade="all, delete-orphan",
        order_by="desc(VersionSuggestion.date_modification), desc(VersionSuggestion.id_version)",
        lazy="dynamic",
    )

    @property
    def nombre_votes(self) -> int:
        """Calcule dynamiquement le nombre de votes enregistrés."""
        return self.votes.count()

    @property
    def derniere_analyse(self):
        """Retourne l'analyse de sentiment la plus récente."""
        return self.analyses_sentiment.first()

    @property
    def sentiment_effectif(self) -> str:
        """Retourne le sentiment corrigé par les RH s'il existe, sinon détecté."""
        analyse = self.derniere_analyse
        if not analyse:
            return "NEUTRE"
        return analyse.sentiment_corrige or analyse.sentiment_detecte

    @property
    def score_confiance_sentiment(self) -> float:
        analyse = self.derniere_analyse
        return float(analyse.score_confiance) if analyse else 0.0

    @property
    def anciennete_jours(self) -> int:
        """Retourne l'ancienneté en jours depuis la création."""
        if not self.date_creation:
            return 0
        delta = datetime.utcnow() - self.date_creation
        return max(0, delta.days)

    @property
    def modifiable_par_employe(self) -> bool:
        """Un employé peut modifier sa suggestion uniquement au statut RECU et non archivée."""
        return self.statut == "RECU" and not self.archive

    def a_vote_par(self, id_utilisateur: int | None) -> bool:
        if not id_utilisateur:
            return False
        from app.models.vote import Vote

        return (
            Vote.query.filter_by(
                id_utilisateur=id_utilisateur, id_suggestion=self.id_suggestion
            ).first()
            is not None
        )

    def __repr__(self) -> str:
        return f"<Suggestion #{self.id_suggestion} '{self.titre[:30]}' [{self.statut}]>"
