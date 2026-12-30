"""Modèle SQLAlchemy : UTILISATEUR."""
from __future__ import annotations

from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


class Utilisateur(UserMixin, db.Model):
    """Compte utilisateur (Employé ou Responsable RH)."""

    __tablename__ = "utilisateur"

    id_utilisateur = db.Column(db.Integer, primary_key=True)
    matricule = db.Column(db.String(20), unique=True, nullable=False, index=True)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    mot_de_passe_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(
        db.String(20), nullable=False, default="EMPLOYE"
    )  # 'EMPLOYE' ou 'RH'
    actif = db.Column(db.Boolean, nullable=False, default=True)
    date_creation = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        db.CheckConstraint("role IN ('EMPLOYE', 'RH')", name="ck_utilisateur_role"),
    )

    # Relations
    suggestions = db.relationship(
        "Suggestion", back_populates="auteur", lazy="dynamic"
    )
    votes = db.relationship("Vote", back_populates="utilisateur", lazy="dynamic")
    notifications = db.relationship(
        "Notification",
        back_populates="utilisateur",
        lazy="dynamic",
        order_by="desc(Notification.date_creation)",
    )
    historiques = db.relationship(
        "HistoriqueStatut", back_populates="utilisateur", lazy="dynamic"
    )
    actions_journal = db.relationship(
        "JournalAction", back_populates="utilisateur", lazy="dynamic"
    )
    versions_modifiees = db.relationship(
        "VersionSuggestion", back_populates="utilisateur", lazy="dynamic"
    )
    corrections_sentiment = db.relationship(
        "AnalyseSentiment",
        back_populates="correcteur",
        foreign_keys="AnalyseSentiment.id_correcteur",
        lazy="dynamic",
    )

    def get_id(self) -> str:
        """Retourne l'identifiant pour Flask-Login."""
        return str(self.id_utilisateur)

    def set_password(self, mot_de_passe: str) -> None:
        """Hache et enregistre le mot de passe de manière sécurisée."""
        self.mot_de_passe_hash = generate_password_hash(mot_de_passe)

    def check_password(self, mot_de_passe: str) -> bool:
        """Vérifie le mot de passe fourni."""
        return check_password_hash(self.mot_de_passe_hash, mot_de_passe)

    @property
    def is_active(self) -> bool:
        return bool(self.actif)

    @property
    def is_rh(self) -> bool:
        return self.role == "RH"

    @property
    def nom_complet(self) -> str:
        return f"{self.prenom} {self.nom}".strip()

    @property
    def initiales(self) -> str:
        p = self.prenom[0] if self.prenom else ""
        n = self.nom[0] if self.nom else ""
        return f"{p}{n}".upper()

    def display_name_for(self, viewer: "Utilisateur | None", anonymize: bool = False) -> str:
        """Affiche le nom selon le paramètre d'anonymisation entre employés."""
        if not anonymize:
            return self.nom_complet
        if viewer is None:
            return f"Employé {self.matricule[-3:]}"
        if viewer.is_rh or viewer.id_utilisateur == self.id_utilisateur:
            return self.nom_complet
        return f"Collaborateur #{self.matricule}"

    def to_dict(self) -> dict:
        return {
            "id_utilisateur": self.id_utilisateur,
            "matricule": self.matricule,
            "nom": self.nom,
            "prenom": self.prenom,
            "nom_complet": self.nom_complet,
            "email": self.email,
            "role": self.role,
            "actif": self.actif,
            "date_creation": self.date_creation.isoformat() if self.date_creation else None,
        }

    def __repr__(self) -> str:
        return f"<Utilisateur {self.matricule} ({self.role})>"
