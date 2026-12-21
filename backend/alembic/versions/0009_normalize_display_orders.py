"""Normaliza display_order y sort_order duplicados sin eliminar filas."""
from alembic import op

revision = "gestion_0009"
down_revision = "gestion_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (PARTITION BY section ORDER BY display_order, created_at, id) - 1 AS n
      FROM editorial_links WHERE deleted_at IS NULL
    )
    UPDATE editorial_links e SET display_order = r.n FROM ranked r WHERE e.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY display_order, created_at, id) - 1 AS n FROM gallery_items WHERE deleted_at IS NULL
    )
    UPDATE gallery_items g SET display_order = r.n FROM ranked r WHERE g.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY display_order, name, id) - 1 AS n
      FROM municipal_procedures WHERE deleted_at IS NULL
    )
    UPDATE municipal_procedures p SET display_order = r.n FROM ranked r WHERE p.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY display_order, name, id) - 1 AS n FROM tourism_spots WHERE deleted_at IS NULL
    )
    UPDATE tourism_spots t SET display_order = r.n FROM ranked r WHERE t.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY display_order, title, id) - 1 AS n FROM transparency_items WHERE deleted_at IS NULL
    )
    UPDATE transparency_items t SET display_order = r.n FROM ranked r WHERE t.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY display_order, created_at, id) - 1 AS n FROM council_members WHERE deleted_at IS NULL
    )
    UPDATE council_members c SET display_order = r.n FROM ranked r WHERE c.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY display_order, label, id) - 1 AS n FROM site_stats
    )
    UPDATE site_stats s SET display_order = r.n FROM ranked r WHERE s.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY display_order, created_at, id) - 1 AS n FROM organizational_units
    )
    UPDATE organizational_units u SET display_order = r.n FROM ranked r WHERE u.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY display_order, created_at, id) - 1 AS n FROM authorities
    )
    UPDATE authorities a SET display_order = r.n FROM ranked r WHERE a.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY sort_order, created_at, id) - 1 AS n FROM institutional_values
    )
    UPDATE institutional_values v SET sort_order = r.n FROM ranked r WHERE v.id = r.id;

    WITH ranked AS (
      SELECT id, ROW_NUMBER() OVER (ORDER BY sort_order, name, id) - 1 AS n FROM gaceta_categories
    )
    UPDATE gaceta_categories c SET sort_order = r.n FROM ranked r WHERE c.id = r.id;
    """)


def downgrade() -> None:
    pass