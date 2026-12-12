"""integrity_on_delete_indexes

Revision ID: ba80713e8d67
Revises: d5cde05e4476
Create Date: 2026-12-12 11:18:05.516262

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "ba80713e8d67"
down_revision: Union[str, Sequence[str], None] = "d5cde05e4476"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _drop_column_fks(table_name: str, column_name: str) -> None:
    """Supprime dynamiquement toutes les clés étrangères portant sur `(table_name, column_name)`."""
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
                  AND c.contype = 'f'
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
    # 1. Nettoyage SQL préalable (orphelins NULL, auto-boucles, déduplication)
    op.execute("DELETE FROM relations WHERE concept_source IS NULL OR concept_cible IS NULL;")
    op.execute("DELETE FROM relations WHERE concept_source = concept_cible;")
    op.execute(
        """
        DELETE FROM relations r1
        USING relations r2
        WHERE r1.id > r2.id
          AND r1.concept_source = r2.concept_source
          AND r1.concept_cible = r2.concept_cible
          AND r1.type_relation = r2.type_relation;
        """
    )
    op.execute("DELETE FROM comments WHERE concept_id IS NULL;")
    op.execute("DELETE FROM concept_views WHERE concept_id IS NULL;")
    op.execute("DELETE FROM positions WHERE vue NOT IN ('physique', 'grille', 'arbre', 'timeline', 'domaines');")

    op.execute(
        """
        DELETE FROM user_favorites
        WHERE (
            (CASE WHEN concept_id IS NOT NULL THEN 1 ELSE 0 END) +
            (CASE WHEN category_id IS NOT NULL THEN 1 ELSE 0 END) +
            (CASE WHEN mathematicien_id IS NOT NULL THEN 1 ELSE 0 END) +
            (CASE WHEN type_id IS NOT NULL THEN 1 ELSE 0 END)
        ) <> 1;
        """
    )
    for target_col in ("concept_id", "category_id", "mathematicien_id", "type_id"):
        op.execute(
            f"""
            DELETE FROM user_favorites uf1
            USING user_favorites uf2
            WHERE uf1.id > uf2.id
              AND uf1.user_id = uf2.user_id
              AND uf1.{target_col} IS NOT NULL
              AND uf1.{target_col} = uf2.{target_col};
            """
        )

    # 2. user_favorites : check constraint, 4 index uniques partiels et ON DELETE CASCADE
    op.create_check_constraint(
        "chk_single_favorite_target",
        "user_favorites",
        "(CASE WHEN concept_id IS NOT NULL THEN 1 ELSE 0 END + "
        "CASE WHEN category_id IS NOT NULL THEN 1 ELSE 0 END + "
        "CASE WHEN mathematicien_id IS NOT NULL THEN 1 ELSE 0 END + "
        "CASE WHEN type_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
    )
    op.create_index(
        "uq_user_favorites_concept",
        "user_favorites",
        ["user_id", "concept_id"],
        unique=True,
        postgresql_where=sa.text("concept_id IS NOT NULL"),
    )
    op.create_index(
        "uq_user_favorites_category",
        "user_favorites",
        ["user_id", "category_id"],
        unique=True,
        postgresql_where=sa.text("category_id IS NOT NULL"),
    )
    op.create_index(
        "uq_user_favorites_mathematicien",
        "user_favorites",
        ["user_id", "mathematicien_id"],
        unique=True,
        postgresql_where=sa.text("mathematicien_id IS NOT NULL"),
    )
    op.create_index(
        "uq_user_favorites_type",
        "user_favorites",
        ["user_id", "type_id"],
        unique=True,
        postgresql_where=sa.text("type_id IS NOT NULL"),
    )

    for col, ref_table in (
        ("concept_id", "concepts"),
        ("category_id", "categories"),
        ("mathematicien_id", "mathematiciens"),
        ("type_id", "type"),
    ):
        _drop_column_fks("user_favorites", col)
        op.create_foreign_key(
            f"user_favorites_{col}_fkey",
            "user_favorites",
            ref_table,
            [col],
            ["id"],
            ondelete="CASCADE",
        )

    # 3. aliases : supprimer la double FK et ne conserver que aliases_concept_id_fkey
    _drop_column_fks("aliases", "concept_id")
    op.create_foreign_key(
        "aliases_concept_id_fkey",
        "aliases",
        "concepts",
        ["concept_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # 4. Triggers : purger dynamiquement tout trigger doublon sur concepts et comments
    op.execute(
        """
        DO $$
        DECLARE
            r RECORD;
        BEGIN
            FOR r IN (
                SELECT tgname
                FROM pg_trigger t
                JOIN pg_class c ON t.tgrelid = c.oid
                JOIN pg_namespace n ON c.relnamespace = n.oid
                WHERE n.nspname = current_schema()
                  AND c.relname = 'concepts'
                  AND NOT t.tgisinternal
                  AND tgname <> 'trg_update_concepts_timestamp'
            ) LOOP
                EXECUTE format('DROP TRIGGER IF EXISTS %I ON concepts;', r.tgname);
            END LOOP;

            FOR r IN (
                SELECT tgname
                FROM pg_trigger t
                JOIN pg_class c ON t.tgrelid = c.oid
                JOIN pg_namespace n ON c.relnamespace = n.oid
                WHERE n.nspname = current_schema()
                  AND c.relname = 'comments'
                  AND NOT t.tgisinternal
                  AND tgname <> 'trg_update_comments_timestamp'
            ) LOOP
                EXECUTE format('DROP TRIGGER IF EXISTS %I ON comments;', r.tgname);
            END LOOP;
        END $$;
        """
    )

    # 5. positions : contrainte chk_positions_vue
    op.create_check_constraint(
        "chk_positions_vue",
        "positions",
        "vue IN ('physique', 'grille', 'arbre', 'timeline', 'domaines')",
    )

    # 6. Stratégies ON DELETE manquantes
    _drop_column_fks("foreign_name", "concept_id")
    op.create_foreign_key(
        "foreign_name_concept_id_fkey",
        "foreign_name",
        "concepts",
        ["concept_id"],
        ["id"],
        ondelete="CASCADE",
    )

    _drop_column_fks("concept_tags", "tag_id")
    op.create_foreign_key(
        "concept_tags_tag_id_fkey",
        "concept_tags",
        "tags",
        ["tag_id"],
        ["id"],
        ondelete="CASCADE",
    )

    _drop_column_fks("concept_views", "concept_id")
    op.alter_column("concept_views", "concept_id", existing_type=sa.Integer(), nullable=False)
    op.create_foreign_key(
        "concept_views_concept_id_fkey",
        "concept_views",
        "concepts",
        ["concept_id"],
        ["id"],
        ondelete="CASCADE",
    )

    _drop_column_fks("user_contributions", "concept_id")
    op.create_foreign_key(
        "user_contributions_concept_id_fkey",
        "user_contributions",
        "concepts",
        ["concept_id"],
        ["id"],
        ondelete="SET NULL",
    )

    _drop_column_fks("concepts", "mathematicien_id")
    op.create_foreign_key(
        "concepts_mathematicien_id_fkey",
        "concepts",
        "mathematiciens",
        ["mathematicien_id"],
        ["id"],
        ondelete="SET NULL",
    )

    _drop_column_fks("concepts", "categorie_id")
    op.create_foreign_key(
        "concepts_categorie_id_fkey",
        "concepts",
        "categories",
        ["categorie_id"],
        ["id"],
        ondelete="SET NULL",
    )

    _drop_column_fks("concepts", "type_id")
    op.create_foreign_key(
        "concepts_type_id_fkey",
        "concepts",
        "type",
        ["type_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # 7. Passages en NOT NULL
    op.alter_column("relations", "concept_source", existing_type=sa.Integer(), nullable=False)
    op.alter_column("relations", "concept_cible", existing_type=sa.Integer(), nullable=False)
    op.alter_column("comments", "concept_id", existing_type=sa.Integer(), nullable=False)

    # 8. Contraintes sur relations
    op.create_check_constraint("chk_relations_no_self_loop", "relations", "concept_source <> concept_cible")
    op.create_unique_constraint(
        "uq_relations_source_cible_type",
        "relations",
        ["concept_source", "concept_cible", "type_relation"],
    )

    # 9. Création des 13 index FK et suppression des 2 index doublons/inutiles
    op.create_index("idx_aliases_concept_id", "aliases", ["concept_id"], unique=False)
    op.create_index("idx_foreign_name_concept_langue", "foreign_name", ["concept_id", "langue"], unique=False)
    op.create_index("idx_concept_drafts_user_id", "concept_drafts", ["user_id"], unique=False)
    op.create_index("idx_concept_drafts_concept_id", "concept_drafts", ["concept_id"], unique=False)
    op.create_index("idx_concept_tags_tag_id", "concept_tags", ["tag_id"], unique=False)
    op.create_index("idx_concepts_sources_source_id", "concepts_sources", ["source_id"], unique=False)
    op.create_index("idx_notifications_concept_id", "notifications", ["concept_id"], unique=False)
    op.create_index("idx_categories_parent_id", "categories", ["parent_id"], unique=False)
    op.create_index("idx_user_contributions_concept_id", "user_contributions", ["concept_id"], unique=False)
    op.create_index("idx_user_favorites_concept_id", "user_favorites", ["concept_id"], unique=False)
    op.create_index("idx_user_favorites_category_id", "user_favorites", ["category_id"], unique=False)
    op.create_index("idx_user_favorites_mathematicien_id", "user_favorites", ["mathematicien_id"], unique=False)
    op.create_index("idx_user_favorites_type_id", "user_favorites", ["type_id"], unique=False)

    op.drop_index("idx_concepts_nom", table_name="concepts", if_exists=True)
    op.drop_index("idx_concepts_verification", table_name="concepts", if_exists=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.create_index("idx_concepts_verification", "concepts", ["verification"], unique=False)
    op.create_index("idx_concepts_nom", "concepts", ["nom"], unique=False)

    op.drop_index("idx_user_favorites_type_id", table_name="user_favorites")
    op.drop_index("idx_user_favorites_mathematicien_id", table_name="user_favorites")
    op.drop_index("idx_user_favorites_category_id", table_name="user_favorites")
    op.drop_index("idx_user_favorites_concept_id", table_name="user_favorites")
    op.drop_index("idx_user_contributions_concept_id", table_name="user_contributions")
    op.drop_index("idx_categories_parent_id", table_name="categories")
    op.drop_index("idx_notifications_concept_id", table_name="notifications")
    op.drop_index("idx_concepts_sources_source_id", table_name="concepts_sources")
    op.drop_index("idx_concept_tags_tag_id", table_name="concept_tags")
    op.drop_index("idx_concept_drafts_concept_id", table_name="concept_drafts")
    op.drop_index("idx_concept_drafts_user_id", table_name="concept_drafts")
    op.drop_index("idx_foreign_name_concept_langue", table_name="foreign_name")
    op.drop_index("idx_aliases_concept_id", table_name="aliases")

    op.drop_constraint("uq_relations_source_cible_type", "relations", type_="unique")
    op.drop_constraint("chk_relations_no_self_loop", "relations", type_="check")

    op.alter_column("comments", "concept_id", existing_type=sa.Integer(), nullable=True)
    op.alter_column("relations", "concept_cible", existing_type=sa.Integer(), nullable=True)
    op.alter_column("relations", "concept_source", existing_type=sa.Integer(), nullable=True)

    _drop_column_fks("concepts", "type_id")
    op.create_foreign_key("concepts_type_id_fk", "concepts", "type", ["type_id"], ["id"])

    _drop_column_fks("concepts", "categorie_id")
    op.create_foreign_key("fk_categorie", "concepts", "categories", ["categorie_id"], ["id"])

    _drop_column_fks("concepts", "mathematicien_id")
    op.create_foreign_key("fk_mathematicien", "concepts", "mathematiciens", ["mathematicien_id"], ["id"])

    _drop_column_fks("user_contributions", "concept_id")
    op.create_foreign_key(
        "user_contributions_concept_id_fkey", "user_contributions", "concepts", ["concept_id"], ["id"]
    )

    _drop_column_fks("concept_views", "concept_id")
    op.alter_column("concept_views", "concept_id", existing_type=sa.Integer(), nullable=True)
    op.create_foreign_key("concept_views_concept_id_fkey", "concept_views", "concepts", ["concept_id"], ["id"])

    _drop_column_fks("concept_tags", "tag_id")
    op.create_foreign_key("concept_tags_tag_id_fkey", "concept_tags", "tags", ["tag_id"], ["id"])

    _drop_column_fks("foreign_name", "concept_id")
    op.create_foreign_key("foreign_name_concepts_id_fk", "foreign_name", "concepts", ["concept_id"], ["id"])

    op.drop_constraint("chk_positions_vue", "positions", type_="check")

    _drop_column_fks("aliases", "concept_id")
    op.create_foreign_key("aliases_concepts_id_fk", "aliases", "concepts", ["concept_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("fk_concept_principal", "aliases", "concepts", ["concept_id"], ["id"], ondelete="CASCADE")

    for col, fk_name, ref_table in (
        ("concept_id", "user_favorites_concept_id_fkey", "concepts"),
        ("category_id", "user_favorites_categories_id_fk", "categories"),
        ("mathematicien_id", "user_favorites_mathematiciens_id_fk", "mathematiciens"),
        ("type_id", "user_favorites_type_id_fk", "type"),
    ):
        _drop_column_fks("user_favorites", col)
        op.create_foreign_key(fk_name, "user_favorites", ref_table, [col], ["id"])

    op.drop_index("uq_user_favorites_type", table_name="user_favorites")
    op.drop_index("uq_user_favorites_mathematicien", table_name="user_favorites")
    op.drop_index("uq_user_favorites_category", table_name="user_favorites")
    op.drop_index("uq_user_favorites_concept", table_name="user_favorites")
    op.drop_constraint("chk_single_favorite_target", "user_favorites", type_="check")
