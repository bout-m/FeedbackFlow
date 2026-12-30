"""Décorateurs d'autorisation côté serveur et utilitaires de routes."""
from __future__ import annotations

from functools import wraps
from flask import abort, flash, jsonify, redirect, request, url_for
from flask_login import current_user


def _wants_json() -> bool:
    return (
        request.accept_mimetypes.best == "application/json"
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or request.path.startswith("/api/")
    )


def rh_required(view_func):
    """Restreint strictement l'accès aux comptes de rôle RH."""

    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            if _wants_json():
                return jsonify({"ok": False, "error": "Authentification requise."}), 401
            flash("Veuillez vous connecter pour accéder à cette page.", "warning")
            return redirect(url_for("auth.login", next=request.url))
        if not current_user.is_rh:
            if _wants_json():
                return (
                    jsonify(
                        {
                            "ok": False,
                            "error": "Accès réservé aux responsables RH.",
                        }
                    ),
                    403,
                )
            abort(403)
        return view_func(*args, **kwargs)

    return wrapper


def employe_or_rh_required(view_func):
    """Autorise tout utilisateur authentifié et actif."""

    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            if _wants_json():
                return jsonify({"ok": False, "error": "Authentification requise."}), 401
            return redirect(url_for("auth.login", next=request.url))
        if not current_user.actif:
            abort(403)
        return view_func(*args, **kwargs)

    return wrapper
