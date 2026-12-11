# CONTEXT.md — MathGraph Backend

Document de référence technique sur l'état réel du backend `mathgraph_backend`.

## Stack & Dépendances
- **Runtime** : Python 3.13+, gestionnaire de paquets `uv` (`pyproject.toml`, `uv.lock`).
- **API** : FastAPI (`redirect_slashes=False`), Uvicorn, SlowAPI (rate limiting mémoire), `asgi-correlation-id`.
- **Base de données** : PostgreSQL 16 via SQLAlchemy 2.0 asynchrone (`AsyncSession`) + `psycopg` v3, migrations Alembic (`migrations/`).
- **Cache optionnel** : Redis 7 (`REDIS_URL`). En absence de `REDIS_URL`, le backend fonctionne directement sur PostgreSQL.
- **Sécurité** : JWT (`python-jose`), hashage `bcrypt`, validation stricte des secrets et de `BACKEND_CORS_ORIGINS` en `production` (`app/core/config.py`).

## Cartographie du Code (`app/`)
- `app/main.py` : initialisation FastAPI, `lifespan` (nettoyage tokens/sessions expirés, fermeture pools DB/Redis), middlewares (sécurité + `api_logs`, CORS, Correlation ID), gestionnaires d'exceptions globaux, endpoints `/health` et `/db-health`.
- `app/api/routes/` : 18 routeurs (`concept`, `auth`, `mathematicien`, `categorie`, `type`, `alias`, `relation`, `source`, `statistics`, `graph`, `user`, `tags`, `comments`, `admin`, `search`, `seo`, `notification`, `draft`).
- `app/services/` : logique métier et orchestration (incluant `embedding_service.py` chargé paresseusement).
- `app/repositories/` : requêtes SQLAlchemy.
- `app/db/models.py` : modèles ORM (`Concept.embedding` est `deferred=True` pour compatibilité avec le Postgres prod sans `pgvector`).
- `app/schemas/` : schémas Pydantic v2 et enveloppe `Response[T]` (`success`, `data`, `error`, `meta`).

## Déploiement Production (Railway)
- **Projet Railway** : `abundant-clarity` (environnement `production`).
- **Service** : `MathsGraph` (`https://mathsgraph-production.up.railway.app`), build via `Dockerfile`, écoute sur `--host 0.0.0.0 --port ${PORT:-8000} --workers 1`.
- **Base de données** : service `Postgres` (`ghcr.io/railwayapp-templates/postgres-ssl:16`, sans `pgvector` ni proxy TCP public).
- **Embeddings** : `sentence-transformers` (PyTorch) est isolé dans l'extra optionnel `ml` (`uv sync --extra ml`) et exclu du build Docker de production (`uv sync --frozen --no-dev --no-cache`). `settings.embeddings_enabled` vaut `False` par défaut en `production` (recherche textuelle active).
- **CORS** : `BACKEND_CORS_ORIGINS` doit lister les origines exactes du frontend (ex. `["https://mathsgraphfrontend-production.up.railway.app"]`, sans `*`).
- **Documentation complète** : voir `docs/environnement.md`.
