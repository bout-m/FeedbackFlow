"""Routes d'administration RH : workflow, sentiments, priorités, délais, thèmes, utilisateurs, journal, paramètres."""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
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
from app.models.journal import JournalAction
from app.models.suggestion import Suggestion
from app.models.theme import Theme
from app.models.utilisateur import Utilisateur
from app.services.sentiment_analysis import (
    get_sentiment_model_info,
    override_sentiment,
    record_sentiment_analysis,
)
from app.services.statistics import compute_delay_analytics, get_filtered_dataset
from app.services.text_processing import extract_top_corpus_keywords, get_nlp_engine_name
from app.services.workflow import STATUT_ORDER, change_status
from app.utils.decorators import rh_required
from app.utils.helpers import log_action
from app.utils.validators import (
    validate_email,
    validate_hex_color,
    validate_priority_weights,
)
from config import BACKUPS_DIR, INSTANCE_DIR, load_runtime_settings, save_runtime_settings

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("")
@admin_bp.route("/")
@rh_required
def index():
    return redirect(url_for("dashboard.dashboard"))


@admin_bp.route("/suggestions")
@rh_required
def suggestions():
    filters = {
        "q": request.args.get("q", ""),
        "theme": request.args.get("theme", "all"),
        "statut": request.args.get("statut", "all"),
        "sentiment": request.args.get("sentiment", "all"),
        "priorite": request.args.get("priorite", "all"),
    }
    show_archived = request.args.get("archive") == "1"
    dataset = get_filtered_dataset(filters=filters, include_archived=show_archived)
    if show_archived:
        dataset = [r for r in dataset if r["archive"]]
    themes = Theme.query.order_by(Theme.nom_theme.asc()).all()
    return render_template(
        "admin/suggestions.html",
        items=dataset,
        filters=filters,
        themes=themes,
        show_archived=show_archived,
    )


@admin_bp.route("/suggestions/<int:suggestion_id>/statut", methods=["POST"])
@rh_required
def changer_statut(suggestion_id: int):
    suggestion = db.session.get(Suggestion, suggestion_id)
    if not suggestion:
        flash("Suggestion introuvable.", "danger")
        return redirect(url_for("admin.suggestions"))

    nouveau_statut = (request.form.get("nouveau_statut") or "").strip().upper()
    commentaire = request.form.get("commentaire", "")
    ok, msg = change_status(
        suggestion=suggestion,
        new_status=nouveau_statut,
        actor_id=current_user.id_utilisateur,
        commentaire=commentaire,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(
        request.referrer or url_for("suggestions.detail", suggestion_id=suggestion_id)
    )


@admin_bp.route("/sentiments")
@rh_required
def sentiments():
    settings = load_runtime_settings(current_app._get_current_object())
    seuil_conf = float(settings.get("sentiment_low_confidence", 0.65))
    filtre = request.args.get("filtre", "all")

    dataset = get_filtered_dataset(include_archived=False)
    low_conf_items = [
        r for r in dataset if r["sentiment_confiance"] < seuil_conf and not r["sentiment_corrige"]
    ]
    if filtre == "low":
        items = low_conf_items
    elif filtre == "corrected":
        items = [r for r in dataset if r["sentiment_corrige"]]
    elif filtre in ("POSITIF", "NEUTRE", "NEGATIF"):
        items = [r for r in dataset if r["sentiment"] == filtre]
    else:
        items = dataset

    texts = [
        f"{r['suggestion'].titre} {r['suggestion'].texte_actuel}" for r in dataset
    ]
    top_keywords = extract_top_corpus_keywords(texts, top_n=20)
    model_info = get_sentiment_model_info()
    nlp_engine = get_nlp_engine_name()

    stats = {
        "total": len(dataset),
        "positif": sum(1 for r in dataset if r["sentiment"] == "POSITIF"),
        "neutre": sum(1 for r in dataset if r["sentiment"] == "NEUTRE"),
        "negatif": sum(1 for r in dataset if r["sentiment"] == "NEGATIF"),
        "faible_confiance": len(low_conf_items),
        "corriges": sum(1 for r in dataset if r["sentiment_corrige"]),
    }
    return render_template(
        "admin/sentiments.html",
        items=items,
        stats=stats,
        filtre=filtre,
        seuil_conf=seuil_conf,
        top_keywords=top_keywords,
        model_info=model_info,
        nlp_engine=nlp_engine,
    )


@admin_bp.route("/sentiments/<int:suggestion_id>/corriger", methods=["POST"])
@rh_required
def corriger_sentiment(suggestion_id: int):
    suggestion = db.session.get(Suggestion, suggestion_id)
    if not suggestion:
        flash("Suggestion introuvable.", "danger")
        return redirect(url_for("admin.sentiments"))
    nouveau = (request.form.get("sentiment_corrige") or "").strip().upper()
    try:
        override_sentiment(suggestion, nouveau, current_user.id_utilisateur, commit=False)
        log_action(
            action="CORRECTION_SENTIMENT",
            entite="SUGGESTION",
            id_entite=suggestion_id,
            details=f"Correction manuelle du sentiment vers {nouveau}.",
            id_utilisateur=current_user.id_utilisateur,
        )
        db.session.commit()
        flash("Sentiment corrigé et enregistré avec succès.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.sentiments"))


@admin_bp.route("/sentiments/reanalyser", methods=["POST"])
@rh_required
def reanalyser_sentiments():
    suggestions = Suggestion.query.filter_by(archive=False).all()
    for s in suggestions:
        # Conserver une éventuelle correction humaine existante sur la dernière analyse
        record_sentiment_analysis(s, commit=False)
    log_action(
        action="REANALYSE_SENTIMENTS",
        entite="ANALYSE_SENTIMENT",
        details=f"Ré-analyse exécutée sur {len(suggestions)} suggestion(s).",
        id_utilisateur=current_user.id_utilisateur,
    )
    db.session.commit()
    flash(f"Analyse de sentiment relancée sur {len(suggestions)} suggestion(s).", "success")
    return redirect(url_for("admin.sentiments"))


@admin_bp.route("/priorites")
@rh_required
def priorites():
    include_realise = request.args.get("inclure_realisees", "1") == "1"
    niveau = request.args.get("niveau", "all")
    dataset = get_filtered_dataset(include_archived=False)
    if not include_realise:
        dataset = [r for r in dataset if r["statut"] != "REALISE"]
    if niveau != "all":
        dataset = [r for r in dataset if r["niveau_priorite"] == niveau]
    settings = load_runtime_settings(current_app._get_current_object())
    return render_template(
        "admin/priorites.html",
        items=dataset,
        include_realise=include_realise,
        niveau=niveau,
        settings=settings,
    )


@admin_bp.route("/suivi")
@rh_required
def suivi():
    """Tableau Kanban des 4 états stricts : Reçu -> Étudié -> Retenu -> Réalisé."""
    dataset = get_filtered_dataset(include_archived=False)
    columns = {s: [] for s in STATUT_ORDER}
    for r in dataset:
        columns[r["statut"]].append(r)
    return render_template("admin/suivi.html", columns=columns, statut_order=STATUT_ORDER)


@admin_bp.route("/delais")
@rh_required
def delais():
    dataset = get_filtered_dataset(include_archived=False)
    analytics = compute_delay_analytics(dataset)
    return render_template("admin/delais.html", analytics=analytics)


@admin_bp.route("/themes")
@rh_required
def themes():
    all_themes = Theme.query.order_by(Theme.nom_theme.asc()).all()
    counts = {
        t.id_theme: t.suggestions.filter_by(archive=False).count() for t in all_themes
    }
    return render_template("admin/themes.html", themes=all_themes, counts=counts)


@admin_bp.route("/themes/save", methods=["POST"])
@rh_required
def save_theme():
    theme_id = request.form.get("id_theme")
    nom = (request.form.get("nom_theme") or "").strip()
    description = (request.form.get("description") or "").strip()
    couleur = (request.form.get("couleur") or "#4F46E5").strip()
    icone = (request.form.get("icone") or "bi-tag").strip()

    if not nom:
        flash("Le nom du thème est obligatoire.", "danger")
        return redirect(url_for("admin.themes"))
    if not validate_hex_color(couleur):
        couleur = "#4F46E5"

    if theme_id:
        t = db.session.get(Theme, int(theme_id))
        if not t:
            flash("Thème introuvable.", "danger")
            return redirect(url_for("admin.themes"))
        conflict = Theme.query.filter(
            db.func.lower(Theme.nom_theme) == nom.lower(),
            Theme.id_theme != t.id_theme,
        ).first()
        if conflict:
            flash("Un autre thème porte déjà ce nom.", "danger")
            return redirect(url_for("admin.themes"))
        t.nom_theme = nom
        t.description = description
        t.couleur = couleur
        t.icone = icone
        log_action("MODIFICATION_THEME", "THEME", t.id_theme, nom, current_user.id_utilisateur)
        flash(f"Thème « {nom} » mis à jour.", "success")
    else:
        if Theme.query.filter(db.func.lower(Theme.nom_theme) == nom.lower()).first():
            flash("Ce thème existe déjà.", "danger")
            return redirect(url_for("admin.themes"))
        t = Theme(nom_theme=nom, description=description, couleur=couleur, icone=icone, actif=True)
        db.session.add(t)
        db.session.flush()
        log_action("CREATION_THEME", "THEME", t.id_theme, nom, current_user.id_utilisateur)
        flash(f"Thème « {nom} » créé.", "success")
    db.session.commit()
    return redirect(url_for("admin.themes"))


@admin_bp.route("/themes/<int:theme_id>/toggle", methods=["POST"])
@rh_required
def toggle_theme(theme_id: int):
    t = db.session.get(Theme, theme_id)
    if t:
        t.actif = not t.actif
        log_action(
            "ACTIVATION_THEME" if t.actif else "DESACTIVATION_THEME",
            "THEME",
            t.id_theme,
            t.nom_theme,
            current_user.id_utilisateur,
        )
        db.session.commit()
        flash(f"Thème « {t.nom_theme} » {'activé' if t.actif else 'désactivé'}.", "info")
    return redirect(url_for("admin.themes"))


@admin_bp.route("/utilisateurs")
@rh_required
def utilisateurs():
    users = Utilisateur.query.order_by(Utilisateur.role.desc(), Utilisateur.matricule.asc()).all()
    return render_template("admin/utilisateurs.html", users=users)


@admin_bp.route("/utilisateurs/creer", methods=["POST"])
@rh_required
def creer_utilisateur():
    prenom = (request.form.get("prenom") or "").strip()
    nom = (request.form.get("nom") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    role = (request.form.get("role") or "EMPLOYE").upper()
    password = request.form.get("password") or "Demo2026!"

    if not prenom or not nom or not validate_email(email) or role not in ("EMPLOYE", "RH"):
        flash("Données utilisateur invalides.", "danger")
        return redirect(url_for("admin.utilisateurs"))
    if Utilisateur.query.filter(db.func.lower(Utilisateur.email) == email).first():
        flash("Cet email est déjà utilisé.", "danger")
        return redirect(url_for("admin.utilisateurs"))

    prefix = "RH" if role == "RH" else "EMP"
    idx = Utilisateur.query.filter_by(role=role).count() + 1
    matricule = f"{prefix}{idx:03d}"
    while Utilisateur.query.filter_by(matricule=matricule).first():
        idx += 1
        matricule = f"{prefix}{idx:03d}"

    user = Utilisateur(
        matricule=matricule,
        prenom=prenom,
        nom=nom,
        email=email,
        role=role,
        actif=True,
        date_creation=datetime.utcnow(),
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    log_action(
        "CREATION_UTILISATEUR",
        "UTILISATEUR",
        user.id_utilisateur,
        f"{matricule} ({role})",
        current_user.id_utilisateur,
    )
    db.session.commit()
    flash(f"Compte {matricule} créé avec succès.", "success")
    return redirect(url_for("admin.utilisateurs"))


@admin_bp.route("/utilisateurs/<int:user_id>/toggle", methods=["POST"])
@rh_required
def toggle_utilisateur(user_id: int):
    user = db.session.get(Utilisateur, user_id)
    if not user:
        flash("Utilisateur introuvable.", "danger")
        return redirect(url_for("admin.utilisateurs"))
    if user.id_utilisateur == current_user.id_utilisateur:
        flash("Vous ne pouvez pas désactiver votre propre compte.", "warning")
        return redirect(url_for("admin.utilisateurs"))
    user.actif = not user.actif
    log_action(
        "ACTIVATION_UTILISATEUR" if user.actif else "DESACTIVATION_UTILISATEUR",
        "UTILISATEUR",
        user.id_utilisateur,
        user.matricule,
        current_user.id_utilisateur,
    )
    db.session.commit()
    flash(f"Compte {user.matricule} {'activé' if user.actif else 'désactivé'}.", "info")
    return redirect(url_for("admin.utilisateurs"))


@admin_bp.route("/utilisateurs/<int:user_id>/reset-password", methods=["POST"])
@rh_required
def reset_password(user_id: int):
    user = db.session.get(Utilisateur, user_id)
    if not user:
        flash("Utilisateur introuvable.", "danger")
        return redirect(url_for("admin.utilisateurs"))
    new_pwd = request.form.get("new_password") or "Demo2026!"
    user.set_password(new_pwd)
    log_action(
        "REINITIALISATION_MOT_DE_PASSE",
        "UTILISATEUR",
        user.id_utilisateur,
        user.matricule,
        current_user.id_utilisateur,
    )
    db.session.commit()
    flash(f"Mot de passe réinitialisé pour {user.matricule}.", "success")
    return redirect(url_for("admin.utilisateurs"))


@admin_bp.route("/journal")
@rh_required
def journal():
    page = max(1, request.args.get("page", 1, type=int))
    action_filter = request.args.get("action", "")
    query = JournalAction.query
    if action_filter:
        query = query.filter(JournalAction.action == action_filter)
    pagination = query.order_by(JournalAction.date_action.desc()).paginate(
        page=page, per_page=25, error_out=False
    )
    distinct_actions = [
        r[0]
        for r in db.session.query(JournalAction.action)
        .distinct()
        .order_by(JournalAction.action.asc())
        .all()
    ]
    return render_template(
        "admin/journal.html",
        pagination=pagination,
        distinct_actions=distinct_actions,
        action_filter=action_filter,
    )


@admin_bp.route("/parametres", methods=["GET", "POST"])
@rh_required
def parametres():
    app_obj = current_app._get_current_object()
    settings = load_runtime_settings(app_obj)

    if request.method == "POST":
        try:
            w_votes = float(request.form.get("priority_weight_votes", 0.5))
            w_age = float(request.form.get("priority_weight_age", 0.3))
            w_freq = float(request.form.get("priority_weight_freq", 0.2))
            clustering_threshold = float(request.form.get("clustering_threshold", 0.5))
            sentiment_low = float(request.form.get("sentiment_low_confidence", 0.65))
            anonymize = request.form.get("anonymize_employees") == "1"
        except ValueError:
            flash("Veuillez saisir des valeurs numériques valides.", "danger")
            return render_template("admin/parametres.html", settings=settings)

        errors = validate_priority_weights(w_votes, w_age, w_freq)
        if not (0.15 <= clustering_threshold <= 0.95):
            errors.append("Le seuil de clustering doit être compris entre 0.15 et 0.95.")
        if not (0.40 <= sentiment_low <= 0.95):
            errors.append("Le seuil de confiance sentiment doit être compris entre 0.40 et 0.95.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("admin/parametres.html", settings=settings)

        new_settings = {
            "priority_weight_votes": round(w_votes, 2),
            "priority_weight_age": round(w_age, 2),
            "priority_weight_freq": round(w_freq, 2),
            "clustering_threshold": round(clustering_threshold, 2),
            "sentiment_low_confidence": round(sentiment_low, 2),
            "anonymize_employees": anonymize,
        }
        save_runtime_settings(new_settings, app_obj)
        log_action(
            "MODIFICATION_PARAMETRES",
            "CONFIG",
            details=str(new_settings),
            id_utilisateur=current_user.id_utilisateur,
            commit=True,
        )
        flash("Paramètres métier sauvegardés et appliqués immédiatement.", "success")
        return redirect(url_for("admin.parametres"))

    backups = sorted(BACKUPS_DIR.glob("*.db"), reverse=True) if BACKUPS_DIR.exists() else []
    return render_template(
        "admin/parametres.html",
        settings=settings,
        backups=backups,
        model_info=get_sentiment_model_info(),
        nlp_engine=get_nlp_engine_name(),
    )


@admin_bp.route("/sauvegarde", methods=["POST"])
@rh_required
def sauvegarde():
    db_path = INSTANCE_DIR / "feedbackflow.db"
    if not db_path.exists():
        flash("Fichier de base de données introuvable.", "danger")
        return redirect(url_for("admin.parametres"))
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    dest = BACKUPS_DIR / f"feedbackflow_backup_{stamp}.db"
    shutil.copy2(db_path, dest)
    log_action(
        "SAUVEGARDE_DB",
        "SYSTEME",
        details=f"Sauvegarde créée : {dest.name}",
        id_utilisateur=current_user.id_utilisateur,
        commit=True,
    )
    flash(f"Sauvegarde créée avec succès : {dest.name}", "success")
    return redirect(url_for("admin.parametres"))
