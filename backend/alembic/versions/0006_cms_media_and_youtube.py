"""Campos media y video_url en contenido editorial."""
from alembic import op

revision = "gestion_0006"
down_revision = "gestion_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE news_articles ADD COLUMN video_url VARCHAR(500);
    ALTER TABLE municipal_events ADD COLUMN video_url VARCHAR(500);
    ALTER TABLE public_notices ADD COLUMN cover_media_id UUID REFERENCES media(id);
    ALTER TABLE public_notices ADD COLUMN video_url VARCHAR(500);
    ALTER TABLE gallery_items ADD COLUMN video_url VARCHAR(500);
    ALTER TABLE municipal_procedures ADD COLUMN media_id UUID REFERENCES media(id);
    ALTER TABLE municipal_procedures ADD COLUMN video_url VARCHAR(500);
    ALTER TABLE tourism_spots ADD COLUMN video_url VARCHAR(500);
    ALTER TABLE transparency_items ADD COLUMN video_url VARCHAR(500);
    ALTER TABLE council_members ADD COLUMN video_url VARCHAR(500);
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE council_members DROP COLUMN IF EXISTS video_url;
    ALTER TABLE transparency_items DROP COLUMN IF EXISTS video_url;
    ALTER TABLE tourism_spots DROP COLUMN IF EXISTS video_url;
    ALTER TABLE municipal_procedures DROP COLUMN IF EXISTS media_id;
    ALTER TABLE municipal_procedures DROP COLUMN IF EXISTS video_url;
    ALTER TABLE gallery_items DROP COLUMN IF EXISTS video_url;
    ALTER TABLE public_notices DROP COLUMN IF EXISTS cover_media_id;
    ALTER TABLE public_notices DROP COLUMN IF EXISTS video_url;
    ALTER TABLE municipal_events DROP COLUMN IF EXISTS video_url;
    ALTER TABLE news_articles DROP COLUMN IF EXISTS video_url;
    """)