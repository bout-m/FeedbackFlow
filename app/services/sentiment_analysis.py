"""Service d'analyse de sentiments en français (POSITIF, NEUTRE, NEGATIF).

Prend en charge un modèle Transformers préentraîné lorsque `USE_TRANSFORMERS=1`
et que les bibliothèques sont disponibles. Sinon, utilise un moteur lexical
contextuel local (négations, intensificateurs, expressions métier RH) afin de
garantir une exécution 100 % fiable et hors-ligne.
"""
from __future__ import annotations

import math
import os
import re
from datetime import datetime

from app.extensions import db
from app.models.sentiment import AnalyseSentiment
from app.services.text_processing import normalize_text

_HF_PIPELINE = None
_HF_TRIED = False
_HF_MODEL_NAME = None

# Lexique pondéré orienté feedbacks internes / entreprise en français
POSITIVE_LEXICON = {
    "satisfait": 2.2, "satisfaite": 2.2, "satisfaits": 2.2, "satisfaites": 2.2,
    "content": 2.0, "contente": 2.0, "ravi": 2.2, "ravie": 2.2,
    "excellent": 2.5, "excellente": 2.5, "excellents": 2.5, "superbe": 2.4,
    "formidable": 2.4, "génial": 2.3, "super": 2.0, "bravo": 2.5,
    "merci": 2.0, "remercier": 1.8, "apprécie": 2.0, "apprécions": 2.0,
    "apprécié": 2.0, "appréciée": 2.0, "appréciable": 1.8,
    "efficace": 1.8, "efficaces": 1.8, "efficacité": 1.6,
    "utile": 1.5, "utiles": 1.5, "pratique": 1.7, "pratiques": 1.7,
    "agréable": 2.0, "agréables": 2.0, "confortable": 1.9, "confortables": 1.9,
    "fluide": 1.6, "rapide": 1.4, "moderne": 1.5, "modernes": 1.5,
    "réussite": 2.2, "réussi": 2.0, "réussie": 2.0, "succès": 2.2,
    "positif": 2.0, "positive": 2.0, "positives": 2.0,
    "bienvenue": 1.6, "exceller": 2.0, "exemplaire": 2.3,
    "bienfait": 1.7, "qualité": 1.2, "félicitations": 2.5,
    "avantage": 1.5, "avantages": 1.5, "bénéfique": 1.8,
    "plaisant": 1.8, "convivial": 1.9, "conviviale": 1.9,
    "motiver": 1.5, "motivant": 1.8, "motivante": 1.8, "motivation": 1.5,
    "encourage": 1.6, "encourageant": 1.9, "encourager": 1.2,
    "heureux": 2.1, "heureuse": 2.1, "fier": 1.9, "fière": 1.9,
    "parfait": 2.4, "parfaite": 2.4, "top": 2.0, "impeccable": 2.3,
    "topissime": 2.4, "souple": 1.2, "flexible": 1.2, "flexibilité": 1.1,
    "harmonieux": 1.7, "chaleureux": 1.8, "dynamique": 1.3,
    "brillant": 2.1, "pertinent": 1.5, "pertinente": 1.5,
    "enrichissant": 1.9, "enrichissante": 1.9, "constructif": 1.7,
    "transparent": 1.5, "transparente": 1.5, "collaboratif": 1.4,
    "solidaire": 1.6, "bienveillant": 1.9, "bienveillance": 1.9,
    "géniale": 2.3, "satisfaisant": 1.9, "satisfaisante": 1.9,
    "fonctionnel": 1.5, "performant": 1.7, "performante": 1.7,
    "fiable": 1.6, "fiables": 1.6, "propre": 1.4, "propres": 1.4,
    "lumineux": 1.5, "spontané": 1.2, "excellentissime": 2.5,
    "fantastique": 2.3, "formidables": 2.4, "adorer": 2.2, "adore": 2.2,
    "adorons": 2.2, "féliciter": 2.3, "soutenir": 1.3, "valoriser": 1.6,
}

NEGATIVE_LEXICON = {
    "mauvais": 2.2, "mauvaise": 2.2, "mauvaises": 2.2, "pire": 2.5,
    "terrible": 2.6, "horrible": 2.6, "catastrophique": 2.8, "catastrophe": 2.6,
    "inutilisable": 2.6, "inutilisables": 2.6, "défaillant": 2.3, "défaillante": 2.3,
    "défectueux": 2.3, "défectueuse": 2.3, "défectueuses": 2.3,
    "panne": 2.1, "pannes": 2.1, "coupure": 2.1, "coupures": 2.1,
    "lent": 1.8, "lente": 1.8, "lents": 1.8, "lentes": 1.8, "lenteur": 1.9, "lenteurs": 1.9,
    "instable": 2.0, "instables": 2.0, "bloqué": 1.9, "bloquée": 1.9, "bloque": 1.8,
    "bug": 1.9, "bugs": 1.9, "erreur": 1.7, "erreurs": 1.7,
    "insuffisant": 2.0, "insuffisante": 2.0, "insuffisants": 2.0, "insuffisantes": 2.0,
    "manque": 1.8, "manquent": 1.8, "absent": 1.7, "absente": 1.7,
    "problème": 1.8, "problèmes": 1.8, "souci": 1.5, "soucis": 1.5,
    "difficile": 1.6, "difficiles": 1.6, "difficulté": 1.7, "difficultés": 1.7,
    "pénible": 2.1, "fatigant": 1.8, "fatigue": 1.8, "épuisant": 2.2,
    "stress": 2.0, "stressant": 2.1, "stressante": 2.1, "surcharge": 2.2,
    "bruyant": 2.0, "bruyante": 2.0, "bruyants": 2.0, "bruyantes": 2.0, "bruit": 1.6,
    "dangereux": 2.5, "dangereuse": 2.5, "danger": 2.4, "risque": 1.8, "risques": 1.8,
    "insécurité": 2.3, "glissant": 2.1, "glissante": 2.1,
    "sale": 2.2, "sales": 2.2, "saleté": 2.2, "odeur": 1.9, "odeurs": 1.9,
    "inconfortable": 2.1, "inconfortables": 2.1, "mal": 1.5, "douleur": 2.2, "douleurs": 2.2,
    "vieillissant": 1.9, "vieillissante": 1.9, "vieillissants": 1.9, "vieux": 1.6, "obsolète": 2.2,
    "obsolètes": 2.2, "cassé": 2.2, "cassée": 2.2, "cassés": 2.2, "abîmé": 2.0, "abîmée": 2.0,
    "frustrant": 2.2, "frustrante": 2.2, "frustration": 2.1,
    "décevant": 2.2, "décevante": 2.2, "déception": 2.2, "déçu": 2.2, "déçue": 2.2,
    "inacceptable": 2.7, "intolérable": 2.7, "impossible": 2.2,
    "compliqué": 1.7, "compliquée": 1.7, "complexe": 1.4, "confus": 1.7, "confusion": 1.7,
    "inefficace": 2.2, "inutile": 2.1, "inadapté": 2.0, "inadaptée": 2.0, "inadaptés": 2.0,
    "cher": 1.6, "chère": 1.6, "trop": 0.9, "saturé": 2.0, "saturée": 2.0,
    "surchargé": 2.1, "surchargée": 2.1, "encombré": 1.9, "encombrée": 1.9,
    "retard": 1.9, "retards": 1.9, "long": 1.1, "interminable": 2.3, "interminables": 2.3,
    "froid": 1.6, "froide": 1.6, "chaud": 1.4, "étouffant": 2.1, "étouffante": 2.1,
    "inexistant": 2.2, "inexistante": 2.2, "dégradé": 2.1, "dégradée": 2.1,
    "insatisfaits": 2.2, "insatisfait": 2.2, "insatisfaite": 2.2, "insatisfaction": 2.2,
    "mécontent": 2.2, "mécontente": 2.2, "mécontentement": 2.2,
    "urgent": 1.6, "urgente": 1.6, "critique": 1.8, "grave": 2.1, "graves": 2.1,
    "sombre": 1.7, "sombres": 1.7, "perdu": 1.5, "perte": 1.8, "pertes": 1.8,
    "débordé": 2.0, "débordée": 2.0, "isolement": 1.8, "isolé": 1.5,
    "opacité": 2.0, "opaque": 1.9, "contradictoire": 1.8, "désorganisé": 2.1,
    "désorganisation": 2.1, "lourd": 1.5, "lourde": 1.5, "lourdeur": 1.7,
    "inquiétant": 2.1, "inquiétante": 2.1, "dérangeant": 1.9, "gênant": 1.8,
    "non-fonctionnel": 2.3, "déconnecte": 2.0, "déconnexions": 2.1, "déconnexion": 2.0,
    "faible": 1.7, "faibles": 1.7, "piètre": 2.2, "médiocre": 2.3, "lamentable": 2.6,
    "déplorable": 2.5, "pauvre": 1.6, "ennuyeux": 1.7, "ennuyeuse": 1.7,
    "manquants": 1.8, "manquant": 1.8, "manquante": 1.8,
}

# Expressions idiomatiques multi-mots
POSITIVE_PHRASES = [
    ("très satisfait", 2.8),
    ("très content", 2.5),
    ("très apprécié", 2.5),
    ("très efficace", 2.4),
    ("très utile", 2.2),
    ("très bonne", 2.4),
    ("très bon", 2.4),
    ("bonne initiative", 2.6),
    ("excellente initiative", 3.0),
    ("bonne idée", 2.2),
    ("grand merci", 2.6),
    ("belle amélioration", 2.6),
    ("vrai plus", 2.0),
    ("pas de problème", 1.8),
    ("aucun problème", 1.8),
]

NEGATIVE_PHRASES = [
    ("ne fonctionne pas", 2.8),
    ("ne marche pas", 2.8),
    ("ne fonctionne plus", 2.8),
    ("ne marche plus", 2.8),
    ("pas assez", 1.8),
    ("trop lent", 2.4),
    ("trop lente", 2.4),
    ("trop bruyant", 2.4),
    ("trop chaud", 1.9),
    ("trop froid", 1.9),
    ("trop long", 2.0),
    ("trop longue", 2.0),
    ("trop souvent", 1.9),
    ("trop cher", 2.0),
    ("trop faible", 2.1),
    ("pas suffisant", 2.1),
    ("pas suffisamment", 2.1),
    ("pas adapté", 2.1),
    ("pas adaptée", 2.1),
    ("pas fiable", 2.3),
    ("pas claire", 1.8),
    ("pas clair", 1.8),
    ("pas satisfait", 2.4),
    ("pas pratique", 2.0),
    ("sans arrêt", 2.0),
    ("mal éclairé", 2.0),
    ("mal isolé", 2.0),
    ("mal organisé", 2.2),
    ("hors service", 2.6),
    ("en panne", 2.4),
    ("à bout", 2.2),
    ("coupure régulière", 2.3),
    ("trop de bruit", 2.3),
    ("manque cruellement", 2.6),
    ("manque de", 1.6),
    ("perte de temps", 2.2),
]

NEGATIONS = {"ne", "n", "pas", "plus", "jamais", "aucun", "aucune", "rien", "sans", "ni", "non"}
INTENSIFIERS = {"très": 1.35, "vraiment": 1.3, "extrêmement": 1.5, "fortement": 1.3, "tout": 1.15, "totalement": 1.4, "complètement": 1.4, "beaucoup": 1.25}


def _load_transformers_pipeline():
    """Charge un pipeline Transformers uniquement si explicitement activé."""
    global _HF_PIPELINE, _HF_TRIED, _HF_MODEL_NAME
    if _HF_TRIED:
        return _HF_PIPELINE
    _HF_TRIED = True
    if os.environ.get("USE_TRANSFORMERS", "0") != "1":
        return None
    model_name = os.environ.get(
        "TRANSFORMERS_MODEL", "cmarkea/distilcamembert-base-sentiment"
    )
    try:
        from transformers import pipeline

        _HF_PIPELINE = pipeline(
            "sentiment-analysis", model=model_name, tokenizer=model_name, truncation=True
        )
        _HF_MODEL_NAME = model_name
    except Exception:
        _HF_PIPELINE = None
        _HF_MODEL_NAME = None
    return _HF_PIPELINE


def _map_hf_label(label: str) -> str:
    low = label.lower()
    if "1" in low or "2" in low or "neg" in low:
        return "NEGATIF"
    if "4" in low or "5" in low or "pos" in low:
        return "POSITIF"
    return "NEUTRE"


def analyze_sentiment_text(text: str) -> dict:
    """Analyse un texte français et retourne sentiment, confiance et modèle."""
    if not text or not text.strip():
        return {
            "sentiment": "NEUTRE",
            "score_confiance": 0.50,
            "modele": "lexique-fr-contextuel-v1",
        }

    # 1. Option Transformers (si activée et installée)
    hf_pipe = _load_transformers_pipeline()
    if hf_pipe is not None:
        try:
            result = hf_pipe(text[:512])[0]
            sentiment = _map_hf_label(str(result.get("label", "")))
            score = float(result.get("score", 0.5))
            score = max(0.0, min(1.0, round(score, 3)))
            return {
                "sentiment": sentiment,
                "score_confiance": score,
                "modele": _HF_MODEL_NAME or "transformers-fr",
            }
        except Exception:
            pass

    # 2. Moteur local lexical contextuel (déterministe, rapide, hors-ligne)
    norm = normalize_text(text)
    tokens = norm.split()
    pos_score = 0.0
    neg_score = 0.0

    # Expressions multi-mots
    for phrase, weight in POSITIVE_PHRASES:
        if phrase in norm:
            pos_score += weight
    for phrase, weight in NEGATIVE_PHRASES:
        if phrase in norm:
            neg_score += weight

    # Analyse token par token avec fenêtre de négation et d'intensification
    for i, tok in enumerate(tokens):
        window_prev = tokens[max(0, i - 3) : i]
        has_negation = any(w in NEGATIONS for w in window_prev)
        mult = 1.0
        for w in window_prev:
            if w in INTENSIFIERS:
                mult = max(mult, INTENSIFIERS[w])

        if tok in POSITIVE_LEXICON:
            val = POSITIVE_LEXICON[tok] * mult
            if has_negation:
                neg_score += val * 0.85
            else:
                pos_score += val
        elif tok in NEGATIVE_LEXICON:
            val = NEGATIVE_LEXICON[tok] * mult
            if has_negation:
                pos_score += val * 0.55
            else:
                neg_score += val

    # Éléments neutres de proposition pure
    is_neutral_proposal = bool(
        re.search(
            r"^(ajouter|installer|créer|mettre en place|proposer|organiser|prévoir|ouvrir|remplacer|renouveler|déployer|aménager)\b",
            norm,
        )
    )

    net = pos_score - neg_score
    total = pos_score + neg_score

    if total < 0.8 or (abs(net) < 1.05 and (is_neutral_proposal or total < 3.0)):
        sentiment = "NEUTRE"
        # Confiance modérée si signaux mixtes
        if total == 0:
            confidence = 0.78 if is_neutral_proposal else 0.68
        elif abs(net) < 0.5:
            confidence = 0.58  # ambigu -> signalé pour vérification humaine
        else:
            confidence = 0.64
    elif net > 0:
        sentiment = "POSITIF"
        strength = min(1.0, abs(net) / (total + 1.2))
        confidence = 0.56 + 0.40 * (1 - math.exp(-abs(net) * 0.6)) * (0.6 + 0.4 * strength)
    else:
        sentiment = "NEGATIF"
        strength = min(1.0, abs(net) / (total + 1.2))
        confidence = 0.56 + 0.40 * (1 - math.exp(-abs(net) * 0.6)) * (0.6 + 0.4 * strength)

    confidence = round(max(0.45, min(0.98, confidence)), 3)

    return {
        "sentiment": sentiment,
        "score_confiance": confidence,
        "modele": "lexique-fr-contextuel-v1 (fallback local)",
    }


def record_sentiment_analysis(suggestion, commit: bool = False) -> AnalyseSentiment:
    """Exécute l'analyse de sentiment sur une suggestion et l'enregistre en base."""
    combined_text = f"{suggestion.titre}. {suggestion.texte_actuel}"
    result = analyze_sentiment_text(combined_text)
    analyse = AnalyseSentiment(
        sentiment_detecte=result["sentiment"],
        score_confiance=result["score_confiance"],
        modele=result["modele"],
        date_analyse=datetime.utcnow(),
        id_suggestion=suggestion.id_suggestion,
    )
    db.session.add(analyse)
    if commit:
        db.session.commit()
    return analyse


def override_sentiment(
    suggestion, new_sentiment: str, id_correcteur: int, commit: bool = True
) -> AnalyseSentiment:
    """Permet à un responsable RH de corriger manuellement le sentiment."""
    if new_sentiment not in ("POSITIF", "NEUTRE", "NEGATIF"):
        raise ValueError(f"Sentiment invalide : {new_sentiment}")
    analyse = suggestion.derniere_analyse
    if analyse is None:
        analyse = record_sentiment_analysis(suggestion, commit=False)
    analyse.sentiment_corrige = new_sentiment
    analyse.id_correcteur = id_correcteur
    if commit:
        db.session.commit()
    return analyse


def get_sentiment_model_info() -> dict:
    """Retourne les informations sur le modèle d'analyse actif."""
    hf_pipe = _load_transformers_pipeline()
    if hf_pipe is not None:
        return {
            "actif": _HF_MODEL_NAME or "transformers-fr",
            "type": "Transformers (local)",
            "offline": True,
        }
    return {
        "actif": "lexique-fr-contextuel-v1 (fallback local)",
        "type": "Lexical contextuel français (négations + intensificateurs)",
        "offline": True,
    }
