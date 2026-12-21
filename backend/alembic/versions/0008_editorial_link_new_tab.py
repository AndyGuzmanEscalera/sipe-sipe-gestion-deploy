"""Enlaces editoriales: abrir en nueva pestaña."""
from alembic import op

revision = "gestion_0008"
down_revision = "gestion_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE editorial_links ADD COLUMN IF NOT EXISTS open_in_new_tab BOOLEAN NOT NULL DEFAULT FALSE;
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE editorial_links DROP COLUMN IF EXISTS open_in_new_tab;
    """)