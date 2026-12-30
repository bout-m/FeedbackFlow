"""Routes du tableau de bord analytique interactif RH (Plotly + filtres temps réel)."""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from app.models.theme import Theme
from app.services.statistics import build_dashboard_payload
from app.utils.decorators import rh_required

dashboard_bp = Blueprint("dashboard", __name__)


def _extract_filters(args) -> dict:
    return {
        "date_debut": args.get("date_debut", ""),
        "date_fin": args.get("date_fin", ""),
        "theme": args.get("theme", "all"),
        "statut": args.get("statut", "all"),
        "sentiment": args.get("sentiment", "all"),
        "priorite": args.get("priorite", "all"),
    }


@dashboard_bp.route("/admin/dashboard")
@rh_required
def dashboard():
    filters = _extract_filters(request.args)
    payload = build_dashboard_payload(filters=filters)
    themes = Theme.query.filter_by(actif=True).order_by(Theme.nom_theme.asc()).all()
    return render_template(
        "admin/dashboard.html",
        payload=payload,
        filters=filters,
        themes=themes,
    )


@dashboard_bp.route("/api/dashboard/data")
@rh_required
def dashboard_data():
    filters = _extract_filters(request.args)
    payload = build_dashboard_payload(filters=filters)
    return jsonify({"ok": True, **payload})
