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
