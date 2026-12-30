"""Service de workflow strict des statuts : RECU -> ETUDIE -> RETENU -> REALISE."""
from __future__ import annotations

from datetime import datetime

from app.extensions import db
from app.models.historique import HistoriqueStatut
from app.models.suggestion import Suggestion
from app.utils.helpers import STATUT_LABELS, log_action, notify_user

ALLOWED_TRANSITIONS = {
    "RECU": "ETUDIE",
    "ETUDIE": "RETENU",
    "RETENU": "REALISE",
    "REALISE": None,
}

STATUT_ORDER = ["RECU", "ETUDIE", "RETENU", "REALISE"]


def can_transition(current_status: str, new_status: str) -> bool:
    """Vérifie si la transition respecte strictement le cycle de vie."""
    return ALLOWED_TRANSITIONS.get(current_status) == new_status


def get_next_status(current_status: str) -> str | None:
    return ALLOWED_TRANSITIONS.get(current_status)


def change_status(
    suggestion: Suggestion,
    new_status: str,
    actor_id: int,
    commentaire: str | None = None,
    change_date: datetime | None = None,
) -> tuple[bool, str]:
    """Effectue une transition de statut valide, trace l'historique et notifie l'auteur."""
    if new_status not in STATUT_ORDER:
        return False, f"Statut inconnu : {new_status}."

    old_status = suggestion.statut
    if old_status == new_status:
        return False, f"La suggestion est déjà au statut « {STATUT_LABELS[old_status]} »."

    if not can_transition(old_status, new_status):
        expected = ALLOWED_TRANSITIONS.get(old_status)
        if expected is None:
            return (
                False,
                "Cette suggestion est déjà au statut final « Réalisé » et ne peut plus être modifiée.",
            )
        return (
            False,
            (
                f"Transition interdite : impossible de passer de « {STATUT_LABELS[old_status]} » "
                f"à « {STATUT_LABELS[new_status]} ». "
                f"La seule étape autorisée est « {STATUT_LABELS[expected]} »."
            ),
        )

    now = change_date or datetime.utcnow()
    suggestion.statut = new_status
    if new_status == "REALISE":
        suggestion.date_realisation = now

    comment_clean = (commentaire or "").strip() or None
    hist = HistoriqueStatut(
        ancien_statut=old_status,
        nouveau_statut=new_status,
        date_changement=now,
        commentaire=comment_clean,
        id_suggestion=suggestion.id_suggestion,
        id_utilisateur=actor_id,
    )
    db.session.add(hist)

    # Notification automatique à l'auteur de la suggestion
    notif_msg = (
        f"Votre suggestion « {suggestion.titre} » est passée de "
        f"{STATUT_LABELS[old_status]} à {STATUT_LABELS[new_status]}."
    )
    if comment_clean:
        notif_msg += f" Commentaire RH : {comment_clean}"

    notify_user(
        id_utilisateur=suggestion.id_utilisateur,
        titre=f"Statut mis à jour : {STATUT_LABELS[new_status]}",
        message=notif_msg,
        id_suggestion=suggestion.id_suggestion,
    )

    log_action(
        action="CHANGEMENT_STATUT",
        entite="SUGGESTION",
        id_entite=suggestion.id_suggestion,
        details=f"{old_status} → {new_status}" + (f" ({comment_clean})" if comment_clean else ""),
        id_utilisateur=actor_id,
    )
    db.session.commit()

    return (
        True,
        f"Statut mis à jour : {STATUT_LABELS[old_status]} → {STATUT_LABELS[new_status]}.",
    )


def toggle_archive(
    suggestion: Suggestion, archive: bool, actor_id: int
) -> tuple[bool, str]:
    """Archive ou désarchive une suggestion indépendamment des 4 statuts."""
    suggestion.archive = bool(archive)
    log_action(
        action="ARCHIVAGE" if archive else "DESARCHIVAGE",
        entite="SUGGESTION",
        id_entite=suggestion.id_suggestion,
        details=f"Suggestion '{suggestion.titre}' archivée={archive}.",
        id_utilisateur=actor_id,
    )
    db.session.commit()
    return (
        True,
        "Suggestion archivée avec succès." if archive else "Suggestion restaurée avec succès.",
    )
