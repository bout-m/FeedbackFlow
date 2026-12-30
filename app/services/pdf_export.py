"""Service de génération de rapports PDF exécutifs (ReportLab + graphiques Matplotlib)."""
from __future__ import annotations

import io
from datetime import datetime
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.statistics import (
    build_dashboard_payload,
    compute_delay_analytics,
    compute_kpis,
    generate_recommendations,
    get_filtered_dataset,
)
from app.utils.helpers import format_date_fr

# Palette FeedbackFlow
INDIGO = colors.HexColor("#4F46E5")
MIDNIGHT = colors.HexColor("#0F172A")
SLATE_LIGHT = colors.HexColor("#F8FAFC")
SLATE_BORDER = colors.HexColor("#E2E8F0")
SLATE_TEXT = colors.HexColor("#1E293B")
SLATE_MUTED = colors.HexColor("#64748B")
SUCCESS = colors.HexColor("#10B981")
WARNING = colors.HexColor("#F59E0B")
DANGER = colors.HexColor("#EF4444")


def _make_bar_chart(labels: list[str], values: list[float], colors_list: list[str], title: str, xlabel: str = "") -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(6.8, 3.2), dpi=160)
    fig.patch.set_facecolor("white")
    y_pos = np.arange(len(labels))
    bars = ax.barh(y_pos, values, color=colors_list or "#4F46E5", height=0.62, edgecolor="none")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8, color="#1E293B")
    ax.invert_yaxis()
    ax.set_title(title, fontsize=10, fontweight="bold", color="#0F172A", pad=10, loc="left")
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=8, color="#64748B")
    ax.grid(axis="x", linestyle="--", alpha=0.35, color="#CBD5E1")
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    for bar, val in zip(bars, values):
        ax.text(
            bar.get_width() + max(values, default=1) * 0.02,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.0f}" if float(val).is_integer() else f"{val:.1f}",
            va="center",
            fontsize=7.5,
            color="#334155",
            fontweight="bold",
        )
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def _make_donut_chart(labels: list[str], values: list[float], colors_list: list[str], title: str) -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(4.4, 3.1), dpi=160)
    fig.patch.set_facecolor("white")
    total = sum(values)
    if total == 0:
        ax.text(0.5, 0.5, "Aucune donnée", ha="center", va="center", color="#64748B")
        ax.axis("off")
    else:
        wedges, texts, autotexts = ax.pie(
            values,
            labels=None,
            colors=colors_list,
            autopct=lambda p: f"{p:.0f}%" if p >= 5 else "",
            startangle=140,
            pctdistance=0.77,
            wedgeprops={"width": 0.44, "edgecolor": "white", "linewidth": 2},
        )
        for at in autotexts:
            at.set_color("white")
            at.set_fontsize(8)
            at.set_fontweight("bold")
        ax.legend(
            wedges,
            [f"{lbl} ({val})" for lbl, val in zip(labels, values)],
            loc="lower center",
            bbox_to_anchor=(0.5, -0.18),
            ncol=2,
            frameon=False,
            fontsize=7.5,
        )
    ax.set_title(title, fontsize=10, fontweight="bold", color="#0F172A", pad=8)
    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def _header_footer(canvas, doc):
    canvas.saveState()
    if doc.page > 1:
        # En-tête discret
        canvas.setStrokeColor(SLATE_BORDER)
        canvas.setLineWidth(0.6)
        canvas.line(1.8 * cm, A4[1] - 1.5 * cm, A4[0] - 1.8 * cm, A4[1] - 1.5 * cm)
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(INDIGO)
        canvas.drawString(1.8 * cm, A4[1] - 1.25 * cm, "FeedbackFlow")
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SLATE_MUTED)
        canvas.drawRightString(
            A4[0] - 1.8 * cm, A4[1] - 1.25 * cm, "Rapport Exécutif RH — Confidentiel"
        )
        # Pied de page
        canvas.line(1.8 * cm, 1.45 * cm, A4[0] - 1.8 * cm, 1.45 * cm)
        canvas.drawString(
            1.8 * cm,
            1.0 * cm,
            f"Généré le {format_date_fr(datetime.utcnow(), include_time=True)}",
        )
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Page {doc.page}")
    canvas.restoreState()


def generate_pdf_report(filters: dict | None = None, period_label: str = "Toutes périodes") -> io.BytesIO:
    """Génère un rapport PDF exécutif complet et retourne un buffer BytesIO."""
    filters = filters or {}
    payload = build_dashboard_payload(filters=filters)
    dataset = get_filtered_dataset(filters=filters, include_archived=False)
    kpis = payload["kpis"]
    delays = compute_delay_analytics(dataset)
    recommendations = payload["recommendations"]
    charts = payload["charts"]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=2.1 * cm,
        bottomMargin=1.9 * cm,
        title="Rapport Exécutif FeedbackFlow",
        author="FeedbackFlow RH Analytics",
    )

    styles = getSampleStyleSheet()
    s_title = ParagraphStyle(
        "FFTitle", parent=styles["Title"], fontSize=28, leading=34, textColor=MIDNIGHT, alignment=0, spaceAfter=10
    )
    s_subtitle = ParagraphStyle(
        "FFSub", parent=styles["Normal"], fontSize=13, leading=18, textColor=SLATE_MUTED, spaceAfter=20
    )
    s_h1 = ParagraphStyle(
        "FFH1", parent=styles["Heading1"], fontSize=14, leading=18, textColor=MIDNIGHT, spaceBefore=14, spaceAfter=8
    )
    s_h2 = ParagraphStyle(
        "FFH2", parent=styles["Heading2"], fontSize=11, leading=14, textColor=INDIGO, spaceBefore=10, spaceAfter=5
    )
    s_body = ParagraphStyle(
        "FFBody", parent=styles["Normal"], fontSize=9.2, leading=13.5, textColor=SLATE_TEXT, spaceAfter=6
    )
    s_small = ParagraphStyle(
        "FFSmall", parent=styles["Normal"], fontSize=8, leading=11, textColor=SLATE_MUTED
    )

    story = []

    # ============ PAGE DE COUVERTURE ============
    band = Table(
        [[Paragraph("<font color='white'><b>FEEDBACKFLOW</b> &nbsp;·&nbsp; ANALYSE RH &amp; NLP</font>", s_body)]],
        colWidths=[17.4 * cm],
    )
    band.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), INDIGO),
                ("LEFTPADDING", (0, 0), (-1, -1), 16),
                ("TOPPADDING", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
                ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ]
        )
    )
    story.append(band)
    story.append(Spacer(1, 3.2 * cm))
    story.append(Paragraph("Rapport de Synthèse<br/>&amp; Analyse des Feedbacks Internes", s_title))
    story.append(
        Paragraph(
            "Système intelligent de gestion et d'analyse des suggestions internes : "
            "sentiments NLP, regroupements sémantiques, priorités dynamiques et délais de traitement.",
            s_subtitle,
        )
    )
    story.append(HRFlowable(width="100%", thickness=2, color=INDIGO, spaceAfter=18))

    meta_data = [
        ["Période analysée", period_label],
        ["Date de génération", format_date_fr(datetime.utcnow(), include_time=True)],
        ["Périmètre", f"{kpis['total_suggestions']} suggestion(s) active(s) analysée(s)"],
        ["Votes comptabilisés", f"{kpis['total_votes']} vote(s) · {kpis['employes_participants']} participant(s)"],
        ["Taux de réalisation", f"{kpis['taux_realisation']} %"],
    ]
    meta_table = Table(meta_data, colWidths=[5.5 * cm, 11.9 * cm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SLATE_LIGHT),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("TEXTCOLOR", (0, 0), (0, -1), MIDNIGHT),
                ("TEXTCOLOR", (1, 0), (1, -1), SLATE_TEXT),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("PADDING", (0, 0), (-1, -1), 10),
                ("LINEBELOW", (0, 0), (-1, -2), 0.5, SLATE_BORDER),
                ("BOX", (0, 0), (-1, -1), 0.8, SLATE_BORDER),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 5.5 * cm))
    story.append(
        Paragraph(
            "Document généré automatiquement par <b>FeedbackFlow</b> pour la direction des Ressources Humaines. "
            "Périmètre strictement dédié aux feedbacks et propositions d'amélioration interne.",
            s_small,
        )
    )
    story.append(PageBreak())

    # ============ 1. SYNTHÈSE EXÉCUTIVE & KPI ============
    story.append(Paragraph("1. Synthèse exécutive et indicateurs clés (KPI)", s_h1))
    story.append(
        Paragraph(
            f"Sur le périmètre analysé, <b>{kpis['total_suggestions']} suggestions</b> ont été recensées, "
            f"cumulant <b>{kpis['total_votes']} votes</b> exprimés par <b>{kpis['employes_participants']} employés participants</b>. "
            f"Le taux de réalisation s'établit à <b>{kpis['taux_realisation']} %</b> "
            f"({kpis['realise']} suggestions réalisées) avec un délai total moyen de "
            f"<b>{kpis['delai_moyen'] if kpis['delai_moyen'] is not None else '—'} jours</b>.",
            s_body,
        )
    )
    story.append(Spacer(1, 0.3 * cm))

    kpi_rows = [
        [
            "Total suggestions", "Votes exprimés", "Participants", "Taux réalisation",
        ],
        [
            str(kpis["total_suggestions"]), str(kpis["total_votes"]),
            str(kpis["employes_participants"]), f"{kpis['taux_realisation']} %",
        ],
        [
            "Reçu / Étudié", "Retenu / Réalisé", "Critiques ouvertes", "Délai moyen (DT)",
        ],
        [
            f"{kpis['recu']} / {kpis['etudie']}", f"{kpis['retenu']} / {kpis['realise']}",
            str(kpis["nb_critiques"]),
            f"{kpis['delai_moyen']} j" if kpis["delai_moyen"] is not None else "—",
        ],
        [
            "Sentiment Positif", "Sentiment Neutre", "Sentiment Négatif", "Groupes détectés",
        ],
        [
            f"{kpis['pct_positif']} %", f"{kpis['pct_neutre']} %",
            f"{kpis['pct_negatif']} %", str(kpis["nb_groupes"]),
        ],
    ]
    kpi_tbl = Table(kpi_rows, colWidths=[4.35 * cm] * 4)
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BACKGROUND", (0, 0), (-1, 0), SLATE_LIGHT),
                ("BACKGROUND", (0, 2), (-1, 2), SLATE_LIGHT),
                ("BACKGROUND", (0, 4), (-1, 4), SLATE_LIGHT),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"),
                ("FONTNAME", (0, 4), (-1, 4), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("FONTSIZE", (0, 2), (-1, 2), 8),
                ("FONTSIZE", (0, 4), (-1, 4), 8),
                ("TEXTCOLOR", (0, 0), (-1, 0), SLATE_MUTED),
                ("TEXTCOLOR", (0, 2), (-1, 2), SLATE_MUTED),
                ("TEXTCOLOR", (0, 4), (-1, 4), SLATE_MUTED),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTNAME", (0, 3), (-1, 3), "Helvetica-Bold"),
                ("FONTNAME", (0, 5), (-1, 5), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 15),
                ("FONTSIZE", (0, 3), (-1, 3), 13),
                ("FONTSIZE", (0, 5), (-1, 5), 13),
                ("TEXTCOLOR", (0, 1), (-1, 1), INDIGO),
                ("TEXTCOLOR", (0, 3), (-1, 3), MIDNIGHT),
                ("TEXTCOLOR", (0, 5), (0, 5), SUCCESS),
                ("TEXTCOLOR", (2, 5), (2, 5), DANGER),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("GRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
            ]
        )
    )
    story.append(kpi_tbl)
    story.append(Spacer(1, 0.5 * cm))

    # ============ 2. SENTIMENTS & STATUTS (GRAPHIQUES) ============
    story.append(Paragraph("2. Analyse des sentiments et répartition des statuts", s_h1))
    donut_sent = _make_donut_chart(
        charts["sentiments"]["labels"],
        charts["sentiments"]["values"],
        charts["sentiments"]["colors"],
        "Répartition des sentiments NLP",
    )
    donut_stat = _make_donut_chart(
        charts["statuts"]["labels"],
        charts["statuts"]["values"],
        charts["statuts"]["colors"],
        "Cycle de vie des statuts",
    )
    charts_row = Table(
        [[Image(donut_sent, width=8.4 * cm, height=5.8 * cm), Image(donut_stat, width=8.4 * cm, height=5.8 * cm)]],
        colWidths=[8.7 * cm, 8.7 * cm],
    )
    charts_row.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story.append(charts_row)

    # ============ 3. ANALYSE PAR THÈME ============
    story.append(Paragraph("3. Répartition des suggestions par thème", s_h1))
    if charts["themes"]["labels"]:
        bar_themes = _make_bar_chart(
            charts["themes"]["labels"][:10],
            charts["themes"]["values"][:10],
            charts["themes"]["colors"][:10],
            "Volume de suggestions par thème",
            "Nombre de suggestions",
        )
        story.append(Image(bar_themes, width=16.5 * cm, height=7.2 * cm))

    # ============ 4. TOP 10 PRIORITÉS ============
    story.append(PageBreak())
    story.append(Paragraph("4. Classement des 10 suggestions prioritaires", s_h1))
    story.append(
        Paragraph(
            "Le score de priorité (0–100) combine dynamiquement le nombre de votes normalisé (50 %), "
            "l'ancienneté (30 %) et la fréquence du thème (20 %). Le sentiment n'affecte jamais ce score.",
            s_body,
        )
    )
    top_rows = [["#", "Titre de la suggestion", "Thème", "Votes", "Statut", "Score"]]
    for r in dataset[:10]:
        titre_short = r["titre"][:50] + "…" if len(r["titre"]) > 50 else r["titre"]
        top_rows.append(
            [
                str(r["rang_priorite"]),
                titre_short,
                r["theme_nom"],
                str(r["votes"]),
                r["statut_label"],
                f"{r['score_priorite']:.1f} ({r['priorite_label']})",
            ]
        )
    top_tbl = Table(top_rows, colWidths=[0.9 * cm, 7.2 * cm, 2.9 * cm, 1.4 * cm, 2.0 * cm, 3.0 * cm])
    top_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), MIDNIGHT),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SLATE_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, SLATE_BORDER),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (3, 0), (3, -1), "CENTER"),
                ("ALIGN", (5, 0), (5, -1), "CENTER"),
                ("PADDING", (0, 0), (-1, -1), 5.5),
            ]
        )
    )
    story.append(top_tbl)
    story.append(Spacer(1, 0.5 * cm))

    # ============ 5. ANALYSE DES DÉLAIS ============
    story.append(Paragraph("5. Comparaison des délais de traitement par thème", s_h1))
    delay_rows = [["Thème", "n (réalisés)", "D1 moy.", "D2 moy.", "D3 moy.", "DT moy.", "Méd. DT", "Min/Max"]]
    for t in delays["par_theme"]:
        dt = t["DT"]
        min_max = f"{dt['min']} / {dt['max']} j" if dt["min"] is not None else "—"
        delay_rows.append(
            [
                t["theme"],
                str(dt["count"]),
                f"{t['D1']['mean']} j" if t["D1"]["mean"] is not None else "—",
                f"{t['D2']['mean']} j" if t["D2"]["mean"] is not None else "—",
                f"{t['D3']['mean']} j" if t["D3"]["mean"] is not None else "—",
                f"{dt['mean']} j" if dt["mean"] is not None else "—",
                f"{dt['median']} j" if dt["median"] is not None else "—",
                min_max,
            ]
        )
    d_tbl = Table(delay_rows, colWidths=[3.8 * cm, 1.8 * cm, 1.8 * cm, 1.8 * cm, 1.8 * cm, 1.9 * cm, 1.9 * cm, 2.6 * cm])
    d_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), INDIGO),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SLATE_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, SLATE_BORDER),
                ("ALIGN", (1, 0), (-1, -1), "CENTER"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(d_tbl)

    if charts["delais"]["labels"]:
        story.append(Spacer(1, 0.35 * cm))
        bar_delais = _make_bar_chart(
            charts["delais"]["labels"],
            charts["delais"]["dt"],
            ["#4F46E5"] * len(charts["delais"]["labels"]),
            "Délai total moyen de traitement (DT) par thème",
            "Jours",
        )
        story.append(Image(bar_delais, width=16.5 * cm, height=6.3 * cm))

    # ============ 6. RECOMMANDATIONS ============
    story.append(Paragraph("6. Recommandations décisionnelles fondées sur les données", s_h1))
    for rec in recommendations:
        rec_tbl = Table(
            [[Paragraph(f"<b>{rec['titre']}</b><br/><font color='#475569'>{rec['texte']}</font>", s_body)]],
            colWidths=[17.4 * cm],
        )
        accent = {
            "danger": DANGER,
            "warning": WARNING,
            "success": SUCCESS,
            "primary": INDIGO,
        }.get(rec["niveau"], SLATE_MUTED)
        rec_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), SLATE_LIGHT),
                    ("LINEBEFORE", (0, 0), (0, -1), 4, accent),
                    ("PADDING", (0, 0), (-1, -1), 9),
                    ("BOX", (0, 0), (-1, -1), 0.4, SLATE_BORDER),
                ]
            )
        )
        story.append(rec_tbl)
        story.append(Spacer(1, 0.25 * cm))

    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    buf.seek(0)
    return buf
