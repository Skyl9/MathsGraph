# Spécification Technique : Refonte et Assainissement du Schéma PostgreSQL 16 (Socle Wiki, MCP & Lean 4)

- **Ticket source :** `mathgraph_obsidian/Tickets/ticket-actif/BDD - Refondre et assainir le schema PostgreSQL.md`
- **Priorité :** P1
- **Statut :** Validée pour découpage en tickets (`/to-tickets`)
- **Références :** `app/db/models.py`, `CONTEXT.md`, `PRODUCT.md`, `migrations/`, `docs/environnement.md`

---

## Problématique (Problem Statement)

Le schéma PostgreSQL actuel de MathGraph (issu de 8 révisions Alembic accumulées entre mai et juillet 2026) permet au prototype de fonctionner, mais présente des défauts structurels bloquants pour l'ouverture du **Wiki collaboratif**, l'intégration du **serveur MCP pour agents délégués**, le déploiement de la **couche Lean 4**, et la stabilité opérationnelle sur **Railway** (~512 Mo RAM / disque contraint) :

1. **Incompatibilité Postgres 16 standard & surconsommation Railway :**
   - `concepts.embedding` (`Vector(384)`) impose l'extension `pgvector` (absente de l'image Postgres 16 standard Railway `postgres-ssl:16`) et la dépendance runtime `pgvector` dans `pyproject.toml`.
   - `security_and_logging_middleware` (`app/main.py`) déclenche une `BackgroundTask` exécutant un `INSERT INTO api_logs` synchrone sur quasi chaque requête (y compris `/health`, `/db-health`, `OPTIONS`), saturant potentiellement le pool SQLAlchemy (`pool_size=5, max_overflow=10`) et le disque sans politique de purge.
   - `concept_views` stocke une ligne par consultation avec `ip_address INET` (donnée personnelle RGPD, croissance non bornée).
2. **Intégrité référentielle défaillante & drift SQL ↔ ORM :**
   - Plusieurs clés étrangères utilisent `ON DELETE NO ACTION` par défaut (`concept_views.concept_id`, `foreign_name.concept_id`, `user_favorites.*`, `user_contributions.concept_id`, `concept_tags.tag_id`), rendant impossible la suppression d'un concept consulté ou mis en favori.
   - **13 clés étrangères** sont dépourvues d'index (`aliases`, `foreign_name`, `concept_drafts`, `concept_tags`, `concepts_sources`, `notifications`, `categories.parent_id`, `user_contributions.concept_id`, `user_favorites.*`).
   - Drift entre `models.py` et la BDD : `chk_single_favorite_target` existe en ORM mais pas dans les migrations ; aucune contrainte `UNIQUE` sur `user_favorites` ; double FK historique sur `aliases.concept_id` (`aliases_concepts_id_fk` et `fk_concept_principal`) ; index `idx_concepts_fts` re-détecté et recréé à chaque migration ; triggers `updated_at` dupliqués/redondants avec SQLAlchemy `onupdate`.
   - Colonnes critiques restées nullables (`relations.concept_source/cible`, `comments.concept_id`, `concept_views.concept_id`, `user_sessions.user_id`, `password_reset_tokens.user_id`) et absence de contraintes anti-boucle/doublon sur `relations`.
3. **Failles de sécurité & bugs transactionnels bloquants pour MCP :**
   - `UserSession.token` (`String(255)`) stocke le JWT en clair au lieu d'un condensat (`SHA-256`) / `jti`, et ni `user_sessions.expires_at` ni `password_reset_tokens.expires_at` ne sont indexés pour le nettoyage périodique.
   - L'édition multi-champs (`DraftService.publish_draft`) boucle sur `ConceptService.updateConcept`, produisant N `COMMIT` séparés sans identifiant de lot (`changeset`), sans verrou optimiste et sans possibilité de *rollback* groupé d'un lot MCP.
   - `ConceptService._update_sources` mute directement les attributs d'un objet `Source` partagé par plusieurs concepts.
4. **Limites du modèle mathématique & historique :**
   - `Mathematicien.date_naissance` / `date_deces` en type `DATE` provoquent un crash Python (`datetime.date` invalide pour année ≤ 0 : Thalès, Pythagore, Euclide).
   - Un concept ne peut être rattaché qu'à un seul mathématicien (`concepts.mathematicien_id`).
   - `Type` ne porte ni contrainte `UNIQUE` ni `requires_proof` (les axiomes et définitions apparaissent à tort dans `/concepts/wanted`).
   - `relations` mélange arêtes déductives (DAG) et liens symétriques (`equivalence`, `reciproque`).
   - `positions` persiste le layout déterministe `grille` et utilise `DELETE` + `INSERT` au lieu d'un `UPSERT` sur clé composite `(vue, concept_id)`.
   - Absence de table dédiée `concept_formalizations` (4 paliers Lean 4) et d'historisation Wiki pour `mathematiciens` et `categories`.

---

## Solution proposée

Exécuter une refonte incrémentale du schéma PostgreSQL 16 et des couches d'accès associées en **3 lots Alembic séquencés, réversibles et sans perte de données** :

- **Lot 1 — 🔴 Critique (Intégrité, Sobriété Railway, Socle MCP) :** *prérequis bloquant pour `MCP` et `Lean`.*
  - Retrait complet de `pgvector` / `concepts.embedding`.
  - Remplacement du logging unitaire `api_logs` par une agrégation journalière `api_metrics_daily` (avec exclusion des sondes `/health`, `/db-health`, `OPTIONS`, polling) et agrégation journalière sans IP de `concept_views`.
  - Hachage `SHA-256` + `jti` dans `user_sessions` et `password_reset_tokens` avec indexation de `expires_at`.
  - Résorption complète du drift ORM ↔ SQL, correction des stratégies `ON DELETE`, passage en `NOT NULL`, contraintes `relations` et `user_favorites`, et indexation des 13 clés étrangères nues.
  - Création du socle `mcp_agent_tokens`, `changesets`, enrichissement de `concept_versions` et `concept_drafts` (`base_global_version`, `status`, `mcp_token_id`), unification transactionnelle dans `apply_concept_changeset` et correction de `_update_sources`.
- **Lot 2 — 🟠 Important (Expressivité mathématique, FTS & Lean 4) :**
  - Association `N–N` `concept_mathematiciens`, années signées entières (`birth_year`, `death_year`, `origin_year`, `year_precision`), champs `summary_intuitive` / `historical_context` sur `concepts`, et `requires_proof` + `UNIQUE` sur `type`.
  - Distinction ontologique `relation_nature` (`deductive` vs `horizontal`) avec garde-fou anti-cycle sur le DAG déductif.
  - Refonte de `positions` (`PK (vue, concept_id)`, retrait de `grille` de la BDD, `UPSERT` atomique pour *warm-start*) et FTS natif PostgreSQL 16 (`search_vector tsvector GENERATED ALWAYS ... STORED` GIN + `pg_trgm` GIN).
  - Création de `concept_formalizations` (4 paliers Lean 4) et d'`entity_versions` (historisation Wiki de `mathematiciens` et `categories`).
- **Lot 3 — 🟢 Confort (Hygiène durable & normalisation) :**
  - Normalisation du nommage (`foreign_names.translated_name`, `concept_types.name`, `category_id`, `TIMESTAMPTZ` unifié, suppression de `relations.date_relation`).
  - Structuration de `notifications` (`event_type`, `actor_id`, index partiel non lus) et `comments` (`is_resolved`, `CHECK` sur `field`).

---

## User Stories (Extensives)

1. **En tant que contributeur Wiki**, je veux pouvoir supprimer ou fusionner un concept obsolète même s'il a déjà été consulté ou mis en favori, sans erreur `IntegrityError` PostgreSQL, afin de maintenir la base propre.
2. **En tant que contributeur Wiki**, je veux que l'édition de plusieurs champs d'un concept (ou la publication d'un brouillon) soit atomique et regroupée dans un seul lot (`changeset`), afin de ne jamais laisser la base dans un état partiellement modifié et de pouvoir annuler un lot complet en une opération.
3. **En tant qu'utilisateur mandatant un agent IA via MCP**, je veux créer des jetons personnels révocables à scopes granulaires (`mcp_agent_tokens`) et choisir entre validation manuelle (`concept_drafts` en `pending_review` avec détection de conflit `base_global_version`) et publication directe, afin de garder le contrôle éditorial sous mon compte.
4. **En tant que modérateur**, je veux identifier clairement les modifications issues d'un agent MCP (`changesets.mcp_token_id`) et effectuer un rollback groupé de toutes ses éditions si un agent dérive, afin de protéger l'intégrité du graphe.
5. **En tant qu'éditeur de contenu historique**, je veux associer plusieurs mathématiciens avec leurs rôles à un même théorème et saisir des années négatives (ex. `-300` pour Euclide) sans crash serveur, afin de représenter fidèlement l'histoire des mathématiques.
6. **En tant que lecteur / chercheur**, je veux rechercher un concept avec tolérance aux fautes de frappe et pondération titre/énoncé/alias via PostgreSQL FTS + `pg_trgm` sans dépendre d'un modèle PyTorch en RAM, afin d'obtenir des résultats rapides et fiables.
7. **En tant que contributeur Lean 4**, je veux renseigner le palier de formalisation (`mathlib_linked`, `statement_formalized`, `proof_pending`, `proof_verified`, `proof_failed`) dans un espace dédié sans bloquer la fiche LaTeX ni exiger de preuve sur les axiomes/définitions (`requires_proof = false`).
8. **En tant qu'administrateur d'infrastructure Railway**, je veux que la base tourne sur PostgreSQL 16 standard sans `pgvector`, sans stockage d'IP dans `concept_views` et avec une journalisation API bornée, afin de garantir la stabilité RAM/disque et la conformité RGPD.

---

## Décisions d'Implémentation

### 1. Schéma de base de données & Migrations Alembic

Toutes les migrations suivent la chaîne existante à partir de la révision HEAD actuelle `836ca5b34b89` (`add_vector_embedding`). Chaque lot correspond à une révision Alembic dédiée (ou sous-révisions atomiques par lot) avec `upgrade()` idempotent sur données réelles et `downgrade()` fonctionnel.

#### Lot 1 — Révision `L1_integrity_railway_mcp_base` (dépend de `836ca5b34b89`)

1. **Retrait de `pgvector` et `concepts.embedding`**
   - SQL : `ALTER TABLE concepts DROP COLUMN IF EXISTS embedding;` puis `DROP EXTENSION IF EXISTS vector;`.
   - ORM : retirer `from pgvector.sqlalchemy import Vector` et `Concept.embedding` dans `app/db/models.py`.
   - Dépendances : supprimer `"pgvector>=0.5.0"` de `pyproject.toml` et régénérer `uv.lock`.

2. **Refonte de `api_logs` → `api_metrics_daily`**
   - Créer `api_metrics_daily` :
     - `metric_date DATE NOT NULL`
     - `method VARCHAR(10) NOT NULL`
     - `endpoint VARCHAR(255) NOT NULL`
     - `hits INTEGER NOT NULL DEFAULT 0`
     - `error_count INTEGER NOT NULL DEFAULT 0`
     - `total_duration_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0`
     - `PRIMARY KEY (metric_date, method, endpoint)`
     - Index : `idx_api_metrics_daily_date` sur `(metric_date DESC)`.
   - Migration de données sans perte : agréger les 7 derniers jours de `api_logs` dans `api_metrics_daily`, puis supprimer `api_logs`.

3. **Refonte de `concept_views` (agrégation journalière sans IP)**
   - Migrer vers la structure agrégée :
     - `concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE`
     - `view_date DATE NOT NULL DEFAULT CURRENT_DATE`
     - `view_count INTEGER NOT NULL DEFAULT 0`
     - `auth_view_count INTEGER NOT NULL DEFAULT 0`
     - `PRIMARY KEY (concept_id, view_date)`
   - Migration de données sans perte : agréger les lignes valides (`WHERE concept_id IS NOT NULL`) par `(concept_id, (viewed_at AT TIME ZONE 'UTC')::date)` avant suppression de `ip_address`, `user_id` et `id`.

4. **Sécurité `user_sessions` & `password_reset_tokens`**
   - `user_sessions` :
     - Purger les lignes où `user_id IS NULL` ou `expires_at < now()`.
     - Ajouter `jti UUID` (`NOT NULL`, `UNIQUE`) et `token_sha256 VARCHAR(64)` (`NOT NULL`, `UNIQUE`, backfill via `encode(sha256(token::bytea), 'hex')`).
     - Passer `user_id` en `NOT NULL`, supprimer `token VARCHAR(255)` et `unique_token`.
     - Ajouter `idx_user_sessions_expires_at` sur `(expires_at)`.
   - `password_reset_tokens` :
     - Purger les lignes où `user_id IS NULL` ou `expires_at < now()`.
     - Ajouter `token_sha256 VARCHAR(64)` (`NOT NULL`, `UNIQUE`, backfill via `encode(sha256(token::bytea), 'hex')`), puis supprimer `token`.
     - Passer `user_id` en `NOT NULL`.
     - Ajouter `idx_password_reset_tokens_expires_at` sur `(expires_at)`.

5. **Résorption du drift ORM ↔ SQL, `ON DELETE`, `NOT NULL` et contraintes**
   - `user_favorites` :
     - Nettoyer les lignes invalides et dédupliquer par `(user_id, target_col)`.
     - Ajouter `CheckConstraint` `chk_single_favorite_target`.
     - Ajouter 4 index uniques partiels :
       - `uq_user_favorites_concept` ON `(user_id, concept_id) WHERE concept_id IS NOT NULL`
       - `uq_user_favorites_category` ON `(user_id, category_id) WHERE category_id IS NOT NULL`
       - `uq_user_favorites_mathematicien` ON `(user_id, mathematicien_id) WHERE mathematicien_id IS NOT NULL`
       - `uq_user_favorites_type` ON `(user_id, type_id) WHERE type_id IS NOT NULL`
     - Recréer les 4 FK (`concept_id`, `category_id`, `mathematicien_id`, `type_id`) avec `ondelete="CASCADE"`.
   - `aliases` : supprimer la contrainte doublon (`fk_concept_principal` / `aliases_concepts_id_fk`) et ne conserver qu'une seule FK `aliases_concept_id_fkey` (`ON DELETE CASCADE`).
   - Triggers `updated_at` / `date_modification` : purger tout trigger doublon sur `concepts` et `comments` et conserver un unique trigger `BEFORE UPDATE` par table (`trg_update_concepts_timestamp` et `trg_update_comments_timestamp`).
   - `positions` : ajouter `chk_positions_vue` (`vue IN ('physique', 'grille', 'arbre', 'timeline', 'domaines')`).
   - Stratégies `ON DELETE` manquantes :
     - `foreign_name.concept_id` → `NOT NULL`, `ON DELETE CASCADE`.
     - `concept_tags.tag_id` → `ON DELETE CASCADE`.
     - `user_contributions.concept_id` → `ON DELETE SET NULL`.
     - `concepts.mathematicien_id` → `ON DELETE SET NULL`.
     - `concepts.categorie_id` → `ON DELETE SET NULL`.
     - `concepts.type_id` → `ON DELETE RESTRICT`.
   - Passages en `NOT NULL` (après purge des orphelins `NULL`) : `relations.concept_source`, `relations.concept_cible`, `comments.concept_id`, `concept_views.concept_id`.
   - Contraintes sur `relations` (après purge des auto-boucles et déduplication) :
     - `chk_relations_no_self_loop` : `CHECK (concept_source <> concept_cible)`
     - `uq_relations_source_cible_type` : `UNIQUE (concept_source, concept_cible, type_relation)`

6. **Indexation (13 FK nues + nettoyage doublons)**
   - Créer les 13 index manquants :
     - `idx_aliases_concept_id` ON `aliases (concept_id)`
     - `idx_foreign_name_concept_langue` ON `foreign_name (concept_id, langue)`
     - `idx_concept_drafts_user_id` ON `concept_drafts (user_id)`
     - `idx_concept_drafts_concept_id` ON `concept_drafts (concept_id)`
     - `idx_concept_tags_tag_id` ON `concept_tags (tag_id)`
     - `idx_concepts_sources_source_id` ON `concepts_sources (source_id)`
     - `idx_notifications_concept_id` ON `notifications (concept_id)`
     - `idx_categories_parent_id` ON `categories (parent_id)`
     - `idx_user_contributions_concept_id` ON `user_contributions (concept_id)`
     - `idx_user_favorites_concept_id` ON `user_favorites (concept_id)`
     - `idx_user_favorites_category_id` ON `user_favorites (category_id)`
     - `idx_user_favorites_mathematicien_id` ON `user_favorites (mathematicien_id)`
     - `idx_user_favorites_type_id` ON `user_favorites (type_id)`
   - Supprimer sur `concepts` : `idx_concepts_nom` et `idx_concepts_verification`.

7. **Socle transactionnel `mcp_agent_tokens`, `changesets` & `concept_drafts`**
   - Créer `mcp_agent_tokens` (`id UUID PK`, `user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE`, `agent_name VARCHAR(100) NOT NULL`, `token_prefix VARCHAR(16) NOT NULL`, `token_sha256 VARCHAR(64) NOT NULL UNIQUE`, `scopes JSONB NOT NULL DEFAULT '["read"]'::jsonb`, `publication_mode VARCHAR(20) NOT NULL DEFAULT 'manual_review'`, `rate_limit_per_hour INTEGER NOT NULL DEFAULT 60`, `expires_at TIMESTAMPTZ`, `revoked_at TIMESTAMPTZ`, `last_used_at TIMESTAMPTZ`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()` + index `user_id`, `expires_at`).
   - Créer `changesets` (`id UUID PK`, `concept_id INTEGER REFERENCES concepts(id) ON DELETE CASCADE`, `user_id UUID REFERENCES users(id) ON DELETE SET NULL`, `mcp_token_id UUID REFERENCES mcp_agent_tokens(id) ON DELETE SET NULL`, `edit_source VARCHAR(20) NOT NULL CHECK (edit_source IN ('web', 'draft', 'mcp', 'rollback'))`, `summary TEXT`, `is_rolled_back BOOLEAN NOT NULL DEFAULT false`, `rolled_back_by_changeset_id UUID REFERENCES changesets(id) ON DELETE SET NULL`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()` + index `(concept_id, created_at DESC)`, `user_id`, `mcp_token_id`).
   - Enrichir `concept_versions` : `changeset_id UUID REFERENCES changesets(id) ON DELETE SET NULL`, `mcp_token_id UUID REFERENCES mcp_agent_tokens(id) ON DELETE SET NULL` (+ index).
   - Enrichir `concept_drafts` : `status VARCHAR(20) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'pending_review', 'approved', 'rejected', 'superseded'))`, `mcp_token_id UUID REFERENCES mcp_agent_tokens(id) ON DELETE SET NULL`, `agent_summary TEXT`, `base_global_version INTEGER`, `reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL`, `reviewed_at TIMESTAMPTZ`, `review_note TEXT` (+ index `(user_id, status)`, `(concept_id, status)`, `mcp_token_id`).

#### Lot 2 — Révision `L2_math_model_fts_lean` (dépend de Lot 1)

1. **Multi-auteurs (`concept_mathematiciens`) & Dates antiques signées**
   - Créer `concept_mathematiciens` (`concept_id`, `mathematicien_id`, `attribution_role`, `display_order`, `PK (concept_id, mathematicien_id, attribution_role)` + index `mathematicien_id`, `(concept_id, display_order)`).
   - Backfill depuis `concepts.mathematicien_id`, puis suppression de `concepts.mathematicien_id`.
   - Sur `mathematiciens` : `birth_year INTEGER`, `death_year INTEGER`, `year_precision VARCHAR(20) NOT NULL DEFAULT 'exact'` (backfill depuis `date_naissance`/`date_deces`).
   - Sur `concepts` : `origin_year INTEGER`, `year_precision VARCHAR(20) NOT NULL DEFAULT 'unknown'`, `summary_intuitive TEXT`, `historical_context TEXT`.
   - Sur `type` : `UNIQUE (type)` et `requires_proof BOOLEAN NOT NULL DEFAULT true` (`false` pour `'axiome'` et `'définition'`).

2. **Ontologie des relations (`relation_nature`)**
   - Ajouter `relation_nature VARCHAR(20) NOT NULL DEFAULT 'deductive'` sur `relations` (`'deductive'` pour `'utilise'`, `'implication'` ; `'horizontal'` pour `'equivalence'`, `'reciproque'`, `'equivalent_to'`, `'converse_of'`).

3. **Positions & FTS natif (`search_vector` + `pg_trgm`)**
   - `positions` : supprimer `WHERE vue = 'grille'`, retirer `'grille'` de `chk_positions_vue`, passer à `PRIMARY KEY (vue, concept_id)` + index `idx_positions_concept_id` (suppression de `id`).
   - FTS & tolérance fautes de frappe : `CREATE EXTENSION IF NOT EXISTS pg_trgm;`, colonne `search_vector tsvector GENERATED ALWAYS AS (...) STORED` avec index GIN, et index `gin_trgm_ops` sur `concepts.nom` et `aliases.alias`.

4. **Table `concept_formalizations` (Lean 4) & Historisation Wiki étendue**
   - Créer `concept_formalizations` (4 paliers `none`, `mathlib_linked`, `statement_formalized`, `proof_pending`, `proof_verified`, `proof_failed` ; `mathlib_identifier`, `doc_gen4_url`, `lean_toolchain`, `mathlib_commit`, `lean_code`, `source_sha256`, `compiler_output`, `axioms_used`, `verified_at`, `updated_by`, `updated_at`).
   - Créer `entity_versions` (`entity_type IN ('mathematicien', 'category')`, `entity_id`, `changeset_id`, `modified_by`, `modified_at`, `field_modified`, `old_value`, `new_value`, `version_number`, `is_rollback`, `note`).

#### Lot 3 — Révision `L3_hygiene_naming_comms` (dépend de Lot 2)

1. **Normalisation du nommage & types**
   - Renommer `foreign_name` → `foreign_names` (`"Nom_étranger"` → `translated_name`, `langue` → `language_code`).
   - Renommer `type` → `concept_types` (`type` → `name`).
   - Renommer `concepts.categorie_id` → `concepts.category_id`.
   - Convertir `concepts.date_modification` en `TIMESTAMPTZ`.
   - Supprimer `relations.date_relation`.

2. **Structuration de `notifications` et `comments`**
   - `notifications` : `event_type`, `actor_id`, `metadata JSONB`, index partiel `idx_notifications_user_unread (user_id, created_at DESC) WHERE is_read = false`.
   - `comments` : `is_resolved`, `resolved_by`, `resolved_at`, et `chk_comments_field`.

---

### 2. Modules, Services & Repositories Backend Touchés

- `app/db/models.py`, `app/core/config.py`, `app/core/tasks.py`, `app/core/security.py`, `app/core/deps.py`, `app/main.py`
- `app/services/concept_service.py` (`apply_concept_changeset`, correction `_update_sources`, retrait embeddings) & `app/repositories/concept_repository.py`
- `app/services/draft_service.py` & `app/repositories/draft_repository.py`
- `app/services/auth_service.py` & `app/repositories/auth_repository.py`
- `app/services/statistics_service.py` & `app/repositories/statistics_repository.py`
- `app/services/admin_service.py` & `app/repositories/admin_repository.py`
- `app/services/search_service.py` & `app/repositories/search_repository.py`
- `app/services/layout_service.py`, `app/repositories/layout_repository.py`, `app/services/graph_service.py`, `app/repositories/graph_repository.py`
- `app/services/relation_service.py`

### 3. Contrats d'API et Flux d'État (Front ↔ Back)

- **Lot 1 :** rétrocompatibilité complète des payloads JSON existants ; champs `Changeset`/`Draft` additifs.
- **Lot 2 :** calcul client du layout `grille` dans `maths_graph_typescript` ; exposition des années signées `birth_year`/`death_year`/`origin_year`, de `mathematiciens[]` et de `formalization`.
- **Lot 3 :** bascule coordonnée `Nom_étranger` → `translated_name` / `language_code` dans `maths_graph_typescript/src/types/` et les composants associés.

---

## Revue Contradictoire (5 Piliers d'Adversité)

1. **Intégrité sur données Railway :** passe SQL de nettoyage/backfill avant chaque contrainte (`NOT NULL`, `UNIQUE`, `CHECK`), purge dynamique des triggers doublons via `pg_trigger`, `pg_dump` préalable obligatoire.
2. **Concurrence (`--workers 1`) :** verrou `SELECT ... FOR UPDATE` sur `concepts` lors du calcul de `version_number`/`global_version` dans `apply_concept_changeset` ; `UPSERT` atomique `ON CONFLICT (vue, concept_id) DO UPDATE` sur `positions`.
3. **Sécurité & Secrets :** stockage exclusif en `SHA-256` hex pour `user_sessions`, `password_reset_tokens` et `mcp_agent_tokens` ; `publication_mode` non modifiable via MCP.
4. **Budget Mémoire (~512 Mo RAM) & Disque Railway :** zéro `pgvector`, zéro PyTorch, tables `api_metrics_daily` et `concept_views` bornées par agrégation journalière.
5. **Reversibilité & Drift Alembic :** suppression de `idx_concepts_fts` au profit de `search_vector` généré `STORED`, et test systématique `alembic upgrade head` + `compare_metadata`.

---

## Décisions de Test

1. **Couture Migrations Alembic (`tests/db/test_migrations.py`) :** exécution de `alembic upgrade head` sur schéma vierge + vérification zéro drift via `compare_metadata` + test de migration sur données *legacy* simulées.
2. **Couture Intégrité PostgreSQL :** suppression d'un concept avec vues/favoris/noms étrangers/tags/contributions sans `IntegrityError`, rejet des doublons et auto-boucles.
3. **Couture Transactionnelle (`apply_concept_changeset`) :** rollback atomique complet en cas d'échec partiel, contrôle optimiste `base_global_version` (`409 Conflict`), non-mutation des `Source` partagées dans `_update_sources`.
4. **Couture Sécurité, Analytics & FTS :** non-stockage en clair des tokens, non-stockage d'IP dans `concept_views`, exclusion des sondes dans `api_metrics_daily`, recherche `pg_trgm` + FTS et mathématiciens antiques (`birth_year = -300`).
5. **Portes :** `cd mathgraph_backend && uv run python scripts/verify.py` (et `cd maths_graph_typescript && npm run verify` pour Lots 2 & 3).

---

## Hors Périmètre (Out of Scope)

- Endpoints MCP `/mcp` et interface de gestion des jetons (ticket `MCP`).
- Runner/worker `lean-verifier` Niveau 2 et webhook signé (ticket `Lean`).
- Refonte UI globale `Maquette_Studio` (ticket `UI/UX`).
- Implémentation du moteur d'arrière-plan coalescé (`asyncio.Lock` + *debounce*) hors schéma/upsert `positions`.
- Réintroduction d'une recherche vectorielle sémantique.
