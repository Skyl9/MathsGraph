---
name: postgres-alembic-ops
description: >-
  Diagnostic PostgreSQL 16 lecture seule et audit du graphe de migrations Alembic
  (unicité des heads, parents cassés, cycles, opérations destructrices DROP/NOT NULL sans default)
  via scripts/check_alembic_graph.py (AST offline) et recettes psql sûres (EXPLAIN dans ROLLBACK,
  verrous, index FK). Use when the user asks to "vérifier les migrations alembic",
  "diagnostiquer postgres", "analyser une requête lente PostgreSQL", "EXPLAIN ANALYZE",
  "vérifier les verrous ou index postgres", or "postgres-alembic-ops".
  When NOT to use: Do not use for SQLite databases (use sqlite-forensics) or Railway
  deployment/CORS checks (use contrat-api-railway).
---

# 🐘 PostgreSQL & Alembic Ops — Audit Offline & Diagnostics Sûrs

Vérifie l'intégrité du graphe Alembic **sans base connectée** et fournit les recettes PostgreSQL strictement lecture seule pour auditer requêtes, index et verrous sans jamais risquer la production.

> **Script déterministe (100 % stdlib AST, offline, lecture seule) :** [scripts/check_alembic_graph.py](scripts/check_alembic_graph.py)

## 1. Garde-Fous Non Négociables
- **Jamais `alembic upgrade` / `alembic downgrade` / DDL sur la base de production** sans sauvegarde vérifiée et validation humaine explicite.
- **Toute analyse `EXPLAIN (ANALYZE, BUFFERS)` sur une requête potentiellement mutante** doit être encapsulée dans `BEGIN; ... ROLLBACK;` (ou limitée à `SELECT`).
- **PostgreSQL 16 standard (sans extensions non installées) :** vérifier la compatibilité des migrations avant tout déploiement.

## 2. Audit du Graphe Alembic (`scripts/check_alembic_graph.py`)
1. **Contrôler toute la chaîne de migrations (offline, auto-détecte `migrations/versions` ou `alembic/versions`) :**
   ```bash
   python3 .agents/skills/postgres-alembic-ops/scripts/check_alembic_graph.py
   ```
2. **Signaux vérifiés automatiquement :**
   - Unicité de la tête (`heads`) — bloque si une branche parallèle nécessite `alembic merge heads`.
   - Intégrité de la chaîne (`down_revision` manquant, révision dupliquée, cycle).
   - Opérations sensibles dans `upgrade()` (`drop_table`, `drop_column`, `add_column(..., nullable=False)` sans `server_default`, SQL destructif).
   - Présence d'un corps `downgrade()` non vide.

## 3. Commandes Alembic & Recettes `psql` Lecture Seule
- **État courant Alembic (local/dev uniquement) :**
  ```bash
  uv run alembic heads
  uv run alembic current
  uv run alembic check
  ```
- **Plan de requête sans effet de bord :**
  ```sql
  BEGIN;
  EXPLAIN (ANALYZE, BUFFERS) SELECT ...;
  ROLLBACK;
  ```
- **Requêtes lentes / verrous actifs (`pg_stat_activity`) :**
  ```sql
  SELECT pid, state, wait_event_type, now() - query_start AS duration, left(query, 120)
  FROM pg_stat_activity
  WHERE state <> 'idle'
  ORDER BY duration DESC;
  ```
- **Index jamais utilisés (`pg_stat_user_indexes`) :**
  ```sql
  SELECT relname AS table_name, indexrelname AS index_name, idx_scan,
         pg_size_pretty(pg_relation_size(indexrelid)) AS size
  FROM pg_stat_user_indexes
  WHERE idx_scan = 0
  ORDER BY pg_relation_size(indexrelid) DESC;
  ```

## ⛔ Ne PAS utiliser ce skill si...
- La base visée est SQLite → utiliser `sqlite-forensics`.
- Le sujet porte sur CORS, ports Docker ou contrat API Railway → utiliser `contrat-api-railway`.
