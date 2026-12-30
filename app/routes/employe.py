"""Routes de l'espace Employé (accueil personnalisé et suivi de mes suggestions)."""
from __future__ import annotations

from flask import Blueprint, render_template
from flask_login import current_user, login_required

from app.models.theme import Theme
from app.services.priority import compute_all_priorities
from app.services.statistics import get_filtered_dataset
from app.services.voting import get_user_voted_ids

employe_bp = Blueprint("employe", __name__, url_prefix="/employe")


@employe_bp.route("")
@employe_bp.route("/")
@login_required
def accueil():
    """Accueil employé : KPIs personnels, suggestions populaires et récentes."""
    dataset = get_filtered_dataset(include_archived=False)
    voted_ids = get_user_voted_ids(current_user.id_utilisateur)

    populaires = sorted(
        dataset, key=lambda r: (-r["votes"], -r["score_priorite"], r["id_suggestion"])
    )[:6]
    recentes = sorted(
        dataset, key=lambda r: (r["date_creation"], r["id_suggestion"]), reverse=True
    )[:6]

    mes_items = [r for r in dataset if r["auteur_id"] == current_user.id_utilisateur]
    stats_perso = {
        "mes_suggestions": len(mes_items),
        "mes_votes": len(voted_ids),
        "mes_retenues": sum(1 for r in mes_items if r["statut"] == "RETENU"),
        "mes_realisees": sum(1 for r in mes_items if r["statut"] == "REALISE"),
        "total_actives": len(dataset),
        "realisees_globales": sum(1 for r in dataset if r["statut"] == "REALISE"),
    }

    themes = Theme.query.filter_by(actif=True).order_by(Theme.nom_theme.asc()).all()
    return render_template(
        "employe/accueil.html",
        populaires=populaires,
        recentes=recentes,
        stats_perso=stats_perso,
        voted_ids=voted_ids,
        themes=themes,
    )


@employe_bp.route("/mes-suggestions")
@login_required
def mes_suggestions():
    """Liste et suivi détaillé des suggestions soumises par l'employé connecté."""
    dataset = get_filtered_dataset(include_archived=True)
    mes_items = [r for r in dataset if r["auteur_id"] == current_user.id_utilisateur]
    mes_items.sort(key=lambda r: r["date_creation"], reverse=True)
    priorities = compute_all_priorities(include_archived=True)
    return render_template(
        "employe/mes_suggestions.html",
        items=mes_items,
        priorities=priorities,
    )
