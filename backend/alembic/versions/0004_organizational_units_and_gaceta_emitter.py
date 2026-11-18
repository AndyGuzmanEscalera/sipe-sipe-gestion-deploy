"""Add organizational units and gaceta emitter.

La tabla de unidades organizacionales y el emisor de la Gaceta forman una
única unidad funcional: el emisor referencia una unidad. Se aplican juntas.
"""
from alembic import op

revision = "gestion_0004"
down_revision = "gestion_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE organizational_units (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      name VARCHAR(200) NOT NULL,
      description TEXT,
      display_order INTEGER NOT NULL DEFAULT 0,
      is_active BOOLEAN NOT NULL DEFAULT TRUE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      CONSTRAINT ck_organizational_units_display_order CHECK (display_order >= 0)
    );
    CREATE UNIQUE INDEX uq_organizational_units_name ON organizational_units (name);
    CREATE INDEX ix_organizational_units_active ON organizational_units (is_active, display_order);

    ALTER TABLE gaceta_documents
      ADD COLUMN emitter_unit_id UUID REFERENCES organizational_units(id) ON DELETE SET NULL,
      ADD COLUMN emitter_label VARCHAR(200),
      ADD CONSTRAINT ck_gaceta_emitter_choice CHECK (emitter_unit_id IS NULL OR emitter_label IS NULL);
    CREATE INDEX ix_gaceta_documents_emitter_unit ON gaceta_documents (emitter_unit_id);

    INSERT INTO permissions (code, description) VALUES
      ('gestion.organizational_units.read', 'Consultar unidades organizacionales'),
      ('gestion.organizational_units.manage', 'Administrar unidades organizacionales')
    ON CONFLICT (code) DO NOTHING;

    INSERT INTO role_permissions (role_id, permission_id)
    SELECT roles.id, permissions.id
    FROM roles
    CROSS JOIN permissions
    WHERE roles.code IN ('ADMIN', 'EDITOR')
      AND permissions.code IN ('gestion.organizational_units.read', 'gestion.organizational_units.manage')
    ON CONFLICT (role_id, permission_id) DO NOTHING;
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM permissions WHERE code IN (
      'gestion.organizational_units.read', 'gestion.organizational_units.manage'
    );
    DROP INDEX IF EXISTS ix_gaceta_documents_emitter_unit;
    ALTER TABLE gaceta_documents
      DROP CONSTRAINT IF EXISTS ck_gaceta_emitter_choice,
      DROP COLUMN IF EXISTS emitter_label,
      DROP COLUMN IF EXISTS emitter_unit_id;
    DROP INDEX IF EXISTS ix_organizational_units_active;
    DROP INDEX IF EXISTS uq_organizational_units_name;
    DROP TABLE IF EXISTS organizational_units;
    """)
