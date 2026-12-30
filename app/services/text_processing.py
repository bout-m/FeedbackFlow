"""Service NLP : prétraitement, normalisation, lemmatisation et extraction de mots-clés (FR).

Utilise spaCy (`fr_core_news_sm`) si disponible et activé, sinon s'appuie sur un
moteur local complet de normalisation, stopwords français (avec préservation des
négations clés) et lemmatisation légère par règles + dictionnaire métier.
"""
from __future__ import annotations

import os
import re
import unicodedata
from collections import Counter

# Négations importantes à conserver systématiquement
FRENCH_NEGATIONS = {
    "ne",
    "pas",
    "plus",
    "jamais",
    "aucun",
    "aucune",
    "rien",
    "sans",
    "ni",
    "non",
    "guère",
    "point",
}

# Stopwords français (hors négations)
FRENCH_STOPWORDS = {
    "le", "la", "les", "un", "une", "des", "du", "de", "d", "l", "au", "aux",
    "ce", "cet", "cette", "ces", "mon", "ton", "son", "ma", "ta", "sa", "mes",
    "tes", "ses", "notre", "votre", "leur", "nos", "vos", "leurs",
    "je", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles", "me", "te",
    "se", "lui", "y", "en", "soi", "moi", "toi", "eux",
    "et", "ou", "où", "mais", "donc", "or", "car", "que", "qui", "quoi", "dont",
    "qu", "si", "s", "comme", "quand", "lorsque", "puisque", "parce", "afin",
    "pour", "par", "avec", "dans", "sur", "sous", "entre", "vers", "chez", "selon",
    "pendant", "depuis", "avant", "après", "contre", "malgré", "parmi", "hors",
    "être", "est", "sont", "était", "étaient", "sera", "seront", "été", "étant",
    "avoir", "a", "ai", "as", "avons", "avez", "ont", "avait", "avaient", "aura",
    "fait", "faire", "peut", "peuvent", "faut", "doit", "doivent", "va", "vont",
    "très", "trop", "bien", "mal", "peu", "beaucoup", "assez", "aussi", "encore",
    "déjà", "toujours", "tout", "tous", "toute", "toutes", "chaque", "quelque",
    "quelques", "plusieurs", "certains", "certaines", "autre", "autres", "même",
    "mêmes", "ici", "là", "alors", "ainsi", "cela", "ça", "ceci", "c", "n", "j",
    "m", "t", "ai", "soit", "serait", "devrait", "pourrait", "voudrait",
    "vraiment", "souvent", "parfois", "notamment", "également", "actuellement",
    "aujourd", "hui", "côté", "niveau", "sein", "part", "fois", "cas", "fin",
    "début", "an", "ans", "jour", "jours", "mois", "heure", "heures",
} - FRENCH_NEGATIONS

# Dictionnaire de lemmatisation légère pour les termes métier fréquents
LEMMA_DICT = {
    "employés": "employé", "employées": "employé", "employée": "employé",
    "collaborateurs": "collaborateur", "collaboratrices": "collaborateur",
    "salariés": "salarié", "équipes": "équipe", "bureaux": "bureau",
    "salles": "salle", "espaces": "espace", "étages": "étage",
    "connexions": "connexion", "réseaux": "réseau", "serveurs": "serveur",
    "ordinateurs": "ordinateur", "écrans": "écran", "clavier": "clavier",
    "claviers": "clavier", "souris": "souris", "imprimantes": "imprimante",
    "logiciels": "logiciel", "applications": "application", "outils": "outil",
    "licences": "licence", "mises": "mise", "pannes": "panne",
    "coupures": "coupure", "lenteurs": "lenteur", "lentes": "lent",
    "lents": "lent", "lente": "lent", "problèmes": "problème",
    "formations": "formation", "ateliers": "atelier", "cours": "cours",
    "certifications": "certification", "compétences": "compétence",
    "réunions": "réunion", "horaires": "horaire", "plannings": "planning",
    "tâches": "tâche", "projets": "projet", "processus": "processus",
    "procédures": "procédure", "repas": "repas", "menus": "menu",
    "végétariens": "végétarien", "végétariennes": "végétarien",
    "options": "option", "cafétérias": "cafétéria", "cantines": "cantine",
    "micro": "micro", "ondes": "onde", "frigos": "frigo",
    "fontaines": "fontaine", "navettes": "navette", "bus": "bus",
    "places": "place", "parkings": "parking", "parking": "parking",
    "vélos": "vélo", "télétravail": "télétravail", "hybrides": "hybride",
    "chaises": "chaise", "ergonomiques": "ergonomique", "ergonomique": "ergonomique",
    "fauteuils": "fauteuil", "lampes": "lampe", "lumières": "lumière",
    "bruits": "bruit", "bruyants": "bruyant", "bruyantes": "bruyant",
    "climatisations": "climatisation", "chauffages": "chauffage",
    "températures": "température", "fenêtres": "fenêtre", "portes": "porte",
    "badges": "badge", "extincteurs": "extincteur", "évacuations": "évacuation",
    "alarmes": "alarme", "sorties": "sortie", "caméras": "caméra",
    "éclairages": "éclairage", "escaliers": "escalier", "trottoirs": "trottoir",
    "informations": "information", "annonces": "annonce", "bulletins": "bulletin",
    "canaux": "canal", "messages": "message", "mails": "mail", "emails": "email",
    "notifications": "notification", "documents": "document", "guides": "guide",
    "pauses": "pause", "activités": "activité", "séances": "séance",
    "sportives": "sportif", "sportifs": "sportif", "événements": "événement",
    "casiers": "casier", "vestiaires": "vestiaire", "toilettes": "toilette",
    "sanitaires": "sanitaire", "ascenseurs": "ascenseur", "chargeurs": "chargeur",
    "câbles": "câble", "multiprises": "multiprise", "casques": "casque",
    "webcams": "webcam", "stationnements": "stationnement", "bornes": "borne",
    "électriques": "électrique", "transports": "transport", "abonnements": "abonnement",
    "remboursements": "remboursement", "installations": "installation",
    "équipements": "équipement", "matériels": "matériel", "fournitures": "fourniture",
    "améliorer": "améliorer", "améliore": "améliorer", "améliorations": "amélioration",
    "amélioration": "amélioration", "installer": "installer", "installation": "installer",
    "remplacer": "remplacer", "renforcer": "renforcer", "réduire": "réduire",
    "proposer": "proposer", "créer": "créer", "organiser": "organiser",
    "mettre": "mettre", "ouvrir": "ouvrir", "augmenter": "augmenter",
    "limiter": "limiter", "simplifier": "simplifier", "sécuriser": "sécuriser",
    "former": "former", "sensibiliser": "sensibiliser", "moderniser": "moderniser",
    "renouveler": "renouveler", "réparer": "réparer", "équiper": "équiper",
    "souhaitons": "souhaiter", "souhaitent": "souhaiter", "souhaite": "souhaiter",
    "manquent": "manquer", "manque": "manquer", "fonctionnent": "fonctionner",
    "fonctionne": "fonctionner", "tombent": "tomber", "tombe": "tomber",
    "permettrait": "permettre", "permet": "permettre", "permettent": "permettre",
    "meilleurs": "meilleur", "meilleures": "meilleur", "meilleure": "meilleur",
    "nouveaux": "nouveau", "nouvelles": "nouveau", "nouvelle": "nouveau",
    "différents": "différent", "différentes": "différent",
    "insuffisants": "insuffisant", "insuffisantes": "insuffisant",
    "insuffisante": "insuffisant", "défectueux": "défectueux",
    "défectueuses": "défectueux", "défectueuse": "défectueux",
    "inutilisables": "inutilisable", "vieillissants": "vieillissant",
    "vieillissantes": "vieillissant", "instables": "instable",
    "disponibles": "disponible", "accessibles": "accessible",
    "adaptés": "adapté", "adaptées": "adapté", "propres": "propre",
    "rapides": "rapide", "fiables": "fiable", "confortables": "confortable",
    "satisfait": "satisfait", "satisfaite": "satisfait", "satisfaits": "satisfait",
    "satisfaites": "satisfait", "content": "content", "contente": "content",
    "ravi": "ravi", "ravie": "ravi", "excellent": "excellent", "excellente": "excellent",
    "excellents": "excellent", "efficace": "efficace", "efficaces": "efficace",
}

_SPACY_NLP = None
_SPACY_TRIED = False


def _get_spacy_nlp():
    """Charge spaCy `fr_core_news_sm` de façon paresseuse s'il est installé."""
    global _SPACY_NLP, _SPACY_TRIED
    if _SPACY_TRIED:
        return _SPACY_NLP
    _SPACY_TRIED = True
    if os.environ.get("USE_SPACY", "1") != "1":
        return None
    try:
        import spacy

        _SPACY_NLP = spacy.load("fr_core_news_sm")
    except Exception:
        _SPACY_NLP = None
    return _SPACY_NLP


def normalize_text(text: str) -> str:
    """Normalise un texte (minuscules, apostrophes, ponctuation, espaces)."""
    if not text:
        return ""
    value = unicodedata.normalize("NFC", str(text)).lower()
    value = value.replace("’", "'").replace("‘", "'").replace("`", "'")
    # Remplacer traits d'union/ponctuation par des espaces tout en gardant les accents
    value = re.sub(r"[^a-zàâäçéèêëîïôöùûüÿœæ0-9\s]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def _light_lemmatize(token: str) -> str:
    """Lemmatisation légère déterministe pour le français."""
    if token in LEMMA_DICT:
        return LEMMA_DICT[token]
    if len(token) > 5 and token.endswith("ements"):
        return token[:-1]
    if len(token) > 5 and token.endswith("ations"):
        return token[:-1]
    if len(token) > 5 and token.endswith("ions"):
        return token[:-1]
    if len(token) > 4 and token.endswith("aux"):
        return token[:-3] + "al"
    if len(token) > 4 and token.endswith("euses"):
        return token[:-4] + "eux"
    if len(token) > 4 and token.endswith("euse"):
        return token[:-3] + "eux"
    if len(token) > 4 and token.endswith("ives"):
        return token[:-3] + "if"
    if len(token) > 4 and token.endswith("ive"):
        return token[:-2] + "if"
    if len(token) > 4 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def tokenize_and_clean(text: str, keep_negations: bool = True) -> list[str]:
    """Tokenise, supprime les stopwords (préserve les négations) et lemmatise."""
    normalized = normalize_text(text)
    if not normalized:
        return []

    nlp = _get_spacy_nlp()
    if nlp is not None:
        doc = nlp(normalized)
        tokens: list[str] = []
        for tok in doc:
            raw = tok.text.strip()
            lemma = (tok.lemma_ or raw).lower().strip()
            if not raw or len(raw) < 2 or raw.isdigit():
                continue
            if keep_negations and raw in FRENCH_NEGATIONS:
                tokens.append(raw)
                continue
            if raw in FRENCH_STOPWORDS or tok.is_stop:
                continue
            tokens.append(LEMMA_DICT.get(raw, lemma))
        return tokens

    # Fallback local rapide et déterministe
    raw_tokens = normalized.split()
    tokens = []
    for tok in raw_tokens:
        if len(tok) < 2 or tok.isdigit():
            continue
        if keep_negations and tok in FRENCH_NEGATIONS:
            tokens.append(tok)
            continue
        if tok in FRENCH_STOPWORDS:
            continue
        tokens.append(_light_lemmatize(tok))
    return tokens


def clean_text(text: str, keep_negations: bool = True) -> str:
    """Retourne le texte nettoyé (mots-clés lemmatisés séparés par des espaces)."""
    return " ".join(tokenize_and_clean(text, keep_negations=keep_negations))


def extract_keywords(text: str, top_n: int = 8) -> list[str]:
    """Extrait les mots-clés les plus représentatifs d'un texte."""
    tokens = [
        t
        for t in tokenize_and_clean(text, keep_negations=False)
        if t not in FRENCH_NEGATIONS and len(t) >= 3
    ]
    if not tokens:
        return []
    counts = Counter(tokens)
    return [word for word, _ in counts.most_common(top_n)]


def extract_top_corpus_keywords(texts: list[str], top_n: int = 20) -> list[dict]:
    """Extrait les termes les plus fréquents sur un corpus de suggestions."""
    counter: Counter[str] = Counter()
    for text in texts:
        tokens = [
            t
            for t in tokenize_and_clean(text, keep_negations=False)
            if t not in FRENCH_NEGATIONS and len(t) >= 3
        ]
        # Compter chaque terme unique au maximum 2 fois par texte pour éviter la domination
        local_counts = Counter(tokens)
        for word, freq in local_counts.items():
            counter[word] += min(freq, 2)
    return [{"mot": word, "frequence": freq} for word, freq in counter.most_common(top_n)]


def get_nlp_engine_name() -> str:
    """Indique le moteur linguistique actif."""
    if _get_spacy_nlp() is not None:
        return "spaCy (fr_core_news_sm)"
    return "Moteur NLP Français Local (normalisation + stopwords + lemmatisation)"
