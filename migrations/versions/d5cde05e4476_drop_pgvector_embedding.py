"""drop_pgvector_embedding

Revision ID: d5cde05e4476
Revises: 836ca5b34b89
Create Date: 2026-12-12 10:23:53.053848

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d5cde05e4476"
down_revision: Union[str, Sequence[str], None] = "836ca5b34b89"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TABLE concepts DROP COLUMN IF EXISTS embedding;")
    op.execute("DROP EXTENSION IF EXISTS vector;")


def downgrade() -> None:
    """Downgrade schema."""
    conn = op.get_bind()
    has_vector = conn.execute(sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")).scalar()
    if has_vector:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        op.execute("ALTER TABLE concepts ADD COLUMN IF NOT EXISTS embedding vector(384);")
