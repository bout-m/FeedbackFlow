"""Routes d'authentification, profil utilisateur et notifications."""
from __future__ import annotations

from datetime import datetime
from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.models.notification import Notification
from app.models.utilisateur import Utilisateur
from app.utils.helpers import log_action
from app.utils.validators import validate_email

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/")
def index():
    """Redirige vers le tableau de bord adapté au rôle ou vers la page de connexion."""
    if current_user.is_authenticated:
        if current_user.is_rh:
            return redirect(url_for("dashboard.dashboard"))
        return redirect(url_for("employe.accueil"))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Connexion sécurisée par email/matricule et mot de passe."""
    if current_user.is_authenticated:
        return redirect(
            url_for("dashboard.dashboard") if current_user.is_rh else url_for("employe.accueil")
        )

    if request.method == "POST":
        identifiant = (request.form.get("email") or "").strip().lower()
        mot_de_passe = request.form.get("password") or ""
        remember = bool(request.form.get("remember"))

        if not identifiant or not mot_de_passe:
            flash("Veuillez saisir votre adresse email (ou matricule) et votre mot de passe.", "danger")
            return render_template("auth/login.html")

        user = (
            Utilisateur.query.filter(
                (db.func.lower(Utilisateur.email) == identifiant)
                | (db.func.lower(Utilisateur.matricule) == identifiant)
            ).first()
        )
        if not user or not user.check_password(mot_de_passe):
            flash("Identifiants incorrects. Veuillez réessayer.", "danger")
            return render_template("auth/login.html")

        if not user.actif:
            flash("Ce compte est désactivé. Contactez un responsable RH.", "warning")
            return render_template("auth/login.html")

        login_user(user, remember=remember)
        log_action(
            action="CONNEXION",
            entite="UTILISATEUR",
            id_entite=user.id_utilisateur,
            details=f"Connexion réussie ({user.role}).",
            id_utilisateur=user.id_utilisateur,
            commit=True,
        )
        flash(f"Bienvenue, {user.prenom} !", "success")
        next_page = request.args.get("next")
        if next_page and next_page.startswith("/") and not next_page.startswith("//"):
            return redirect(next_page)
        return redirect(
            url_for("dashboard.dashboard") if user.is_rh else url_for("employe.accueil")
        )

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Inscription d'un nouveau compte employé."""
    if current_user.is_authenticated:
        return redirect(url_for("employe.accueil"))

    if request.method == "POST":
        prenom = (request.form.get("prenom") or "").strip()
        nom = (request.form.get("nom") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""

        errors = []
        if not prenom or not nom:
            errors.append("Le nom et le prénom sont obligatoires.")
        if not validate_email(email):
            errors.append("Veuillez saisir une adresse email valide.")
        if len(password) < 6:
            errors.append("Le mot de passe doit contenir au moins 6 caractères.")
        if password != confirm:
            errors.append("Les mots de passe ne correspondent pas.")
        if email and Utilisateur.query.filter(db.func.lower(Utilisateur.email) == email).first():
            errors.append("Cette adresse email est déjà utilisée.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("auth/register.html")

        # Génération d'un matricule unique
        last_count = Utilisateur.query.count() + 1
        matricule = f"EMP{last_count:03d}"
        while Utilisateur.query.filter_by(matricule=matricule).first():
            last_count += 1
            matricule = f"EMP{last_count:03d}"

        user = Utilisateur(
            matricule=matricule,
            prenom=prenom,
            nom=nom,
            email=email,
            role="EMPLOYE",
            actif=True,
            date_creation=datetime.utcnow(),
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        log_action(
            action="INSCRIPTION",
            entite="UTILISATEUR",
            id_entite=user.id_utilisateur,
            details=f"Nouveau compte employé {matricule}.",
            id_utilisateur=user.id_utilisateur,
        )
        db.session.commit()
        login_user(user)
        flash(f"Compte créé avec succès ! Votre matricule est {matricule}.", "success")
        return redirect(url_for("employe.accueil"))

    return render_template("auth/register.html")


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    log_action(
        action="DECONNEXION",
        entite="UTILISATEUR",
        id_entite=current_user.id_utilisateur,
        id_utilisateur=current_user.id_utilisateur,
        commit=True,
    )
    logout_user()
    flash("Vous avez été déconnecté avec succès.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profil", methods=["GET", "POST"])
@login_required
def profil():
    """Consultation du profil et changement sécurisé du mot de passe."""
    if request.method == "POST":
        action = request.form.get("action")
        if action == "password":
            old_pwd = request.form.get("old_password") or ""
            new_pwd = request.form.get("new_password") or ""
            confirm = request.form.get("confirm_password") or ""
            if not current_user.check_password(old_pwd):
                flash("L'ancien mot de passe est incorrect.", "danger")
            elif len(new_pwd) < 6:
                flash("Le nouveau mot de passe doit contenir au moins 6 caractères.", "danger")
            elif new_pwd != confirm:
                flash("Les nouveaux mots de passe ne correspondent pas.", "danger")
            else:
                current_user.set_password(new_pwd)
                log_action(
                    action="MODIFICATION_MOT_DE_PASSE",
                    entite="UTILISATEUR",
                    id_entite=current_user.id_utilisateur,
                    id_utilisateur=current_user.id_utilisateur,
                )
                db.session.commit()
                flash("Votre mot de passe a été mis à jour avec succès.", "success")
        elif action == "info":
            prenom = (request.form.get("prenom") or "").strip()
            nom = (request.form.get("nom") or "").strip()
            if not prenom or not nom:
                flash("Le nom et le prénom ne peuvent pas être vides.", "danger")
            else:
                current_user.prenom = prenom
                current_user.nom = nom
                db.session.commit()
                flash("Informations de profil mises à jour.", "success")

    nb_suggestions = current_user.suggestions.filter_by(archive=False).count()
    nb_votes = current_user.votes.count()
    nb_realisees = current_user.suggestions.filter_by(statut="REALISE", archive=False).count()
    return render_template(
        "auth/profil.html",
        nb_suggestions=nb_suggestions,
        nb_votes=nb_votes,
        nb_realisees=nb_realisees,
    )


@auth_bp.route("/notifications")
@login_required
def notifications():
    """Liste des notifications internes de l'utilisateur."""
    items = (
        Notification.query.filter_by(id_utilisateur=current_user.id_utilisateur)
        .order_by(Notification.date_creation.desc())
        .limit(100)
        .all()
    )
    return render_template("auth/notifications.html", notifications=items)


@auth_bp.route("/api/notifications/<int:notif_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notif_id: int):
    notif = Notification.query.filter_by(
        id_notification=notif_id, id_utilisateur=current_user.id_utilisateur
    ).first_or_404()
    notif.lu = True
    db.session.commit()
    unread = Notification.query.filter_by(
        id_utilisateur=current_user.id_utilisateur, lu=False
    ).count()
    return jsonify({"ok": True, "unread": unread})


@auth_bp.route("/api/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    Notification.query.filter_by(
        id_utilisateur=current_user.id_utilisateur, lu=False
    ).update({"lu": True})
    db.session.commit()
    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
        return jsonify({"ok": True, "unread": 0})
    flash("Toutes vos notifications ont été marquées comme lues.", "success")
    return redirect(url_for("auth.notifications"))
