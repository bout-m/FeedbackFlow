"""Générateur reproductible des données de démonstration FeedbackFlow (100 suggestions exactes).

Répartition stricte :
- Informatique : 15
- Conditions de travail : 12
- Organisation : 12
- Restauration : 10
- Transport : 10
- Communication : 10
- Formation : 9
- Bien-être : 8
- Sécurité : 7
- Équipements : 7
Total = 100 suggestions.
"""
from __future__ import annotations

import csv
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.extensions import db
from app.models.historique import HistoriqueStatut
from app.models.notification import Notification
from app.models.suggestion import Suggestion
from app.models.theme import Theme
from app.models.utilisateur import Utilisateur
from app.models.vote import Vote
from app.services.clustering import run_auto_clustering
from app.services.sentiment_analysis import record_sentiment_analysis
from app.services.text_processing import clean_text
from app.utils.helpers import log_action
from config import DATA_DIR

THEMES_DEF = [
    ("Informatique", "Réseau, logiciels, Wi-Fi, postes de travail et support IT.", "#4F46E5", "bi-laptop"),
    ("Conditions de travail", "Ergonomie, acoustique, climatisation, éclairage et espaces.", "#0EA5E9", "bi-building"),
    ("Organisation", "Réunions, télétravail, horaires, coordination et processus.", "#8B5CF6", "bi-diagram-3"),
    ("Restauration", "Cafétéria, menus, distributeurs et pauses déjeuner.", "#F59E0B", "bi-cup-hot"),
    ("Transport", "Parking, navettes, mobilité douce et remboursement trajets.", "#14B8A6", "bi-bus-front"),
    ("Communication", "Transparence interne, annonces, bulletins et canaux d'échange.", "#EC4899", "bi-megaphone"),
    ("Formation", "Montée en compétences, ateliers, certifications et e-learning.", "#6366F1", "bi-mortarboard"),
    ("Bien-être", "Qualité de vie au travail, sport, pauses et convivialité.", "#10B981", "bi-heart-pulse"),
    ("Sécurité", "Contrôle d'accès, évacuation, éclairage extérieur et prévention.", "#EF4444", "bi-shield-check"),
    ("Équipements", "Imprimantes, écrans, casques, fournitures et mobilier.", "#64748B", "bi-tools"),
]

# Exactement 100 suggestions réalistes, variées et avec des clusters similaires volontaires
SUGGESTIONS_CATALOG: dict[str, list[tuple[str, str]]] = {
    "Informatique": [
        ("Connexion Wi-Fi très lente au 2e étage", "La connexion Internet Wi-Fi au deuxième étage est très lente et subit des coupures régulières pendant les visioconférences, ce qui rend le travail difficile."),
        ("Instabilité chronique du réseau Wi-Fi dans les bureaux", "Les employés subissent une connexion Wi-Fi trop lente et instable dans les bureaux du deuxième étage. Il faut renforcer les bornes réseau pour éviter ces coupures."),
        ("Améliorer la rapidité de la connexion Internet interne", "Nous rencontrons des lenteurs importantes sur la connexion Internet des bureaux chaque matin. Augmenter le débit réseau améliorerait fortement notre productivité."),
        ("Coupures fréquentes du VPN en télétravail", "Le VPN interne se déconnecte trop souvent en télétravail, provoquant des pertes de temps et de la frustration lors des accès aux serveurs sécurisés."),
        ("Déployer un VPN plus fiable pour les équipes distantes", "Remplacer ou optimiser le serveur VPN actuel afin de limiter les déconnexions fréquentes rencontrées par les collaborateurs en télétravail."),
        ("Renouveler les licences des outils collaboratifs", "Très bonne initiative d'avoir introduit le nouvel outil collaboratif en ligne, il est efficace et apprécié. Prolonger les licences pour toute l'entreprise."),
        ("Ajouter une authentification SSO unique", "Mettre en place une connexion SSO unique pour éviter de saisir plusieurs mots de passe différents sur les applications internes chaque matin."),
        ("Mettre à jour les navigateurs et logiciels métier", "Plusieurs logiciels métier restent obsolètes et provoquent des bugs bloquants. Planifier des mises à jour automatiques mensuelles."),
        ("Créer un portail simple de suivi des tickets IT", "Ajouter un portail clair pour suivre l'avancement des demandes d'assistance informatique en temps réel avec délai estimé."),
        ("Sauvegarde automatique cloud des dossiers partagés", "Mettre en place une sauvegarde quotidienne automatique sur le cloud interne afin d'éviter toute perte de documents critiques."),
        ("Optimiser la vitesse d'ouverture de l'ERP", "L'application ERP est extrêmement lente entre 9h et 11h et bloque les saisies urgentes. Une optimisation serveur est nécessaire."),
        ("Support informatique très réactif et efficace", "Je suis très satisfait de la rapidité du support informatique cette année, les interventions sont efficaces et agréables."),
        ("Former au phishing et à la cybersécurité pratique", "Organiser de courtes simulations pratiques de phishing pour renforcer la vigilance numérique de tous les employés."),
        ("Autoriser les mises en veille intelligentes sur les PC", "Configurer les postes informatiques pour optimiser l'autonomie batterie et réduire la consommation électrique nocturne."),
        ("Installer un espace de test pour les nouvelles apps", "Créer un environnement bac à sable interne permettant aux équipes métier de tester les nouvelles applications avant déploiement."),
    ],
    "Conditions de travail": [
        ("Bruit excessif dans l'open space nord", "L'open space nord est trop bruyant toute la journée, les appels téléphoniques nuisent à la concentration. Installer des panneaux acoustiques."),
        ("Réduire le bruit dans l'open space avec des cloisons", "Installer des cloisons acoustiques dans l'open space pour réduire le bruit ambiant et permettre un travail plus calme."),
        ("Climatisation défaillante au troisième étage", "La climatisation est en panne et la température devient étouffante au troisième étage en été. C'est très inconfortable pour travailler."),
        ("Réparer le système de climatisation et chauffage", "Le système de climatisation et chauffage est mal réglé dans les salles de réunion, il fait trop froid le matin et trop chaud l'après-midi."),
        ("Améliorer l'éclairage naturel des salles intérieures", "Les salles intérieures sont trop sombres et fatiguent les yeux. Ajouter des lampes LED à lumière douce et réglable."),
        ("Créer des bulles silencieuses pour les appels", "Aménager deux cabines téléphoniques insonorisées par étage pour passer les visioconférences sans déranger les collègues."),
        ("Renforcer l'isolation thermique près des fenêtres", "Les bureaux situés près des baies vitrées subissent des courants d'air froid en hiver, il faut vérifier les joints d'étanchéité."),
        ("Très content de la rénovation des salles de réunion", "Je suis très content de la rénovation récente des salles de réunion, l'espace est lumineux, moderne et agréable."),
        ("Augmenter le nombre de plantes vertes dépolluantes", "Installer davantage de plantes vertes dans les couloirs et plateaux pour améliorer le confort visuel et la qualité de l'air."),
        ("Améliorer la ventilation des sous-sols et archives", "La ventilation de la salle d'archives est insuffisante et crée des odeurs désagréables lors des recherches documentaires."),
        ("Installer des stores réglables contre les reflets", "Les reflets du soleil rendent les écrans illisibles vers 15h sur la façade ouest. Des stores orientables résoudraient ce souci."),
        ("Rénover le revêtement usé du couloir principal", "La moquette du couloir principal est abîmée et sale à plusieurs endroits, un remplacement propre améliorerait le cadre de travail."),
    ],
    "Organisation": [
        ("Étendre le télétravail à deux jours par semaine", "Permettre deux jours de télétravail par semaine pour les postes compatibles améliorerait la concentration et l'équilibre vie pro/perso."),
        ("Assouplir la politique de télétravail hybride", "Proposer un cadre clair et flexible de télétravail hybride pour tous les services afin de limiter les déplacements inutiles."),
        ("Réduire le nombre de réunions sans ordre du jour", "Trop de réunions longues et inefficaces font perdre du temps. Rendre obligatoire un ordre du jour concis et limiter la durée à 45 minutes."),
        ("Instaurer une demi-journée sans réunion par semaine", "Définir le mercredi matin sans réunion interne pour permettre aux équipes de se concentrer sereinement sur les dossiers de fond."),
        ("Mettre en place des horaires flexibles le matin", "Autoriser une plage d'arrivée flexible entre 8h et 9h30 avec compensation horaire en fin de journée pour fluidifier la présence."),
        ("Clarifier la validation des congés et absences", "Le processus de validation des demandes est trop complexe et manque de visibilité. Simplifier le circuit de validation interne."),
        ("Améliorer la passation des dossiers avant congés", "Mettre en place un modèle simple de fiche de relais avant chaque absence longue afin d'éviter la confusion dans les équipes."),
        ("Bonne initiative que le point hebdomadaire d'équipe", "Le nouveau rituel hebdomadaire d'équipe est une excellente initiative, il est constructif, rapide et motivant."),
        ("Optimiser la réservation des salles de réunion", "Mettre en place la libération automatique d'une salle réservée si personne ne se présente dans les 10 minutes."),
        ("Documenter les procédures internes sur un wiki", "Centraliser toutes les procédures administratives et opérationnelles dans un guide unique facile à consulter."),
        ("Rééquilibrer la charge de travail en fin de mois", "La surcharge de travail en fin de mois crée du stress important. Anticiper la planification des clôtures dès le 20."),
        ("Encourager les ateliers inter-services mensuels", "Organiser un court atelier mensuel entre départements pour mieux comprendre les contraintes et fluidifier la collaboration."),
    ],
    "Restauration": [
        ("Ajouter davantage de plats végétariens à la cantine", "Les options végétariennes sont insuffisantes à la cantine d'entreprise. Proposer au moins deux menus végétariens variés chaque jour."),
        ("Diversifier les menus végétariens et équilibrés", "Nous souhaitons des repas plus équilibrés et des menus végétariens renouvelés chaque semaine dans la cafétéria."),
        ("Réduire le temps d'attente à la cafétéria à midi", "La file d'attente à la cafétéria est interminable entre 12h15 et 13h. Ouvrir une deuxième caisse ou un paiement rapide."),
        ("Ajouter un micro-ondes supplémentaire dans la salle pause", "Deux micro-ondes ne suffisent pas pour tout l'étage à midi. Installer deux appareils supplémentaires pour éviter l'attente."),
        ("Installer une fontaine d'eau filtrée à chaque étage", "Ajouter une fontaine d'eau fraîche et filtrée près de la salle pause pour réduire l'usage des bouteilles en plastique."),
        ("Qualité appréciée des nouveaux petits-déjeuners", "Merci pour les petits-déjeuners du vendredi matin, c'est convivial, très apprécié et renforce la cohésion."),
        ("Améliorer l'hygiène des réfrigérateurs partagés", "Mettre en place un nettoyage hebdomadaire obligatoire des frigos partagés pour éviter les mauvaises odeurs."),
        ("Proposer des tarifs plus accessibles aux stagiaires", "Les prix actuels du restaurant interne sont trop chers pour les stagiaires et alternants. Créer une subvention dédiée."),
        ("Remplacer le café du distributeur du rez-de-chaussée", "Le café du distributeur est de mauvaise qualité et la machine tombe souvent en panne. Passer à un fournisseur fiable."),
        ("Mettre des corbeilles de fruits frais le lundi", "Proposer un panier de fruits de saison chaque lundi matin dans l'espace café pour encourager de bonnes habitudes."),
    ],
    "Transport": [
        ("Agrandir le parking employés devenu saturé", "Le parking interne est saturé dès 8h45 et trouver une place devient impossible. Aménager des places supplémentaires ou un système de partage."),
        ("Optimiser l'attribution des places de parking", "Mettre en place une application de réservation des places de parking libres lorsque certains collègues sont en télétravail."),
        ("Ajouter un local sécurisé pour les vélos", "Créer un abri vélos sécurisé et couvert avec arceaux pour encourager la mobilité douce et éviter les vols."),
        ("Installer des bornes de recharge pour voitures électriques", "Installer quatre bornes de recharge électrique sur le parking afin d'accompagner la transition énergétique des employés."),
        ("Augmenter la fréquence des navettes du matin", "Les retards fréquents des navettes du matin pénalisent les arrivées. Ajouter un départ supplémentaire à 8h10."),
        ("Navettes très pratiques et ponctuelles cette saison", "Je suis satisfait du nouveau trajet des navettes d'entreprise, le service est ponctuel, confortable et très pratique."),
        ("Encourager le covoiturage entre collègues voisins", "Lancer une plateforme interne de covoiturage pour réduire les frais de trajet et l'empreinte carbone."),
        ("Réviser le remboursement des abonnements de transport", "Augmenter le taux de prise en charge des abonnements mensuels de bus et tramway pour soutenir le pouvoir d'achat."),
        ("Améliorer la signalisation à la sortie du parking", "La sortie du parking est dangereuse aux heures de pointe par manque de visibilité. Installer un miroir panoramique."),
        ("Prévoir des casiers pour casques et équipements vélo", "Ajouter des vestiaires et petits casiers secs pour ranger les casques, gants et vestes de pluie des cyclistes."),
    ],
    "Communication": [
        ("Améliorer la transparence sur les décisions internes", "Il y a un manque de visibilité sur l'avancement des projets stratégiques. Diffuser un résumé mensuel clair et transparent."),
        ("Lancer une newsletter mensuelle synthétique", "Créer un bulletin interne court chaque début de mois regroupant les actualités clés, réussites et événements à venir."),
        ("Réduire les emails envoyés en copie à tout le monde", "Trop d'emails généraux inutiles saturent les boîtes de réception. Utiliser des listes de diffusion ciblées par service."),
        ("Excellente communication lors du dernier séminaire", "La présentation du dernier séminaire était claire, positive et très motivante. Merci pour cette belle transparence."),
        ("Centraliser les annonces RH sur un seul canal", "Les informations importantes sont dispersées entre mails et affichages, ce qui crée de la confusion. Tout regrouper au même endroit."),
        ("Afficher les écrans d'information dans le hall", "Installer un écran d'affichage dynamique dans le hall d'accueil présentant les chiffres clés et rappels sécurité."),
        ("Mieux communiquer sur les résultats des feedbacks", "Publier chaque trimestre un bilan des suggestions étudiées, retenues et réalisées pour encourager la participation."),
        ("Simplifier le vocabulaire des notes de service", "Certaines notes internes sont trop longues et opaques. Ajouter un encadré « En bref » en trois points en tête de document."),
        ("Créer un canal d'échange dédié aux nouveaux arrivants", "Mettre en place un espace convivial pour aider les nouveaux collaborateurs à poser leurs questions rapidement."),
        ("Organiser une réunion questions-réponses trimestrielle", "Tenir une session trimestrielle ouverte de questions-réponses avec la direction pour renforcer le dialogue interne."),
    ],
    "Formation": [
        ("Proposer davantage de formations en anglais professionnel", "Mettre en place des ateliers réguliers d'anglais professionnel adaptés aux niveaux débutant et intermédiaire."),
        ("Développer un catalogue de formations Excel et données", "Organiser des sessions pratiques sur Excel avancé, analyse de données et tableaux de bord pour gagner en efficacité."),
        ("Faciliter l'accès aux certifications métiers reconnues", "Mettre en place un budget annuel clair permettant aux collaborateurs volontaires de préparer une certification officielle."),
        ("Atelier de gestion du temps très enrichissant", "La formation récente sur la gestion du temps était excellente et très enrichissante, j'applique déjà les méthodes."),
        ("Lancer une plateforme e-learning en libre accès", "Offrir un accès illimité à une bibliothèque de cours vidéo courts pour se former à son propre rythme."),
        ("Créer un programme de mentorat interne", "Associer les employés expérimentés aux nouveaux arrivants pour faciliter le transfert de compétences."),
        ("Organiser des ateliers sur la prise de parole en public", "Proposer des ateliers pratiques en petit groupe pour renforcer l'aisance lors des présentations clients."),
        ("Former les managers au feedback constructif", "Offrir un parcours court aux encadrants pour développer la bienveillance et l'écoute active au quotidien."),
        ("Prévoir du temps dédié à l'auto-formation mensuelle", "Accorder deux heures par mois sur le temps de travail pour suivre un module de formation métier."),
    ],
    "Bien-être": [
        ("Organiser des séances de sport ou yoga après le travail", "Proposer une séance hebdomadaire de yoga ou de renforcement musculaire en fin de journée pour réduire le stress."),
        ("Aménager une vraie salle de détente conviviale", "Créer un espace détente confortable avec fauteuils, calme et jeux calmes pour déconnecter pendant la pause."),
        ("Très appréciable l'initiative des journées conviviales", "Les moments de convivialité trimestriels sont superbes et apportent une excellente ambiance au sein des équipes."),
        ("Sensibiliser à la prévention du stress et surcharge", "Mettre en place des ateliers pratiques sur la gestion du stress et la déconnexion numérique hors horaires."),
        ("Mettre en place des partenariats avec des salles de sport", "Négocier un tarif préférentiel dans une salle de sport proche du site pour encourager l'activité physique."),
        ("Respecter le droit à la déconnexion le soir", "Éviter l'envoi de messages professionnels tardifs non urgents après 19h et encourager l'envoi programmé."),
        ("Célébrer les réussites collectives des équipes", "Mettre en avant publiquement les projets réussis afin de valoriser les efforts fournis et booster la motivation."),
        ("Proposer un coin sieste calme pour les longues journées", "Aménager un petit espace calme de micro-sieste de 15 minutes accessible sur réservation."),
    ],
    "Sécurité": [
        ("Renforcer l'éclairage du parking extérieur la nuit", "Le parking extérieur est trop sombre en hiver après 18h, ce qui crée un sentiment d'insécurité. Installer des projecteurs LED."),
        ("Réparer l'éclairage défectueux de l'escalier de secours", "Plusieurs ampoules de la cage d'escalier B sont hors service, rendant l'évacuation dangereuse en cas d'urgence."),
        ("Contrôler plus strictement l'accès par badge visiteur", "Renforcer l'enregistrement des visiteurs à l'accueil et limiter l'accès sans badge aux zones sensibles."),
        ("Organiser deux exercices d'évacuation par an", "Planifier des exercices d'évacuation réguliers avec debriefing clair pour que chacun connaisse les consignes."),
        ("Sécuriser le sol glissant à l'entrée par temps de pluie", "L'entrée principale devient très glissante quand il pleut, risque élevé de chute. Installer des tapis antidérapants."),
        ("Vérifier la signalétique et les extincteurs chaque trimestre", "Mettre à jour les plans d'évacuation affichés et vérifier la date de validité de tous les extincteurs."),
        ("Ajouter une trousse de premiers secours par étage", "Disposer d'une trousse de premiers secours complète et accessible à chaque étage avec affichage du référent SST."),
    ],
    "Équipements": [
        ("Remplacer les chaises de bureau inconfortables", "Plusieurs chaises ergonomiques sont cassées et provoquent des douleurs dorsales. Renouveler progressivement le mobilier."),
        ("Fournir des fauteuils ergonomiques pour tous les postes", "Équiper chaque poste de travail d'un fauteuil ergonomique réglable avec soutien lombaire pour prévenir les douleurs."),
        ("Ajouter une imprimante réseau au deuxième étage", "Ajouter une imprimante multifonction au deuxième étage pour éviter de descendre à chaque impression."),
        ("Fournir un second écran externe sur demande", "Mettre à disposition un deuxième écran pour les employés travaillant sur des tableaux ou documents volumineux."),
        ("Renouveler les casques audio défectueux", "Beaucoup de casques pour visioconférences grésillent ou sont cassés. Constituer un stock de casques fiables."),
        ("Installer davantage de multiprises sur les tables de réunion", "Manque de prises électriques dans la salle de réunion principale. Ajouter des blocs prises intégrés avec ports USB."),
        ("Nouveaux écrans larges vraiment performants", "Les nouveaux écrans larges installés dans notre service sont impeccables, rapides et très confortables au quotidien."),
    ],
}


def seed_all(force_reset: bool = False) -> None:
    app = create_app("development")
    with app.app_context():
        if force_reset:
            db.drop_all()
            db.create_all()

        if Suggestion.query.count() > 0 and not force_reset:
            print(
                f"La base contient déjà {Suggestion.query.count()} suggestion(s). "
                "Utilisez --reset pour régénérer intégralement."
            )
            return

        rng = random.Random(42)
        now = datetime.utcnow()

        # 1. Créer les utilisateurs (2 RH + 25 employés)
        rh_accounts = [
            ("RH001", "El Amrani", "Salma", "rh@feedbackflow.fr", "AdminRH2026!"),
            ("RH002", "Benali", "Karim", "karim.benali@feedbackflow.fr", "AdminRH2026!"),
        ]
        emp_names = [
            ("Bennani", "Youssef"), ("Tazi", "Amina"), ("Idrissi", "Mehdi"),
            ("Chraibi", "Kenza"), ("Berrada", "Omar"), ("Fassi", "Sara"),
            ("Alami", "Hamza"), ("Mansouri", "Nadia"), ("Ziani", "Reda"),
            ("Kettani", "Imane"), ("Lahlou", "Anas"), ("Sefrioui", "Meryem"),
            ("Ouali", "Rachid"), ("Bouchikhi", "Hajar"), ("Naciri", "Tarik"),
            ("Rami", "Sofia"), ("Tahiri", "Adil"), ("Mourad", "Latifa"),
            ("Ghazi", "Saad"), ("Jbari", "Chaimae"), ("Kabbaj", "Yassine"),
            ("Benslimane", "Rim"), ("Haddad", "Walid"), ("Zaki", "Houda"),
            ("Slaoui", "Soufiane"),
        ]

        rh_users = []
        for mat, nom, prenom, email, pwd in rh_accounts:
            u = Utilisateur(
                matricule=mat, nom=nom, prenom=prenom, email=email,
                role="RH", actif=True, date_creation=now - timedelta(days=200),
            )
            u.set_password(pwd)
            db.session.add(u)
            rh_users.append(u)

        emp_users = []
        for i, (nom, prenom) in enumerate(emp_names, start=1):
            mat = f"EMP{i:03d}"
            email = f"emp{i:03d}@feedbackflow.fr"
            u = Utilisateur(
                matricule=mat, nom=nom, prenom=prenom, email=email,
                role="EMPLOYE", actif=True, date_creation=now - timedelta(days=rng.randint(150, 210)),
            )
            u.set_password("Employe2026!")
            db.session.add(u)
            emp_users.append(u)

        # 2. Créer les 10 thèmes
        themes_map: dict[str, Theme] = {}
        for nom_theme, desc, couleur, icone in THEMES_DEF:
            t = Theme(
                nom_theme=nom_theme, description=desc,
                couleur=couleur, icone=icone, actif=True,
            )
            db.session.add(t)
            themes_map[nom_theme] = t

        db.session.flush()

        # 3. Créer EXACTEMENT 100 suggestions avec statuts et historiques cohérents
        status_pool = (
            ["RECU"] * 28 + ["ETUDIE"] * 24 + ["RETENU"] * 20 + ["REALISE"] * 28
        )
        rng.shuffle(status_pool)

        # Profils de votes (inclut ~10 suggestions sans vote et des pics élevés)
        vote_profiles = (
            [0] * 10
            + [rng.randint(1, 3) for _ in range(25)]
            + [rng.randint(4, 8) for _ in range(32)]
            + [rng.randint(9, 15) for _ in range(22)]
            + [rng.randint(16, 22) for _ in range(11)]
        )
        rng.shuffle(vote_profiles)

        csv_rows = []
        idx = 0
        for theme_name, items in SUGGESTIONS_CATALOG.items():
            theme_obj = themes_map[theme_name]
            for titre, texte in items:
                statut_final = status_pool[idx]
                nb_votes = vote_profiles[idx]
                auteur = emp_users[idx % len(emp_users)]
                rh_actor = rng.choice(rh_users)

                # Dates réalistes sur les 165 derniers jours
                if statut_final == "REALISE":
                    age_days = rng.randint(45, 165)
                elif statut_final == "RETENU":
                    age_days = rng.randint(25, 130)
                elif statut_final == "ETUDIE":
                    age_days = rng.randint(12, 100)
                else:
                    age_days = rng.randint(1, 80)

                dt_create = now - timedelta(
                    days=age_days, hours=rng.randint(0, 20), minutes=rng.randint(0, 59)
                )

                s = Suggestion(
                    titre=titre,
                    texte_original=texte,
                    texte_actuel=texte,
                    texte_nettoye=clean_text(f"{titre} {texte}"),
                    date_creation=dt_create,
                    statut=statut_final,
                    archive=False,
                    groupe_verrouille=False,
                    id_utilisateur=auteur.id_utilisateur,
                    id_theme=theme_obj.id_theme,
                )
                db.session.add(s)
                db.session.flush()

                # Construction d'un historique chronologique cohérent
                db.session.add(
                    HistoriqueStatut(
                        ancien_statut=None,
                        nouveau_statut="RECU",
                        date_changement=dt_create,
                        commentaire="Suggestion soumise par l'employé.",
                        id_suggestion=s.id_suggestion,
                        id_utilisateur=auteur.id_utilisateur,
                    )
                )

                # Délais légèrement différenciés selon le thème pour des comparaisons parlantes
                theme_factor = {
                    "Communication": 0.7,
                    "Restauration": 0.85,
                    "Bien-être": 0.9,
                    "Informatique": 1.25,
                    "Transport": 1.4,
                    "Équipements": 1.3,
                    "Sécurité": 0.75,
                }.get(theme_name, 1.0)

                cur_dt = dt_create
                if statut_final in ("ETUDIE", "RETENU", "REALISE"):
                    d1 = max(1, int(rng.randint(2, 10) * theme_factor))
                    cur_dt = min(now - timedelta(hours=3), cur_dt + timedelta(days=d1))
                    db.session.add(
                        HistoriqueStatut(
                            ancien_statut="RECU",
                            nouveau_statut="ETUDIE",
                            date_changement=cur_dt,
                            commentaire="Analyse de faisabilité réalisée par l'équipe RH.",
                            id_suggestion=s.id_suggestion,
                            id_utilisateur=rh_actor.id_utilisateur,
                        )
                    )
                if statut_final in ("RETENU", "REALISE"):
                    d2 = max(1, int(rng.randint(3, 14) * theme_factor))
                    cur_dt = min(now - timedelta(hours=2), cur_dt + timedelta(days=d2))
                    db.session.add(
                        HistoriqueStatut(
                            ancien_statut="ETUDIE",
                            nouveau_statut="RETENU",
                            date_changement=cur_dt,
                            commentaire="Proposition retenue pour intégration au plan d'action.",
                            id_suggestion=s.id_suggestion,
                            id_utilisateur=rh_actor.id_utilisateur,
                        )
                    )
                if statut_final == "REALISE":
                    d3 = max(1, int(rng.randint(4, 22) * theme_factor))
                    cur_dt = min(now - timedelta(hours=1), cur_dt + timedelta(days=d3))
                    s.date_realisation = cur_dt
                    db.session.add(
                        HistoriqueStatut(
                            ancien_statut="RETENU",
                            nouveau_statut="REALISE",
                            date_changement=cur_dt,
                            commentaire="Amélioration déployée et confirmée auprès des équipes.",
                            id_suggestion=s.id_suggestion,
                            id_utilisateur=rh_actor.id_utilisateur,
                        )
                    )
                    db.session.add(
                        Notification(
                            id_utilisateur=auteur.id_utilisateur,
                            id_suggestion=s.id_suggestion,
                            titre="Votre suggestion est réalisée !",
                            message=f"Bonne nouvelle : « {titre} » a été déployée.",
                            lu=rng.random() < 0.65,
                            date_creation=cur_dt,
                        )
                    )
                elif statut_final == "RETENU":
                    db.session.add(
                        Notification(
                            id_utilisateur=auteur.id_utilisateur,
                            id_suggestion=s.id_suggestion,
                            titre="Suggestion retenue",
                            message=f"Votre proposition « {titre} » est retenue par les RH.",
                            lu=rng.random() < 0.5,
                            date_creation=cur_dt,
                        )
                    )

                # Analyse NLP de sentiment
                analyse = record_sentiment_analysis(s, commit=False)

                # Votes individuels uniques (employés distincts)
                if nb_votes > 0:
                    voters = rng.sample(emp_users, k=min(nb_votes, len(emp_users)))
                    for v_user in voters:
                        delta_v = max(1, int((now - dt_create).total_seconds()))
                        v_date = dt_create + timedelta(seconds=rng.randint(0, delta_v))
                        db.session.add(
                            Vote(
                                id_utilisateur=v_user.id_utilisateur,
                                id_suggestion=s.id_suggestion,
                                date_vote=min(now, v_date),
                            )
                        )

                csv_rows.append(
                    [
                        s.id_suggestion, titre, texte, theme_name,
                        auteur.matricule, dt_create.strftime("%Y-%m-%d"),
                        statut_final, nb_votes, analyse.sentiment_detecte,
                    ]
                )
                idx += 1

        assert idx == 100, f"Attendu 100 suggestions, obtenu {idx}"

        log_action(
            action="INITIALISATION_SEED",
            entite="SYSTEME",
            details="Base peuplée avec 100 suggestions, 10 thèmes, 27 comptes et votes uniques.",
            id_utilisateur=rh_users[0].id_utilisateur,
        )
        db.session.commit()

        # Exécuter le clustering automatique initial (seuil par défaut 0.50)
        cluster_res = run_auto_clustering(threshold=0.50, id_utilisateur=rh_users[0].id_utilisateur)

        # Exporter une copie CSV dans data/suggestions.csv
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        csv_path = DATA_DIR / "suggestions.csv"
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(
                ["id", "titre", "description", "theme", "auteur", "date_creation", "statut", "votes", "sentiment"]
            )
            writer.writerows(csv_rows)

        print("=================================================")
        print("  FeedbackFlow — Seed terminé avec succès !")
        print(f"  Utilisateurs  : {Utilisateur.query.count()} (2 RH + 25 Employés)")
        print(f"  Thèmes        : {Theme.query.count()}")
        print(f"  Suggestions   : {Suggestion.query.count()} (exactement 100)")
        print(f"  Votes uniques : {Vote.query.count()}")
        print(
            f"  Groupes auto  : {cluster_res['groupes_crees']} "
            f"({cluster_res['suggestions_regroupees']} regroupées)"
        )
        print(f"  Export CSV    : {csv_path}")
        print("=================================================")


if __name__ == "__main__":
    seed_all(force_reset="--reset" in sys.argv)
