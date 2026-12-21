"""Marcar mensajes de contacto como leídos."""
from alembic import op

revision = "gestion_0007"
down_revision = "gestion_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE contact_messages ADD COLUMN IF NOT EXISTS is_read BOOLEAN NOT NULL DEFAULT FALSE;
    ALTER TABLE contact_messages ADD COLUMN IF NOT EXISTS read_at TIMESTAMPTZ;
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE contact_messages DROP COLUMN IF EXISTS read_at;
    ALTER TABLE contact_messages DROP COLUMN IF EXISTS is_read;
    """)