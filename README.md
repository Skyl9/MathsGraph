# MathsGraph API (Backend)

Bienvenue dans le dépôt backend du projet **MathsGraph**. Il s'agit d'une API RESTful construite avec FastAPI, servant de moteur pour le projet graphique interactif.

## 🛠 Stack Technique

- **Framework :** [FastAPI](https://fastapi.tiangolo.com/) (Python 3.13+)
- **Base de Données :** PostgreSQL 16 avec [SQLAlchemy 2.0](https://docs.sqlalchemy.org/en/20/) (Mode Asynchrone `AsyncSession`) et driver `psycopg` (v3)
- **Cache facultatif :** Redis 7; sans Redis, les requêtes utilisent PostgreSQL
- **Rate-Limiting :** SlowAPI avec stockage mémoire
- **Gestionnaire de paquets :** [`uv`](https://docs.astral.sh/uv/)
- **Validation des données :** Pydantic v2
- **Authentification :** JWT (JSON Web Tokens) & Bcrypt
- **Tests :** `pytest`, `pytest-asyncio`, `pytest-cov`
- **Qualité de code :** Ruff (linter/formatter), Mypy (typage)

---

## 🏗 Architecture du Projet

L'architecture est découpée en couches distinctes pour séparer la logique métier de la présentation API :

```text
app/
├── api/             # Couche présentation (Endpoints, Routeurs FastAPI)
│   └── routes/      # Définition des routes (ex: concept_routes.py)
├── core/            # Configuration globale, middleware, sécurité, exceptions et logs
├── db/              # Configuration DB, Session asynchrone et Modèles (SQLAlchemy)
├── repositories/    # Couche d'accès aux données (Requêtes SQLAlchemy)
├── schemas/         # Modèles Pydantic pour la validation des requêtes et réponses
├── services/        # Couche logique métier (Business Logic)
└── utils/           # Fonctions utilitaires diverses
tests/               # Tests unitaires et d'intégration automatisés (Pytest)
```

- **Routes (`app/api/routes`)** : Elles ne font que recevoir la requête, valider les entrées avec Pydantic et appeler le service correspondant. Aucune logique métier complexe ne doit s'y trouver.
- **Services (`app/services`)** : Contient toute l'orchestration métier.
- **Repositories (`app/repositories`)** : Exécute les requêtes SQL (via SQLAlchemy).
- **Exceptions Métier** : Les erreurs doivent utiliser les exceptions personnalisées du dossier `app/core/exceptions.py`.

---

## 🚀 Installation & Lancement en local

### 1. Prérequis
- Python 3.13+
- `uv` installé (`pip install uv` ou via brew/curl)
- Une base de données PostgreSQL locale (ou Docker)
- Redis (facultatif, uniquement pour activer le cache)

### 2. Cloner et Installer les dépendances

```bash
# Dans le dossier backend
uv sync
```

### 3. Configuration de l'environnement
Créez un fichier `.env` à la racine en vous basant sur le fichier de configuration :

```dotenv title=dev
ENVIRONMENT=development
DB_USER=postgres
DB_PASSWORD=votre_mot_de_passe
DB_HOST=localhost
DB_PORT=5432
DB_NAME=app_db
DATABASE_URL=postgresql+psycopg://postgres:votre_mot_de_passe@localhost:5432/app_db

SECRET_KEY=une_clé_très_secrète_pour_jwt
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440

NEW_FRONTEND_URL=http://localhost:8000
```

### 4. Démarrer PostgreSQL et lancer l'application
Depuis la racine du dépôt, le Compose de développement démarre PostgreSQL sans ajouter Redis :

```bash
docker compose -f docker-compose.dev.yml up -d postgres
```

Démarrez ensuite l'API avec rechargement à chaud :

```bash
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
L'API sera disponible sur `http://127.0.0.1:8000`. 
📚 **La documentation Swagger interactive sera générée sur `http://127.0.0.1:8000/docs`.**

Pour activer le cache local plus tard, démarrez aussi Redis avec `docker compose -f docker-compose.dev.yml --profile cache up -d redis`, puis définissez `REDIS_URL=redis://localhost:6379` dans `.env`.

Les instructions de démarrage frontend/backend et la cartographie Railway sont dans [`docs/environnement.md`](docs/environnement.md).

---

## 🧪 Tests et Qualité de code

Le projet utilise `pytest` avec une base de données de test jetable (isolation totale via `transaction.rollback()`).

**Exécuter les tests unitaires isolés (sans PostgreSQL ni Redis) :**
```bash
uv run pytest -m unit --no-cov
```

**Exécuter les tests d'intégration (PostgreSQL requis) :**
```bash
uv run pytest -m integration --no-cov
```

**Exécuter toute la suite de tests avec le rapport de couverture :**
```bash
uv run pytest tests/ --cov=app --cov-report=term-missing
```

**Linter / Formatter :**
Le projet est formaté et vérifié via **Ruff**.
```bash
uv run ruff check .    # Vérifier le code
uv run ruff check --fix . # Corriger automatiquement
```

## 🧰 Scripts de maintenance

Les scripts qui écrivent dans la base sont limités à `ENVIRONMENT=development` et à une base locale. Ils demandent aussi une confirmation explicite :

```bash
uv run python scripts/populate_dev_db.py --confirm-write
```

La sauvegarde PostgreSQL utilise `DB_NAME` et `DB_USER` s'ils sont définis. Par défaut, elle écrit dans `../_archive/database-snapshots/Annexe math_graph`; `BACKUP_DIR` permet de choisir une autre destination. La purge des anciennes sauvegardes est désactivée par défaut ; l'activer seulement après vérification avec `PURGE_OLD_BACKUPS=true` et `RETENTION_DAYS`.

```bash
bash scripts/backup_db.sh
```

---

## 🔒 Sécurité et Bonnes Pratiques

- **Protection des Routes :** Toute modification de données (POST, PATCH, DELETE) requiert l'injection de la dépendance `Depends(get_current_user_payload)`.
- **Typage Strict :** Les données entrantes doivent toujours passer par un validateur **Pydantic** (`app/schemas/`). Jamais de manipulation de dictionnaires bruts non typés dans les routes.
- **SQL Injection :** Grâce à l'utilisation de `SQLAlchemy` (v2.0) avec les requêtes asynchrones ou les requêtes paramétrées, l'application est protégée contre les injections SQL classiques.
