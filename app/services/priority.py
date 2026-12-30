"""Service de calcul dynamique du score de priorité (0–100).

Formule :
    P = 100 * (w_V * V_n + w_A * A_n + w_F * F_n)
avec par défaut w_V = 0.50, w_A = 0.30, w_F = 0.20, et :
    V_n = V / max(1, V_max)
    A_n = A / max(1, A_max)
    F_n = F / max(1, F_max)

Les maxima sont calculés sur l'ensemble des suggestions non archivées.
Règle d'égalité : ancienneté décroissante, puis id_suggestion croissant.
Le sentiment est analytique et n'influence JAMAIS le score de priorité.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from flask import current_app
from sqlalchemy import func

from app.extensions import db
from app.models.suggestion import Suggestion
from app.models.vote import Vote
from config import load_runtime_settings


def get_priority_weights(app=None) -> tuple[float, float, float]:
    """Récupère les pondérations configurables (votes, ancienneté, fréquence)."""
    try:
        settings = load_runtime_settings(app or current_app._get_current_object())
    except Exception:
        settings = {
            "priority_weight_votes": 0.50,
            "priority_weight_age": 0.30,
            "priority_weight_freq": 0.20,
        }
    return (
        float(settings.get("priority_weight_votes", 0.50)),
        float(settings.get("priority_weight_age", 0.30)),
        float(settings.get("priority_weight_freq", 0.20)),
    )


def get_priority_level(score: float) -> tuple[str, str, str]:
    """Retourne (code, libellé, classe_css) selon le score 0–100."""
    if score >= 75.0:
        return "CRITIQUE", "Critique", "priority-critique"
    if score >= 50.0:
        return "ELEVEE", "Élevée", "priority-elevee"
    if score >= 25.0:
        return "MOYENNE", "Moyenne", "priority-moyenne"
    return "FAIBLE", "Faible", "priority-faible"


def compute_all_priorities(
    include_archived: bool = False,
    weights: tuple[float, float, float] | None = None,
    reference_date: datetime | None = None,
) -> dict[int, dict]:
    """Calcule le score de priorité dynamique de toutes les suggestions.

    Retourne un dictionnaire indexé par `id_suggestion` contenant :
    votes, anciennete, freq_theme, v_norm, a_norm, f_norm, score, niveau, label, badge_class, rang.
    """
    ref = reference_date or datetime.utcnow()
    w_v, w_a, w_f = weights if weights is not None else get_priority_weights()

    # Ensemble de référence : suggestions non archivées
    active_suggestions = Suggestion.query.filter_by(archive=False).all()
    if include_archived:
        target_suggestions = Suggestion.query.all()
    else:
        target_suggestions = active_suggestions

    if not target_suggestions:
        return {}

    # Comptage groupé des votes en une seule requête SQL
    vote_rows = (
        db.session.query(Vote.id_suggestion, func.count(Vote.id_vote))
        .group_by(Vote.id_suggestion)
        .all()
    )
    votes_map = {sid: int(cnt) for sid, cnt in vote_rows}

    # Fréquence des thèmes sur les suggestions non archivées
    theme_freq = Counter(s.id_theme for s in active_suggestions)

    # Maxima calculés uniquement sur les suggestions non archivées (protection division par zéro)
    v_max = max(
        (votes_map.get(s.id_suggestion, 0) for s in active_suggestions),
        default=0,
    )
    a_max = max(
        (max(0, (ref - s.date_creation).days) for s in active_suggestions if s.date_creation),
        default=0,
    )
    f_max = max(theme_freq.values(), default=0)

    v_denom = max(1, v_max)
    a_denom = max(1, a_max)
    f_denom = max(1, f_max)

    entries: list[dict] = []
    for s in target_suggestions:
        v = votes_map.get(s.id_suggestion, 0)
        a = max(0, (ref - s.date_creation).days) if s.date_creation else 0
        f = theme_freq.get(s.id_theme, 0)

        v_n = v / v_denom
        a_n = a / a_denom
        f_n = f / f_denom

        score = round(100.0 * (w_v * v_n + w_a * a_n + w_f * f_n), 2)
        score = max(0.0, min(100.0, score))
        niveau, label, badge_class = get_priority_level(score)

        entries.append(
            {
                "id_suggestion": s.id_suggestion,
                "votes": v,
                "anciennete": a,
                "freq_theme": f,
                "v_norm": round(v_n, 4),
                "a_norm": round(a_n, 4),
                "f_norm": round(f_n, 4),
                "v_max": v_max,
                "a_max": a_max,
                "f_max": f_max,
                "w_v": w_v,
                "w_a": w_a,
                "w_f": w_f,
                "score": score,
                "niveau": niveau,
                "label": label,
                "badge_class": badge_class,
                "statut": s.statut,
                "archive": s.archive,
            }
        )

    # Tri : score décroissant, puis ancienneté décroissante, puis id_suggestion croissant
    entries.sort(
        key=lambda e: (-e["score"], -e["anciennete"], e["id_suggestion"])
    )

    result: dict[int, dict] = {}
    for rank, item in enumerate(entries, start=1):
        item["rang"] = rank
        result[item["id_suggestion"]] = item

    return result


def compute_suggestion_priority(suggestion_id: int) -> dict | None:
    """Calcule le détail de priorité pour une seule suggestion."""
    all_p = compute_all_priorities(include_archived=True)
    return all_p.get(suggestion_id)
