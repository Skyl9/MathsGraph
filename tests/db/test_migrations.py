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

                # Vérifier la réversibilité de la migration BDD-1 (downgrade -> upgrade head)
                command.downgrade(alembic_cfg, "836ca5b34b89")
                command.upgrade(alembic_cfg, "head")

                has_embedding_after_roundtrip = conn.execute(
                    text(
                        "SELECT 1 FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = 'concepts' AND column_name = 'embedding'"
                    ),
                    {"schema": ALEMBIC_TEST_SCHEMA},
                ).scalar()
                assert has_embedding_after_roundtrip is None
            finally:
                conn.rollback()
                conn.execute(text("SET search_path TO public"))
                conn.execute(text(f"DROP SCHEMA IF EXISTS {ALEMBIC_TEST_SCHEMA} CASCADE"))
                conn.commit()
    finally:
        engine.dispose()
