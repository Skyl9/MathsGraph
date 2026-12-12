from pathlib import Path
from typing import Any

from alembic import command
from alembic.autogenerate.api import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, text

from app.db.models import Base
from tests.conftest import TEST_DB_CONFIG

ALEMBIC_TEST_SCHEMA = "alembic_test_schema"
BACKEND_ROOT = Path(__file__).resolve().parents[2]

# Drift connu et documenté dans docs/specs/bdd-schema-postgresql.md (résolu en BDD-6).
DOCUMENTED_INDEX_DRIFT = {"idx_concepts_fts"}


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
            conn.execute(text(f"SET search_path TO {ALEMBIC_TEST_SCHEMA}"))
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

                # Vérifier la présence des 13 index FK et la suppression des 2 index inutiles
                expected_indexes = {
                    "idx_aliases_concept_id",
                    "idx_foreign_name_concept_langue",
                    "idx_concept_drafts_user_id",
                    "idx_concept_drafts_concept_id",
                    "idx_concept_tags_tag_id",
                    "idx_concepts_sources_source_id",
                    "idx_notifications_concept_id",
                    "idx_categories_parent_id",
                    "idx_user_contributions_concept_id",
                    "idx_user_favorites_concept_id",
                    "idx_user_favorites_category_id",
                    "idx_user_favorites_mathematicien_id",
                    "idx_user_favorites_type_id",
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
            finally:
                conn.rollback()
                conn.execute(text("SET search_path TO public"))
                conn.execute(text(f"DROP SCHEMA IF EXISTS {ALEMBIC_TEST_SCHEMA} CASCADE"))
                conn.commit()
    finally:
        engine.dispose()
