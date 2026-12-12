"""analytics_views_hashed_tokens

Revision ID: 447206d9ec3f
Revises: ba80713e8d67
Create Date: 2026-12-12 11:23:33.500000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "447206d9ec3f"
down_revision: Union[str, Sequence[str], None] = "ba80713e8d67"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _drop_column_unique_constraints(table_name: str, column_name: str) -> None:
    """Supprime dynamiquement toute contrainte UNIQUE portant uniquement sur `(table_name, column_name)`."""
    op.execute(
        f"""
        DO $$
        DECLARE
            r RECORD;
        BEGIN
            FOR r IN (
                SELECT c.conname
                FROM pg_constraint c
                JOIN pg_class t ON c.conrelid = t.oid
                JOIN pg_namespace n ON t.relnamespace = n.oid
                JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(c.conkey)
                WHERE n.nspname = current_schema()
                  AND t.relname = '{table_name}'
                  AND c.contype = 'u'
                  AND array_length(c.conkey, 1) = 1
                  AND a.attname = '{column_name}'
            ) LOOP
                EXECUTE format('ALTER TABLE {table_name} DROP CONSTRAINT IF EXISTS %I;', r.conname);
            END LOOP;
        END $$;
        """
    )


def upgrade() -> None:
    """Upgrade schema."""
    # 1. api_logs -> api_metrics_daily
    op.create_table(
        "api_metrics_daily",
        sa.Column("metric_date", sa.Date(), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("hits", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_duration_ms", sa.Double(), server_default="0.0", nullable=False),
        sa.PrimaryKeyConstraint("metric_date", "method", "endpoint"),
    )
    op.create_index("idx_api_metrics_daily_date", "api_metrics_daily", [sa.text("metric_date DESC")], unique=False)

    op.execute(
        """
        INSERT INTO api_metrics_daily (metric_date, method, endpoint, hits, error_count, total_duration_ms)
        SELECT
            (created_at AT TIME ZONE 'UTC')::date AS metric_date,
            LEFT(method, 10) AS method,
            LEFT(endpoint, 255) AS endpoint,
            COUNT(*)::integer AS hits,
            COUNT(*) FILTER (WHERE status_code >= 400)::integer AS error_count,
            COALESCE(SUM(duration_ms), 0.0)::double precision AS total_duration_ms
        FROM api_logs
        WHERE created_at >= (now() AT TIME ZONE 'UTC')::date - INTERVAL '7 days'
        GROUP BY (created_at AT TIME ZONE 'UTC')::date, LEFT(method, 10), LEFT(endpoint, 255)
        ON CONFLICT (metric_date, method, endpoint) DO UPDATE SET
            hits = api_metrics_daily.hits + EXCLUDED.hits,
            error_count = api_metrics_daily.error_count + EXCLUDED.error_count,
            total_duration_ms = api_metrics_daily.total_duration_ms + EXCLUDED.total_duration_ms;
        """
    )
    op.drop_table("api_logs")

    # 2. concept_views -> agrégation journalière sans IP
    op.create_table(
        "concept_views_new",
        sa.Column("concept_id", sa.Integer(), nullable=False),
        sa.Column("view_date", sa.Date(), server_default=sa.text("CURRENT_DATE"), nullable=False),
        sa.Column("view_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("auth_view_count", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["concept_id"],
            ["concepts.id"],
            name="concept_views_new_concept_id_fkey",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("concept_id", "view_date", name="concept_views_pkey_new"),
    )
    op.execute(
        """
        INSERT INTO concept_views_new (concept_id, view_date, view_count, auth_view_count)
        SELECT
            concept_id,
            COALESCE((viewed_at AT TIME ZONE 'UTC')::date, CURRENT_DATE) AS view_date,
            COUNT(*)::integer AS view_count,
            COUNT(*) FILTER (WHERE user_id IS NOT NULL)::integer AS auth_view_count
        FROM concept_views
        WHERE concept_id IS NOT NULL
        GROUP BY concept_id, COALESCE((viewed_at AT TIME ZONE 'UTC')::date, CURRENT_DATE)
        ON CONFLICT (concept_id, view_date) DO UPDATE SET
            view_count = concept_views_new.view_count + EXCLUDED.view_count,
            auth_view_count = concept_views_new.auth_view_count + EXCLUDED.auth_view_count;
        """
    )
    op.drop_table("concept_views")
    op.execute("ALTER TABLE concept_views_new RENAME TO concept_views;")
    op.execute("ALTER TABLE concept_views RENAME CONSTRAINT concept_views_pkey_new TO concept_views_pkey;")
    op.execute(
        "ALTER TABLE concept_views RENAME CONSTRAINT concept_views_new_concept_id_fkey TO concept_views_concept_id_fkey;"
    )

    # 3. user_sessions -> jti + token_sha256 + idx_user_sessions_expires_at
    op.execute("DELETE FROM user_sessions WHERE user_id IS NULL OR expires_at < now();")
    op.add_column("user_sessions", sa.Column("jti", sa.UUID(), nullable=True))
    op.add_column("user_sessions", sa.Column("token_sha256", sa.String(length=64), nullable=True))
    op.execute("UPDATE user_sessions SET jti = gen_random_uuid(), token_sha256 = encode(sha256(token::bytea), 'hex');")
    op.alter_column("user_sessions", "jti", existing_type=sa.UUID(), nullable=False)
    op.alter_column("user_sessions", "token_sha256", existing_type=sa.String(length=64), nullable=False)
    op.alter_column("user_sessions", "user_id", existing_type=sa.UUID(), nullable=False)
    _drop_column_unique_constraints("user_sessions", "token")
    op.drop_column("user_sessions", "token")
    op.create_unique_constraint("user_sessions_jti_key", "user_sessions", ["jti"])
    op.create_unique_constraint("user_sessions_token_sha256_key", "user_sessions", ["token_sha256"])
    op.create_index("idx_user_sessions_expires_at", "user_sessions", ["expires_at"], unique=False)

    # 4. password_reset_tokens -> token_sha256 + idx_password_reset_tokens_expires_at
    op.execute("DELETE FROM password_reset_tokens WHERE user_id IS NULL OR expires_at < now();")
    op.add_column("password_reset_tokens", sa.Column("token_sha256", sa.String(length=64), nullable=True))
    op.execute("UPDATE password_reset_tokens SET token_sha256 = encode(sha256(token::bytea), 'hex');")
    op.alter_column("password_reset_tokens", "token_sha256", existing_type=sa.String(length=64), nullable=False)
    op.alter_column("password_reset_tokens", "user_id", existing_type=sa.UUID(), nullable=False)
    _drop_column_unique_constraints("password_reset_tokens", "token")
    op.drop_column("password_reset_tokens", "token")
    op.create_unique_constraint("password_reset_tokens_token_sha256_key", "password_reset_tokens", ["token_sha256"])
    op.create_index("idx_password_reset_tokens_expires_at", "password_reset_tokens", ["expires_at"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    # 4. password_reset_tokens
    op.drop_index("idx_password_reset_tokens_expires_at", table_name="password_reset_tokens")
    op.drop_constraint("password_reset_tokens_token_sha256_key", "password_reset_tokens", type_="unique")
    op.add_column("password_reset_tokens", sa.Column("token", sa.String(length=255), nullable=True))
    op.execute("UPDATE password_reset_tokens SET token = token_sha256;")
    op.alter_column("password_reset_tokens", "token", existing_type=sa.String(length=255), nullable=False)
    op.create_unique_constraint("password_reset_tokens_token_key", "password_reset_tokens", ["token"])
    op.alter_column("password_reset_tokens", "user_id", existing_type=sa.UUID(), nullable=True)
    op.drop_column("password_reset_tokens", "token_sha256")

    # 3. user_sessions
    op.drop_index("idx_user_sessions_expires_at", table_name="user_sessions")
    op.drop_constraint("user_sessions_token_sha256_key", "user_sessions", type_="unique")
    op.drop_constraint("user_sessions_jti_key", "user_sessions", type_="unique")
    op.add_column("user_sessions", sa.Column("token", sa.String(length=255), nullable=True))
    op.execute("UPDATE user_sessions SET token = token_sha256;")
    op.alter_column("user_sessions", "token", existing_type=sa.String(length=255), nullable=False)
    op.create_unique_constraint("unique_token", "user_sessions", ["token"])
    op.alter_column("user_sessions", "user_id", existing_type=sa.UUID(), nullable=True)
    op.drop_column("user_sessions", "token_sha256")
    op.drop_column("user_sessions", "jti")

    # 2. concept_views
    op.drop_table("concept_views")
    op.create_table(
        "concept_views",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("concept_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("viewed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("ip_address", sa.dialects.postgresql.INET(), nullable=True),
        sa.ForeignKeyConstraint(["concept_id"], ["concepts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_concept_views_user_id", "concept_views", ["user_id"], unique=False)
    op.create_index("idx_concept_views_concept_id", "concept_views", ["concept_id"], unique=False)

    # 1. api_metrics_daily -> api_logs
    op.drop_index("idx_api_metrics_daily_date", table_name="api_metrics_daily")
    op.drop_table("api_metrics_daily")
    op.create_table(
        "api_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_api_logs_created_at", "api_logs", ["created_at"], unique=False)
    op.create_index("idx_api_logs_endpoint", "api_logs", ["endpoint"], unique=False)
