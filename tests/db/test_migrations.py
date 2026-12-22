from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate.api import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, text

from app.db.models import Base
from tests.conftest import TEST_DB_CONFIG

pytestmark = pytest.mark.integration

ALEMBIC_TEST_SCHEMA = "alembic_test_schema"
BACKEND_ROOT = Path(__file__).resolve().parents[2]

# Drift connu : plus aucun drift toléré depuis BDD-6.
DOCUMENTED_INDEX_DRIFT: set[str] = set()


def _sync_test_db_url() -> str:
    return (
        f"postgresql+psycopg://{TEST_DB_CONFIG['user']}:{TEST_DB_CONFIG['password']}"
        f"@{TEST_DB_CONFIG['host']}:{TEST_DB_CONFIG['port']}/{TEST_DB_CONFIG['database']}"
    )


def _is_documented_drift(diff: Any) -> bool:
    if isinstance(diff, tuple) and len(diff) >= 2 and diff[0] in {"remove_index", "add_index"}:
        return getattr(diff[1], "name", None) in DOCUMENTED_INDEX_DRIFT
    return False


def test_alembic_upgrade_head_and_no_critical_drift() -> None:
    """Exécute `alembic upgrade head` sur un schéma isolé et vérifie l'absence de drift critique ORM ↔ SQL."""
    engine = create_engine(_sync_test_db_url())
    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))

    try:
        with engine.connect() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {ALEMBIC_TEST_SCHEMA} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {ALEMBIC_TEST_SCHEMA}"))
            conn.execute(text(f"SET search_path TO {ALEMBIC_TEST_SCHEMA}, public"))
            conn.commit()

            try:
                alembic_cfg.attributes["connection"] = conn
                command.upgrade(alembic_cfg, "head")

                # Vérifier que concepts.embedding et l'extension vector sont absents après upgrade head
                has_embedding_col = conn.execute(
                    text(
                        "SELECT 1 FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = 'concepts' AND column_name = 'embedding'"
                    ),
                    {"schema": ALEMBIC_TEST_SCHEMA},
                ).scalar()
                assert has_embedding_col is None

                has_vector_ext = conn.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")).scalar()
                assert has_vector_ext is None

                # Vérifier la conformité ORM ↔ SQL via compare_metadata
                migration_ctx = MigrationContext.configure(conn, opts={"target_metadata": Base.metadata})
                diffs = compare_metadata(migration_ctx, Base.metadata)
                unexpected_diffs = [diff for diff in diffs if not _is_documented_drift(diff)]
                assert unexpected_diffs == [], f"Drift ORM ↔ SQL inattendu : {unexpected_diffs}"

                # Vérifier la réversibilité de la migration BDD-2 (downgrade -> upgrade head)
                command.downgrade(alembic_cfg, "d5cde05e4476")
                command.upgrade(alembic_cfg, "head")

                # Vérifier qu'une seule FK existe sur aliases(concept_id)
                alias_fks = (
                    conn.execute(
                        text(
                            "SELECT c.conname FROM pg_constraint c "
                            "JOIN pg_class t ON c.conrelid = t.oid "
                            "JOIN pg_namespace n ON t.relnamespace = n.oid "
                            "WHERE n.nspname = :schema AND t.relname = 'aliases' AND c.contype = 'f'"
                        ),
                        {"schema": ALEMBIC_TEST_SCHEMA},
                    )
                    .scalars()
                    .all()
                )
                assert alias_fks == ["aliases_concept_id_fkey"]

                # Vérifier qu'il y a au plus 1 trigger non-interne sur concepts et comments
                for tbl, expected_tg in (
                    ("concepts", "trg_update_concepts_timestamp"),
                    ("comments", "trg_update_comments_timestamp"),
                ):
                    triggers = (
                        conn.execute(
                            text(
                                "SELECT tgname FROM pg_trigger t "
                                "JOIN pg_class c ON t.tgrelid = c.oid "
                                "JOIN pg_namespace n ON c.relnamespace = n.oid "
                                "WHERE n.nspname = :schema AND c.relname = :tbl AND NOT t.tgisinternal"
                            ),
                            {"schema": ALEMBIC_TEST_SCHEMA, "tbl": tbl},
                        )
                        .scalars()
                        .all()
                    )
                    assert triggers == [expected_tg]

                # Vérifier la présence des 13 index FK + index BDD-3..8 et la suppression des 2 index inutiles
                expected_indexes = {
                    "idx_aliases_concept_id",
                    "idx_foreign_names_language_code",
                    "idx_foreign_names_concept_language",
                    "idx_concepts_category_id",
                    "idx_concept_drafts_user_id",
                    "idx_concept_drafts_concept_id",
                    "idx_concept_tags_tag_id",
                    "idx_concepts_sources_source_id",
                    "idx_notifications_concept_id",
                    "idx_notifications_actor_id",
                    "idx_notifications_user_unread",
                    "idx_comments_resolved_by",
                    "idx_categories_parent_id",
                    "idx_user_contributions_concept_id",
                    "idx_user_favorites_concept_id",
                    "idx_user_favorites_category_id",
                    "idx_user_favorites_mathematicien_id",
                    "idx_user_favorites_type_id",
                    "idx_api_metrics_daily_date",
                    "idx_user_sessions_expires_at",
                    "idx_password_reset_tokens_expires_at",
                    "idx_mcp_agent_tokens_user_id",
                    "idx_mcp_agent_tokens_expires_at",
                    "idx_changesets_concept_created",
                    "idx_changesets_user_id",
                    "idx_changesets_mcp_token_id",
                    "idx_concept_versions_changeset_id",
                    "idx_concept_versions_mcp_token_id",
                    "idx_concept_drafts_user_status",
                    "idx_concept_drafts_concept_status",
                    "idx_concept_drafts_mcp_token_id",
                    "idx_concept_formalizations_maturity_level",
                    "idx_concept_formalizations_mathlib_identifier",
                    "idx_entity_versions_entity",
                    "idx_entity_versions_changeset_id",
                    "idx_entity_versions_modified_by",
                    "idx_entity_versions_modified_at",
                }
                existing_indexes = set(
                    conn.execute(
                        text("SELECT indexname FROM pg_indexes WHERE schemaname = :schema"),
                        {"schema": ALEMBIC_TEST_SCHEMA},
                    )
                    .scalars()
                    .all()
                )
                assert expected_indexes.issubset(existing_indexes)
                assert "idx_concepts_nom" not in existing_indexes
                assert "idx_concepts_verification" not in existing_indexes

                # Vérifier les tables BDD-3 (api_metrics_daily remplace api_logs, concept_views sans IP)
                existing_tables = set(
                    conn.execute(
                        text("SELECT tablename FROM pg_tables WHERE schemaname = :schema"),
                        {"schema": ALEMBIC_TEST_SCHEMA},
                    )
                    .scalars()
                    .all()
                )
                assert "api_metrics_daily" in existing_tables
                assert "api_logs" not in existing_tables
                assert "mcp_agent_tokens" in existing_tables
                assert "changesets" in existing_tables
                assert "concept_formalizations" in existing_tables
                assert "entity_versions" in existing_tables
                assert "foreign_names" in existing_tables
                assert "foreign_name" not in existing_tables
                assert "concept_types" in existing_tables
                assert "type" not in existing_tables

                # Vérifier la réversibilité et la normalisation de BDD-8 (downgrade f3a9c1d2e4b5 -> seed -> upgrade head)
                command.downgrade(alembic_cfg, "f3a9c1d2e4b5")
                bdd8_user_id = conn.execute(
                    text(
                        "INSERT INTO users (id, username, email, password_hash) "
                        "VALUES (gen_random_uuid(), 'bdd8_u', 'bdd8@example.com', 'h') RETURNING id"
                    )
                ).scalar_one()
                bdd8_type_id = conn.execute(
                    text("INSERT INTO type (type) VALUES ('théorème_bdd8') RETURNING id")
                ).scalar_one()
                bdd8_concept_id = conn.execute(
                    text(
                        "INSERT INTO concepts (nom, enonce, type_id) "
                        "VALUES ('BDD8 Concept', 'BDD8 enonce', :tid) RETURNING id"
                    ),
                    {"tid": bdd8_type_id},
                ).scalar_one()
                conn.execute(
                    text(
                        'INSERT INTO foreign_name ("Nom_étranger", langue, concept_id) '
                        "VALUES ('Pythagorean Theorem', 'en', :cid)"
                    ),
                    {"cid": bdd8_concept_id},
                )
                conn.execute(
                    text(
                        "INSERT INTO comments (concept_id, user_id, content, field) VALUES "
                        "(:cid, :uid, 'c1', 'categorie'), "
                        "(:cid, :uid, 'c2', 'api_test'), "
                        "(:cid, :uid, 'c3', 'noms_etrangers')"
                    ),
                    {"cid": bdd8_concept_id, "uid": bdd8_user_id},
                )
                conn.commit()

                command.upgrade(alembic_cfg, "head")

                fn_row = conn.execute(
                    text("SELECT translated_name, language_code FROM foreign_names WHERE concept_id = :cid"),
                    {"cid": bdd8_concept_id},
                ).one()
                assert fn_row == ("Pythagorean Theorem", "en")

                type_name = conn.execute(
                    text("SELECT name FROM concept_types WHERE id = :tid"),
                    {"tid": bdd8_type_id},
                ).scalar_one()
                assert type_name == "théorème_bdd8"

                normalized_fields = (
                    conn.execute(
                        text("SELECT field FROM comments WHERE concept_id = :cid ORDER BY id"),
                        {"cid": bdd8_concept_id},
                    )
                    .scalars()
                    .all()
                )
                assert normalized_fields == ["category", "general", "foreign_names"]

                dm_type = conn.execute(
                    text(
                        "SELECT data_type FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = 'concepts' AND column_name = 'date_modification'"
                    ),
                    {"schema": ALEMBIC_TEST_SCHEMA},
                ).scalar_one()
                assert dm_type == "timestamp with time zone"

                has_date_relation = conn.execute(
                    text(
                        "SELECT 1 FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = 'relations' AND column_name = 'date_relation'"
                    ),
                    {"schema": ALEMBIC_TEST_SCHEMA},
                ).scalar()
                assert has_date_relation is None

                # Vérifier la réversibilité de la migration BDD-7 (downgrade e7f4a2b8c9d1 -> upgrade head)
                command.downgrade(alembic_cfg, "e7f4a2b8c9d1")
                tables_after_downgrade = set(
                    conn.execute(
                        text("SELECT tablename FROM pg_tables WHERE schemaname = :schema"),
                        {"schema": ALEMBIC_TEST_SCHEMA},
                    )
                    .scalars()
                    .all()
                )
                assert "concept_formalizations" not in tables_after_downgrade
                assert "entity_versions" not in tables_after_downgrade
                command.upgrade(alembic_cfg, "head")

                # Vérifier la réversibilité de la migration BDD-4 (downgrade 447206d9ec3f -> upgrade head)
                command.downgrade(alembic_cfg, "447206d9ec3f")
                command.upgrade(alembic_cfg, "head")

                cv_columns = (
                    conn.execute(
                        text(
                            "SELECT column_name FROM information_schema.columns "
                            "WHERE table_schema = :schema AND table_name = 'concept_views' "
                            "ORDER BY ordinal_position"
                        ),
                        {"schema": ALEMBIC_TEST_SCHEMA},
                    )
                    .scalars()
                    .all()
                )
                assert cv_columns == ["concept_id", "view_date", "view_count", "auth_view_count"]

                # Vérifier la migration de données legacy BDD-3 (downgrade -> seed -> upgrade head)
                import hashlib

                command.downgrade(alembic_cfg, "ba80713e8d67")
                user_id = conn.execute(
                    text(
                        "INSERT INTO users (id, username, email, password_hash) "
                        "VALUES (gen_random_uuid(), 'legacy_u', 'legacy@example.com', 'h') RETURNING id"
                    )
                ).scalar_one()
                type_id = conn.execute(text("INSERT INTO type (type) VALUES ('théorème') RETURNING id")).scalar_one()
                concept_id = conn.execute(
                    text(
                        "INSERT INTO concepts (nom, enonce, type_id) "
                        "VALUES ('Legacy Concept', 'Legacy enonce', :tid) RETURNING id"
                    ),
                    {"tid": type_id},
                ).scalar_one()
                conn.execute(
                    text(
                        "INSERT INTO api_logs (endpoint, method, status_code, duration_ms, created_at) VALUES "
                        "('/concepts', 'GET', 200, 12.5, now()), "
                        "('/concepts', 'GET', 500, 27.5, now())"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO concept_views (concept_id, user_id, viewed_at, ip_address) VALUES "
                        "(:cid, NULL, now(), '127.0.0.1'), "
                        "(:cid, :uid, now(), '127.0.0.2')"
                    ),
                    {"cid": concept_id, "uid": user_id},
                )
                conn.execute(
                    text(
                        "INSERT INTO user_sessions (user_id, token, expires_at) "
                        "VALUES (:uid, 'raw-session-token', now() + interval '1 day')"
                    ),
                    {"uid": user_id},
                )
                conn.execute(
                    text(
                        "INSERT INTO password_reset_tokens (user_id, token, expires_at) "
                        "VALUES (:uid, 'raw-reset-token', now() + interval '1 day')"
                    ),
                    {"uid": user_id},
                )
                conn.commit()

                command.upgrade(alembic_cfg, "head")

                metric_row = conn.execute(
                    text(
                        "SELECT hits, error_count, total_duration_ms FROM api_metrics_daily "
                        "WHERE method = 'GET' AND endpoint = '/concepts'"
                    )
                ).one()
                assert metric_row == (2, 1, 40.0)

                cv_row = conn.execute(
                    text("SELECT view_count, auth_view_count FROM concept_views WHERE concept_id = :cid"),
                    {"cid": concept_id},
                ).one()
                assert cv_row == (2, 1)

                sess_row = conn.execute(
                    text("SELECT jti, token_sha256 FROM user_sessions WHERE user_id = :uid"),
                    {"uid": user_id},
                ).one()
                assert sess_row[0] is not None
                assert sess_row[1] == hashlib.sha256(b"raw-session-token").hexdigest()

                reset_hash = conn.execute(
                    text("SELECT token_sha256 FROM password_reset_tokens WHERE user_id = :uid"),
                    {"uid": user_id},
                ).scalar_one()
                assert reset_hash == hashlib.sha256(b"raw-reset-token").hexdigest()
            finally:
                conn.rollback()
                conn.execute(text("SET search_path TO public"))
                conn.execute(text(f"DROP SCHEMA IF EXISTS {ALEMBIC_TEST_SCHEMA} CASCADE"))
                conn.commit()
    finally:
        engine.dispose()
