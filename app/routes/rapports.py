"""Routes de reporting, export PDF/Excel/CSV et import en masse CSV."""
from __future__ import annotations

from datetime import datetime
from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user

from app.models.theme import Theme
from app.services.csv_export import export_suggestions_csv, import_suggestions_csv
from app.services.excel_export import generate_excel_report
from app.services.pdf_export import generate_pdf_report
from app.services.statistics import get_filtered_dataset
from app.utils.decorators import rh_required
from app.utils.helpers import log_action

rapports_bp = Blueprint("rapports", __name__, url_prefix="/admin/rapports")


def _build_filters_and_label(args) -> tuple[dict, str]:
    filters = {
        "date_debut": args.get("date_debut", ""),
        "date_fin": args.get("date_fin", ""),
        "theme": args.get("theme", "all"),
        "statut": args.get("statut", "all"),
        "sentiment": args.get("sentiment", "all"),
        "priorite": args.get("priorite", "all"),
    }
    if filters["date_debut"] and filters["date_fin"]:
        period = f"Du {filters['date_debut']} au {filters['date_fin']}"
    elif filters["date_debut"]:
        period = f"Depuis le {filters['date_debut']}"
    elif filters["date_fin"]:
        period = f"Jusqu'au {filters['date_fin']}"
    else:
        period = "Toutes périodes"
    return filters, period


@rapports_bp.route("")
@rapports_bp.route("/")
@rh_required
def index():
    filters, period_label = _build_filters_and_label(request.args)
    dataset = get_filtered_dataset(filters=filters, include_archived=False)
    themes = Theme.query.filter_by(actif=True).order_by(Theme.nom_theme.asc()).all()
    return render_template(
        "admin/rapports.html",
        filters=filters,
        period_label=period_label,
        total_filtre=len(dataset),
        themes=themes,
    )


@rapports_bp.route("/pdf")
@rh_required
def export_pdf():
    filters, period_label = _build_filters_and_label(request.args)
    buf = generate_pdf_report(filters=filters, period_label=period_label)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M")
    log_action(
        "EXPORT_PDF",
        "RAPPORT",
        details=f"Période: {period_label}, filtres={filters}",
        id_utilisateur=current_user.id_utilisateur,
        commit=True,
    )
    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"FeedbackFlow_Rapport_{stamp}.pdf",
    )


@rapports_bp.route("/excel")
@rh_required
def export_excel():
    filters, period_label = _build_filters_and_label(request.args)
    buf = generate_excel_report(filters=filters, period_label=period_label)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M")
    log_action(
        "EXPORT_EXCEL",
        "RAPPORT",
        details=f"Période: {period_label}, 8 feuilles générées.",
        id_utilisateur=current_user.id_utilisateur,
        commit=True,
    )
    return send_file(
        buf,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"FeedbackFlow_Donnees_{stamp}.xlsx",
    )


@rapports_bp.route("/csv")
@rh_required
def export_csv():
    filters, period_label = _build_filters_and_label(request.args)
    buf = export_suggestions_csv(filters=filters)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M")
    log_action(
        "EXPORT_CSV",
        "RAPPORT",
        details=f"Période: {period_label}",
        id_utilisateur=current_user.id_utilisateur,
        commit=True,
    )
    return send_file(
        buf,
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name=f"FeedbackFlow_Suggestions_{stamp}.csv",
    )


@rapports_bp.route("/import-csv", methods=["POST"])
@rh_required
def import_csv():
    file = request.files.get("csv_file")
    if not file or not file.filename:
        flash("Veuillez sélectionner un fichier CSV.", "danger")
        return redirect(url_for("rapports.index"))
    if not file.filename.lower().endswith(".csv"):
        flash("Seuls les fichiers au format .csv sont acceptés.", "danger")
        return redirect(url_for("rapports.index"))

    res = import_suggestions_csv(file.stream, actor_id=current_user.id_utilisateur)
    if res["importees"] > 0:
        flash(
            f"{res['importees']} suggestion(s) importée(s) et analysée(s) avec succès.",
            "success",
        )
    for err in res["erreurs"][:5]:
        flash(err, "warning")
    if res["importees"] == 0 and not res["erreurs"]:
        flash("Aucune ligne valide trouvée dans le fichier CSV.", "warning")
    return redirect(url_for("rapports.index"))
