# Environnement MathGraph

Ce guide décrit l'environnement partagé par les dépôts backend et frontend, et la procédure de démarrage locale. Les secrets restent dans Railway en production et dans les fichiers `.env` locaux en développement; ne jamais les copier dans la documentation.

## Production Railway

Les deux dépôts sont reliés au projet Railway `abundant-clarity`, environnement `production` :

| Service Railway | Dépôt source | Build et port |
| --- | --- | --- |
| `MathsGraph` | `Skyl9/MathsGraph` | Dockerfile du backend, port `8000` |
| `MathsGraphFrontend` | `Skyl9/MathsGraphFrontend` | Dockerfile du frontend, port `8080` |
| `Postgres` | Base gérée par Railway | Volume persistant Railway |

Railway construit chacun des dépôts directement depuis sa branche `master` avec son Dockerfile. Le frontend reçoit `VITE_BACKEND_LINK` au démarrage via `env.sh`, qui génère `env-config.js`. Les valeurs de configuration et secrets de production se gèrent dans les variables du service Railway, jamais dans les dépôts.

Il n'y a pas de service Redis dédié dans ce projet Railway. Redis sert uniquement de cache facultatif; sans `REDIS_URL`, le cache est désactivé et les requêtes utilisent PostgreSQL. Un Redis externe pourra être ajouté plus tard en configurant `REDIS_URL`.

Le modèle d'embeddings PyTorch ne se charge qu'à la demande. Les embeddings sont désactivés par défaut en production car son chargement approche la limite mémoire Railway actuelle; la recherche reste textuelle. En développement et en test, ils restent activés. Ne définir `ENABLE_EMBEDDINGS=true` en production qu'après avoir confirmé une marge mémoire suffisante.

Les anciens fichiers de déploiement Scaleway sont conservés dans [`archive/scaleway`](archive/scaleway/). Ils ne pilotent pas les déploiements Railway observés.

## Développement local

Les deux clones restent voisins sous `Projets/MathGraph/` : `mathgraph_backend/` et `maths_graph_typescript/`.

### 1. Préparer le backend et PostgreSQL

Depuis `mathgraph_backend/` :

```bash
cp -n .env.example .env
uv sync
docker compose -f docker-compose.dev.yml up -d postgres
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

L'API et sa documentation sont disponibles sur `http://localhost:8000` et `http://localhost:8000/docs`.

### 2. Démarrer le frontend

Dans un second terminal, depuis `maths_graph_typescript/` :

```bash
cp .env.example .env
npm ci
npm start
```

Le frontend est disponible sur `http://localhost:3000`; son `.env` doit pointer vers `http://localhost:8000` avec `VITE_BACKEND_LINK`.

### 3. Activer Redis seulement si nécessaire

PostgreSQL suffit au lancement local. Pour tester le cache Redis :

```bash
docker compose -f docker-compose.dev.yml --profile cache up -d redis
```

Puis définir `REDIS_URL=redis://localhost:6379` dans `mathgraph_backend/.env`. Le cache n'est jamais requis pour démarrer la pile locale.

`docker compose -f docker-compose.dev.yml down` arrête PostgreSQL sans effacer ses données. N'utiliser `down -v` que pour supprimer volontairement la base locale.
