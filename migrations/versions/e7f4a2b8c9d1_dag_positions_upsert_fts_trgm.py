"""dag_positions_upsert_fts_trgm

Revision ID: e7f4a2b8c9d1
Revises: c2a8e4f91d3b
Create Date: 2026-12-12 12:25:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "e7f4a2b8c9d1"
down_revision: Union[str, Sequence[str], None] = "c2a8e4f91d3b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: relation_nature DAG, positions PK(vue, concept_id) sans grille, search_vector + pg_trgm."""
    # 1. Extension pg_trgm
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # 2. Ontologie des relations (deductive vs horizontal)
    op.add_column(
        "relations",
        sa.Column("relation_nature", sa.String(length=20), server_default="deductive", nullable=False),
    )
    op.execute(
        """
        UPDATE relations
        SET relation_nature = CASE
            WHEN type_relation IN ('equivalence', 'reciproque') THEN 'horizontal'
            ELSE 'deductive'
        END
        """
    )
    op.create_check_constraint(
        "chk_relations_type_nature",
        "relations",
        "((type_relation = ANY (ARRAY['utilise', 'implication'])) AND relation_nature = 'deductive') "
        "OR ((type_relation = ANY (ARRAY['equivalence', 'reciproque'])) AND relation_nature = 'horizontal')",
    )

    # 3. Refonte de positions : suppression de 'grille', PK(vue, concept_id), retrait de id
    op.execute("DELETE FROM positions WHERE vue = 'grille'")
    op.execute(
        """
        DELETE FROM positions p
        USING positions p2
        WHERE p.vue = p2.vue
          AND p.concept_id = p2.concept_id
          AND p.id < p2.id
        """
    )
    op.drop_constraint("chk_positions_vue", "positions", type_="check")
    op.execute(
        """
        DO $$
        DECLARE
            r RECORD;
        BEGIN
            FOR r IN (
                SELECT c.conname
                FROM pg_constraint c
                JOIN pg_class t ON c.conrelid = t.oid
                JOIN pg_namespace n ON t.relnamespace = n.oid
                WHERE t.relname = 'positions'
                  AND n.nspname = current_schema()
                  AND c.contype IN ('p', 'u')
            ) LOOP
                EXECUTE format('ALTER TABLE positions DROP CONSTRAINT IF EXISTS %I', r.conname);
            END LOOP;
        END $$;
        """
    )
    op.drop_column("positions", "id")
    op.create_primary_key("positions_pkey", "positions", ["vue", "concept_id"])
    op.create_index("idx_positions_concept_id", "positions", ["concept_id"], unique=False)
    op.create_check_constraint(
        "chk_positions_vue",
        "positions",
        "vue IN ('physique', 'arbre', 'timeline', 'domaines')",
    )

    # 4. FTS natif search_vector + index GIN + pg_trgm
    op.drop_index("idx_concepts_fts", table_name="concepts", if_exists=True)
    op.add_column(
        "concepts",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('french', coalesce(nom, '')), 'A') || "
                "setweight(to_tsvector('french', coalesce(summary_intuitive, '')), 'B') || "
                "setweight(to_tsvector('french', coalesce(enonce, '')), 'C')",
                persisted=True,
            ),
            nullable=True,
        ),
    )
    op.create_index("idx_concepts_search_vector", "concepts", ["search_vector"], unique=False, postgresql_using="gin")
    op.create_index(
        "idx_concepts_nom_trgm",
        "concepts",
        ["nom"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"nom": "gin_trgm_ops"},
    )
    op.create_index(
        "idx_aliases_alias_trgm",
        "aliases",
        ["alias"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"alias": "gin_trgm_ops"},
    )


def downgrade() -> None:
    """Downgrade schema: restaurer idx_concepts_fts, positions.id et retirer relation_nature."""
    # 4. Retrait pg_trgm & search_vector
    op.drop_index("idx_aliases_alias_trgm", table_name="aliases", if_exists=True)
    op.drop_index("idx_concepts_nom_trgm", table_name="concepts", if_exists=True)
    op.drop_index("idx_concepts_search_vector", table_name="concepts", if_exists=True)
    op.drop_column("concepts", "search_vector")
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_concepts_fts ON concepts "
        "USING gin (to_tsvector('french', ((nom || ' ') || enonce)))"
    )

    # 3. Restauration de positions
    op.drop_constraint("chk_positions_vue", "positions", type_="check")
    op.drop_index("idx_positions_concept_id", table_name="positions", if_exists=True)
    op.drop_constraint("positions_pkey", "positions", type_="primary")
    op.add_column("positions", sa.Column("id", sa.Integer(), autoincrement=True, nullable=False))
    op.create_primary_key("positions_pkey", "positions", ["id"])
    op.create_unique_constraint("positions_concept_id_vue_key", "positions", ["concept_id", "vue"])
    op.create_check_constraint(
        "chk_positions_vue",
        "positions",
        "vue IN ('physique', 'grille', 'arbre', 'timeline', 'domaines')",
    )

    # 2. Retrait relation_nature
    op.drop_constraint("chk_relations_type_nature", "relations", type_="check")
    op.drop_column("relations", "relation_nature")
