"""Suite de tests automatisés couvrant les 20 scénarios de validation (T01 à T20)."""
from __future__ import annotations

import io
from datetime import datetime, timedelta
from openpyxl import load_workbook

from app import create_app
from app.extensions import db
from app.models.groupe import Groupe
from app.models.historique import HistoriqueStatut
from app.models.suggestion import Suggestion
from app.models.theme import Theme
from app.models.utilisateur import Utilisateur
from app.models.version import VersionSuggestion
from app.models.vote import Vote
from app.services.clustering import (
    create_manual_group,
    merge_groups,
    move_suggestion_to_group,
    run_auto_clustering,
)
from app.services.excel_export import generate_excel_report
from app.services.pdf_export import generate_pdf_report
from app.services.priority import compute_all_priorities
from app.services.sentiment_analysis import analyze_sentiment_text, record_sentiment_analysis
from app.services.statistics import compute_suggestion_delays
from app.services.voting import cast_vote
from app.services.workflow import change_status
from tests.conftest import login


# T01 — Ajouter une suggestion valide
def test_t01_create_valid_suggestion(client, sample_data):
    login(client, "emp1@test.fr", "Emp123!")
    resp = client.post(
        "/suggestions/nouvelle",
        data={
            "titre": "Améliorer l'éclairage du couloir B",
            "id_theme": sample_data["t_it"].id_theme,
            "texte": "Installer des lampes LED plus lumineuses et automatiques dans le couloir B.",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    created = Suggestion.query.filter_by(titre="Améliorer l'éclairage du couloir B").first()
    assert created is not None
    assert created.statut == "RECU"
    assert created.texte_original == created.texte_actuel
    assert created.derniere_analyse is not None


# T02 — Ajouter une suggestion vide (refus)
def test_t02_reject_empty_suggestion(client, sample_data):
    login(client, "emp1@test.fr", "Emp123!")
    before = Suggestion.query.count()
    resp = client.post(
        "/suggestions/nouvelle",
        data={"titre": "", "id_theme": "", "texte": ""},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert Suggestion.query.count() == before
    assert "obligatoire" in resp.get_data(as_text=True).lower()


# T03 — Voter pour une suggestion
def test_t03_single_vote_accepted(sample_data):
    res = cast_vote(sample_data["e2"].id_utilisateur, sample_data["s1"].id_suggestion)
    assert res["ok"] is True
    assert res["votes"] == 1


# T04 — Voter deux fois avec le même identifiant (refusé)
def test_t04_duplicate_vote_refused(sample_data):
    first = cast_vote(sample_data["e2"].id_utilisateur, sample_data["s1"].id_suggestion)
    second = cast_vote(sample_data["e2"].id_utilisateur, sample_data["s1"].id_suggestion)
    assert first["ok"] is True
    assert second["ok"] is False
    assert second["code"] == "DUPLICATE"
    assert Vote.query.filter_by(id_suggestion=sample_data["s1"].id_suggestion).count() == 1


# T05 — Voter avec deux employés différents (acceptés)
def test_t05_multi_user_votes_accepted(sample_data):
    r1 = cast_vote(sample_data["e2"].id_utilisateur, sample_data["s1"].id_suggestion)
    r2 = cast_vote(sample_data["e3"].id_utilisateur, sample_data["s1"].id_suggestion)
    assert r1["ok"] is True and r2["ok"] is True
    assert sample_data["s1"].nombre_votes == 2


# T06 — Classer une suggestion sans vote
def test_t06_zero_vote_suggestion_ranked(sample_data):
    cast_vote(sample_data["e2"].id_utilisateur, sample_data["s1"].id_suggestion)
    priorities = compute_all_priorities()
    s2_id = sample_data["s2"].id_suggestion
    assert s2_id in priorities
    assert priorities[s2_id]["votes"] == 0
    assert priorities[s2_id]["score"] >= 0.0
    assert priorities[s2_id]["rang"] >= 1


# T07 — Fusionner deux groupes (tous les textes originaux conservés)
def test_t07_merge_groups_preserves_texts(sample_data):
    s1, s2 = sample_data["s1"], sample_data["s2"]
    orig1, orig2 = s1.texte_original, s2.texte_original

    g1 = create_manual_group("Groupe A", "Desc A", [s1.id_suggestion], lock=True, id_utilisateur=sample_data["rh"].id_utilisateur)
    g2 = create_manual_group("Groupe B", "Desc B", [s2.id_suggestion], lock=True, id_utilisateur=sample_data["rh"].id_utilisateur)

    res = merge_groups(g1.id_groupe, g2.id_groupe, new_name="Groupe Fusionné", id_utilisateur=sample_data["rh"].id_utilisateur)
    assert res["total_suggestions"] == 2
    assert db.session.get(Suggestion, s1.id_suggestion).texte_original == orig1
    assert db.session.get(Suggestion, s2.id_suggestion).texte_original == orig2
    assert db.session.get(Suggestion, s1.id_suggestion).id_groupe == g2.id_groupe
    assert db.session.get(Groupe, g1.id_groupe).actif is False


# T08 — Déplacer une suggestion
def test_t08_move_suggestion_updates_group(sample_data):
    s1 = sample_data["s1"]
    g = create_manual_group("Cible", None, [], lock=True, id_utilisateur=sample_data["rh"].id_utilisateur)
    move_suggestion_to_group(s1, g.id_groupe, lock=True, id_utilisateur=sample_data["rh"].id_utilisateur)
    reloaded = db.session.get(Suggestion, s1.id_suggestion)
    assert reloaded.id_groupe == g.id_groupe
    assert reloaded.groupe_verrouille is True


# T09 — Relancer le clustering (corrections verrouillées conservées)
def test_t09_reclustering_preserves_locked_groups(sample_data):
    s1, s2 = sample_data["s1"], sample_data["s2"]
    g_locked = create_manual_group(
        "Groupe Verrouillé RH", None, [s1.id_suggestion], lock=True, id_utilisateur=sample_data["rh"].id_utilisateur
    )
    # Ajouter une 3e suggestion similaire non verrouillée
    s3 = Suggestion(
        titre="Wi-Fi lent dans les bureaux",
        texte_original="Connexion Wi-Fi très lente et coupures réseau.",
        texte_actuel="Connexion Wi-Fi très lente et coupures réseau.",
        texte_nettoye="connexion wifi lent bureau coupure réseau",
        date_creation=datetime.utcnow(),
        statut="RECU",
        id_utilisateur=sample_data["e3"].id_utilisateur,
        id_theme=sample_data["t_it"].id_theme,
    )
    db.session.add(s3)
    db.session.commit()

    res = run_auto_clustering(threshold=0.40, id_utilisateur=sample_data["rh"].id_utilisateur)
    assert res["suggestions_verrouillees"] >= 1
    assert db.session.get(Suggestion, s1.id_suggestion).id_groupe == g_locked.id_groupe
    assert db.session.get(Suggestion, s1.id_suggestion).groupe_verrouille is True


# T10 — Modifier un statut (historique enregistré)
def test_t10_valid_status_transition_logs_history(sample_data):
    s1 = sample_data["s1"]
    rh = sample_data["rh"]
    ok, _ = change_status(s1, "ETUDIE", rh.id_utilisateur, "Étude lancée")
    assert ok is True
    assert s1.statut == "ETUDIE"
    hist = HistoriqueStatut.query.filter_by(id_suggestion=s1.id_suggestion, nouveau_statut="ETUDIE").first()
    assert hist is not None
    assert hist.ancien_statut == "RECU"


# T11 — Effectuer une transition interdite (refusée)
def test_t11_invalid_status_transition_refused(sample_data):
    s1 = sample_data["s1"]
    rh = sample_data["rh"]
    ok, msg = change_status(s1, "REALISE", rh.id_utilisateur, "Saut interdit")
    assert ok is False
    assert "interdite" in msg.lower()
    assert s1.statut == "RECU"


# T12 — Calculer les délais D1, D2, D3, DT
def test_t12_delay_calculations(sample_data):
    s1 = sample_data["s1"]
    rh = sample_data["rh"]
    t0 = s1.date_creation
    change_status(s1, "ETUDIE", rh.id_utilisateur, change_date=t0 + timedelta(days=3))
    change_status(s1, "RETENU", rh.id_utilisateur, change_date=t0 + timedelta(days=8))
    change_status(s1, "REALISE", rh.id_utilisateur, change_date=t0 + timedelta(days=18))

    delays = compute_suggestion_delays(s1)
    assert delays["D1"] == 3.0
    assert delays["D2"] == 5.0
    assert delays["D3"] == 10.0
    assert delays["DT"] == 18.0


# T13 — Analyser un sentiment (classification + confiance enregistrées)
def test_t13_sentiment_analysis_recorded(sample_data):
    neg = analyze_sentiment_text("La connexion est très mauvaise, lente et inutilisable.")
    pos = analyze_sentiment_text("Je suis très satisfait de ces nouvelles installations efficaces.")
    neu = analyze_sentiment_text("Ajouter une imprimante au deuxième étage.")
    assert neg["sentiment"] == "NEGATIF" and 0.0 <= neg["score_confiance"] <= 1.0
    assert pos["sentiment"] == "POSITIF" and 0.0 <= pos["score_confiance"] <= 1.0
    assert neu["sentiment"] == "NEUTRE" and 0.0 <= neu["score_confiance"] <= 1.0


# T14 — Exporter un PDF valide
def test_t14_pdf_export_valid(sample_data):
    buf = generate_pdf_report()
    content = buf.getvalue()
    assert content.startswith(b"%PDF")
    assert len(content) > 1500


# T15 — Exporter un Excel (8 feuilles exactes)
def test_t15_excel_export_eight_sheets(sample_data):
    buf = generate_excel_report()
    wb = load_workbook(io.BytesIO(buf.getvalue()))
    expected = [
        "Synthèse", "Suggestions", "Priorités", "Sentiments",
        "Thèmes", "Groupes", "Délais", "Historique",
    ]
    assert wb.sheetnames == expected


# T16 — Filtrer le Dashboard
def test_t16_dashboard_filters_update_stats(client, sample_data):
    login(client, "rh@test.fr", "Admin123!")
    all_resp = client.get("/api/dashboard/data")
    assert all_resp.status_code == 200
    assert all_resp.get_json()["kpis"]["total_suggestions"] == 2

    filt_resp = client.get(f"/api/dashboard/data?theme={sample_data['t_it'].id_theme}")
    assert filt_resp.status_code == 200
    assert filt_resp.get_json()["kpis"]["total_suggestions"] == 1


# T17 — Accéder à l'administration comme employé (refusé 403)
def test_t17_rbac_denies_employee_admin_access(client, sample_data):
    login(client, "emp1@test.fr", "Emp123!")
    resp = client.get("/admin/dashboard")
    assert resp.status_code == 403
    resp2 = client.get("/api/dashboard/data")
    assert resp2.status_code == 403


# T18 — Générer les données initiales : exactement 100 suggestions
def test_t18_seed_catalog_has_exactly_100_suggestions():
    from scripts.seed_data import SUGGESTIONS_CATALOG, THEMES_DEF
    total = sum(len(items) for items in SUGGESTIONS_CATALOG.values())
    assert len(THEMES_DEF) == 10
    assert total == 100


# T19 — Calculer les priorités sans aucun vote (aucune division par zéro)
def test_t19_priority_no_votes_no_zero_division(sample_data):
    assert Vote.query.count() == 0
    priorities = compute_all_priorities()
    assert len(priorities) == 2
    for p in priorities.values():
        assert p["votes"] == 0
        assert 0.0 <= p["score"] <= 100.0


# T20 — Persistance des données après redémarrage de l'app (fichier SQLite)
def test_t20_persistence_across_app_restart(tmp_path):
    db_file = tmp_path / "persist_test.db"
    uri = f"sqlite:///{db_file.as_posix()}"

    app1 = create_app("testing", config_overrides={"SQLALCHEMY_DATABASE_URI": uri})
    with app1.app_context():
        u = Utilisateur(matricule="EMP900", nom="Persist", prenom="Test", email="p@test.fr", role="EMPLOYE", actif=True)
        u.set_password("Secret123!")
        t = Theme(nom_theme="PersistTheme", couleur="#4F46E5", icone="bi-tag", actif=True)
        db.session.add_all([u, t])
        db.session.flush()
        s = Suggestion(
            titre="Suggestion persistante",
            texte_original="Texte original conservé après redémarrage.",
            texte_actuel="Texte original conservé après redémarrage.",
            statut="RECU",
            id_utilisateur=u.id_utilisateur,
            id_theme=t.id_theme,
        )
        db.session.add(s)
        db.session.commit()
        saved_id = s.id_suggestion
        db.session.remove()
        db.engine.dispose()

    # Deuxième instance indépendante
    app2 = create_app("testing", config_overrides={"SQLALCHEMY_DATABASE_URI": uri})
    with app2.app_context():
        found = db.session.get(Suggestion, saved_id)
        assert found is not None
        assert found.texte_original == "Texte original conservé après redémarrage."
        db.session.remove()
        db.engine.dispose()


# Bonus — Modification versionnée en statut RECU conserve texte_original
def test_bonus_versioned_edit_keeps_original_immutable(client, sample_data):
    login(client, "emp1@test.fr", "Emp123!")
    s1 = sample_data["s1"]
    orig = s1.texte_original
    resp = client.post(
        f"/suggestions/{s1.id_suggestion}/modifier",
        data={
            "titre": "Connexion Wi-Fi très lente (mise à jour)",
            "id_theme": sample_data["t_it"].id_theme,
            "texte": "Version améliorée de la description concernant le Wi-Fi lent au 2e étage.",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    reloaded = db.session.get(Suggestion, s1.id_suggestion)
    assert reloaded.texte_original == orig
    assert "Version améliorée" in reloaded.texte_actuel
    assert VersionSuggestion.query.filter_by(id_suggestion=s1.id_suggestion).count() == 1
