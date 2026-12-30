"""Fonctions utilitaires d'affichage, de formatage et d'audit."""
from __future__ import annotations

from datetime import datetime
from app.extensions import db
from app.models.journal import JournalAction
from app.models.notification import Notification

STATUT_LABELS = {
    "RECU": "Reçu",
    "ETUDIE": "Étudié",
    "RETENU": "Retenu",
    "REALISE": "Réalisé",
}

STATUT_BADGES = {
    "RECU": "status-recu",
    "ETUDIE": "status-etudie",
    "RETENU": "status-retenu",
    "REALISE": "status-realise",
}

SENTIMENT_LABELS = {
    "POSITIF": "Positif",
    "NEUTRE": "Neutre",
    "NEGATIF": "Négatif",
}

SENTIMENT_COLORS = {
    "POSITIF": "#10B981",
    "NEUTRE": "#3B82F6",
    "NEGATIF": "#EF4444",
}

PRIORITY_LABELS = {
    "CRITIQUE": "Critique",
    "ELEVEE": "Élevée",
    "MOYENNE": "Moyenne",
    "FAIBLE": "Faible",
}

PRIORITY_COLORS = {
    "CRITIQUE": "#EF4444",
    "ELEVEE": "#F59E0B",
    "MOYENNE": "#3B82F6",
    "FAIBLE": "#10B981",
}

MOIS_FR = [
    "",
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
]


def format_date_fr(dt: datetime | None, include_time: bool = False) -> str:
    """Formate une date en français lisible."""
    if dt is None:
        return "—"
    date_part = f"{dt.day:02d} {MOIS_FR[dt.month]} {dt.year}"
    if include_time:
        return f"{date_part} à {dt.strftime('%H:%M')}"
    return date_part


def format_relative_fr(dt: datetime | None) -> str:
    """Retourne une durée relative en français (ex: 'il y a 3 j')."""
    if dt is None:
        return "—"
    delta = datetime.utcnow() - dt
    secs = int(delta.total_seconds())
    if secs < 60:
        return "à l'instant"
    if secs < 3600:
        return f"il y a {secs // 60} min"
    if secs < 86400:
        return f"il y a {secs // 3600} h"
    days = secs // 86400
    if days < 30:
        return f"il y a {days} j"
    months = days // 30
    if months < 12:
        return f"il y a {months} mois"
    return f"il y a {days // 365} an(s)"


def log_action(
    action: str,
    entite: str,
    id_entite: int | None = None,
    details: str | None = None,
    id_utilisateur: int | None = None,
    commit: bool = False,
) -> JournalAction:
    """Enregistre une action sensible dans JOURNAL_ACTION."""
    entry = JournalAction(
        action=action,
        entite=entite,
        id_entite=id_entite,
        details=details,
        id_utilisateur=id_utilisateur,
        date_action=datetime.utcnow(),
    )
    db.session.add(entry)
    if commit:
        db.session.commit()
    return entry


def notify_user(
    id_utilisateur: int,
    titre: str,
    message: str,
    id_suggestion: int | None = None,
    commit: bool = False,
) -> Notification:
    """Crée une notification interne pour un utilisateur."""
    notif = Notification(
        id_utilisateur=id_utilisateur,
        titre=titre[:150],
        message=message,
        id_suggestion=id_suggestion,
        lu=False,
        date_creation=datetime.utcnow(),
    )
    db.session.add(notif)
    if commit:
        db.session.commit()
    return notif


def parse_date_param(value: str | None, end_of_day: bool = False) -> datetime | None:
    """Parse une date ISO (YYYY-MM-DD) reçue en paramètre URL."""
    if not value:
        return None
    try:
        dt = datetime.strptime(value.strip(), "%Y-%m-%d")
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59)
        return dt
    except ValueError:
        return None
