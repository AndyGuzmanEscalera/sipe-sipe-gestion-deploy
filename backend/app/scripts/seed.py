from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import OrganizationalUnit, Permission, Role, RolePermission

PERMISSIONS = [
    'gestion.settings.read', 'gestion.settings.manage', 'gestion.mayor.read', 'gestion.mayor.manage',
    'gestion.institutional.read', 'gestion.institutional.manage',
    'gestion.authorities.read', 'gestion.authorities.manage',
    'gestion.organizational_units.read', 'gestion.organizational_units.manage',
    'gestion.gaceta.read', 'gestion.gaceta.manage',
    'gestion.gaceta.publish', 'gestion.media.read', 'gestion.media.upload', 'gestion.media.manage',
    'gestion.news.read', 'gestion.news.manage',
    'gestion.events.read', 'gestion.events.manage',
    'gestion.notices.read', 'gestion.notices.manage',
    'gestion.gallery.read', 'gestion.gallery.manage',
    'gestion.procedures.read', 'gestion.procedures.manage',
    'gestion.tourism.read', 'gestion.tourism.manage',
    'gestion.transparency.read', 'gestion.transparency.manage',
    'gestion.council.read', 'gestion.council.manage',
    'gestion.stats.read', 'gestion.stats.manage',
    'gestion.links.read', 'gestion.links.manage',
    'gestion.contact.read',
    'gestion.users.read', 'gestion.users.manage', 'gestion.roles.read', 'gestion.roles.manage', 'gestion.roles.assign',
]
EDITOR = {
    'gestion.settings.read', 'gestion.mayor.read', 'gestion.institutional.read',
    'gestion.authorities.read', 'gestion.authorities.manage',
    'gestion.organizational_units.read', 'gestion.organizational_units.manage',
    'gestion.gaceta.read', 'gestion.gaceta.manage', 'gestion.gaceta.publish',
    'gestion.media.read', 'gestion.media.upload',
    'gestion.news.read', 'gestion.news.manage',
    'gestion.events.read', 'gestion.events.manage',
    'gestion.notices.read', 'gestion.notices.manage',
    'gestion.gallery.read', 'gestion.gallery.manage',
    'gestion.procedures.read', 'gestion.procedures.manage',
    'gestion.tourism.read', 'gestion.tourism.manage',
    'gestion.transparency.read', 'gestion.transparency.manage',
    'gestion.council.read', 'gestion.council.manage',
    'gestion.stats.read', 'gestion.stats.manage',
    'gestion.links.read', 'gestion.links.manage',
}

# Catálogo de unidades organizacionales del municipio.
#
# Procedencia: era el fixture `organizationalUnits` del sitio público
# (src/data/institucional.ts del repositorio website_sipe_sipe), eliminado al
# migrar esa sección a la API pública. Es también el catálogo de emisores
# disponibles para los documentos de Gaceta.
#
# La carga es idempotente: no duplica registros ni sobrescribe los cambios
# hechos desde el panel. Sólo crea las unidades que faltan.
ORGANIZATIONAL_UNIT_CATALOG = [
    'Alcaldía',
    'Concejo Municipal',
    'Secretaría de Gobierno',
    'Secretaría de Hacienda',
    'Secretaría de Obras Públicas',
    'Secretaría de Desarrollo Humano',
    'Secretaría de Desarrollo Económico',
    'Unidad de Comunicación',
    'Unidad de Sistemas e Informática',
]

def _seed_organizational_units(db) -> int:
    existing = {row.name for row in db.scalars(select(OrganizationalUnit)).all()}
    created = 0
    for index, name in enumerate(ORGANIZATIONAL_UNIT_CATALOG):
        if name in existing:
            continue
        db.add(OrganizationalUnit(
            name=name,
            description=None,
            display_order=index,
            is_active=True,
        ))
        created += 1
    return created

def main() -> None:
    db = SessionLocal()
    try:
        permissions = {}
        for code in PERMISSIONS:
            item = db.scalar(select(Permission).where(Permission.code == code))
            if item is None:
                item = Permission(code=code, description=code)
                db.add(item)
            permissions[code] = item
        db.flush()
        for code, name in [('ADMIN', 'Administrador'), ('EDITOR', 'Editor')]:
            role = db.scalar(select(Role).where(Role.code == code))
            if role is None:
                role = Role(code=code, name=name, description=f'Rol {name}')
                db.add(role)
            role.permissions = list(permissions.values()) if code == 'ADMIN' else [permissions[p] for p in EDITOR]
        units = _seed_organizational_units(db)
        db.commit()
        from app.scripts.seed_portal_content import main as seed_portal_content

        seed_portal_content()
        print('Permisos y roles iniciales creados/actualizados.')
        print(f'Unidades organizacionales: {units} creadas.')
    finally:
        db.close()

if __name__ == '__main__':
    main()
