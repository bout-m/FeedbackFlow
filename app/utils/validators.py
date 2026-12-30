"""Validateurs de données métier et formulaires côté serveur."""
from __future__ import annotations

import re

VALID_STATUTS = ("RECU", "ETUDIE", "RETENU", "REALISE")
VALID_SENTIMENTS = ("POSITIF", "NEUTRE", "NEGATIF")
VALID_ROLES = ("EMPLOYE", "RH")

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def validate_suggestion_payload(titre: str | None, texte: str | None, id_theme) -> list[str]:
    """Valide les champs obligatoires d'une suggestion."""
    errors: list[str] = []
    titre_clean = (titre or "").strip()
    texte_clean = (texte or "").strip()

    if not titre_clean:
        errors.append("Le titre de la suggestion est obligatoire.")
    elif len(titre_clean) < 5:
        errors.append("Le titre doit contenir au moins 5 caractères.")
    elif len(titre_clean) > 150:
        errors.append("Le titre ne doit pas dépasser 150 caractères.")

    if not texte_clean:
        errors.append("La description de la suggestion ne peut pas être vide.")
    elif len(texte_clean) < 15:
        errors.append("La description doit contenir au moins 15 caractères.")
    elif len(texte_clean) > 5000:
        errors.append("La description ne doit pas dépasser 5000 caractères.")

    try:
        theme_int = int(id_theme)
        if theme_int <= 0:
            raise ValueError()
    except (TypeError, ValueError):
        errors.append("Veuillez sélectionner un thème valide.")

    return errors


def validate_email(email: str | None) -> bool:
    return bool(email and EMAIL_RE.match(email.strip()))


def validate_hex_color(color: str | None) -> bool:
    return bool(color and HEX_COLOR_RE.match(color.strip()))


def validate_priority_weights(w_votes: float, w_age: float, w_freq: float) -> list[str]:
    errors: list[str] = []
    for name, val in [("votes", w_votes), ("ancienneté", w_age), ("fréquence", w_freq)]:
        if val < 0 or val > 1:
            errors.append(f"Le poids '{name}' doit être compris entre 0 et 1.")
    total = round(w_votes + w_age + w_freq, 4)
    if abs(total - 1.0) > 0.01:
        errors.append(
            f"La somme des pondérations doit être égale à 100 % (actuellement {total * 100:.1f} %)."
        )
    return errors
