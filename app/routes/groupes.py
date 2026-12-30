"""Routes RH pour le clustering automatique et la gestion manuelle des groupes."""
from __future__ import annotations

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user

from app.extensions import db
from app.models.groupe import Groupe
from app.models.suggestion import Suggestion
from app.services.clustering import (
    create_manual_group,
    merge_groups,
    move_suggestion_to_group,
    rename_group,
    run_auto_clustering,
    split_group,
    toggle_group_lock,
)
from app.utils.decorators import rh_required
from config import load_runtime_settings, save_runtime_settings

groupes_bp = Blueprint("groupes", __name__, url_prefix="/admin/groupes")


@groupes_bp.route("")
@groupes_bp.route("/")
@rh_required
def index():
    """Vue complète des groupes actifs et suggestions isolées."""
    groupes = Groupe.query.filter_by(actif=True).order_by(Groupe.id_groupe.desc()).all()
    grouped_data = []
    for g in groupes:
        members = (
            g.suggestions.filter_by(archive=False)
            .order_by(Suggestion.date_creation.desc())
            .all()
        )
        grouped_data.append({"groupe": g, "suggestions": members})

    isolees = (
        Suggestion.query.filter_by(archive=False, id_groupe=None)
        .order_by(Suggestion.date_creation.desc())
        .all()
    )
    settings = load_runtime_settings(current_app._get_current_object())
    return render_template(
        "admin/groupes.html",
        grouped_data=grouped_data,
        isolees=isolees,
        seuil_defaut=settings.get("clustering_threshold", 0.50),
        all_groupes=groupes,
    )


@groupes_bp.route("/clustering", methods=["POST"])
@rh_required
def clustering():
    try:
        seuil = float(request.form.get("seuil", 0.50))
    except ValueError:
        seuil = 0.50
    seuil = max(0.15, min(0.95, seuil))
    save_runtime_settings({"clustering_threshold": seuil}, current_app._get_current_object())

    res = run_auto_clustering(threshold=seuil, id_utilisateur=current_user.id_utilisateur)
    flash(
        (
            f"Regroupement terminé (seuil {int(res['seuil'] * 100)} %) : "
            f"{res['groupes_crees']} groupe(s) créé(s), "
            f"{res['suggestions_regroupees']} suggestion(s) regroupée(s), "
            f"{res['suggestions_verrouillees']} correction(s) manuelle(s) préservée(s)."
        ),
        "success",
    )
    return redirect(url_for("groupes.index"))


@groupes_bp.route("/creer", methods=["POST"])
@rh_required
def creer():
    nom = request.form.get("nom_groupe", "")
    description = request.form.get("description", "")
    raw_ids = request.form.getlist("suggestion_ids")
    ids = [int(i) for i in raw_ids if i.isdigit()]
    try:
        g = create_manual_group(
            nom_groupe=nom,
            description=description,
            suggestion_ids=ids,
            lock=True,
            id_utilisateur=current_user.id_utilisateur,
        )
        flash(f"Groupe manuel « {g.nom_groupe} » créé avec succès.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("groupes.index"))


@groupes_bp.route("/<int:groupe_id>/renommer", methods=["POST"])
@rh_required
def renommer(groupe_id: int):
    g = db.session.get(Groupe, groupe_id)
    if not g:
        flash("Groupe introuvable.", "danger")
        return redirect(url_for("groupes.index"))
    try:
        rename_group(
            g,
            request.form.get("nom_groupe", ""),
            request.form.get("description"),
            id_utilisateur=current_user.id_utilisateur,
        )
        flash(f"Groupe renommé en « {g.nom_groupe} ».", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("groupes.index"))


@groupes_bp.route("/fusionner", methods=["POST"])
@rh_required
def fusionner():
    try:
        source_id = int(request.form.get("source_id", 0))
        target_id = int(request.form.get("target_id", 0))
        new_name = request.form.get("new_name")
        res = merge_groups(
            source_id=source_id,
            target_id=target_id,
            new_name=new_name,
            id_utilisateur=current_user.id_utilisateur,
        )
        flash(
            (
                f"Fusion réussie ! {res['total_suggestions']} suggestion(s) regroupées dans "
                f"« {res['groupe_cible'].nom_groupe} ». 100 % des textes originaux sont préservés et verrouillés."
            ),
            "success",
        )
    except (ValueError, AssertionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("groupes.index"))


@groupes_bp.route("/<int:groupe_id>/separer", methods=["POST"])
@rh_required
def separer(groupe_id: int):
    raw_ids = request.form.getlist("suggestion_ids")
    ids = [int(i) for i in raw_ids if i.isdigit()]
    new_name = request.form.get("new_group_name", "")
    try:
        new_g = split_group(
            groupe_id=groupe_id,
            suggestion_ids=ids,
            new_group_name=new_name,
            id_utilisateur=current_user.id_utilisateur,
        )
        flash(
            f"Séparation effectuée : nouveau groupe « {new_g.nom_groupe} » créé.", "success"
        )
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("groupes.index"))


@groupes_bp.route("/deplacer", methods=["POST"])
@rh_required
def deplacer():
    try:
        suggestion_id = int(request.form.get("suggestion_id", 0))
        target_raw = request.form.get("target_group_id", "")
        target_id = int(target_raw) if target_raw and target_raw != "none" else None
        s = db.session.get(Suggestion, suggestion_id)
        if not s:
            raise ValueError("Suggestion introuvable.")
        move_suggestion_to_group(
            s,
            target_id,
            lock=True,
            id_utilisateur=current_user.id_utilisateur,
        )
        flash(
            "Affectation mise à jour et verrouillée (protégée contre le re-clustering).",
            "success",
        )
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("groupes.index"))


@groupes_bp.route("/<int:groupe_id>/verrou", methods=["POST"])
@rh_required
def verrou(groupe_id: int):
    g = db.session.get(Groupe, groupe_id)
    if not g:
        flash("Groupe introuvable.", "danger")
        return redirect(url_for("groupes.index"))
    lock_state = request.form.get("locked") == "1"
    toggle_group_lock(g, lock_state, id_utilisateur=current_user.id_utilisateur)
    flash(
        f"Groupe « {g.nom_groupe} » {'verrouillé' if lock_state else 'déverrouillé'}.",
        "info",
    )
    return redirect(url_for("groupes.index"))
