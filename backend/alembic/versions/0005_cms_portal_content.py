"""CMS portal content modules (noticias, eventos, avisos, etc.)."""
from alembic import op

revision = "gestion_0005"
down_revision = "gestion_0004"
branch_labels = None
depends_on = None

CMS_PERMISSIONS = [
    ("gestion.news.read", "Consultar noticias"),
    ("gestion.news.manage", "Administrar noticias"),
    ("gestion.events.read", "Consultar eventos"),
    ("gestion.events.manage", "Administrar eventos"),
    ("gestion.notices.read", "Consultar avisos"),
    ("gestion.notices.manage", "Administrar avisos"),
    ("gestion.gallery.read", "Consultar galería"),
    ("gestion.gallery.manage", "Administrar galería"),
    ("gestion.procedures.read", "Consultar trámites"),
    ("gestion.procedures.manage", "Administrar trámites"),
    ("gestion.tourism.read", "Consultar turismo"),
    ("gestion.tourism.manage", "Administrar turismo"),
    ("gestion.transparency.read", "Consultar transparencia"),
    ("gestion.transparency.manage", "Administrar transparencia"),
    ("gestion.council.read", "Consultar concejo"),
    ("gestion.council.manage", "Administrar concejo"),
    ("gestion.stats.read", "Consultar indicadores"),
    ("gestion.stats.manage", "Administrar indicadores"),
    ("gestion.links.read", "Consultar enlaces editoriales"),
    ("gestion.links.manage", "Administrar enlaces editoriales"),
    ("gestion.contact.read", "Consultar mensajes de contacto"),
]

EDITOR_CODES = (
    "gestion.news.read",
    "gestion.news.manage",
    "gestion.events.read",
    "gestion.events.manage",
    "gestion.notices.read",
    "gestion.notices.manage",
    "gestion.gallery.read",
    "gestion.gallery.manage",
    "gestion.procedures.read",
    "gestion.procedures.manage",
    "gestion.tourism.read",
    "gestion.tourism.manage",
    "gestion.transparency.read",
    "gestion.transparency.manage",
    "gestion.council.read",
    "gestion.council.manage",
    "gestion.stats.read",
    "gestion.stats.manage",
    "gestion.links.read",
    "gestion.links.manage",
)


def upgrade() -> None:
    op.execute("""
    CREATE TABLE news_articles (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      title VARCHAR(500) NOT NULL,
      slug VARCHAR(200) NOT NULL,
      excerpt TEXT NOT NULL DEFAULT '',
      body TEXT NOT NULL DEFAULT '',
      category VARCHAR(120),
      author VARCHAR(200),
      cover_media_id UUID REFERENCES media(id),
      published_at DATE NOT NULL,
      featured BOOLEAN NOT NULL DEFAULT FALSE,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );
  CREATE UNIQUE INDEX uq_news_articles_slug ON news_articles (slug);

    CREATE TABLE municipal_events (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      title VARCHAR(500) NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      location VARCHAR(300) NOT NULL DEFAULT '',
      starts_at TIMESTAMPTZ NOT NULL,
      ends_at TIMESTAMPTZ,
      media_id UUID REFERENCES media(id),
      featured BOOLEAN NOT NULL DEFAULT FALSE,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );

    CREATE TABLE public_notices (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      title VARCHAR(500) NOT NULL,
      tag VARCHAR(80) NOT NULL DEFAULT 'Aviso',
      description TEXT NOT NULL DEFAULT '',
      link_url VARCHAR(500) NOT NULL DEFAULT '',
      start_date DATE NOT NULL,
      end_date DATE,
      priority INTEGER NOT NULL DEFAULT 0,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );

    CREATE TABLE gallery_items (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      media_id UUID NOT NULL REFERENCES media(id),
      title VARCHAR(300) NOT NULL DEFAULT '',
      caption TEXT NOT NULL DEFAULT '',
      credit TEXT NOT NULL DEFAULT '',
      display_order INTEGER NOT NULL DEFAULT 0,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );

    CREATE TABLE municipal_procedures (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      name VARCHAR(300) NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      requirements TEXT NOT NULL DEFAULT '',
      cost_label VARCHAR(120) NOT NULL DEFAULT '',
      hours_label VARCHAR(200) NOT NULL DEFAULT '',
      unit_name VARCHAR(200) NOT NULL DEFAULT '',
      duration_days INTEGER,
      links_json TEXT NOT NULL DEFAULT '[]',
      documents_json TEXT NOT NULL DEFAULT '[]',
      display_order INTEGER NOT NULL DEFAULT 0,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );

    CREATE TABLE tourism_spots (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      name VARCHAR(300) NOT NULL,
      slug VARCHAR(200) NOT NULL,
      summary TEXT NOT NULL DEFAULT '',
      location_label VARCHAR(300) NOT NULL DEFAULT '',
      distance_km VARCHAR(40),
      extra_info TEXT NOT NULL DEFAULT '',
      media_id UUID REFERENCES media(id),
      display_order INTEGER NOT NULL DEFAULT 0,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );
  CREATE UNIQUE INDEX uq_tourism_spots_slug ON tourism_spots (slug);

    CREATE TABLE transparency_items (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      title VARCHAR(300) NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      url VARCHAR(500) NOT NULL DEFAULT '',
      media_id UUID REFERENCES media(id),
      item_type VARCHAR(80) NOT NULL DEFAULT 'link',
      icon VARCHAR(40) NOT NULL DEFAULT 'document',
      display_order INTEGER NOT NULL DEFAULT 0,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );

    CREATE TABLE council_members (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      name VARCHAR(200) NOT NULL,
      role VARCHAR(200) NOT NULL DEFAULT '',
      block VARCHAR(200) NOT NULL DEFAULT '',
      commission VARCHAR(200) NOT NULL DEFAULT '',
      description TEXT NOT NULL DEFAULT '',
      photo_media_id UUID REFERENCES media(id),
      display_order INTEGER NOT NULL DEFAULT 0,
      is_active BOOLEAN NOT NULL DEFAULT TRUE,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );

    CREATE TABLE council_settings (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      president_name VARCHAR(200) NOT NULL DEFAULT '',
      session_schedule TEXT NOT NULL DEFAULT '',
      supplementary_info TEXT NOT NULL DEFAULT '',
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE TABLE site_stats (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      stat_key VARCHAR(80),
      label VARCHAR(200) NOT NULL,
      value VARCHAR(120) NOT NULL,
      unit VARCHAR(80) NOT NULL DEFAULT '',
      display_order INTEGER NOT NULL DEFAULT 0,
      is_active BOOLEAN NOT NULL DEFAULT TRUE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
  CREATE UNIQUE INDEX uq_site_stats_key ON site_stats (stat_key);

    CREATE TABLE editorial_links (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      section VARCHAR(40) NOT NULL,
      label VARCHAR(200) NOT NULL,
      href VARCHAR(500) NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      icon VARCHAR(40) NOT NULL DEFAULT '',
      display_order INTEGER NOT NULL DEFAULT 0,
      is_active BOOLEAN NOT NULL DEFAULT TRUE,
      is_published BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deleted_at TIMESTAMPTZ
    );

    CREATE TABLE contact_messages (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      name VARCHAR(200) NOT NULL,
      email VARCHAR(255) NOT NULL,
      subject VARCHAR(300) NOT NULL,
      message TEXT NOT NULL,
      client_ip VARCHAR(64),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    INSERT INTO council_settings (id, president_name, session_schedule, supplementary_info)
    VALUES ('00000000-0000-0000-0000-000000000001', '', '', '');
    """)
    for code, description in CMS_PERMISSIONS:
        op.execute(
            f"INSERT INTO permissions (code, description) VALUES ('{code}', '{description}') ON CONFLICT (code) DO NOTHING;"
        )
    for code in EDITOR_CODES:
        op.execute(f"""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r, permissions p
        WHERE r.code = 'EDITOR' AND p.code = '{code}'
        ON CONFLICT DO NOTHING;
        """)
    for code, _ in CMS_PERMISSIONS:
        op.execute(f"""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r, permissions p
        WHERE r.code = 'ADMIN' AND p.code = '{code}'
        ON CONFLICT DO NOTHING;
        """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS contact_messages;
    DROP TABLE IF EXISTS editorial_links;
    DROP TABLE IF EXISTS site_stats;
    DROP TABLE IF EXISTS council_settings;
    DROP TABLE IF EXISTS council_members;
    DROP TABLE IF EXISTS transparency_items;
    DROP TABLE IF EXISTS tourism_spots;
    DROP TABLE IF EXISTS municipal_procedures;
    DROP TABLE IF EXISTS gallery_items;
    DROP TABLE IF EXISTS public_notices;
    DROP TABLE IF EXISTS municipal_events;
    DROP TABLE IF EXISTS news_articles;
    """)