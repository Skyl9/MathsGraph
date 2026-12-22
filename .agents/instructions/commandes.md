## Commandes Canoniques & Cycle de Vie

Toutes les opérations d'ingénierie backend s'exécutent via l'environnement virtuel géré par `uv` (Python 3.13+).

### Installation & Base de Données Locale
```bash
uv sync                                         # installer dépendances runtime + dev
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
uv run pytest -m unit --no-cov                 # tests unitaires isolés (sans DB ni Redis)
uv run pytest -m integration --no-cov          # tests d'intégration (PostgreSQL requis)
uv run pytest tests/ --cov=app --cov-report=term-missing
uv run ruff check .                             # lint
uv run ruff check --fix .                       # auto-fix lint
uv run mypy app/                                # typage statique
```

### Porte de Vérification Canonique (`scripts/verify.py`)
```bash
uv run python scripts/verify.py                 # chaîne complète : drift, ruff, ruff-format, mypy, unit, integration
uv run python scripts/verify.py --fix           # resynchronise les instructions + ruff --fix avant contrôle
uv run python scripts/verify.py --no-tests      # contrôles statiques rapides (sans pytest)
uv run python scripts/verify.py --step <nom>    # exécute une étape ciblée (drift|ruff|ruff-format|mypy|unit|integration|pytest)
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
