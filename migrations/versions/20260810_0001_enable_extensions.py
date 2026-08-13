"""Enable PostgreSQL extensions used by EarthLens.

Revision ID: 20260810_0001
Revises: None
Create Date: 2026-08-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260810_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Enable vector similarity and database-generated UUID support."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')


def downgrade() -> None:
    """Keep shared extensions installed when rolling back the application schema."""
    # Extensions may be used by other schemas, so a downgrade does not remove them.
