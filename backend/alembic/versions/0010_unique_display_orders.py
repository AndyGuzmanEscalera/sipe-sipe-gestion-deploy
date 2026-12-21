"""Índices únicos de orden por ámbito (tras normalización gestion_0009)."""
from alembic import op

revision = "gestion_0010"
down_revision = "gestion_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS uq_editorial_links_section_order
      ON editorial_links (section, display_order) WHERE deleted_at IS NULL;

    CREATE UNIQUE INDEX IF NOT EXISTS uq_gallery_items_display_order
      ON gallery_items (display_order) WHERE deleted_at IS NULL;

    CREATE UNIQUE INDEX IF NOT EXISTS uq_municipal_procedures_display_order
      ON municipal_procedures (display_order) WHERE deleted_at IS NULL;

    CREATE UNIQUE INDEX IF NOT EXISTS uq_tourism_spots_display_order
      ON tourism_spots (display_order) WHERE deleted_at IS NULL;

    CREATE UNIQUE INDEX IF NOT EXISTS uq_transparency_items_display_order
      ON transparency_items (display_order) WHERE deleted_at IS NULL;

    CREATE UNIQUE INDEX IF NOT EXISTS uq_council_members_display_order
      ON council_members (display_order) WHERE deleted_at IS NULL;

    CREATE UNIQUE INDEX IF NOT EXISTS uq_site_stats_display_order
      ON site_stats (display_order);

    CREATE UNIQUE INDEX IF NOT EXISTS uq_organizational_units_display_order
      ON organizational_units (display_order);

    CREATE UNIQUE INDEX IF NOT EXISTS uq_authorities_display_order
      ON authorities (display_order);

    CREATE UNIQUE INDEX IF NOT EXISTS uq_institutional_values_sort_order
      ON institutional_values (sort_order);

    CREATE UNIQUE INDEX IF NOT EXISTS uq_gaceta_categories_sort_order
      ON gaceta_categories (sort_order);
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX IF EXISTS uq_gaceta_categories_sort_order;
    DROP INDEX IF EXISTS uq_institutional_values_sort_order;
    DROP INDEX IF EXISTS uq_authorities_display_order;
    DROP INDEX IF EXISTS uq_organizational_units_display_order;
    DROP INDEX IF EXISTS uq_site_stats_display_order;
    DROP INDEX IF EXISTS uq_council_members_display_order;
    DROP INDEX IF EXISTS uq_transparency_items_display_order;
    DROP INDEX IF EXISTS uq_tourism_spots_display_order;
    DROP INDEX IF EXISTS uq_municipal_procedures_display_order;
    DROP INDEX IF EXISTS uq_gallery_items_display_order;
    DROP INDEX IF EXISTS uq_editorial_links_section_order;
    """)