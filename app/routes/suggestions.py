"""Routes CRUD, recherche dynamique, édition versionnée et détection de similarité."""
from __future__ import annotations

from datetime import datetime
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from app.extensions import db
from app.models.groupe import Groupe
from app.models.historique import HistoriqueStatut
from app.models.suggestion import Suggestion
from app.models.theme import Theme
from app.models.version import VersionSuggestion
from app.services.priority import compute_suggestion_priority
from app.services.sentiment_analysis import record_sentiment_analysis
from app.services.similarity import find_similar_suggestions
from app.services.statistics import compute_suggestion_delays, get_filtered_dataset
from app.services.text_processing import clean_text, extract_keywords
from app.services.voting import get_user_voted_ids, has_user_voted
from app.services.workflow import get_next_status, toggle_archive
from app.utils.decorators import rh_required
from app.utils.helpers import log_action
from app.utils.validators import validate_suggestion_payload
from config import load_runtime_settings

suggestions_bp = Blueprint("suggestions", __name__)


def _sort_dataset(rows: list[dict], sort_by: str) -> list[dict]:
    if sort_by == "votes_desc":
        return sorted(rows, key=lambda r: (-r["votes"], -r["score_priorite"], r["id_suggestion"]))
    if sort_by == "date_desc":
        return sorted(rows, key=lambda r: r["date_creation"], reverse=True)
    if sort_by == "date_asc":
        return sorted(rows, key=lambda r: r["date_creation"])
    if sort_by == "titre_asc":
        return sorted(rows, key=lambda r: r["titre"].lower())
    # Par défaut : priorité décroissante, ancienneté décroissante, ID croissant
    return sorted(rows, key=lambda r: (r["rang_priorite"], r["id_suggestion"]))


@suggestions_bp.route("/suggestions")
@login_required
def liste():
    """Catalogue complet des suggestions avec recherche, filtres, tri et pagination."""
    filters = {
        "q": request.args.get("q", ""),
        "theme": request.args.get("theme", "all"),
        "statut": request.args.get("statut", "all"),
        "sentiment": request.args.get("sentiment", "all"),
        "priorite": request.args.get("priorite", "all"),
        "groupe": request.args.get("groupe", "all"),
        "date_debut": request.args.get("date_debut", ""),
        "date_fin": request.args.get("date_fin", ""),
    }
    sort_by = request.args.get("sort", "priorite_desc")
    show_archived = current_user.is_rh and request.args.get("archive") == "1"

    dataset = get_filtered_dataset(filters=filters, include_archived=show_archived)
    if show_archived:
        dataset = [r for r in dataset if r["archive"]]
    dataset = _sort_dataset(dataset, sort_by)

    # Pagination manuelle propre
    per_page = int(current_app.config.get("ITEMS_PER_PAGE", 12))
    page = max(1, request.args.get("page", 1, type=int))
    total = len(dataset)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    start = (page - 1) * per_page
    items = dataset[start : start + per_page]

    themes = Theme.query.filter_by(actif=True).order_by(Theme.nom_theme.asc()).all()
    groupes = Groupe.query.filter_by(actif=True).order_by(Groupe.nom_groupe.asc()).all()
    voted_ids = get_user_voted_ids(current_user.id_utilisateur)

    return render_template(
        "employe/suggestions_liste.html",
        items=items,
        filters=filters,
        sort_by=sort_by,
        show_archived=show_archived,
        themes=themes,
        groupes=groupes,
        voted_ids=voted_ids,
        page=page,
        total_pages=total_pages,
        total=total,
    )


@suggestions_bp.route("/suggestions/nouvelle", methods=["GET", "POST"])
@login_required
def nouvelle():
    """Création d'une suggestion avec prétraitement NLP et analyse de sentiment."""
    themes = Theme.query.filter_by(actif=True).order_by(Theme.nom_theme.asc()).all()

    if request.method == "POST":
        titre = (request.form.get("titre") or "").strip()
        texte = (request.form.get("texte") or "").strip()
        id_theme = request.form.get("id_theme")

        errors = validate_suggestion_payload(titre, texte, id_theme)
        theme = None
        if not errors:
            theme = db.session.get(Theme, int(id_theme))
            if not theme or not theme.actif:
                errors.append("Le thème sélectionné n'est pas valide.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "employe/suggestion_form.html",
                themes=themes,
                form_data={"titre": titre, "texte": texte, "id_theme": id_theme},
                mode="create",
            )

        now = datetime.utcnow()
        suggestion = Suggestion(
            titre=titre,
            texte_original=texte,  # STRICTEMENT IMMUABLE
            texte_actuel=texte,
            texte_nettoye=clean_text(f"{titre} {texte}"),
            date_creation=now,
            statut="RECU",
            archive=False,
            groupe_verrouille=False,
            id_utilisateur=current_user.id_utilisateur,
            id_theme=theme.id_theme,
        )
        db.session.add(suggestion)
        db.session.flush()

        # Historique initial (ancien_statut = NULL)
        db.session.add(
            HistoriqueStatut(
                ancien_statut=None,
                nouveau_statut="RECU",
                date_changement=now,
                commentaire="Suggestion soumise par l'employé.",
                id_suggestion=suggestion.id_suggestion,
                id_utilisateur=current_user.id_utilisateur,
            )
        )

        # Analyse NLP automatique de sentiment
        analyse = record_sentiment_analysis(suggestion, commit=False)

        log_action(
            action="CREATION_SUGGESTION",
            entite="SUGGESTION",
            id_entite=suggestion.id_suggestion,
            details=f"'{titre}' (thème: {theme.nom_theme}, sentiment: {analyse.sentiment_detecte}).",
            id_utilisateur=current_user.id_utilisateur,
        )
        db.session.commit()

        flash("Votre suggestion a été publiée et analysée avec succès !", "success")
        return redirect(url_for("suggestions.detail", suggestion_id=suggestion.id_suggestion))

    return render_template(
        "employe/suggestion_form.html",
        themes=themes,
        form_data={"titre": "", "texte": "", "id_theme": ""},
        mode="create",
    )


@suggestions_bp.route("/suggestions/<int:suggestion_id>")
@login_required
def detail(suggestion_id: int):
    """Fiche détaillée : texte original, versions, NLP, similarités, priorité, workflow."""
    suggestion = db.session.get(Suggestion, suggestion_id)
    if not suggestion:
        abort(404)

    prio = compute_suggestion_priority(suggestion_id)
    delays = compute_suggestion_delays(suggestion)
    analyse = suggestion.derniere_analyse
    deja_vote = has_user_voted(current_user.id_utilisateur, suggestion_id)
    keywords = extract_keywords(f"{suggestion.titre} {suggestion.texte_actuel}", top_n=8)
    similaires = find_similar_suggestions(
        suggestion.titre,
        suggestion.texte_actuel,
        threshold=0.22,
        top_k=5,
        exclude_id=suggestion.id_suggestion,
    )
    historique = suggestion.historique_statuts.all()
    versions = suggestion.versions.all()
    next_status = get_next_status(suggestion.statut)
    groupes = (
        Groupe.query.filter_by(actif=True).order_by(Groupe.nom_groupe.asc()).all()
        if current_user.is_rh
        else []
    )
    settings = load_runtime_settings(current_app._get_current_object())

    return render_template(
        "employe/suggestion_detail.html",
        suggestion=suggestion,
        prio=prio,
        delays=delays,
        analyse=analyse,
        deja_vote=deja_vote,
        keywords=keywords,
        similaires=similaires,
        historique=historique,
        versions=versions,
        next_status=next_status,
        groupes=groupes,
        low_conf_threshold=settings.get("sentiment_low_confidence", 0.65),
    )


@suggestions_bp.route("/suggestions/<int:suggestion_id>/modifier", methods=["GET", "POST"])
@login_required
def modifier(suggestion_id: int):
    """Édition autorisée uniquement pour l'auteur tant que la suggestion est au statut RECU.

    Conserve strictement `texte_original` et sauvegarde l'ancienne version dans VERSION_SUGGESTION.
    """
    suggestion = db.session.get(Suggestion, suggestion_id)
    if not suggestion:
        abort(404)

    if suggestion.id_utilisateur != current_user.id_utilisateur:
        flash("Vous ne pouvez modifier que vos propres suggestions.", "danger")
        return redirect(url_for("suggestions.detail", suggestion_id=suggestion_id))

    if not suggestion.modifiable_par_employe:
        flash(
            "Cette suggestion ne peut plus être modifiée car elle a déjà dépassé le statut « Reçu ».",
            "warning",
        )
        return redirect(url_for("suggestions.detail", suggestion_id=suggestion_id))

    themes = Theme.query.filter_by(actif=True).order_by(Theme.nom_theme.asc()).all()

    if request.method == "POST":
        titre = (request.form.get("titre") or "").strip()
        texte = (request.form.get("texte") or "").strip()
        id_theme = request.form.get("id_theme")

        errors = validate_suggestion_payload(titre, texte, id_theme)
        theme = None
        if not errors:
            theme = db.session.get(Theme, int(id_theme))
            if not theme or not theme.actif:
                errors.append("Le thème sélectionné est invalide.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "employe/suggestion_form.html",
                themes=themes,
                form_data={"titre": titre, "texte": texte, "id_theme": id_theme},
                mode="edit",
                suggestion=suggestion,
            )

        # Archiver l'ancienne version AVANT mise à jour (texte_original reste immuable !)
        db.session.add(
            VersionSuggestion(
                ancien_titre=suggestion.titre,
                ancien_texte=suggestion.texte_actuel,
                date_modification=datetime.utcnow(),
                id_suggestion=suggestion.id_suggestion,
                id_utilisateur=current_user.id_utilisateur,
            )
        )

        suggestion.titre = titre
        suggestion.texte_actuel = texte
        suggestion.texte_nettoye = clean_text(f"{titre} {texte}")
        suggestion.id_theme = theme.id_theme

        # Ré-analyser le sentiment sur la nouvelle version
        record_sentiment_analysis(suggestion, commit=False)

        log_action(
            action="MODIFICATION_SUGGESTION",
            entite="SUGGESTION",
            id_entite=suggestion.id_suggestion,
            details="Version précédente archivée dans VERSION_SUGGESTION (texte_original préservé).",
            id_utilisateur=current_user.id_utilisateur,
        )
        db.session.commit()

        flash(
            "Suggestion mise à jour. L'ancienne version et le texte original sont conservés.",
            "success",
        )
        return redirect(url_for("suggestions.detail", suggestion_id=suggestion.id_suggestion))

    return render_template(
        "employe/suggestion_form.html",
        themes=themes,
        form_data={
            "titre": suggestion.titre,
            "texte": suggestion.texte_actuel,
            "id_theme": suggestion.id_theme,
        },
        mode="edit",
        suggestion=suggestion,
    )


@suggestions_bp.route("/suggestions/<int:suggestion_id>/archiver", methods=["POST"])
@rh_required
def archiver(suggestion_id: int):
    suggestion = db.session.get(Suggestion, suggestion_id)
    if not suggestion:
        abort(404)
    target_state = not suggestion.archive
    _, msg = toggle_archive(suggestion, target_state, current_user.id_utilisateur)
    flash(msg, "info")
    return redirect(
        request.referrer or url_for("suggestions.detail", suggestion_id=suggestion_id)
    )


@suggestions_bp.route("/api/suggestions/similar", methods=["POST"])
@login_required
def api_similar():
    """Détection en temps réel de suggestions similaires avant soumission."""
    payload = request.get_json(silent=True) or {}
    titre = (payload.get("titre") or "").strip()
    texte = (payload.get("texte") or "").strip()
    exclude_id = payload.get("exclude_id")

    if len(titre) + len(texte) < 10:
        return jsonify({"ok": True, "items": []})

    items = find_similar_suggestions(
        titre=titre,
        texte=texte,
        threshold=0.28,
        top_k=4,
        exclude_id=exclude_id,
    )
    return jsonify({"ok": True, "items": items})
