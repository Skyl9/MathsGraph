# GEMINI.md — MathGraph Backend (FastAPI)

Contexte et règles canoniques pour Gemini / Antigravity sur le dépôt `mathgraph_backend`.

<!-- CANONICAL:START:commandes -->
<!-- ⚠️ BLOC AUTO-GÉNÉRÉ DEPUIS .agents/instructions/commandes.md - NE PAS MODIFIER MANUELLEMENT -->

## Commandes Canoniques & Cycle de Vie

Toutes les opérations d'ingénierie backend s'exécutent via l'environnement virtuel géré par `uv` (Python 3.13+).

### Installation & Base de Données Locale
```bash
uv sync                                         # installer dépendances runtime + dev (sans PyTorch/ML)
uv sync --extra ml                              # optionnel : inclure sentence-transformers / PyTorch en local
cp -n .env.example .env                         # initialiser le .env local
docker compose -f docker-compose.dev.yml up -d postgres
```
Redis est facultatif : sans `REDIS_URL`, le cache est désactivé et les requêtes utilisent PostgreSQL. Pour l'activer localement :
```bash
docker compose -f docker-compose.dev.yml --profile cache up -d redis
```

### Lancement de l'API en Développement
```bash
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Documentation Swagger en développement : `http://127.0.0.1:8000/docs`.

### Tests & Qualité (Parcimonie)
Pour une modification locale, cibler d'abord le fichier ou le test concerné :
```bash
uv run pytest tests/path/test_file.py
uv run pytest tests/                            # suite complète
uv run pytest tests/ --cov=app --cov-report=term-missing
uv run ruff check .                             # lint
uv run ruff check --fix .                       # auto-fix lint
uv run mypy app/                                # typage statique
```

### Porte de Vérification Canonique (`scripts/verify.py`)
```bash
uv run python scripts/verify.py                 # chaîne complète : drift, ruff, mypy, pytest
uv run python scripts/verify.py --fix           # resynchronise les instructions + ruff --fix avant contrôle
uv run python scripts/verify.py --no-tests      # contrôles statiques rapides (sans pytest)
uv run python scripts/verify.py --step <nom>    # exécute une étape ciblée (drift|ruff|mypy|pytest)
```

### Synchronisation des Instructions Agents
```bash
uv run python scripts/sync_agent_instructions.py --check  # vérifie l'absence de dérive (fail-fast)
uv run python scripts/sync_agent_instructions.py          # régénère AGENTS.md, CLAUDE.md, GEMINI.md
```

### Production Railway
Le service Railway `MathsGraph` (projet `abundant-clarity`, environnement `production`) déploie automatiquement depuis `master` via `Dockerfile` (`--host 0.0.0.0 --port ${PORT:-8000} --workers 1`).
```bash
curl -i https://mathsgraph-production.up.railway.app/health
curl -i https://mathsgraph-production.up.railway.app/db-health
```
<!-- CANONICAL:END:commandes -->

<!-- CANONICAL:START:regles_ingenierie -->
<!-- ⚠️ BLOC AUTO-GÉNÉRÉ DEPUIS .agents/instructions/regles_ingenierie.md - NE PAS MODIFIER MANUELLEMENT -->

## Règles d'Ingénierie & Conventions Non Négociables

### 1. Langue de Communication
Toutes les synthèses, explications, documentations et propositions de commits adressées à l'utilisateur sont rédigées en **français**.

### 2. Architecture en Couches Stricte
- **Routes (`app/api/routes/`)** : validation Pydantic, dépendances de sécurité (`Depends`), délégation au service et formatage `ApiResponse`. Aucune logique métier complexe.
- **Services (`app/services/`)** : orchestration métier et gestion des transactions (`commit` côté route ou service cohérent).
- **Repositories (`app/repositories/`)** : requêtes SQLAlchemy 2.0 asynchrones (`AsyncSession`).
- **Exceptions (`app/core/exceptions.py`)** : toujours utiliser les exceptions métier (`BadRequestException`, `NotFoundException`, `AuthenticationException`, `ForbiddenException`, `ConflictException`, `InternalServerError`).

### 3. Qualité, Typage & Logging
- **Lint & Typage** : respecter `ruff` (`line-length = 120`) et `mypy` (Python 3.13) définis dans `pyproject.toml`.
- **Zéro `print()` en production** : utiliser `logger = logging.getLogger(__name__)` avec le niveau approprié (`DEBUG`, `INFO`, `WARNING`, `ERROR`).

### 4. Sécurité & Base de Données
- **Contrôle d'accès** : toute route de mutation (`POST`, `PATCH`, `DELETE`) protégée doit utiliser `Depends(get_current_user)` ou `Depends(get_current_admin_payload)` (sauf routes publiques explicitement voulues comme `/register`, `/token`, `/password-reset/*`, `/statistics/concepts/{id}`).
- **Requêtes SQL** : requêtes préparées SQLAlchemy exclusivement ; aucune interpolation `f-string` dans du SQL.
- **CORS & Secrets** : `validate_production_security` interdit `*` dans `BACKEND_CORS_ORIGINS` et les valeurs par défaut de `SECRET_KEY` / `PASSWORD_SALT` en production. Ne jamais copier de secrets dans les dépôts ni dans `mathgraph_obsidian/`.
- **Tests isolés** : ne jamais exécuter de tests sur une base de production ; la fixture de transaction assure le `ROLLBACK` automatique.

### 5. Discipline Git (Zéro Commit Autonome)
L'agent ne doit **JAMAIS** exécuter `git commit` ou `git push` sans accord explicite préalable de l'utilisateur. En fin de tâche modifiant l'arbre Git, appliquer le skill `proposer-commits` (Conventional Commits v1.0.0 en français, fichiers ciblés, sans `git add .`).

### 6. Parcimonie & Doute Pré-Implémentation
- Lire directement les fichiers sources concernés avant toute hypothèse (schémas SQLAlchemy, routes, `api.ts` frontend).
- En itération, lancer d'abord le test ou contrôle ciblé ; exécuter `scripts/verify.py` avant de proposer le commit final.
- Si `>= 2` inconnus techniques subsistent (schéma BDD, migration `pgvector`, contrat API Front/Back, auth cross-origin), lever les doutes avant d'écrire du code.

### 7. Isolation `Portfolio_Obsidian`
Ne jamais écrire dans `Portfolio_Obsidian/`. Le suivi des tickets MathGraph se fait exclusivement dans `../mathgraph_obsidian/` via le skill `obsidian-vault`.
<!-- CANONICAL:END:regles_ingenierie -->

<!-- CANONICAL:START:architecture_points_cles -->
<!-- ⚠️ BLOC AUTO-GÉNÉRÉ DEPUIS .agents/instructions/architecture_points_cles.md - NE PAS MODIFIER MANUELLEMENT -->

## Points Clés d'Architecture Technique

- **API FastAPI Async** : `app/main.py` configure `FastAPI(redirect_slashes=False, lifespan=lifespan)`, le rate limiting `SlowAPI`, `CorrelationIdMiddleware`, `CORSMiddleware` et un middleware de sécurité/logging (`api_logs` en `BackgroundTask`).
- **Format de Réponse Unifié** : la quasi-totalité des routes retourne `{"success": bool, "data": T, "error": str | None, "meta": str | None}` (sauf `/token` qui suit le format OAuth2 `Token` et les endpoints de diagnostic `/health`, `/db-health`).
- **Base de Données PostgreSQL 16 (`psycopg` v3)** :
  - En production Railway, le service `Postgres` utilise l'image `ghcr.io/railwayapp-templates/postgres-ssl:16` (sans l'extension `pgvector`).
  - La colonne `Concept.embedding` dans `app/db/models.py` est déclarée avec `deferred=True` afin de ne pas être incluse dans les requêtes `SELECT` tant que `pgvector` n'est pas déployé en prod.
- **Embeddings & Mémoire Railway** : le modèle PyTorch (`sentence-transformers`) est chargé paresseusement et `settings.embeddings_enabled` vaut `False` par défaut en `production` (surchargé uniquement via `ENABLE_EMBEDDINGS=true`). `Dockerfile` lance 1 seul worker uvicorn (`--workers 1`) sur `--host 0.0.0.0 --port ${PORT:-8000}`.
- **Authentification JWT par Cookie** : `/token` place le JWT dans un cookie (`access_token`, `secure=True`, `samesite="none"`), consommé par `/me` et les routes protégées ; le frontend envoie `credentials: "include"`.
- **Versioning & Rollback** : toute modification d'un champ sensible d'un concept enregistre une révision dans `concept_versions` via `add_concept_version`.
- **Adaptateurs d'Instructions Unifiés** : `.agents/instructions/*.md` est la source unique projetée dans `AGENTS.md`, `CLAUDE.md` et `GEMINI.md` par `scripts/sync_agent_instructions.py`.
<!-- CANONICAL:END:architecture_points_cles -->

<!-- CANONICAL:START:catalogue_skills -->
<!-- ⚠️ BLOC AUTO-GÉNÉRÉ DEPUIS .agents/instructions/catalogue_skills.md - NE PAS MODIFIER MANUELLEMENT -->

## Compétences du Dépôt (`.agents/skills/`)

Consulter le `SKILL.md` correspondant avant d'exécuter la tâche associée.

### Gouvernance, Git & Suivi
- `.agents/skills/proposer-commits/SKILL.md` — découpage atomique et propositions Conventional Commits v1.0.0 en français (zéro commit autonome).
- `.agents/skills/obsidian-vault/SKILL.md` — gestion du Kanban `../mathgraph_obsidian/Avancement du projet.md` et des tickets.
- `.agents/skills/contrat-api-railway/SKILL.md` — synchronisation du contrat Front ↔ Back (`api.ts` / `ApiTypes`) et checklist déploiement Railway.

### Développement, Tests & Audit Backend
- `.agents/skills/create-endpoints/SKILL.md` — création de routes/services/repositories FastAPI.
- `.agents/skills/generate-api-tests/SKILL.md` — génération de tests d'intégration `pytest` / `httpx`.
- `.agents/skills/proactive-type-sync/SKILL.md` — alignement des schémas Pydantic et types TypeScript.
- `.agents/skills/proactive-security-guard/SKILL.md` — revue sécurité (auth, SQL, CORS, headers).
- `.agents/skills/proactive-doc-updater/SKILL.md` — mise à jour de la documentation technique.
- `.agents/skills/audit/` — audits thématiques du backend.
- `.agents/skills/create-skills/SKILL.md`, `.agents/skills/professeur-pedagogue/SKILL.md`, `.agents/skills/synthese/SKILL.md`.
<!-- CANONICAL:END:catalogue_skills -->
