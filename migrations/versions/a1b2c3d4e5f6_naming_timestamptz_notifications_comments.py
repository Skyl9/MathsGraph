"""naming_timestamptz_notifications_comments

Revision ID: a1b2c3d4e5f6
Revises: f3a9c1d2e4b5
Create Date: 2026-12-14 12:25:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "f3a9c1d2e4b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: normalisation nommage, TIMESTAMPTZ, notifications et comments."""
    # 1. Renommer foreign_name -> foreign_names (Nom_étranger -> translated_name, langue -> language_code)
    op.rename_table("foreign_name", "foreign_names")
    op.alter_column("foreign_names", "Nom_étranger", new_column_name="translated_name", existing_type=sa.Text())
    op.alter_column("foreign_names", "langue", new_column_name="language_code", existing_type=sa.Text())
    op.execute("ALTER INDEX IF EXISTS idx_foreign_name_langue RENAME TO idx_foreign_names_language_code;")
    op.execute("ALTER INDEX IF EXISTS idx_foreign_name_concept_langue RENAME TO idx_foreign_names_concept_language;")

    # 2. Renommer type -> concept_types (type -> name)
    op.rename_table("type", "concept_types")
    op.alter_column("concept_types", "type", new_column_name="name", existing_type=sa.Text())
    op.execute("ALTER TABLE concept_types RENAME CONSTRAINT uq_type_type TO uq_concept_types_name;")

    # 3. concepts : categorie_id -> category_id, date_modification -> TIMESTAMPTZ
    op.alter_column("concepts", "categorie_id", new_column_name="category_id", existing_type=sa.Integer())
    op.execute("ALTER INDEX IF EXISTS idx_concepts_categorie_id RENAME TO idx_concepts_category_id;")
    op.alter_column(
        "concepts",
        "date_modification",
        existing_type=sa.DateTime(),
        type_=sa.DateTime(timezone=True),
        postgresql_using="date_modification AT TIME ZONE 'UTC'",
        nullable=False,
        existing_server_default=sa.text("CURRENT_TIMESTAMP"),
    )

    # 4. relations : supprimer colonne morte date_relation
    op.drop_column("relations", "date_relation")

    # 5. notifications : event_type, actor_id, metadata JSONB, index partiel non lus
    op.add_column(
        "notifications",
        sa.Column("event_type", sa.String(length=50), server_default="concept_updated", nullable=False),
    )
    op.add_column("notifications", sa.Column("actor_id", sa.Uuid(), nullable=True))
    op.add_column(
        "notifications",
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_foreign_key(
        "notifications_actor_id_fkey",
        "notifications",
        "users",
        ["actor_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "chk_notifications_event_type",
        "notifications",
        "event_type IN ('concept_updated', 'comment_added', 'comment_reply', 'comment_resolved', "
        "'draft_submitted', 'draft_approved', 'draft_rejected', "
        "'formalization_verified', 'formalization_failed', 'system')",
    )
    op.create_index("idx_notifications_actor_id", "notifications", ["actor_id"], unique=False)
    op.create_index(
        "idx_notifications_user_unread",
        "notifications",
        ["user_id", sa.literal_column("created_at DESC")],
        unique=False,
        postgresql_where=sa.text("is_read = false"),
    )

    # 6. comments : normalisation des valeurs existantes + is_resolved, resolved_by, resolved_at, chk_comments_field
    op.execute(
        """
        UPDATE comments
        SET field = CASE
            WHEN field IN ('categorie', 'categories') THEN 'category'
            WHEN field = 'sources' THEN 'source'
            WHEN field = 'aliases' THEN 'alias'
            WHEN field = 'relations' THEN 'relation'
            WHEN field = 'tags' THEN 'tag'
            WHEN field IN ('noms_etrangers', 'foreign_name') THEN 'foreign_names'
            WHEN field = 'historique' THEN 'Historique'
            WHEN field = 'mathematiciens' THEN 'mathematicien'
            WHEN field IS NULL OR field NOT IN (
                'general', 'nom', 'type', 'enonce', 'category', 'mathematicien',
                'demonstration', 'summary_intuitive', 'historical_context',
                'alias', 'source', 'relation', 'tag', 'Historique',
                'foreign_names', 'lean_statement', 'lean_proof'
            ) THEN 'general'
            ELSE field
        END;
        """
    )
    op.add_column(
        "comments",
        sa.Column("is_resolved", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("comments", sa.Column("resolved_by", sa.Uuid(), nullable=True))
    op.add_column("comments", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "comments_resolved_by_fkey",
        "comments",
        "users",
        ["resolved_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "chk_comments_field",
        "comments",
        "field IN ('general', 'nom', 'type', 'enonce', 'category', 'mathematicien', "
        "'demonstration', 'summary_intuitive', 'historical_context', 'alias', 'source', "
        "'relation', 'tag', 'Historique', 'foreign_names', 'lean_statement', 'lean_proof')",
    )
    op.create_index("idx_comments_resolved_by", "comments", ["resolved_by"], unique=False)


def downgrade() -> None:
    """Downgrade schema: restauration nommage historique, TIMESTAMP naïf et retrait colonnes notifications/comments."""
    op.drop_index("idx_comments_resolved_by", table_name="comments")
    op.drop_constraint("chk_comments_field", "comments", type_="check")
    op.drop_constraint("comments_resolved_by_fkey", "comments", type_="foreignkey")
    op.drop_column("comments", "resolved_at")
    op.drop_column("comments", "resolved_by")
    op.drop_column("comments", "is_resolved")

    op.drop_index("idx_notifications_user_unread", table_name="notifications")
    op.drop_index("idx_notifications_actor_id", table_name="notifications")
    op.drop_constraint("chk_notifications_event_type", "notifications", type_="check")
    op.drop_constraint("notifications_actor_id_fkey", "notifications", type_="foreignkey")
    op.drop_column("notifications", "metadata")
    op.drop_column("notifications", "actor_id")
    op.drop_column("notifications", "event_type")

    op.add_column("relations", sa.Column("date_relation", sa.DateTime(), nullable=True))

    op.alter_column(
        "concepts",
        "date_modification",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.DateTime(),
        postgresql_using="date_modification AT TIME ZONE 'UTC'",
        nullable=False,
        existing_server_default=sa.text("CURRENT_TIMESTAMP"),
    )
    op.execute("ALTER INDEX IF EXISTS idx_concepts_category_id RENAME TO idx_concepts_categorie_id;")
    op.alter_column("concepts", "category_id", new_column_name="categorie_id", existing_type=sa.Integer())

    op.execute("ALTER TABLE concept_types RENAME CONSTRAINT uq_concept_types_name TO uq_type_type;")
    op.alter_column("concept_types", "name", new_column_name="type", existing_type=sa.Text())
    op.rename_table("concept_types", "type")

    op.execute("ALTER INDEX IF EXISTS idx_foreign_names_concept_language RENAME TO idx_foreign_name_concept_langue;")
    op.execute("ALTER INDEX IF EXISTS idx_foreign_names_language_code RENAME TO idx_foreign_name_langue;")
    op.alter_column("foreign_names", "language_code", new_column_name="langue", existing_type=sa.Text())
    op.alter_column("foreign_names", "translated_name", new_column_name="Nom_étranger", existing_type=sa.Text())
    op.rename_table("foreign_names", "foreign_name")
