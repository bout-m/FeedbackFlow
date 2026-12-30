"""Service d'export Excel multi-feuilles (OpenPyXL) — 8 feuilles formatées."""
from __future__ import annotations

import io
from collections import Counter
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.models.groupe import Groupe
from app.models.historique import HistoriqueStatut
from app.services.statistics import (
    compute_delay_analytics,
    compute_kpis,
    get_filtered_dataset,
)
from app.utils.helpers import STATUT_LABELS

INDIGO_FILL = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
MIDNIGHT_FILL = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10, name="Calibri")
TITLE_FONT = Font(color="0F172A", bold=True, size=14, name="Calibri")
BODY_FONT = Font(color="1E293B", size=10, name="Calibri")
BOLD_FONT = Font(color="0F172A", bold=True, size=10, name="Calibri")

THIN_BORDER = Border(
    left=Side(style="thin", color="E2E8F0"),
    right=Side(style="thin", color="E2E8F0"),
    top=Side(style="thin", color="E2E8F0"),
    bottom=Side(style="thin", color="E2E8F0"),
)

SENTIMENT_FILLS = {
    "Positif": PatternFill(start_color="D1FAE5", end_color="D1FAE5", fill_type="solid"),
    "Neutre": PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid"),
    "Négatif": PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
}

PRIORITY_FILLS = {
    "Critique": PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
    "Élevée": PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
    "Moyenne": PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid"),
    "Faible": PatternFill(start_color="D1FAE5", end_color="D1FAE5", fill_type="solid"),
}


def _style_table(ws, start_row: int = 1, max_width: int = 55) -> None:
    """Applique l'en-tête Indigo, le zébrage, les bordures et l'ajustement automatique."""
    ws.views.sheetView[0].showGridLines = True
    for col_idx in range(1, ws.max_column + 1):
        cell = ws.cell(row=start_row, column=col_idx)
        cell.fill = INDIGO_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[start_row].height = 24

    for row_idx in range(start_row + 1, ws.max_row + 1):
        ws.row_dimensions[row_idx].height = 20
        is_zebra = (row_idx - start_row) % 2 == 0
        for col_idx in range(1, ws.max_column + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            if not c.font or c.font == Font():
                c.font = BODY_FONT
            if is_zebra and c.fill.fill_type is None:
                c.fill = ZEBRA_FILL
            c.border = THIN_BORDER
            c.alignment = Alignment(vertical="center", wrap_text=False)

    # Largeur auto
    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 10
        for row_idx in range(start_row, min(ws.max_row + 1, start_row + 120)):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[col_letter].width = min(max_width, max_len + 4)

    ws.freeze_panes = f"A{start_row + 1}"


def generate_excel_report(filters: dict | None = None, period_label: str = "Toutes périodes") -> io.BytesIO:
    """Génère un classeur Excel professionnel contenant exactement 8 feuilles formatées."""
    dataset = get_filtered_dataset(filters=filters, include_archived=False)
    kpis = compute_kpis(dataset)
    delays = compute_delay_analytics(dataset)

    wb = Workbook()

    # ---------- 1. Synthèse ----------
    ws1 = wb.active
    ws1.title = "Synthèse"
    ws1.merge_cells("A1:D1")
    ws1["A1"] = "FeedbackFlow — Rapport de Synthèse RH"
    ws1["A1"].font = Font(color="FFFFFF", bold=True, size=15, name="Calibri")
    ws1["A1"].fill = MIDNIGHT_FILL
    ws1["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 32

    ws1["A2"] = "Période analysée"
    ws1["B2"] = period_label
    ws1["C2"] = "Date de génération"
    ws1["D2"] = datetime.utcnow().strftime("%d/%m/%Y %H:%M")
    ws1["A2"].font = BOLD_FONT
    ws1["C2"].font = BOLD_FONT

    ws1.append([])
    ws1.append(["Indicateur clé (KPI)", "Valeur", "Unité / Détail", "Catégorie"])
    kpi_entries = [
        ("Nombre total de suggestions", kpis["total_suggestions"], "suggestions", "Volume"),
        ("Nombre total de votes", kpis["total_votes"], "votes uniques", "Engagement"),
        ("Employés participants", kpis["employes_participants"], "auteurs & votants", "Engagement"),
        ("Moyenne de votes par suggestion", kpis["moyenne_votes"], "votes / suggestion", "Engagement"),
        ("Suggestions sans vote", kpis["nb_sans_vote"], "restent classées", "Engagement"),
        ("Suggestions reçues", kpis["recu"], "statut Reçu", "Workflow"),
        ("Suggestions étudiées", kpis["etudie"], "statut Étudié", "Workflow"),
        ("Suggestions retenues", kpis["retenu"], "statut Retenu", "Workflow"),
        ("Suggestions réalisées", kpis["realise"], "statut Réalisé", "Workflow"),
        ("Taux de réalisation", kpis["taux_realisation"], "%", "Performance"),
        ("Délai total moyen (DT)", kpis["delai_moyen"] if kpis["delai_moyen"] is not None else "—", "jours (réalisées)", "Performance"),
        ("Sentiment positif", kpis["pct_positif"], f"% ({kpis['nb_positif']})", "NLP"),
        ("Sentiment neutre", kpis["pct_neutre"], f"% ({kpis['nb_neutre']})", "NLP"),
        ("Sentiment négatif", kpis["pct_negatif"], f"% ({kpis['nb_negatif']})", "NLP"),
        ("Groupes de similarité actifs", kpis["nb_groupes"], "groupes", "Clustering"),
        ("Suggestions critiques ouvertes", kpis["nb_critiques"], "score ≥ 75", "Priorité"),
    ]
    for row in kpi_entries:
        ws1.append(list(row))
    _style_table(ws1, start_row=4)

    # ---------- 2. Suggestions ----------
    ws2 = wb.create_sheet("Suggestions")
    ws2.append(
        [
            "ID", "Titre", "Texte original", "Thème", "Auteur (Matricule)",
            "Date création", "Statut", "Date réalisation", "Votes",
            "Sentiment", "Confiance (%)", "Groupe", "Score Priorité", "Niveau",
        ]
    )
    for r in dataset:
        s = r["suggestion"]
        ws2.append(
            [
                r["id_suggestion"],
                r["titre"],
                s.texte_original,
                r["theme_nom"],
                r["auteur_matricule"],
                r["date_creation"].strftime("%Y-%m-%d") if r["date_creation"] else "",
                r["statut_label"],
                r["date_realisation"].strftime("%Y-%m-%d") if r["date_realisation"] else "",
                r["votes"],
                r["sentiment_label"],
                round(r["sentiment_confiance"] * 100, 1),
                r["groupe_nom"] or "Aucun",
                r["score_priorite"],
                r["priorite_label"],
            ]
        )
    _style_table(ws2, start_row=1, max_width=50)
    for row_idx in range(2, ws2.max_row + 1):
        sc = ws2.cell(row=row_idx, column=10)
        if sc.value in SENTIMENT_FILLS:
            sc.fill = SENTIMENT_FILLS[sc.value]
        pc = ws2.cell(row=row_idx, column=14)
        if pc.value in PRIORITY_FILLS:
            pc.fill = PRIORITY_FILLS[pc.value]

    # ---------- 3. Priorités ----------
    ws3 = wb.create_sheet("Priorités")
    ws3.append(
        [
            "Rang", "ID", "Titre", "Thème", "Votes", "Ancienneté (j)",
            "Fréquence thème", "Score /100", "Niveau", "Statut",
        ]
    )
    sorted_prio = sorted(
        dataset, key=lambda r: (r["rang_priorite"], r["id_suggestion"])
    )
    for r in sorted_prio:
        ws3.append(
            [
                r["rang_priorite"],
                r["id_suggestion"],
                r["titre"],
                r["theme_nom"],
                r["votes"],
                r["anciennete"],
                r["freq_theme"],
                r["score_priorite"],
                r["priorite_label"],
                r["statut_label"],
            ]
        )
    _style_table(ws3, start_row=1)
    for row_idx in range(2, ws3.max_row + 1):
        pc = ws3.cell(row=row_idx, column=9)
        if pc.value in PRIORITY_FILLS:
            pc.fill = PRIORITY_FILLS[pc.value]

    # ---------- 4. Sentiments ----------
    ws4 = wb.create_sheet("Sentiments")
    ws4.append(
        [
            "ID", "Titre", "Thème", "Sentiment détecté", "Sentiment corrigé",
            "Sentiment effectif", "Confiance (%)", "Modèle NLP", "Date analyse",
        ]
    )
    for r in dataset:
        analyse = r["suggestion"].derniere_analyse
        ws4.append(
            [
                r["id_suggestion"],
                r["titre"],
                r["theme_nom"],
                analyse.sentiment_detecte if analyse else "NEUTRE",
                analyse.sentiment_corrige if (analyse and analyse.sentiment_corrige) else "—",
                r["sentiment_label"],
                round(r["sentiment_confiance"] * 100, 1),
                analyse.modele if analyse else "—",
                analyse.date_analyse.strftime("%Y-%m-%d %H:%M") if analyse else "—",
            ]
        )
    _style_table(ws4, start_row=1)
    for row_idx in range(2, ws4.max_row + 1):
        sc = ws4.cell(row=row_idx, column=6)
        if sc.value in SENTIMENT_FILLS:
            sc.fill = SENTIMENT_FILLS[sc.value]

    # ---------- 5. Thèmes ----------
    ws5 = wb.create_sheet("Thèmes")
    ws5.append(
        [
            "Thème", "Total suggestions", "Total votes", "Score priorité moyen",
            "Positif", "Neutre", "Négatif", "Réalisées", "Taux réalisation (%)",
        ]
    )
    themes_seen = sorted({r["theme_nom"] for r in dataset})
    for tname in themes_seen:
        items = [r for r in dataset if r["theme_nom"] == tname]
        cnt = len(items)
        votes_t = sum(r["votes"] for r in items)
        avg_p = round(sum(r["score_priorite"] for r in items) / cnt, 1) if cnt else 0
        sc = Counter(r["sentiment"] for r in items)
        real_t = sum(1 for r in items if r["statut"] == "REALISE")
        ws5.append(
            [
                tname,
                cnt,
                votes_t,
                avg_p,
                sc.get("POSITIF", 0),
                sc.get("NEUTRE", 0),
                sc.get("NEGATIF", 0),
                real_t,
                round((real_t / cnt) * 100, 1) if cnt else 0.0,
            ]
        )
    _style_table(ws5, start_row=1)

    # ---------- 6. Groupes ----------
    ws6 = wb.create_sheet("Groupes")
    ws6.append(
        ["ID Groupe", "Nom du groupe", "Type", "Verrouillé", "Nb suggestions", "ID Suggestions", "Description"]
    )
    for g in Groupe.query.filter_by(actif=True).order_by(Groupe.id_groupe.asc()).all():
        members = [s.id_suggestion for s in g.suggestions.filter_by(archive=False).all()]
        ws6.append(
            [
                g.id_groupe,
                g.nom_groupe,
                g.type_creation,
                "Oui" if g.est_verrouille else "Non",
                len(members),
                ", ".join(f"#{i}" for i in members),
                g.description or "",
            ]
        )
    _style_table(ws6, start_row=1, max_width=55)

    # ---------- 7. Délais ----------
    ws7 = wb.create_sheet("Délais")
    ws7.append(
        [
            "Thème", "Total", "Réalisées (n)",
            "D1 Moy. (j)", "D2 Moy. (j)", "D3 Moy. (j)",
            "DT Moy. (j)", "DT Médiane (j)", "DT Min (j)", "DT Max (j)", "Attente moy. ouvertes (j)",
        ]
    )
    for t in delays["par_theme"]:
        ws7.append(
            [
                t["theme"],
                t["total"],
                t["DT"]["count"],
                t["D1"]["mean"] if t["D1"]["mean"] is not None else "—",
                t["D2"]["mean"] if t["D2"]["mean"] is not None else "—",
                t["D3"]["mean"] if t["D3"]["mean"] is not None else "—",
                t["DT"]["mean"] if t["DT"]["mean"] is not None else "—",
                t["DT"]["median"] if t["DT"]["median"] is not None else "—",
                t["DT"]["min"] if t["DT"]["min"] is not None else "—",
                t["DT"]["max"] if t["DT"]["max"] is not None else "—",
                t["attente"]["mean"] if t["attente"]["mean"] is not None else "—",
            ]
        )
    _style_table(ws7, start_row=1)

    # ---------- 8. Historique ----------
    ws8 = wb.create_sheet("Historique")
    ws8.append(
        ["ID Hist.", "ID Suggestion", "Titre", "Ancien statut", "Nouveau statut", "Date changement", "Responsable", "Commentaire"]
    )
    s_ids = [r["id_suggestion"] for r in dataset]
    if s_ids:
        hist_rows = (
            HistoriqueStatut.query.filter(HistoriqueStatut.id_suggestion.in_(s_ids))
            .order_by(HistoriqueStatut.date_changement.desc())
            .all()
        )
        for h in hist_rows:
            ws8.append(
                [
                    h.id_historique,
                    h.id_suggestion,
                    h.suggestion.titre if h.suggestion else "",
                    STATUT_LABELS.get(h.ancien_statut, "Création") if h.ancien_statut else "Création",
                    STATUT_LABELS.get(h.nouveau_statut, h.nouveau_statut),
                    h.date_changement.strftime("%Y-%m-%d %H:%M") if h.date_changement else "",
                    h.utilisateur.nom_complet if h.utilisateur else "—",
                    h.commentaire or "",
                ]
            )
    _style_table(ws8, start_row=1, max_width=48)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
