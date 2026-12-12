"""multi_authors_signed_years_requires_proof

Revision ID: c2a8e4f91d3b
Revises: 7af1017ae55b
Create Date: 2026-12-12 12:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c2a8e4f91d3b"
down_revision: Union[str, Sequence[str], None] = "7af1017ae55b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: multi-auteurs, années antiques signées et Type.requires_proof."""
    # 1. Table d'association N-N concept_mathematiciens
    op.create_table(
        "concept_mathematiciens",
        sa.Column("concept_id", sa.Integer(), nullable=False),
        sa.Column("mathematicien_id", sa.Integer(), nullable=False),
        sa.Column("attribution_role", sa.String(length=30), server_default="auteur", nullable=False),
        sa.Column("display_order", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["concept_id"], ["concepts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mathematicien_id"], ["mathematiciens.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("concept_id", "mathematicien_id", "attribution_role"),
    )
    op.create_index(
        "idx_concept_mathematiciens_mathematicien_id",
        "concept_mathematiciens",
        ["mathematicien_id"],
        unique=False,
    )
    op.create_index(
        "idx_concept_mathematiciens_concept_order",
        "concept_mathematiciens",
        ["concept_id", "display_order"],
        unique=False,
    )

    # Backfill des concepts.mathematicien_id non nuls avant suppression de la colonne
    op.execute(
        """
        INSERT INTO concept_mathematiciens (concept_id, mathematicien_id, attribution_role, display_order)
        SELECT id, mathematicien_id, 'auteur', 0
        FROM concepts
        WHERE mathematicien_id IS NOT NULL
        ON CONFLICT DO NOTHING
        """
    )

    op.drop_index("idx_concepts_mathematicien_id", table_name="concepts", if_exists=True)
    op.drop_column("concepts", "mathematicien_id")

    # 2. Enrichissement de concepts (origin_year, year_precision, summary_intuitive, historical_context)
    op.add_column("concepts", sa.Column("origin_year", sa.Integer(), nullable=True))
    op.add_column(
        "concepts",
        sa.Column("year_precision", sa.String(length=20), server_default="unknown", nullable=False),
    )
    op.add_column("concepts", sa.Column("summary_intuitive", sa.Text(), nullable=True))
    op.add_column("concepts", sa.Column("historical_context", sa.Text(), nullable=True))
    op.create_check_constraint(
        "chk_concepts_year_precision",
        "concepts",
        "year_precision IN ('exact', 'circa', 'century', 'unknown')",
    )

    # 3. Années signées sur mathematiciens + backfill depuis date_naissance / date_deces
    op.add_column("mathematiciens", sa.Column("birth_year", sa.Integer(), nullable=True))
    op.add_column("mathematiciens", sa.Column("death_year", sa.Integer(), nullable=True))
    op.add_column(
        "mathematiciens",
        sa.Column("year_precision", sa.String(length=20), server_default="exact", nullable=False),
    )
    op.create_check_constraint(
        "chk_mathematiciens_year_precision",
        "mathematiciens",
        "year_precision IN ('exact', 'circa', 'century', 'unknown')",
    )
    op.execute(
        """
        UPDATE mathematiciens
        SET birth_year = EXTRACT(YEAR FROM date_naissance)::INTEGER,
            death_year = EXTRACT(YEAR FROM date_deces)::INTEGER
        WHERE date_naissance IS NOT NULL OR date_deces IS NOT NULL
        """
    )

    # 4. Type.requires_proof et contrainte UNIQUE(type)
    op.add_column(
        "type",
        sa.Column("requires_proof", sa.Boolean(), server_default="true", nullable=False),
    )
    op.execute(
        """
        UPDATE type
        SET requires_proof = false
        WHERE lower(type) IN ('axiome', 'définition', 'definition')
        """
    )
    op.create_unique_constraint("uq_type_type", "type", ["type"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("uq_type_type", "type", type_="unique")
    op.drop_column("type", "requires_proof")

    op.drop_constraint("chk_mathematiciens_year_precision", "mathematiciens", type_="check")
    op.drop_column("mathematiciens", "year_precision")
    op.drop_column("mathematiciens", "death_year")
    op.drop_column("mathematiciens", "birth_year")

    op.drop_constraint("chk_concepts_year_precision", "concepts", type_="check")
    op.drop_column("concepts", "historical_context")
    op.drop_column("concepts", "summary_intuitive")
    op.drop_column("concepts", "year_precision")
    op.drop_column("concepts", "origin_year")

    op.add_column("concepts", sa.Column("mathematicien_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "concepts_mathematicien_id_fkey",
        "concepts",
        "mathematiciens",
        ["mathematicien_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_concepts_mathematicien_id", "concepts", ["mathematicien_id"], unique=False)
    op.execute(
        """
        UPDATE concepts c
        SET mathematicien_id = sub.mathematicien_id
        FROM (
            SELECT DISTINCT ON (concept_id) concept_id, mathematicien_id
            FROM concept_mathematiciens
            ORDER BY concept_id, display_order ASC
        ) AS sub
        WHERE c.id = sub.concept_id
        """
    )

    op.drop_index("idx_concept_mathematiciens_concept_order", table_name="concept_mathematiciens")
    op.drop_index("idx_concept_mathematiciens_mathematicien_id", table_name="concept_mathematiciens")
    op.drop_table("concept_mathematiciens")
