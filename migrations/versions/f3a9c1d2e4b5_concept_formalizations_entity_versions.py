"""concept_formalizations_entity_versions

Revision ID: f3a9c1d2e4b5
Revises: e7f4a2b8c9d1
Create Date: 2026-12-14 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "f3a9c1d2e4b5"
down_revision: Union[str, Sequence[str], None] = "e7f4a2b8c9d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: création de concept_formalizations (Lean 4) et entity_versions (Wiki)."""
    # 1. Table concept_formalizations (4 paliers Lean 4)
    op.create_table(
        "concept_formalizations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("concept_id", sa.Integer(), nullable=False),
        sa.Column("maturity_level", sa.String(length=30), server_default="none", nullable=False),
        sa.Column("mathlib_identifier", sa.String(length=255), nullable=True),
        sa.Column("doc_gen4_url", sa.Text(), nullable=True),
        sa.Column("lean_toolchain", sa.String(length=100), nullable=True),
        sa.Column("mathlib_commit", sa.String(length=64), nullable=True),
        sa.Column("lean_code", sa.Text(), nullable=True),
        sa.Column("source_sha256", sa.String(length=64), nullable=True),
        sa.Column("compiler_output", sa.Text(), nullable=True),
        sa.Column("axioms_used", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "maturity_level IN ('none', 'mathlib_linked', 'statement_formalized', 'proof_pending', 'proof_verified', 'proof_failed')",
            name="chk_concept_formalizations_maturity_level",
        ),
        sa.ForeignKeyConstraint(["concept_id"], ["concepts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("concept_id"),
    )
    op.create_index(
        "idx_concept_formalizations_maturity_level",
        "concept_formalizations",
        ["maturity_level"],
        unique=False,
    )
    op.create_index(
        "idx_concept_formalizations_mathlib_identifier",
        "concept_formalizations",
        ["mathlib_identifier"],
        unique=False,
    )

    # 2. Table entity_versions (historisation Wiki pour mathematiciens et categories)
    op.create_table(
        "entity_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=30), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("changeset_id", sa.Uuid(), nullable=True),
        sa.Column("modified_by", sa.Uuid(), nullable=True),
        sa.Column("modified_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("field_modified", sa.String(length=50), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("version_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column("is_rollback", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "entity_type IN ('mathematicien', 'category')",
            name="chk_entity_versions_entity_type",
        ),
        sa.ForeignKeyConstraint(["changeset_id"], ["changesets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["modified_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_entity_versions_entity", "entity_versions", ["entity_type", "entity_id"], unique=False)
    op.create_index("idx_entity_versions_changeset_id", "entity_versions", ["changeset_id"], unique=False)
    op.create_index("idx_entity_versions_modified_by", "entity_versions", ["modified_by"], unique=False)
    op.create_index("idx_entity_versions_modified_at", "entity_versions", ["modified_at"], unique=False)


def downgrade() -> None:
    """Downgrade schema: suppression de entity_versions et concept_formalizations."""
    op.drop_index("idx_entity_versions_modified_at", table_name="entity_versions")
    op.drop_index("idx_entity_versions_modified_by", table_name="entity_versions")
    op.drop_index("idx_entity_versions_changeset_id", table_name="entity_versions")
    op.drop_index("idx_entity_versions_entity", table_name="entity_versions")
    op.drop_table("entity_versions")

    op.drop_index("idx_concept_formalizations_mathlib_identifier", table_name="concept_formalizations")
    op.drop_index("idx_concept_formalizations_maturity_level", table_name="concept_formalizations")
    op.drop_table("concept_formalizations")
