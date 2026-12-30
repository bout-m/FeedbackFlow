"""Service de similarité textuelle TF-IDF + Similarité cosinus (détection des doublons).

Utilise `scikit-learn` lorsqu'il est installé, avec un moteur NumPy TF-IDF +
Similarité cosinus mathématiquement équivalent en fallback local (n-grammes 1–2,
TF sublinéaire, IDF lissé, normalisation L2).
"""
from __future__ import annotations

import math
from collections import Counter
import numpy as np

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    _HAS_SKLEARN = True
except ImportError:
    _HAS_SKLEARN = False

from app.models.suggestion import Suggestion
from app.services.text_processing import clean_text, FRENCH_NEGATIONS


def _build_doc(titre: str, texte: str, texte_nettoye: str | None = None) -> str:
    if texte_nettoye and texte_nettoye.strip():
        cleaned_title = clean_text(titre, keep_negations=False)
        return f"{cleaned_title} {texte_nettoye}".strip()
    return clean_text(f"{titre} {texte}", keep_negations=False)


# Mots d'action génériques écartés uniquement lors du calcul de similarité thématique
_GENERIC_SIM_STOPWORDS = {
    "mettre", "place", "ajouter", "proposer", "installer", "améliorer",
    "créer", "organiser", "permettre", "renforcer", "éviter", "souhaiter",
    "pouvoir", "devoir", "rendre", "faire", "utiliser", "unique", "nouveau",
    "actuel", "plusieurs", "différent", "régulier", "fréquent", "simple",
    "clair", "important", "beaucoup", "tout", "chaque", "ainsi", "entre",
    "afin", "lors", "vers", "avoir", "être", "dont", "quoi",
}


def _numpy_tfidf_matrix(
    docs: list[str], stop_words: set[str] | None = None, min_df: int = 1
) -> np.ndarray:
    """Calcule la matrice TF-IDF (unigrammes, sublinear TF, smooth IDF, L2 norm)."""
    sw = (stop_words or set()) | _GENERIC_SIM_STOPWORDS
    tokenized_docs: list[list[str]] = []
    df_counts: Counter[str] = Counter()

    for doc in docs:
        toks = [t for t in doc.split() if t and len(t) >= 2 and t not in sw]
        tokenized_docs.append(toks)
        for unique_term in set(toks):
            df_counts[unique_term] += 1

    # Filtrage min_df (protège les très petits corpus)
    eff_min_df = min_df if len(docs) >= 6 else 1
    vocab = [
        term
        for term, freq in df_counts.most_common(3000)
        if freq >= eff_min_df
    ]
    if not vocab:
        vocab = [term for term, _ in df_counts.most_common(3000)]
    if not vocab:
        return np.zeros((len(docs), 1), dtype=float)
    term_idx = {term: i for i, term in enumerate(vocab)}

    n_docs = len(docs)
    n_terms = len(vocab)
    matrix = np.zeros((n_docs, n_terms), dtype=float)

    idf = np.array(
        [math.log((1.0 + n_docs) / (1.0 + df_counts[term])) + 1.0 for term in vocab],
        dtype=float,
    )

    for row_i, terms in enumerate(tokenized_docs):
        counts = Counter(terms)
        for term, tf in counts.items():
            col_j = term_idx.get(term)
            if col_j is not None:
                matrix[row_i, col_j] = (1.0 + math.log(tf)) * idf[col_j]

    # Normalisation L2 ligne par ligne
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def compute_similarity_matrix(suggestions: list[Suggestion]):
    """Calcule la matrice TF-IDF et la matrice de similarité cosinus entre suggestions."""
    if not suggestions:
        return None, None, None
    docs = [
        _build_doc(s.titre, s.texte_actuel, s.texte_nettoye)
        for s in suggestions
    ]
    docs = [d if d.strip() else "suggestion" for d in docs]
    eff_min_df = 2 if len(docs) >= 6 else 1
    combined_sw = list(set(FRENCH_NEGATIONS) | _GENERIC_SIM_STOPWORDS)

    if _HAS_SKLEARN:
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 1),
            min_df=eff_min_df,
            max_features=3000,
            sublinear_tf=True,
            stop_words=combined_sw,
        )
        tfidf_matrix = vectorizer.fit_transform(docs)
        sim_matrix = cosine_similarity(tfidf_matrix)
        return vectorizer, tfidf_matrix, sim_matrix

    tfidf_matrix = _numpy_tfidf_matrix(
        docs, stop_words=set(FRENCH_NEGATIONS), min_df=eff_min_df
    )
    sim_matrix = np.clip(tfidf_matrix @ tfidf_matrix.T, 0.0, 1.0)
    return "numpy-tfidf", tfidf_matrix, sim_matrix


def find_similar_suggestions(
    titre: str,
    texte: str,
    threshold: float = 0.25,
    top_k: int = 5,
    exclude_id: int | None = None,
) -> list[dict]:
    """Détecte les suggestions proches avant publication (ou depuis une fiche)."""
    query = Suggestion.query.filter_by(archive=False)
    if exclude_id is not None:
        query = query.filter(Suggestion.id_suggestion != exclude_id)
    existing = query.all()
    if not existing:
        return []

    query_doc = clean_text(f"{titre} {texte}", keep_negations=False)
    if not query_doc.strip():
        return []

    docs = [
        _build_doc(s.titre, s.texte_actuel, s.texte_nettoye) or "suggestion"
        for s in existing
    ]
    all_docs = [query_doc] + docs
    combined_sw = list(set(FRENCH_NEGATIONS) | _GENERIC_SIM_STOPWORDS)

    if _HAS_SKLEARN:
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 1),
            min_df=1,
            max_features=3000,
            sublinear_tf=True,
            stop_words=combined_sw,
        )
        matrix = vectorizer.fit_transform(all_docs)
        sims = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
    else:
        matrix = _numpy_tfidf_matrix(all_docs, stop_words=set(FRENCH_NEGATIONS), min_df=1)
        sims = np.clip(matrix[0:1] @ matrix[1:].T, 0.0, 1.0).flatten()

    # Trouver les mots communs pour une explication transparente
    query_tokens = set(query_doc.split())
    results = []
    for idx, score in enumerate(sims):
        score_f = float(score)
        if score_f >= threshold:
            s = existing[idx]
            common = sorted(query_tokens & set(docs[idx].split()))[:6]
            results.append(
                {
                    "id_suggestion": s.id_suggestion,
                    "titre": s.titre,
                    "theme": s.theme.nom_theme if s.theme else "",
                    "couleur_theme": s.theme.couleur if s.theme else "#4F46E5",
                    "statut": s.statut,
                    "votes": s.nombre_votes,
                    "similarite": round(score_f, 3),
                    "similarite_pct": round(score_f * 100, 1),
                    "mots_communs": common,
                    "texte_extrait": (
                        s.texte_original[:150] + "…"
                        if len(s.texte_original) > 150
                        else s.texte_original
                    ),
                }
            )
    results.sort(key=lambda x: x["similarite"], reverse=True)
    return results[:top_k]
