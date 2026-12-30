"""Service d'export et d'importation en masse CSV (UTF-8 avec BOM pour Excel)."""
from __future__ import annotations

import csv
import io
from datetime import datetime

from app.extensions import db
from app.models.historique import HistoriqueStatut
from app.models.suggestion import Suggestion
from app.models.theme import Theme
from app.services.sentiment_analysis import record_sentiment_analysis
from app.services.statistics import get_filtered_dataset
from app.services.text_processing import clean_text
from app.utils.helpers import log_action
from app.utils.validators import validate_suggestion_payload


def export_suggestions_csv(filters: dict | None = None) -> io.BytesIO:
    """Exporte les suggestions filtrées en CSV UTF-8-SIG."""
    dataset = get_filtered_dataset(filters=filters, include_archived=False)
    text_buf = io.StringIO()
    writer = csv.writer(text_buf, delimiter=";")
    writer.writerow(
        [
            "ID",
            "Titre",
            "Texte original",
            "Thème",
            "Auteur Matricule",
            "Date création",
            "Statut",
            "Votes",
            "Sentiment",
            "Confiance",
            "Groupe",
            "Score Priorité",
            "Niveau Priorité",
            "Délai DT (jours)",
        ]
    )
    for r in dataset:
        s = r["suggestion"]
        writer.writerow(
            [
                r["id_suggestion"],
                r["titre"],
                s.texte_original,
                r["theme_nom"],
                r["auteur_matricule"],
                r["date_creation"].strftime("%Y-%m-%d") if r["date_creation"] else "",
                r["statut_label"],
                r["votes"],
                r["sentiment_label"],
                f"{r['sentiment_confiance']:.3f}",
                r["groupe_nom"] or "",
                f"{r['score_priorite']:.2f}",
                r["priorite_label"],
                r["DT"] if r["DT"] is not None else "",
            ]
        )

    raw_bytes = text_buf.getvalue().encode("utf-8-sig")
    return io.BytesIO(raw_bytes)


def import_suggestions_csv(file_stream, actor_id: int) -> dict:
    """Importe des suggestions en masse depuis un fichier CSV (colonnes: titre, description/texte, theme)."""
    raw = file_stream.read()
    if isinstance(raw, bytes):
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                content = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            return {"importees": 0, "erreurs": ["Encodage du fichier non reconnu (utilisez UTF-8)."]}
    else:
        content = raw

    if not content.strip():
        return {"importees": 0, "erreurs": ["Le fichier CSV est vide."]}

    # Détection automatique du séparateur (, ou ;)
    sample = content[:2048]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)

    if not reader.fieldnames:
        return {"importees": 0, "erreurs": ["En-têtes CSV manquants."]}

    themes_by_name = {
        t.nom_theme.strip().lower(): t for t in Theme.query.filter_by(actif=True).all()
    }
    default_theme = next(iter(themes_by_name.values()), None)

    imported = 0
    errors: list[str] = []

    for line_no, row in enumerate(reader, start=2):
        # Normalisation des clés d'en-têtes
        norm_row = {
            (k or "").strip().lower(): (v or "").strip() for k, v in row.items()
        }
        titre = norm_row.get("titre") or norm_row.get("title") or ""
        texte = (
            norm_row.get("description")
            or norm_row.get("texte")
            or norm_row.get("texte_original")
            or norm_row.get("contenu")
            or ""
        )
        theme_name = (norm_row.get("theme") or norm_row.get("thème") or "").lower()
        theme = themes_by_name.get(theme_name) or default_theme
        if not theme:
            errors.append(f"Ligne {line_no} : aucun thème actif disponible.")
            continue

        validation_errors = validate_suggestion_payload(titre, texte, theme.id_theme)
        if validation_errors:
            errors.append(f"Ligne {line_no} : {' '.join(validation_errors)}")
            continue

        suggestion = Suggestion(
            titre=titre[:150],
            texte_original=texte,
            texte_actuel=texte,
            texte_nettoye=clean_text(f"{titre} {texte}"),
            date_creation=datetime.utcnow(),
            statut="RECU",
            id_utilisateur=actor_id,
            id_theme=theme.id_theme,
        )
        db.session.add(suggestion)
        db.session.flush()

        db.session.add(
            HistoriqueStatut(
                ancien_statut=None,
                nouveau_statut="RECU",
                date_changement=suggestion.date_creation,
                commentaire="Importée via CSV par les RH.",
                id_suggestion=suggestion.id_suggestion,
                id_utilisateur=actor_id,
            )
        )
        record_sentiment_analysis(suggestion, commit=False)
        imported += 1

    if imported > 0:
        log_action(
            action="IMPORT_CSV",
            entite="SUGGESTION",
            details=f"{imported} suggestion(s) importée(s), {len(errors)} erreur(s).",
            id_utilisateur=actor_id,
        )
        db.session.commit()
    else:
        db.session.rollback()

    return {"importees": imported, "erreurs": errors}
