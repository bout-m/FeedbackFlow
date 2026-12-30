# FeedbackFlow

**Système intelligent de gestion et d'analyse des suggestions internes**

Application web Flask modulaire (MVC + couche Services) destinée à la collecte des feedbacks internes des employés, au regroupement automatique par similarité textuelle (**TF-IDF + Cosine Similarity + Clustering hiérarchique**), à l'analyse de sentiments en français, à la priorisation dynamique et au reporting exécutif (**PDF, Excel 8 feuilles, CSV**).

> **Périmètre :** Exclusivement dédié aux feedbacks et suggestions d'amélioration interne des employés (distinct du suivi administratif RH).

---

## Comptes de démonstration

| Rôle | Email / Identifiant | Mot de passe |
|---|---|---|
| **Responsable RH (Admin)** | `rh@feedbackflow.fr` | `AdminRH2026!` |
| **Responsable RH 2** | `karim.benali@feedbackflow.fr` | `AdminRH2026!` |
| **Employé (EMP001)** | `emp001@feedbackflow.fr` | `Employe2026!` |
| **Autres employés** | `emp002@feedbackflow.fr` … `emp025@feedbackflow.fr` | `Employe2026!` |

---

## Installation & lancement

### 1. Activer l'environnement virtuel
```powershell
cd C:\Users\PC\Desktop\FeedbackFlow
.\.venv\Scripts\Activate.ps1
```

### 2. Installer les dépendances
```powershell
pip install -r requirements.txt
```
*(Optionnel — NLP avancé spaCy / Transformers)* :
```powershell
pip install -r requirements-nlp.txt
python -m spacy download fr_core_news_sm
```
Par défaut, FeedbackFlow embarque un **moteur NLP local français** (normalisation, stopwords avec préservation des négations, lemmatisation) et un **analyseur de sentiments contextuel hors-ligne** afin de fonctionner instantanément sans dépendre d'Internet.

### 3. Initialiser et peupler la base (100 suggestions)
```powershell
python scripts/init_db.py
python scripts/seed_data.py --reset
```

### 4. Lancer l'application
```powershell
python run.py
```
Ouvrez ensuite : **http://127.0.0.1:5000**

### 5. Lancer les tests automatisés (20 scénarios)
```powershell
pytest -v
```

### 6. Sauvegarder la base SQLite
```powershell
python scripts/backup_db.py
```

---

## Architecture (MVC + Services)

```text
FeedbackFlow/
├── run.py                  # Point d'entrée Flask
├── config.py               # Configuration & paramètres dynamiques
├── requirements.txt        # Dépendances principales
├── requirements-nlp.txt    # Dépendances NLP avancées (optionnelles)
├── app/
│   ├── __init__.py         # Application factory
│   ├── extensions.py       # SQLAlchemy, Flask-Login, CSRF, PRAGMA FK
│   ├── models/             # 10 tables relationnelles SQLAlchemy
│   ├── routes/             # 8 blueprints Flask (Auth, Employé, Admin, Votes, Groupes, Dashboard, Rapports…)
│   ├── services/           # NLP, Sentiment, Similarité, Clustering, Priorité, Workflow, Stats, PDF/Excel/CSV
│   ├── templates/          # Jinja2 + Bootstrap 5 + Design System SaaS
│   ├── static/             # CSS (clair/sombre), JS (AJAX, Plotly), Logo SVG
│   └── utils/              # Décorateurs RBAC, validateurs, helpers d'audit
├── scripts/                # init_db.py, seed_data.py (100 suggestions), backup_db.py
├── tests/                  # Suite pytest (T01 à T20)
├── instance/               # Base SQLite feedbackflow.db
└── data/                   # Export initial suggestions.csv
```

---

## Formule de priorité dynamique (0–100)

$$P = 100 \times (0.50 \cdot V_n + 0.30 \cdot A_n + 0.20 \cdot F_n)$$

- $V_n = \frac{V}{\max(1, V_{\max})}$, $A_n = \frac{A}{\max(1, A_{\max})}$, $F_n = \frac{F}{\max(1, F_{\max})}$
- Niveaux : **Critique** (75–100), **Élevée** (50–74,9), **Moyenne** (25–49,9), **Faible** (0–24,9).
- Les pondérations sont configurables dans **Paramètres RH**.
- Le sentiment NLP est purement analytique et **ne modifie jamais** le score de priorité.

---

## Workflow strict des statuts

`Reçu → Étudié → Retenu → Réalisé`

Toute transition non conforme est refusée côté serveur. L'archivage reste indépendant afin de préserver exactement les quatre statuts métier.
