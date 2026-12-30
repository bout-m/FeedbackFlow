"""Fixtures Pytest partagées pour la suite de validation FeedbackFlow."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.extensions import db
from app.models.historique import HistoriqueStatut
from app.models.suggestion import Suggestion
from app.models.theme import Theme
from app.models.utilisateur import Utilisateur
from app.services.sentiment_analysis import record_sentiment_analysis
from app.services.text_processing import clean_text


@pytest.fixture
def app():
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def sample_data(app):
    """Crée 1 RH, 3 employés, 2 thèmes et 2 suggestions de test."""
    now = datetime.utcnow()
    rh = Utilisateur(
        matricule="RH001", nom="Admin", prenom="Salma",
        email="rh@test.fr", role="RH", actif=True, date_creation=now - timedelta(days=90),
    )
    rh.set_password("Admin123!")

    e1 = Utilisateur(
        matricule="EMP001", nom="One", prenom="Ali",
        email="emp1@test.fr", role="EMPLOYE", actif=True, date_creation=now - timedelta(days=90),
    )
    e1.set_password("Emp123!")

    e2 = Utilisateur(
        matricule="EMP002", nom="Two", prenom="Sara",
        email="emp2@test.fr", role="EMPLOYE", actif=True, date_creation=now - timedelta(days=90),
    )
    e2.set_password("Emp123!")

    e3 = Utilisateur(
        matricule="EMP003", nom="Three", prenom="Omar",
        email="emp3@test.fr", role="EMPLOYE", actif=True, date_creation=now - timedelta(days=90),
    )
    e3.set_password("Emp123!")

    t_it = Theme(nom_theme="Informatique", description="IT", couleur="#4F46E5", icone="bi-laptop", actif=True)
    t_rest = Theme(nom_theme="Restauration", description="Cantine", couleur="#F59E0B", icone="bi-cup-hot", actif=True)

    db.session.add_all([rh, e1, e2, e3, t_it, t_rest])
    db.session.flush()

    s1 = Suggestion(
        titre="Connexion Wi-Fi très lente au 2e étage",
        texte_original="La connexion Internet Wi-Fi est trop lente et inutilisable dans les bureaux.",
        texte_actuel="La connexion Internet Wi-Fi est trop lente et inutilisable dans les bureaux.",
        texte_nettoye=clean_text("Connexion Wi-Fi très lente au 2e étage. La connexion Internet Wi-Fi est trop lente et inutilisable dans les bureaux."),
        date_creation=now - timedelta(days=30),
        statut="RECU",
        id_utilisateur=e1.id_utilisateur,
        id_theme=t_it.id_theme,
    )
    s2 = Suggestion(
        titre="Ajouter des menus végétariens à la cantine",
        texte_original="Proposer deux menus végétariens variés chaque jour à la cafétéria.",
        texte_actuel="Proposer deux menus végétariens variés chaque jour à la cafétéria.",
        texte_nettoye=clean_text("Ajouter des menus végétariens à la cantine. Proposer deux menus végétariens variés chaque jour à la cafétéria."),
        date_creation=now - timedelta(days=10),
        statut="RECU",
        id_utilisateur=e2.id_utilisateur,
        id_theme=t_rest.id_theme,
    )
    db.session.add_all([s1, s2])
    db.session.flush()

    for s, u in ((s1, e1), (s2, e2)):
        db.session.add(
            HistoriqueStatut(
                ancien_statut=None, nouveau_statut="RECU",
                date_changement=s.date_creation, commentaire="Création",
                id_suggestion=s.id_suggestion, id_utilisateur=u.id_utilisateur,
            )
        )
        record_sentiment_analysis(s, commit=False)

    db.session.commit()
    return {"rh": rh, "e1": e1, "e2": e2, "e3": e3, "t_it": t_it, "t_rest": t_rest, "s1": s1, "s2": s2}


def login(client, email: str, password: str):
    return client.post(
        "/login", data={"email": email, "password": password}, follow_redirects=False
    )
