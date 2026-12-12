"""mcp_tokens_changesets_drafts

Revision ID: 7af1017ae55b
Revises: 447206d9ec3f
Create Date: 2026-12-12 11:54:31.815893

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "7af1017ae55b"
down_revision: Union[str, Sequence[str], None] = "447206d9ec3f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Table mcp_agent_tokens
    op.create_table(
        "mcp_agent_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("agent_name", sa.String(length=100), nullable=False),
        sa.Column("token_prefix", sa.String(length=16), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "scopes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[\"read\"]'::jsonb"),
            nullable=False,
        ),
        sa.Column("publication_mode", sa.String(length=20), server_default="manual_review", nullable=False),
        sa.Column("rate_limit_per_hour", sa.Integer(), server_default="60", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index("idx_mcp_agent_tokens_user_id", "mcp_agent_tokens", ["user_id"], unique=False)
    op.create_index("idx_mcp_agent_tokens_expires_at", "mcp_agent_tokens", ["expires_at"], unique=False)

    # 2. Table changesets
    op.create_table(
        "changesets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("concept_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("mcp_token_id", sa.Uuid(), nullable=True),
        sa.Column("edit_source", sa.String(length=20), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("is_rolled_back", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("rolled_back_by_changeset_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("edit_source IN ('web', 'draft', 'mcp', 'rollback')", name="chk_changesets_edit_source"),
        sa.ForeignKeyConstraint(["concept_id"], ["concepts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mcp_token_id"], ["mcp_agent_tokens.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["rolled_back_by_changeset_id"], ["changesets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_changesets_concept_created",
        "changesets",
        ["concept_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_index("idx_changesets_user_id", "changesets", ["user_id"], unique=False)
    op.create_index("idx_changesets_mcp_token_id", "changesets", ["mcp_token_id"], unique=False)

    # 3. Enrichissement de concept_versions
    op.add_column("concept_versions", sa.Column("changeset_id", sa.Uuid(), nullable=True))
    op.add_column("concept_versions", sa.Column("mcp_token_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "concept_versions_changeset_id_fkey",
        "concept_versions",
        "changesets",
        ["changeset_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "concept_versions_mcp_token_id_fkey",
        "concept_versions",
        "mcp_agent_tokens",
        ["mcp_token_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_concept_versions_changeset_id", "concept_versions", ["changeset_id"], unique=False)
    op.create_index("idx_concept_versions_mcp_token_id", "concept_versions", ["mcp_token_id"], unique=False)

    # 4. Enrichissement de concept_drafts
    op.add_column(
        "concept_drafts",
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
    )
    op.add_column("concept_drafts", sa.Column("mcp_token_id", sa.Uuid(), nullable=True))
    op.add_column("concept_drafts", sa.Column("agent_summary", sa.Text(), nullable=True))
    op.add_column("concept_drafts", sa.Column("base_global_version", sa.Integer(), nullable=True))
    op.add_column("concept_drafts", sa.Column("reviewed_by", sa.Uuid(), nullable=True))
    op.add_column("concept_drafts", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("concept_drafts", sa.Column("review_note", sa.Text(), nullable=True))
    op.create_check_constraint(
        "chk_concept_drafts_status",
        "concept_drafts",
        "status IN ('draft', 'pending_review', 'approved', 'rejected', 'superseded')",
    )
    op.create_foreign_key(
        "concept_drafts_mcp_token_id_fkey",
        "concept_drafts",
        "mcp_agent_tokens",
        ["mcp_token_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "concept_drafts_reviewed_by_fkey",
        "concept_drafts",
        "users",
        ["reviewed_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_concept_drafts_user_status", "concept_drafts", ["user_id", "status"], unique=False)
    op.create_index("idx_concept_drafts_concept_status", "concept_drafts", ["concept_id", "status"], unique=False)
    op.create_index("idx_concept_drafts_mcp_token_id", "concept_drafts", ["mcp_token_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    # 4. concept_drafts
    op.drop_index("idx_concept_drafts_mcp_token_id", table_name="concept_drafts")
    op.drop_index("idx_concept_drafts_concept_status", table_name="concept_drafts")
    op.drop_index("idx_concept_drafts_user_status", table_name="concept_drafts")
    op.drop_constraint("concept_drafts_reviewed_by_fkey", "concept_drafts", type_="foreignkey")
    op.drop_constraint("concept_drafts_mcp_token_id_fkey", "concept_drafts", type_="foreignkey")
    op.drop_constraint("chk_concept_drafts_status", "concept_drafts", type_="check")
    op.drop_column("concept_drafts", "review_note")
    op.drop_column("concept_drafts", "reviewed_at")
    op.drop_column("concept_drafts", "reviewed_by")
    op.drop_column("concept_drafts", "base_global_version")
    op.drop_column("concept_drafts", "agent_summary")
    op.drop_column("concept_drafts", "mcp_token_id")
    op.drop_column("concept_drafts", "status")

    # 3. concept_versions
    op.drop_index("idx_concept_versions_mcp_token_id", table_name="concept_versions")
    op.drop_index("idx_concept_versions_changeset_id", table_name="concept_versions")
    op.drop_constraint("concept_versions_mcp_token_id_fkey", "concept_versions", type_="foreignkey")
    op.drop_constraint("concept_versions_changeset_id_fkey", "concept_versions", type_="foreignkey")
    op.drop_column("concept_versions", "mcp_token_id")
    op.drop_column("concept_versions", "changeset_id")

    # 2. changesets
    op.drop_index("idx_changesets_mcp_token_id", table_name="changesets")
    op.drop_index("idx_changesets_user_id", table_name="changesets")
    op.drop_index("idx_changesets_concept_created", table_name="changesets")
    op.drop_table("changesets")

    # 1. mcp_agent_tokens
    op.drop_index("idx_mcp_agent_tokens_expires_at", table_name="mcp_agent_tokens")
    op.drop_index("idx_mcp_agent_tokens_user_id", table_name="mcp_agent_tokens")
    op.drop_table("mcp_agent_tokens")
