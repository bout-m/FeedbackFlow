"""Service de gestion sécurisée des votes (1 vote unique par employé et par suggestion)."""
from __future__ import annotations

from datetime import datetime
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.suggestion import Suggestion
from app.models.vote import Vote
from app.utils.helpers import log_action


def cast_vote(id_utilisateur: int, id_suggestion: int) -> dict:
    """Enregistre un vote unique pour une suggestion.

    Double protection :
    1. Vérification applicative avant insertion.
    2. Contrainte SQL `UNIQUE(id_utilisateur, id_suggestion)` en base.
    """
    suggestion = db.session.get(Suggestion, id_suggestion)
    if not suggestion:
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": "La suggestion demandée est introuvable.",
            "votes": 0,
        }
    if suggestion.archive:
        return {
            "ok": False,
            "code": "ARCHIVED",
            "message": "Impossible de voter pour une suggestion archivée.",
            "votes": suggestion.nombre_votes,
        }

    existing = Vote.query.filter_by(
        id_utilisateur=id_utilisateur, id_suggestion=id_suggestion
    ).first()
    if existing:
        return {
            "ok": False,
            "code": "DUPLICATE",
            "message": "Vous avez déjà voté pour cette suggestion.",
            "votes": suggestion.nombre_votes,
            "deja_vote": True,
        }

    try:
        vote = Vote(
            id_utilisateur=id_utilisateur,
            id_suggestion=id_suggestion,
            date_vote=datetime.utcnow(),
        )
        db.session.add(vote)
        log_action(
            action="VOTE",
            entite="SUGGESTION",
            id_entite=id_suggestion,
            details=f"Vote enregistré par utilisateur #{id_utilisateur}.",
            id_utilisateur=id_utilisateur,
        )
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {
            "ok": False,
            "code": "DUPLICATE",
            "message": "Vous avez déjà voté pour cette suggestion.",
            "votes": suggestion.nombre_votes,
            "deja_vote": True,
        }

    return {
        "ok": True,
        "code": "CREATED",
        "message": "Merci ! Votre vote a bien été enregistré.",
        "votes": suggestion.nombre_votes,
        "deja_vote": True,
    }


def has_user_voted(id_utilisateur: int | None, id_suggestion: int) -> bool:
    if not id_utilisateur:
        return False
    return (
        Vote.query.filter_by(
            id_utilisateur=id_utilisateur, id_suggestion=id_suggestion
        ).first()
        is not None
    )


def get_user_voted_ids(id_utilisateur: int | None) -> set[int]:
    if not id_utilisateur:
        return set()
    rows = (
        db.session.query(Vote.id_suggestion)
        .filter_by(id_utilisateur=id_utilisateur)
        .all()
    )
    return {r[0] for r in rows}
