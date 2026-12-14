# Runbook Exploitation & Stabilité Railway (`abundant-clarity`)

Ce runbook consigne l'état vérifié de l'infrastructure Railway de MathGraph (**audit du 2026-12-14**), les seuils d'observabilité et les procédures de sauvegarde, restauration, diagnostic, déploiement et retour arrière.

> [!IMPORTANT]
> Aucune valeur de variable d'environnement ni aucun secret n'est stocké dans ce document. Les variables se gèrent exclusivement dans Railway (`production`) ou dans les `.env` locaux non commités.

---

## Inventaire Railway (`production`)

- **Workspace :** `skyl9's Projects` (`a9c2e583-5f83-47e5-a4b7-41a6f81978cd`, plan `FREE`)
- **Projet :** `abundant-clarity` (`e6a36678-2f97-4991-921e-b23fb02fa115`)
- **Environnement :** `production` (`4b4cc3f6-0910-42b4-9e17-a2a1e4e4ea47`)
- **Région :** `europe-west4-drams3a` (1 réplica par service)

| Service | ID Railway | Source / Image | Domaine / Volume | Port | Politique de veille & redémarrage |
| --- | --- | --- | --- | --- | --- |
| `MathsGraph` | `ac0ed8df-826f-475e-886a-947976ba4c0f` | `Skyl9/MathsGraph` (`master`, `Dockerfile`) | `https://mathsgraph-production.up.railway.app` | `8000` | `sleepApplication: true` (imposé plan `FREE`), `healthcheckPath: /health`, `restartPolicyType: ON_FAILURE` (10), `preDeployCommand: ["/app/.venv/bin/alembic upgrade head"]` |
| `MathsGraphFrontend` | `6f44507c-5481-43d9-ae5c-936568356b04` | `Skyl9/MathsGraphFrontend` (`master`, `Dockerfile`) | `https://mathsgraphfrontend-production.up.railway.app` | `8080` | `sleepApplication: true` (imposé plan `FREE`), `healthcheckPath: /env-config.js`, `restartPolicyType: ON_FAILURE` (10) |
| `Postgres` | `74d70cee-b005-4ce7-ad30-81314d7a8164` | `ghcr.io/railwayapp-templates/postgres-ssl:16` | Volume `snake-volume` (`/var/lib/postgresql/data`, 500 Mo max) | `5432` | `sleepApplication: true` (imposé plan `FREE`), `restartPolicyType: ON_FAILURE` (10 essais) |

---

## 1. Sauvegarde et restauration PostgreSQL

### État observé (2026-12-14)

- **PITR Railway & Backups de volume (`snake-volume`, `91f65513-bff0-4c95-8584-f4c610950da2`) :** indisponibles sur le workspace actuel en plan `FREE` (*« Manual backups and backup schedules are only available for Pro workspaces »*).
- **Contrainte `sleepApplication` vérifiée :** sur le plan `FREE`, Railway impose le mode serverless (`sleepApplication: true`). La tentative de passage à `sleepApplication: false` a été rejetée au déploiement (*« Free plan deployments must be serverless »*) et immédiatement rétablie.
- **Utilisation volume :** `133,47 Mo / 500 Mo` (`26,7%`), pas de PgBouncer (`attached: false`).
- **Risque identifié :** sans plan Pro (ou job externe planifié de `pg_dump` 16 chiffré vers stockage objet / artefact privé), aucune sauvegarde automatisée n'existe côté Railway ; la mise en veille (`sleepApplication: true`) reste obligatoire en `FREE` et provoque une récupération WAL à chaque réveil (`database system was not properly shut down; automatic recovery in progress`).

### Procédure de sauvegarde manuelle (logique, hors production destructive)

Utiliser impérativement un client **`pg_dump` / `pg_restore` 16.x** (même version majeure que `postgres-ssl:16`). Un client 18.x émet `SET transaction_timeout = 0;` et provoque une erreur lors de la restauration sur PostgreSQL 16.

```bash
# Récupérer l'URL de connexion publique depuis Railway au moment de l'opération (sans l'enregistrer)
pg_dump "<DATABASE_PUBLIC_URL>" \
  --format=custom \
  --no-owner \
  --no-acl \
  -f "backup_mathgraph_$(date -u +%Y%m%dT%H%M%SZ).dump"
```

### Procédure de restauration vers une base isolée

Ne **jamais** restaurer directement dans la base de production sans validation explicite et sauvegarde préalable :

```bash
# 1. Créer une base cible isolée (locale ou nouveau service Railway Postgres)
createdb mathgraph_restore_check

# 2. Restaurer le dump avec arrêt à la première erreur
pg_restore \
  --dbname="postgresql://<user>:<password>@<host>:<port>/mathgraph_restore_check" \
  --no-owner \
  --no-acl \
  --exit-on-error \
  backup_mathgraph_<timestamp>.dump

# 3. Vérifier l'état Alembic, les tables et les données clés
psql "postgresql://<user>:<password>@<host>:<port>/mathgraph_restore_check" \
  -c "SELECT version_num FROM alembic_version;" \
  -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public';" \
  -c "SELECT count(*) FROM concepts;"
```

### Scénario de restauration testé (2026-12-14)

- **Périmètre :** test isolé exécuté sur deux bases locales temporaires (`mathgraph_backup_src_drill` → `mathgraph_restore_dst_drill`, serveur local PostgreSQL 16.16) sans aucun accès à la base de production.
- **Étapes exécutées :**
  1. Application complète des migrations Alembic (`alembic upgrade head` → `a1b2c3d4e5f6`) et insertion d'un concept synthétique (`Pythagore Drill`).
  2. Export logique `pg_dump` 16.x (`--format=custom --no-owner --no-acl`).
  3. Restauration `pg_restore` 16.x (`--no-owner --no-acl --exit-on-error`) dans `mathgraph_restore_dst_drill`.
  4. Vérification : 0 erreur, `alembic_version = a1b2c3d4e5f6`, **29 tables** restaurées, colonne générée `search_vector` (`tsvector`) présente et non nulle.
  5. Suppression des deux bases temporaires et du dump `/tmp/mathgraph_drill.dump`.

---

## 2. Santé et observabilité des services

### État observé (2026-12-14)

- **Endpoints applicatifs existants :**
  - API `GET /health` → `200 OK` (`{"status":"ok","message":"FastAPI is running!"}`), sans test DB.
  - API `GET /db-health` → `SELECT 1` avec timeout `3.0s` (`200 OK` si DB prête, `504` si timeout, `500` si erreur psycopg).
  - Frontend `GET /` et `GET /env-config.js` → `200 OK` (Nginx port `8080`, runtime config non cachée).
- **Health checks Railway (configurés le 2026-12-14) :** `healthcheckPath: /health` (`MathsGraph`), `healthcheckPath: /env-config.js` (`MathsGraphFrontend`), `restartPolicyType: ON_FAILURE` (10 tentatives max) sur les deux services.
- **Incident de réveil froid DB observé en direct :**
  - Le `2026-12-14T14:47:32Z`, `GET /db-health` a renvoyé **HTTP 500** (`server closed the connection unexpectedly`) car `Postgres` sortait de veille (`SLEEPING`, recovery WAL). À `14:48:11Z`, `GET /db-health` est revenu à **HTTP 200**.
  - Le `2026-12-12T11:18:03Z`, la tâche de fond `app.core.tasks.clean_expired_tokens_and_sessions` a échoué au démarrage pour la même raison (`FATAL: the database system is starting up`).
- **Journaux d'erreur :**
  - Backend : `app/core/logging_config.py` séparait initialement mal `stdout`/`stderr` (`StreamHandler` sans `stream=sys.stdout`, classant les `INFO` en `level: "error"` dans Railway) ; corrigé avec routage explicite `< WARNING` → `sys.stdout` et `>= WARNING` → `sys.stderr`.
  - Frontend : `src/services/logger.ts` journalise uniquement dans la console navigateur (`console.error`) sans collecteur distant (Sentry désactivé/commenté).
- **Alertes :** `notificationRules: []` sur le workspace `skyl9's Projects` ; aucun webhook configuré ; 1 tableau de bord d'observabilité par défaut (`98e13af2-a7b5-4ce1-a4e5-37e5c94fde5a`).

### Seuils et métriques relevés (fenêtre 24h au 2026-12-14)

| Service | Métrique mesurée | Limite Railway (`FREE`) | Seuil d'alerte recommandé |
| --- | --- | --- | --- |
| `MathsGraph` (API) | RAM `354,35 Mo` (`67,6%`), CPU `2,3%` | `524,29 Mo` / `1 vCPU` | RAM > `420 Mo` (`80%`) ou 5xx répétés |
| `MathsGraphFrontend` | RAM `46,24 Mo` (`8,8%`), CPU `< 0,1%` | `524,29 Mo` / `1 vCPU` | RAM > `400 Mo` ou HTTP != 200 sur `/env-config.js` |
| `Postgres` | RAM `29,33 Mo` (`5,6%`), Disque `133,47 Mo` (`26,7%`) | `524,29 Mo` / `500 Mo` | Disque > `400 Mo` (`80%`) |

### Marche à suivre en cas d'échec

1. Tester `curl -i https://mathsgraph-production.up.railway.app/health` puis `/db-health` (à 10 s d'intervalle si `Postgres` sort de veille).
2. Tester `curl -i https://mathsgraphfrontend-production.up.railway.app/env-config.js` (vérifier que `VITE_BACKEND_LINK` pointe vers l'API attendue).
3. Inspecter les logs Railway bornés :
   ```bash
   railway logs --project e6a36678-2f97-4991-921e-b23fb02fa115 --environment 4b4cc3f6-0910-42b4-9e17-a2a1e4e4ea47 --service MathsGraph --since 30m --lines 200 --json
   railway logs --project e6a36678-2f97-4991-921e-b23fb02fa115 --environment 4b4cc3f6-0910-42b4-9e17-a2a1e4e4ea47 --service Postgres --since 30m --lines 100 --json
   ```
4. Inspecter la consommation mémoire/CPU/volume :
   ```bash
   railway metrics --project e6a36678-2f97-4991-921e-b23fb02fa115 --environment 4b4cc3f6-0910-42b4-9e17-a2a1e4e4ea47 --all --since 6h --json
   ```
5. En cas de `Killed` OOM (> 524 Mo) : vérifier la présence d'imports lourds au démarrage, maintenir `--workers 1` dans `Dockerfile` et relancer uniquement après correction.

---

## 3. Déploiement et retour arrière

### État observé (2026-12-14)

- **Déploiement automatique :** déclenché sur push `master` pour `MathsGraph` et `MathsGraphFrontend` (`builder: DOCKERFILE`).
- **Manque corrigé (`preDeployCommand`) :** le `2026-12-14`, `preDeployCommand: null` avait laissé `Postgres` sans table `alembic_version` après déploiement de `181d936` (**HTTP 500 sur `GET /graph`**, `column concepts.category_id does not exist`). Après sauvegarde `pg_dump` v16, la base de production a été estampillée à `7323d2c13e11`, migrée vers `a1b2c3d4e5f6` (`head`), et `preDeployCommand: "/app/.venv/bin/alembic upgrade head"` a été activé sur `MathsGraph`.

### Critères d'un déploiement sain

Un déploiement Railway n'est considéré sain qu'après vérification de **tous** ces points (le statut `SUCCESS` seul ne suffit pas) :
1. Statut Railway `SUCCESS` (ou `SLEEPING` après démarrage sain) sur `MathsGraph` / `MathsGraphFrontend`.
2. `alembic current` == `head` sur la base cible (via `preDeployCommand` ou exécution contrôlée avant bascule).
3. `GET /health` → HTTP 200 (`{"status":"ok",...}`).
4. `GET /db-health` → HTTP 200 (`{"status":"ok","db":"connected",...}`).
5. `GET /graph` → HTTP 200 avec données JSON valides.
6. Frontend `GET /` et `GET /env-config.js` → HTTP 200 avec `VITE_BACKEND_LINK` correct.

### Procédure de retour arrière (Rollback)

1. Identifier le dernier déploiement stable dans l'historique :
   ```bash
   railway deployment list --project e6a36678-2f97-4991-921e-b23fb02fa115 --environment 4b4cc3f6-0910-42b4-9e17-a2a1e4e4ea47 --service MathsGraph --limit 10 --json
   ```
2. **Cas A — aucune migration BDD incompatible :** déclencher le rollback depuis l'interface Railway (*Redeploy* sur le déploiement stable précédent) ou `git revert <commit>` sur `master`.
3. **Cas B — le déploiement incriminé a appliqué une migration Alembic :**
   - Réaliser d'abord un `pg_dump` de sécurité de l'état courant.
   - Revenir à la révision Alembic compatible avec la version cible (`alembic downgrade <rev>`), puis redéployer l'image/commit précédent.
4. Revalider la checklist complète de déploiement sain.

### Séparation d'un futur environnement de validation (`staging`)

- Créer un environnement isolé sans jamais partager le volume/la base `Postgres` de production :
  ```bash
  railway environment new staging --duplicate production --json
  ```
- Relier `staging` à une branche dédiée (ex. `staging` ou `develop`) distincte de `master`.
- Vérifier que `Postgres` dans `staging` possède sa propre `DATABASE_URL` et que `MathsGraphFrontend` (`staging`) pointe son `VITE_BACKEND_LINK` et `BACKEND_CORS_ORIGINS` vers l'API `staging` exclusivement.
- Note de capacité : sur le plan `FREE` actuel, les ressources/services simultanés ou volumes additionnels peuvent nécessiter un passage au plan supérieur (Hobby/Pro) avant de maintenir un `staging` permanent.
