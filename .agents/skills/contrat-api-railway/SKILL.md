---
name: contrat-api-railway
description: Vérifie la synchronisation du contrat d'interface Front ↔ Back (routes, schémas Pydantic, ApiResponse, auth cookies) et la checklist de déploiement Railway (CORS, ports, healthchecks, Postgres/pgvector). Use when modifying API routes, schemas, env vars, CORS, Dockerfiles, or troubleshooting production on Railway.
---

# Contrat d'Interface Front ↔ Back & Checklist Railway

Ce skill garantit que toute évolution d'API ou d'infrastructure reste alignée entre `mathgraph_backend` et `maths_graph_typescript` en local et sur Railway.

## 1. Synchronisation du Contrat Front ↔ Back
Pour toute route ajoutée, modifiée ou supprimée dans `mathgraph_backend/app/api/routes/` :
1. **Format de réponse** : respecter `{"success": bool, "data": T, "error": str | None, "meta": str | None}` (sauf `/token`, `/health`, `/db-health`).
2. **Chemins exacts (`redirect_slashes=False`)** : vérifier la concordance exacte avec ou sans slash final dans `../maths_graph_typescript/src/services/api.ts`.
3. **Types TypeScript** : mettre à jour les interfaces correspondantes dans `../maths_graph_typescript/src/types/ApiTypes/`.
4. **Authentification & Cookies** : le frontend envoie `credentials: "include"`. Les cookies de session (`access_token`) doivent rester compatibles cross-origin (`secure=True`, `samesite="none"` en production).

## 2. Checklist Déploiement Railway (`abundant-clarity` / `production`)
- **Backend (`MathsGraph`)** :
  - `Dockerfile` doit écouter sur `--host 0.0.0.0 --port ${PORT:-8000} --workers 1` (jamais `--host ::` qui provoque un `502 Application failed to respond` avec le proxy Railway).
  - `BACKEND_CORS_ORIGINS` (JSON valide, sans `*`) doit inclure l'origine exacte du frontend (`https://mathsgraphfrontend-production.up.railway.app` et tout domaine custom actif).
  - `settings.embeddings_enabled` reste `False` par défaut en prod (limite mémoire Railway).
  - La base `Postgres` Railway (`postgres-ssl:16`) n'inclut pas `pgvector` : toute colonne `Vector` sur les modèles SQLAlchemy doit rester `deferred=True` tant que l'image Postgres n'est pas migrée vers `pgvector`.
- **Frontend (`MathsGraphFrontend`)** :
  - Construit via `Dockerfile` (Nginx port `8080`) ; `env.sh` génère `/env-config.js` au démarrage avec `VITE_BACKEND_LINK` (sans slash final).
- **Vérification post-déploiement** :
  ```bash
  curl -i https://mathsgraph-production.up.railway.app/health
  curl -i https://mathsgraph-production.up.railway.app/db-health
  curl -i https://mathsgraphfrontend-production.up.railway.app/env-config.js
  curl -i -X OPTIONS -H "Origin: https://mathsgraphfrontend-production.up.railway.app" -H "Access-Control-Request-Method: GET" https://mathsgraph-production.up.railway.app/graph
  ```
