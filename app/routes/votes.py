"""Routes de vote sécurisé (AJAX JSON et fallback HTML)."""
from __future__ import annotations

from flask import Blueprint, flash, jsonify, redirect, request, url_for
from flask_login import current_user, login_required

from app.services.priority import compute_suggestion_priority
from app.services.voting import cast_vote

votes_bp = Blueprint("votes", __name__)


@votes_bp.route("/api/votes/<int:suggestion_id>", methods=["POST"])
@login_required
def api_vote(suggestion_id: int):
    result = cast_vote(current_user.id_utilisateur, suggestion_id)
    prio = compute_suggestion_priority(suggestion_id)
    result["score_priorite"] = prio["score"] if prio else 0.0
    result["priorite_label"] = prio["label"] if prio else "Faible"
    result["priorite_badge"] = prio["badge_class"] if prio else "priority-faible"

    status_code = 201 if result["ok"] else (409 if result["code"] == "DUPLICATE" else 400)
    return jsonify(result), status_code


@votes_bp.route("/votes/<int:suggestion_id>", methods=["POST"])
@login_required
def vote_form(suggestion_id: int):
    result = cast_vote(current_user.id_utilisateur, suggestion_id)
    flash(result["message"], "success" if result["ok"] else "warning")
    return redirect(
        request.referrer or url_for("suggestions.detail", suggestion_id=suggestion_id)
    )
