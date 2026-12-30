"""Service de statistiques, filtrage, calcul des délais et recommandations automatiques."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
import numpy as np
import pandas as pd

from app.models.groupe import Groupe
from app.models.suggestion import Suggestion
from app.models.theme import Theme
from app.models.vote import Vote
from app.services.priority import compute_all_priorities
from app.services.text_processing import extract_top_corpus_keywords
from app.utils.helpers import (
    MOIS_FR,
    PRIORITY_COLORS,
    PRIORITY_LABELS,
    SENTIMENT_COLORS,
    SENTIMENT_LABELS,
    STATUT_LABELS,
    parse_date_param,
)


def compute_suggestion_delays(suggestion: Suggestion) -> dict:
    """Calcule D1, D2, D3, DT et la durée d'attente à partir de l'historique."""
    events: dict[str, datetime] = {}
    for h in suggestion.historique_statuts.all():
        # Conserver la première occurrence de chaque statut
        if h.nouveau_statut not in events:
            events[h.nouveau_statut] = h.date_changement

    d_recu = events.get("RECU") or suggestion.date_creation
    d_etudie = events.get("ETUDIE")
    d_retenu = events.get("RETENU")
    d_realise = events.get("REALISE") or suggestion.date_realisation

    def _diff_days(start: datetime | None, end: datetime | None) -> float | None:
        if not start or not end:
            return None
        delta = (end - start).total_seconds() / 86400.0
        return round(max(0.0, delta), 2)

    d1 = _diff_days(d_recu, d_etudie)
    d2 = _diff_days(d_etudie, d_retenu)
    d3 = _diff_days(d_retenu, d_realise)
    dt = _diff_days(d_recu, d_realise) if suggestion.statut == "REALISE" else None
    attente = (
        round(max(0.0, (datetime.utcnow() - d_recu).total_seconds() / 86400.0), 1)
        if suggestion.statut != "REALISE" and d_recu
        else None
    )

    return {
        "d_recu": d_recu,
        "d_etudie": d_etudie,
        "d_retenu": d_retenu,
        "d_realise": d_realise,
        "D1": d1,
        "D2": d2,
        "D3": d3,
        "DT": dt,
        "attente_jours": attente,
    }


def _stats_summary(values: list[float]) -> dict:
    if not values:
        return {"count": 0, "min": None, "max": None, "mean": None, "median": None}
    arr = np.array(values, dtype=float)
    return {
        "count": int(len(arr)),
        "min": round(float(np.min(arr)), 1),
        "max": round(float(np.max(arr)), 1),
        "mean": round(float(np.mean(arr)), 1),
        "median": round(float(np.median(arr)), 1),
    }


def get_filtered_dataset(filters: dict | None = None, include_archived: bool = False) -> list[dict]:
    """Charge et enrichit les suggestions filtrées avec votes, priorité, sentiment et délais."""
    filters = filters or {}
    priorities = compute_all_priorities(include_archived=include_archived)

    query = Suggestion.query
    if not include_archived:
        query = query.filter_by(archive=False)

    theme_id = filters.get("theme")
    if theme_id not in (None, "", "all"):
        try:
            query = query.filter(Suggestion.id_theme == int(theme_id))
        except (ValueError, TypeError):
            pass

    statut = filters.get("statut")
    if statut and statut != "all":
        query = query.filter(Suggestion.statut == statut)

    groupe_id = filters.get("groupe")
    if groupe_id not in (None, "", "all"):
        if groupe_id == "none":
            query = query.filter(Suggestion.id_groupe.is_(None))
        else:
            try:
                query = query.filter(Suggestion.id_groupe == int(groupe_id))
            except (ValueError, TypeError):
                pass

    date_debut = parse_date_param(filters.get("date_debut"), end_of_day=False)
    if date_debut:
        query = query.filter(Suggestion.date_creation >= date_debut)

    date_fin = parse_date_param(filters.get("date_fin"), end_of_day=True)
    if date_fin:
        query = query.filter(Suggestion.date_creation <= date_fin)

    suggestions = query.all()

    sentiment_filter = filters.get("sentiment")
    priority_filter = filters.get("priorite")
    q_filter = (filters.get("q") or "").strip().lower()

    rows: list[dict] = []
    for s in suggestions:
        prio = priorities.get(
            s.id_suggestion,
            {
                "votes": 0,
                "anciennete": s.anciennete_jours,
                "freq_theme": 0,
                "score": 0.0,
                "niveau": "FAIBLE",
                "label": "Faible",
                "badge_class": "priority-faible",
                "rang": 999,
                "v_norm": 0.0,
                "a_norm": 0.0,
                "f_norm": 0.0,
            },
        )
        analyse = s.derniere_analyse
        sentiment_code = (
            (analyse.sentiment_corrige or analyse.sentiment_detecte)
            if analyse
            else "NEUTRE"
        )
        confiance = float(analyse.score_confiance) if analyse else 0.0

        if sentiment_filter and sentiment_filter != "all" and sentiment_code != sentiment_filter:
            continue
        if priority_filter and priority_filter != "all" and prio["niveau"] != priority_filter:
            continue
        if q_filter:
            haystack = f"{s.titre} {s.texte_original} {s.texte_actuel} {s.theme.nom_theme if s.theme else ''}".lower()
            if q_filter not in haystack:
                continue

        delays = compute_suggestion_delays(s)
        rows.append(
            {
                "suggestion": s,
                "id_suggestion": s.id_suggestion,
                "titre": s.titre,
                "theme_id": s.id_theme,
                "theme_nom": s.theme.nom_theme if s.theme else "—",
                "theme_couleur": s.theme.couleur if s.theme else "#4F46E5",
                "groupe_id": s.id_groupe,
                "groupe_nom": s.groupe.nom_groupe if s.groupe else None,
                "auteur_id": s.id_utilisateur,
                "auteur_nom": s.auteur.nom_complet if s.auteur else "—",
                "auteur_matricule": s.auteur.matricule if s.auteur else "—",
                "date_creation": s.date_creation,
                "date_realisation": s.date_realisation,
                "statut": s.statut,
                "statut_label": STATUT_LABELS.get(s.statut, s.statut),
                "sentiment": sentiment_code,
                "sentiment_label": SENTIMENT_LABELS.get(sentiment_code, sentiment_code),
                "sentiment_confiance": confiance,
                "sentiment_corrige": bool(analyse and analyse.sentiment_corrige),
                "votes": prio["votes"],
                "anciennete": prio["anciennete"],
                "freq_theme": prio["freq_theme"],
                "score_priorite": prio["score"],
                "niveau_priorite": prio["niveau"],
                "priorite_label": prio["label"],
                "priorite_badge": prio["badge_class"],
                "rang_priorite": prio["rang"],
                "archive": s.archive,
                "D1": delays["D1"],
                "D2": delays["D2"],
                "D3": delays["D3"],
                "DT": delays["DT"],
                "attente_jours": delays["attente_jours"],
            }
        )

    rows.sort(key=lambda r: (r["rang_priorite"], r["id_suggestion"]))
    return rows


def compute_delay_analytics(dataset: list[dict]) -> dict:
    """Calcule les métriques globales et par thème des délais D1, D2, D3, DT et attente."""
    d1_all = [r["D1"] for r in dataset if r["D1"] is not None]
    d2_all = [r["D2"] for r in dataset if r["D2"] is not None]
    d3_all = [r["D3"] for r in dataset if r["D3"] is not None]
    dt_all = [r["DT"] for r in dataset if r["DT"] is not None]
    att_all = [r["attente_jours"] for r in dataset if r["attente_jours"] is not None]

    by_theme_raw: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: {"D1": [], "D2": [], "D3": [], "DT": [], "attente": [], "couleur": "#4F46E5", "total": 0}
    )
    for r in dataset:
        tname = r["theme_nom"]
        bucket = by_theme_raw[tname]
        bucket["couleur"] = r["theme_couleur"]
        bucket["total"] += 1
        for k in ("D1", "D2", "D3", "DT"):
            if r[k] is not None:
                bucket[k].append(r[k])
        if r["attente_jours"] is not None:
            bucket["attente"].append(r["attente_jours"])

    par_theme = []
    for tname, vals in by_theme_raw.items():
        par_theme.append(
            {
                "theme": tname,
                "couleur": vals["couleur"],
                "total": vals["total"],
                "D1": _stats_summary(vals["D1"]),
                "D2": _stats_summary(vals["D2"]),
                "D3": _stats_summary(vals["D3"]),
                "DT": _stats_summary(vals["DT"]),
                "attente": _stats_summary(vals["attente"]),
            }
        )

    # Trier par délai total moyen croissant (les thèmes sans réalisation en bas)
    par_theme.sort(
        key=lambda x: (x["DT"]["mean"] is None, x["DT"]["mean"] or 9999, x["theme"])
    )

    realized_themes = [t for t in par_theme if t["DT"]["mean"] is not None]
    plus_rapide = realized_themes[0] if realized_themes else None
    plus_lent = realized_themes[-1] if realized_themes else None

    long_waiting = sorted(
        [r for r in dataset if r["statut"] != "REALISE" and r["attente_jours"] is not None],
        key=lambda r: r["attente_jours"],
        reverse=True,
    )[:10]

    return {
        "global": {
            "D1": _stats_summary(d1_all),
            "D2": _stats_summary(d2_all),
            "D3": _stats_summary(d3_all),
            "DT": _stats_summary(dt_all),
            "attente": _stats_summary(att_all),
        },
        "par_theme": par_theme,
        "theme_plus_rapide": plus_rapide,
        "theme_plus_lent": plus_lent,
        "attente_longue": long_waiting,
    }


def compute_kpis(dataset: list[dict]) -> dict:
    """Calcule l'ensemble des KPI exécutifs RH sur le jeu de données filtré."""
    total = len(dataset)
    total_votes = sum(r["votes"] for r in dataset)
    suggestion_ids = [r["id_suggestion"] for r in dataset]

    # Employés participants (auteurs OU votants sur les suggestions filtrées)
    authors = {r["auteur_id"] for r in dataset}
    voters: set[int] = set()
    if suggestion_ids:
        voter_rows = (
            Vote.query.filter(Vote.id_suggestion.in_(suggestion_ids))
            .with_entities(Vote.id_utilisateur)
            .distinct()
            .all()
        )
        voters = {v[0] for v in voter_rows}
    participants = len(authors | voters)

    statut_counts = Counter(r["statut"] for r in dataset)
    recu = statut_counts.get("RECU", 0)
    etudie = statut_counts.get("ETUDIE", 0)
    retenu = statut_counts.get("RETENU", 0)
    realise = statut_counts.get("REALISE", 0)

    taux_realisation = round((realise / total) * 100, 1) if total else 0.0

    sent_counts = Counter(r["sentiment"] for r in dataset)
    pct_positif = round((sent_counts.get("POSITIF", 0) / total) * 100, 1) if total else 0.0
    pct_neutre = round((sent_counts.get("NEUTRE", 0) / total) * 100, 1) if total else 0.0
    pct_negatif = round((sent_counts.get("NEGATIF", 0) / total) * 100, 1) if total else 0.0

    dt_vals = [r["DT"] for r in dataset if r["DT"] is not None]
    delai_moyen = round(float(np.mean(dt_vals)), 1) if dt_vals else None

    active_group_ids = {r["groupe_id"] for r in dataset if r["groupe_id"] is not None}
    nb_groupes = len(active_group_ids)
    total_groupes_actifs = Groupe.query.filter_by(actif=True).count()

    critiques = sum(
        1 for r in dataset if r["niveau_priorite"] == "CRITIQUE" and r["statut"] != "REALISE"
    )
    critiques_total = sum(1 for r in dataset if r["niveau_priorite"] == "CRITIQUE")
    zero_votes = sum(1 for r in dataset if r["votes"] == 0)

    return {
        "total_suggestions": total,
        "total_votes": total_votes,
        "employes_participants": participants,
        "recu": recu,
        "etudie": etudie,
        "retenu": retenu,
        "realise": realise,
        "taux_realisation": taux_realisation,
        "delai_moyen": delai_moyen,
        "nb_positif": sent_counts.get("POSITIF", 0),
        "nb_neutre": sent_counts.get("NEUTRE", 0),
        "nb_negatif": sent_counts.get("NEGATIF", 0),
        "pct_positif": pct_positif,
        "pct_neutre": pct_neutre,
        "pct_negatif": pct_negatif,
        "nb_groupes": nb_groupes if nb_groupes else total_groupes_actifs,
        "nb_critiques": critiques,
        "nb_critiques_total": critiques_total,
        "nb_sans_vote": zero_votes,
        "moyenne_votes": round(total_votes / total, 1) if total else 0.0,
    }


def generate_recommendations(dataset: list[dict], kpis: dict, delays: dict) -> list[dict]:
    """Génère des recommandations décisionnelles automatiques fondées sur les données."""
    recs: list[dict] = []
    if not dataset:
        return [
            {
                "niveau": "info",
                "icone": "bi-info-circle",
                "titre": "Aucune donnée pour les filtres actifs",
                "texte": "Élargissez la période ou réinitialisez les filtres pour afficher des recommandations exploitables.",
            }
        ]

    # 1. Thème le plus sollicité
    theme_counts = Counter(r["theme_nom"] for r in dataset)
    if theme_counts:
        top_theme, top_cnt = theme_counts.most_common(1)[0]
        pct = round((top_cnt / len(dataset)) * 100, 1)
        neg_in_theme = sum(
            1 for r in dataset if r["theme_nom"] == top_theme and r["sentiment"] == "NEGATIF"
        )
        recs.append(
            {
                "niveau": "primary",
                "icone": "bi-bullseye",
                "titre": f"Priorité thématique : {top_theme}",
                "texte": (
                    f"Ce thème concentre {top_cnt} suggestions ({pct} % du volume), "
                    f"dont {neg_in_theme} à tonalité négative. Un plan d'action dédié produira "
                    "l'impact le plus visible sur la satisfaction interne."
                ),
            }
        )

    # 2. Suggestions critiques ouvertes
    crit_open = [
        r for r in dataset if r["niveau_priorite"] == "CRITIQUE" and r["statut"] != "REALISE"
    ]
    if crit_open:
        top_titles = ", ".join(f"« {r['titre'][:40]} »" for r in crit_open[:2])
        recs.append(
            {
                "niveau": "danger",
                "icone": "bi-exclamation-triangle",
                "titre": f"{len(crit_open)} suggestion(s) critique(s) à traiter rapidement",
                "texte": (
                    f"Accélérez l'instruction de {top_titles} "
                    "dont le score de priorité dépasse 75/100."
                ),
            }
        )

    # 3. Sentiment négatif élevé
    if kpis["pct_negatif"] >= 35.0:
        recs.append(
            {
                "niveau": "warning",
                "icone": "bi-emoji-frown",
                "titre": f"Tension perçue élevée ({kpis['pct_negatif']} % de retours négatifs)",
                "texte": (
                    "Les retours critiques représentent plus d'un tiers du volume. "
                    "Privilégiez la communication transparente sur les actions déjà retenues "
                    "et vérifiez les thèmes les plus exposés."
                ),
            }
        )
    elif kpis["pct_positif"] >= 30.0:
        recs.append(
            {
                "niveau": "success",
                "icone": "bi-emoji-smile",
                "titre": f"Climat constructif ({kpis['pct_positif']} % de tonalité positive)",
                "texte": (
                    "Les équipes valorisent les améliorations déjà engagées. "
                    "Capitalisez sur ces réussites dans la newsletter interne."
                ),
            }
        )

    # 4. Délais de traitement
    slow = delays.get("theme_plus_lent")
    fast = delays.get("theme_plus_rapide")
    if slow and fast and slow["theme"] != fast["theme"]:
        recs.append(
            {
                "niveau": "warning",
                "icone": "bi-clock-history",
                "titre": f"Écart de délai important sur {slow['theme']}",
                "texte": (
                    f"Le délai moyen atteint {slow['DT']['mean']} j pour « {slow['theme']} » "
                    f"contre {fast['DT']['mean']} j pour « {fast['theme']} ». "
                    "Identifiez les goulots d'étranglement entre Étudié et Retenu."
                ),
            }
        )

    # 5. Suggestions en attente longue au statut RECU
    recu_old = [
        r for r in dataset if r["statut"] == "RECU" and (r["attente_jours"] or 0) >= 30
    ]
    if recu_old:
        recs.append(
            {
                "niveau": "info",
                "icone": "bi-inbox",
                "titre": f"{len(recu_old)} suggestion(s) « Reçu » depuis plus de 30 jours",
                "texte": (
                    "Planifiez une revue RH hebdomadaire pour qualifier ces propositions "
                    "vers le statut « Étudié » et renforcer l'engagement des contributeurs."
                ),
            }
        )

    # 6. Suggestions sans vote
    if kpis["nb_sans_vote"] > 0:
        recs.append(
            {
                "niveau": "secondary",
                "icone": "bi-hand-thumbs-up",
                "titre": f"{kpis['nb_sans_vote']} suggestion(s) sans vote encore classée(s)",
                "texte": (
                    "Mettez en avant les propositions récentes ou peu votées dans l'espace "
                    "employé afin de recueillir un avis plus représentatif."
                ),
            }
        )

    return recs[:6]


def build_dashboard_payload(filters: dict | None = None) -> dict:
    """Construit l'intégralité des KPI, graphiques Plotly et recommandations du Dashboard."""
    dataset = get_filtered_dataset(filters=filters, include_archived=False)
    kpis = compute_kpis(dataset)
    delays = compute_delay_analytics(dataset)
    recommendations = generate_recommendations(dataset, kpis, delays)

    # 1. Suggestions par thème
    theme_counter = Counter(r["theme_nom"] for r in dataset)
    theme_colors_map = {r["theme_nom"]: r["theme_couleur"] for r in dataset}
    themes_sorted = theme_counter.most_common()
    chart_themes = {
        "labels": [t for t, _ in themes_sorted],
        "values": [c for _, c in themes_sorted],
        "colors": [theme_colors_map.get(t, "#4F46E5") for t, _ in themes_sorted],
    }

    # 2. Répartition des sentiments
    chart_sentiments = {
        "labels": ["Positif", "Neutre", "Négatif"],
        "values": [kpis["nb_positif"], kpis["nb_neutre"], kpis["nb_negatif"]],
        "colors": [
            SENTIMENT_COLORS["POSITIF"],
            SENTIMENT_COLORS["NEUTRE"],
            SENTIMENT_COLORS["NEGATIF"],
        ],
    }

    # 3. Suggestions par statut
    chart_statuts = {
        "labels": [STATUT_LABELS[s] for s in ("RECU", "ETUDIE", "RETENU", "REALISE")],
        "values": [kpis["recu"], kpis["etudie"], kpis["retenu"], kpis["realise"]],
        "colors": ["#64748B", "#3B82F6", "#F59E0B", "#10B981"],
    }

    # 4. Évolution mensuelle
    monthly_counts: dict[str, int] = defaultdict(int)
    for r in dataset:
        dt = r["date_creation"]
        if dt:
            key = dt.strftime("%Y-%m")
            monthly_counts[key] += 1
    monthly_keys = sorted(monthly_counts.keys())
    monthly_labels = [
        f"{MOIS_FR[int(k.split('-')[1])]} {k.split('-')[0][2:]}" for k in monthly_keys
    ]
    chart_evolution = {
        "labels": monthly_labels,
        "values": [monthly_counts[k] for k in monthly_keys],
    }

    # 5. Top 10 des priorités
    top10 = sorted(
        dataset, key=lambda r: (-r["score_priorite"], -r["anciennete"], r["id_suggestion"])
    )[:10]
    top10_rev = list(reversed(top10))
    chart_top10 = {
        "labels": [
            (r["titre"][:36] + "…" if len(r["titre"]) > 36 else r["titre"])
            for r in top10_rev
        ],
        "values": [r["score_priorite"] for r in top10_rev],
        "colors": [PRIORITY_COLORS.get(r["niveau_priorite"], "#4F46E5") for r in top10_rev],
        "ids": [r["id_suggestion"] for r in top10_rev],
        "votes": [r["votes"] for r in top10_rev],
    }

    # 6. Délais moyens par thème
    delay_themes = [t for t in delays["par_theme"] if t["DT"]["mean"] is not None]
    chart_delais = {
        "labels": [t["theme"] for t in delay_themes],
        "dt": [t["DT"]["mean"] for t in delay_themes],
        "d1": [t["D1"]["mean"] or 0 for t in delay_themes],
        "d2": [t["D2"]["mean"] or 0 for t in delay_themes],
        "d3": [t["D3"]["mean"] or 0 for t in delay_themes],
        "counts": [t["DT"]["count"] for t in delay_themes],
    }

    # 7. Sentiments par thème (barres empilées)
    t_names = [t for t, _ in themes_sorted]
    sent_by_theme = {t: {"POSITIF": 0, "NEUTRE": 0, "NEGATIF": 0} for t in t_names}
    for r in dataset:
        if r["theme_nom"] in sent_by_theme:
            sent_by_theme[r["theme_nom"]][r["sentiment"]] += 1
    chart_sent_theme = {
        "labels": t_names,
        "positif": [sent_by_theme[t]["POSITIF"] for t in t_names],
        "neutre": [sent_by_theme[t]["NEUTRE"] for t in t_names],
        "negatif": [sent_by_theme[t]["NEGATIF"] for t in t_names],
    }

    # 8. Mots-clés les plus fréquents
    texts = [
        f"{r['suggestion'].titre} {r['suggestion'].texte_actuel}" for r in dataset
    ]
    top_kw = extract_top_corpus_keywords(texts, top_n=15)
    top_kw_rev = list(reversed(top_kw))
    chart_keywords = {
        "labels": [k["mot"] for k in top_kw_rev],
        "values": [k["frequence"] for k in top_kw_rev],
    }

    # 9. Activité des votes (courbe temporelle par mois)
    vote_monthly: dict[str, int] = defaultdict(int)
    s_ids = [r["id_suggestion"] for r in dataset]
    if s_ids:
        votes_rows = (
            Vote.query.filter(Vote.id_suggestion.in_(s_ids))
            .with_entities(Vote.date_vote)
            .all()
        )
        for (dv,) in votes_rows:
            if dv:
                vote_monthly[dv.strftime("%Y-%m")] += 1
    vk = sorted(vote_monthly.keys())
    chart_votes = {
        "labels": [f"{MOIS_FR[int(k.split('-')[1])]} {k.split('-')[0][2:]}" for k in vk],
        "values": [vote_monthly[k] for k in vk],
    }

    # 10. Répartition des priorités
    prio_counts = Counter(r["niveau_priorite"] for r in dataset)
    prio_order = ["CRITIQUE", "ELEVEE", "MOYENNE", "FAIBLE"]
    chart_priorites = {
        "labels": [PRIORITY_LABELS[p] for p in prio_order],
        "values": [prio_counts.get(p, 0) for p in prio_order],
        "colors": [PRIORITY_COLORS[p] for p in prio_order],
    }

    return {
        "kpis": kpis,
        "delays": {
            "global": delays["global"],
            "par_theme": delays["par_theme"],
            "theme_plus_rapide": delays["theme_plus_rapide"],
            "theme_plus_lent": delays["theme_plus_lent"],
        },
        "recommendations": recommendations,
        "charts": {
            "themes": chart_themes,
            "sentiments": chart_sentiments,
            "statuts": chart_statuts,
            "evolution": chart_evolution,
            "top10": chart_top10,
            "delais": chart_delais,
            "sent_theme": chart_sent_theme,
            "keywords": chart_keywords,
            "votes": chart_votes,
            "priorites": chart_priorites,
        },
        "top_keywords": top_kw,
    }


def get_dataset_dataframe(dataset: list[dict]) -> pd.DataFrame:
    """Convertit un dataset enrichi en DataFrame Pandas propre pour l'analyse/export."""
    records = []
    for r in dataset:
        records.append(
            {
                "ID": r["id_suggestion"],
                "Titre": r["titre"],
                "Thème": r["theme_nom"],
                "Statut": r["statut_label"],
                "Sentiment": r["sentiment_label"],
                "Confiance": round(r["sentiment_confiance"] * 100, 1),
                "Votes": r["votes"],
                "Ancienneté (j)": r["anciennete"],
                "Score Priorité": r["score_priorite"],
                "Niveau Priorité": r["priorite_label"],
                "Rang": r["rang_priorite"],
                "Groupe": r["groupe_nom"] or "Aucun",
                "Date création": r["date_creation"].strftime("%Y-%m-%d") if r["date_creation"] else "",
                "D1 (j)": r["D1"],
                "D2 (j)": r["D2"],
                "D3 (j)": r["D3"],
                "DT (j)": r["DT"],
            }
        )
    return pd.DataFrame(records)
