"""Service de regroupement automatique (Clustering hiérarchique) et gestion manuelle des groupes.

Garanties métier :
- La similarité est calculée via TF-IDF + Similarité cosinus.
- Les regroupements corrigés/verrouillés manuellement (`groupe_verrouille=True`)
  ne sont JAMAIS écrasés lors d'une relance du clustering automatique.
- La fusion de deux groupes s'exécute dans une transaction atomique et conserve
  100 % des textes originaux.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from app.extensions import db
from app.models.groupe import Groupe
from app.models.suggestion import Suggestion
from app.services.similarity import compute_similarity_matrix
from app.services.text_processing import extract_keywords
from app.utils.helpers import log_action


def _generate_group_name(suggestions: list[Suggestion]) -> str:
    """Construit un libellé lisible à partir des mots-clés communs d'un cluster."""
    counter: Counter[str] = Counter()
    for s in suggestions:
        kws = extract_keywords(f"{s.titre} {s.texte_actuel}", top_n=6)
        for kw in kws:
            counter[kw] += 1
    top = [w.capitalize() for w, _ in counter.most_common(3)]
    if top:
        return " · ".join(top)
    return suggestions[0].titre[:60] if suggestions else "Groupe thématique"


def run_auto_clustering(
    threshold: float = 0.50, id_utilisateur: int | None = None
) -> dict:
    """Exécute le clustering hiérarchique agglomératif (average linkage) sur les suggestions.

    Les suggestions dont `groupe_verrouille=True` conservent leur groupe actuel intact.
    """
    threshold = max(0.10, min(0.95, float(threshold)))

    # Seules les suggestions non archivées et NON verrouillées participent au re-clustering
    unlocked = Suggestion.query.filter_by(archive=False, groupe_verrouille=False).all()
    locked_count = Suggestion.query.filter_by(archive=False, groupe_verrouille=True).count()

    if len(unlocked) < 2:
        return {
            "groupes_crees": 0,
            "suggestions_regroupees": 0,
            "suggestions_isolees": len(unlocked),
            "suggestions_verrouillees": locked_count,
            "seuil": threshold,
        }

    # Détacher les suggestions non verrouillées des anciens groupes AUTO
    for s in unlocked:
        s.id_groupe = None

    # Désactiver les groupes AUTO devenus vides (les groupes MANUEL et verrouillés restent intacts)
    auto_groups = Groupe.query.filter_by(type_creation="AUTO", actif=True).all()
    for g in auto_groups:
        has_locked = (
            Suggestion.query.filter_by(
                id_groupe=g.id_groupe, groupe_verrouille=True, archive=False
            ).count()
            > 0
        )
        if not has_locked:
            g.actif = False

    db.session.flush()

    # Calculer matrice TF-IDF + similarité cosinus
    _, _, sim_matrix = compute_similarity_matrix(unlocked)
    sim_matrix = np.clip(sim_matrix, 0.0, 1.0)
    np.fill_diagonal(sim_matrix, 1.0)

    # Distance cosinus = 1 - similarité
    dist_matrix = np.clip(1.0 - sim_matrix, 0.0, 1.0)
    # Assurer la symétrie parfaite pour squareform
    dist_matrix = (dist_matrix + dist_matrix.T) / 2.0
    np.fill_diagonal(dist_matrix, 0.0)

    condensed = squareform(dist_matrix, checks=False)
    Z = linkage(condensed, method="average")
    distance_threshold = 1.0 - threshold
    labels = fcluster(Z, t=distance_threshold, criterion="distance")

    clusters: dict[int, list[Suggestion]] = {}
    for s, label in zip(unlocked, labels):
        clusters.setdefault(int(label), []).append(s)

    groupes_crees = 0
    suggestions_regroupees = 0
    suggestions_isolees = 0

    for members in clusters.values():
        if len(members) >= 2:
            # Calculer la similarité moyenne interne au cluster
            idxs = [unlocked.index(m) for m in members]
            pair_sims = [
                sim_matrix[idxs[i], idxs[j]]
                for i in range(len(idxs))
                for j in range(i + 1, len(idxs))
            ]
            avg_sim = float(np.mean(pair_sims)) if pair_sims else threshold
            nom = _generate_group_name(members)
            desc = (
                f"Regroupement automatique de {len(members)} suggestions proches "
                f"(seuil {int(threshold * 100)} %, cohésion moyenne {int(avg_sim * 100)} %)."
            )
            groupe = Groupe(
                nom_groupe=nom[:150],
                description=desc,
                type_creation="AUTO",
                actif=True,
                date_creation=datetime.utcnow(),
            )
            db.session.add(groupe)
            db.session.flush()
            for m in members:
                m.id_groupe = groupe.id_groupe
            groupes_crees += 1
            suggestions_regroupees += len(members)
        else:
            suggestions_isolees += 1

    log_action(
        action="CLUSTERING_AUTO",
        entite="GROUPE",
        details=(
            f"Seuil={threshold:.2f}, groupes_créés={groupes_crees}, "
            f"regroupées={suggestions_regroupees}, isolées={suggestions_isolees}, "
            f"verrouillées_préservées={locked_count}"
        ),
        id_utilisateur=id_utilisateur,
    )
    db.session.commit()

    return {
        "groupes_crees": groupes_crees,
        "suggestions_regroupees": suggestions_regroupees,
        "suggestions_isolees": suggestions_isolees,
        "suggestions_verrouillees": locked_count,
        "seuil": threshold,
    }


def create_manual_group(
    nom_groupe: str,
    description: str | None = None,
    suggestion_ids: list[int] | None = None,
    lock: bool = True,
    id_utilisateur: int | None = None,
) -> Groupe:
    """Crée un groupe manuel et y associe éventuellement des suggestions."""
    nom_clean = (nom_groupe or "").strip()
    if not nom_clean:
        raise ValueError("Le nom du groupe est obligatoire.")

    groupe = Groupe(
        nom_groupe=nom_clean[:150],
        description=(description or "").strip() or None,
        type_creation="MANUEL",
        actif=True,
        date_creation=datetime.utcnow(),
    )
    db.session.add(groupe)
    db.session.flush()

    if suggestion_ids:
        suggestions = Suggestion.query.filter(
            Suggestion.id_suggestion.in_(suggestion_ids)
        ).all()
        for s in suggestions:
            s.id_groupe = groupe.id_groupe
            if lock:
                s.groupe_verrouille = True

    log_action(
        action="CREATION_GROUPE",
        entite="GROUPE",
        id_entite=groupe.id_groupe,
        details=f"Groupe manuel '{groupe.nom_groupe}' ({len(suggestion_ids or [])} suggestion(s)).",
        id_utilisateur=id_utilisateur,
    )
    db.session.commit()
    return groupe


def rename_group(
    groupe: Groupe, nom_groupe: str, description: str | None = None, id_utilisateur: int | None = None
) -> Groupe:
    """Renomme un groupe et le marque comme manuel."""
    nom_clean = (nom_groupe or "").strip()
    if not nom_clean:
        raise ValueError("Le nom du groupe ne peut pas être vide.")
    ancien_nom = groupe.nom_groupe
    groupe.nom_groupe = nom_clean[:150]
    if description is not None:
        groupe.description = description.strip() or None
    groupe.type_creation = "MANUEL"
    log_action(
        action="RENOMMAGE_GROUPE",
        entite="GROUPE",
        id_entite=groupe.id_groupe,
        details=f"'{ancien_nom}' → '{groupe.nom_groupe}'",
        id_utilisateur=id_utilisateur,
    )
    db.session.commit()
    return groupe


def merge_groups(
    source_id: int,
    target_id: int,
    new_name: str | None = None,
    id_utilisateur: int | None = None,
) -> dict:
    """Fusionne deux groupes dans une transaction atomique sans perte de texte.

    Tous les `texte_original` et `texte_actuel` sont vérifiés avant validation.
    Les suggestions du groupe fusionné sont verrouillées (`groupe_verrouille=True`).
    """
    if source_id == target_id:
        raise ValueError("Impossible de fusionner un groupe avec lui-même.")

    source = db.session.get(Groupe, source_id)
    target = db.session.get(Groupe, target_id)
    if not source or not source.actif:
        raise ValueError("Le groupe source est introuvable ou inactif.")
    if not target or not target.actif:
        raise ValueError("Le groupe cible est introuvable ou inactif.")

    # Sauvegarde en mémoire des textes originaux pour vérification d'intégrité
    source_suggestions = list(source.suggestions.all())
    target_suggestions = list(target.suggestions.all())
    all_before = {
        s.id_suggestion: (s.texte_original, s.texte_actuel)
        for s in (source_suggestions + target_suggestions)
    }

    try:
        for s in source_suggestions:
            s.id_groupe = target.id_groupe
            s.groupe_verrouille = True
        for s in target_suggestions:
            s.groupe_verrouille = True

        if new_name and new_name.strip():
            target.nom_groupe = new_name.strip()[:150]
        target.type_creation = "MANUEL"
        target.actif = True

        source.actif = False
        db.session.flush()

        # Vérification stricte de conservation des textes originaux
        for sid, (orig, act) in all_before.items():
            s_after = db.session.get(Suggestion, sid)
            assert s_after is not None, f"Suggestion #{sid} perdue après fusion !"
            assert s_after.texte_original == orig, f"Texte original altéré pour #{sid} !"
            assert s_after.texte_actuel == act, f"Texte actuel altéré pour #{sid} !"

        log_action(
            action="FUSION_GROUPES",
            entite="GROUPE",
            id_entite=target.id_groupe,
            details=(
                f"Fusion '{source.nom_groupe}' (#{source.id_groupe}) → "
                f"'{target.nom_groupe}' (#{target.id_groupe}). "
                f"{len(all_before)} suggestion(s) conservées intégralement."
            ),
            id_utilisateur=id_utilisateur,
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    return {
        "groupe_cible": target,
        "suggestions_deplacees": len(source_suggestions),
        "total_suggestions": len(all_before),
    }


def split_group(
    groupe_id: int,
    suggestion_ids: list[int],
    new_group_name: str,
    id_utilisateur: int | None = None,
) -> Groupe:
    """Sépare une sélection de suggestions vers un nouveau groupe manuel verrouillé."""
    source = db.session.get(Groupe, groupe_id)
    if not source:
        raise ValueError("Groupe introuvable.")
    if not suggestion_ids:
        raise ValueError("Sélectionnez au moins une suggestion à séparer.")
    nom_clean = (new_group_name or "").strip()
    if not nom_clean:
        raise ValueError("Veuillez saisir un nom pour le nouveau groupe.")

    new_group = Groupe(
        nom_groupe=nom_clean[:150],
        description=f"Groupe créé par séparation depuis « {source.nom_groupe} ».",
        type_creation="MANUEL",
        actif=True,
        date_creation=datetime.utcnow(),
    )
    db.session.add(new_group)
    db.session.flush()

    moved = 0
    for sid in suggestion_ids:
        s = db.session.get(Suggestion, sid)
        if s and s.id_groupe == source.id_groupe:
            s.id_groupe = new_group.id_groupe
            s.groupe_verrouille = True
            moved += 1

    if moved == 0:
        db.session.rollback()
        raise ValueError("Aucune suggestion valide trouvée dans ce groupe.")

    # Si le groupe source devient vide, le désactiver proprement
    if source.suggestions.filter_by(archive=False).count() == 0:
        source.actif = False

    log_action(
        action="SEPARATION_GROUPE",
        entite="GROUPE",
        id_entite=new_group.id_groupe,
        details=f"{moved} suggestion(s) déplacées de '{source.nom_groupe}' vers '{new_group.nom_groupe}'.",
        id_utilisateur=id_utilisateur,
    )
    db.session.commit()
    return new_group


def move_suggestion_to_group(
    suggestion: Suggestion,
    target_group_id: int | None,
    lock: bool = True,
    id_utilisateur: int | None = None,
) -> Suggestion:
    """Déplace ou retire une suggestion d'un groupe et verrouille le choix."""
    old_group_id = suggestion.id_groupe
    if target_group_id is None:
        suggestion.id_groupe = None
        suggestion.groupe_verrouille = lock
        action_detail = f"Retrait du groupe #{old_group_id} (verrouillé={lock})."
    else:
        target = db.session.get(Groupe, target_group_id)
        if not target or not target.actif:
            raise ValueError("Le groupe cible est introuvable ou inactif.")
        suggestion.id_groupe = target.id_groupe
        suggestion.groupe_verrouille = lock
        target.type_creation = "MANUEL"
        action_detail = (
            f"Déplacement groupe #{old_group_id} → #{target.id_groupe} ('{target.nom_groupe}')."
        )

    log_action(
        action="DEPLACEMENT_SUGGESTION_GROUPE",
        entite="SUGGESTION",
        id_entite=suggestion.id_suggestion,
        details=action_detail,
        id_utilisateur=id_utilisateur,
    )
    db.session.commit()
    return suggestion


def toggle_group_lock(groupe: Groupe, locked: bool, id_utilisateur: int | None = None) -> None:
    """Verrouille ou déverrouille toutes les suggestions d'un groupe."""
    if locked:
        groupe.type_creation = "MANUEL"
    else:
        groupe.type_creation = "AUTO"
    for s in groupe.suggestions.filter_by(archive=False).all():
        s.groupe_verrouille = locked
    log_action(
        action="VERROUILLAGE_GROUPE" if locked else "DEVERROUILLAGE_GROUPE",
        entite="GROUPE",
        id_entite=groupe.id_groupe,
        details=f"Groupe '{groupe.nom_groupe}' verrouillé={locked}.",
        id_utilisateur=id_utilisateur,
    )
    db.session.commit()
