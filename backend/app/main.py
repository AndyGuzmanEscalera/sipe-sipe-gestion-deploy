from datetime import date, datetime, timezone
from pathlib import Path
import hashlib
import re
import uuid
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from starlette.responses import StreamingResponse

from app.auth import auth_response, create_access_token, ensure_permission, get_current_user, login_user, refresh_user, revoke_from_request, user_response, require_permission, set_refresh_cookie, clear_refresh_cookie
from app.core.config import get_settings
from app.core.cors import configure_cors
from app.core.database import get_db
from app.core.error_middleware import SafeErrorMiddleware
from app.core.security import clear_refresh_cookie, set_refresh_cookie
from app.core.storage import get_storage_service
from app.models import Authority, GacetaCategory, GacetaDocument, InstitutionalContent, InstitutionalValue, Mayor, Media, OrganizationalUnit, Permission, Role, SiteSetting, User
from app.common.schemas import PaginatedResponse, paginate

settings = get_settings()
app = FastAPI(title='Sipe Sipe Gestión API', version=settings.app_version)
app.add_middleware(SafeErrorMiddleware)


class PublicCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if request.url.path.startswith('/api/public/'):
            response.headers.setdefault('Cache-Control', 'public, max-age=30')
        return response


app.add_middleware(PublicCacheMiddleware)
configure_cors(app, settings)

class LoginRequest(BaseModel):
    username: str
    password: str

class SettingValues(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = ''
    shortName: str = ''
    motto: str = ''
    locationLine: str = ''
    email: str = ''
    supportEmail: str = ''
    phone: str = ''
    address: str = ''
    hours: str = ''
    copyright: str = ''
    edition: str = ''
    facebook: str = ''
    instagram: str = ''
    youtube: str = ''

class MayorPayload(BaseModel):
    name: str = Field(max_length=200)
    title: str = Field(max_length=200)
    welcome_title: str = Field(default='', max_length=300)
    message: str = ''
    photo_note: str = ''

class InstitutionalPayload(BaseModel):
    mission: str = ''
    vision: str = ''

class ValuePayload(BaseModel):
    value: str = Field(min_length=1, max_length=500)
    sort_order: int = 0
    is_active: bool = True

UnitDisplayOrder = Annotated[int, Field(ge=0, le=2_147_483_647)]


class OrganizationalUnitPayload(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: str | None = None
    display_order: UnitDisplayOrder = 0
    is_active: bool = True

class OrganizationalUnitOrderItem(BaseModel):
    id: uuid.UUID
    display_order: UnitDisplayOrder

class OrganizationalUnitReorderPayload(BaseModel):
    items: list[OrganizationalUnitOrderItem]

class AuthorityOrderItem(BaseModel):
    id: uuid.UUID
    display_order: int

class AuthorityReorderPayload(BaseModel):
    items: list[AuthorityOrderItem]

class CategoryPayload(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    sort_order: int = 0
    is_active: bool = True

class UserPayload(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=12)
    is_active: bool = True
    role_ids: list[uuid.UUID] = []

class RolePayload(BaseModel):
    code: str = Field(min_length=2, max_length=100)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    is_active: bool = True
    permission_ids: list[uuid.UUID] = []

def setting_response(db: Session) -> dict:
    values = {row.key: row.value for row in db.scalars(select(SiteSetting)).all()}
    return values

# Claves que el sitio público puede consultar. Todo lo demás queda bajo
# autenticación de administración.
PUBLIC_SETTING_KEYS = (
    'name',
    'shortName',
    'motto',
    'locationLine',
    'email',
    'phone',
    'address',
    'hours',
    'copyright',
    'edition',
    'facebook',
    'instagram',
    'youtube',
)

def public_setting_response(db: Session) -> dict:
    rows = db.scalars(select(SiteSetting).where(SiteSetting.key.in_(PUBLIC_SETTING_KEYS)))
    return {row.key: row.value for row in rows}

def media_url(media_id: uuid.UUID | None) -> str | None:
    return f'{settings.public_base_url}/api/public/media/{media_id}' if media_id else None

def media_response(row: Media | None) -> dict | None:
    if row is None:
        return None
    return {'id': str(row.id), 'original_filename': row.original_filename, 'mime_type': row.mime_type, 'size_bytes': row.size_bytes, 'sha256': row.sha256, 'kind': row.kind, 'url': media_url(row.id)}

def media_admin_response(row: Media) -> dict:
    return {
        'id': str(row.id),
        'original_filename': row.original_filename,
        'mime_type': row.mime_type,
        'size_bytes': row.size_bytes,
        'sha256': row.sha256,
        'kind': row.kind,
        'storage_path': row.storage_path,
        'url': media_url(row.id),
        'is_active': row.is_active,
        'superseded_at': row.superseded_at.isoformat() if row.superseded_at else None,
        'deleted_at': row.deleted_at.isoformat() if row.deleted_at else None,
        'created_at': row.created_at.isoformat() if row.created_at else None,
    }

def supersede_media(db: Session, row: Media | None) -> None:
    """Marca un archivo como reemplazado.

    El binario NO se borra del disco: se conserva para auditoría. El archivo
    deja de servirse públicamente porque `is_active` pasa a False.
    """
    if row is None or not row.is_active:
        return
    row.is_active = False
    row.superseded_at = datetime.now(timezone.utc)

def store_upload(upload: UploadFile, kind: str, owner_id: uuid.UUID, db: Session) -> Media:
    allowed = {'pdf': {'application/pdf'}, 'image': {'image/jpeg', 'image/png', 'image/webp'}}
    mime = (upload.content_type or '').lower()
    if mime not in allowed[kind]:
        raise HTTPException(422, f'Tipo de archivo no permitido: {mime}')
    payload = upload.file.read()
    maximum = settings.max_pdf_size_bytes if kind == 'pdf' else settings.max_image_size_bytes
    if not payload or len(payload) > maximum:
        raise HTTPException(413, 'Archivo vacío o supera el tamaño máximo')
    if kind == 'pdf' and not payload.startswith(b'%PDF-'):
        raise HTTPException(422, 'El archivo no contiene una firma PDF válida')
    if kind == 'image' and not (payload.startswith(b'\xff\xd8\xff') or payload.startswith(b'\x89PNG') or payload.startswith(b'RIFF')):
        raise HTTPException(422, 'El archivo no contiene una imagen válida')
    name = Path(upload.filename or 'archivo').name
    safe = re.sub(r'[^A-Za-z0-9._-]+', '_', name).strip('._')[:200] or 'archivo'
    row_id = uuid.uuid4()
    extension = Path(safe).suffix.lower() or ('.pdf' if kind == 'pdf' else '.bin')
    key = f'{"gaceta" if kind == "pdf" else "media"}/{datetime.now().year}/{row_id}/{row_id}{extension}'
    get_storage_service().put(key, payload)
    row = Media(id=row_id, original_filename=safe, mime_type=mime, size_bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest(), storage_path=key, kind=kind, uploaded_by_user_id=owner_id)
    db.add(row)
    db.flush()
    return row

@app.get('/health')
def health() -> dict[str, str]:
    return {'status': 'ok', 'service': settings.app_name}

@app.get('/health/database')
def health_database(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(select(func.count()).select_from(User))
    return {'status': 'ok', 'database': 'connected'}

@app.post('/api/admin/auth/login')
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user, raw = login_user(db, body.username, body.password)
    return auth_response(response, db, user, raw)

@app.post('/api/admin/auth/refresh')
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(settings.cookie_name)
    if not raw:
        raise HTTPException(401, 'Sesión inválida')
    user, new_raw = refresh_user(db, raw)
    token, expires = create_access_token(user.id)
    set_refresh_cookie(response, new_raw)
    return {'access_token': token, 'expires_in': expires}

@app.post('/api/admin/auth/logout', status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    revoke_from_request(db, request)
    clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response

@app.get('/api/admin/auth/me')
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_response(db, user)

@app.get('/api/public/site-settings')
def public_settings(db: Session = Depends(get_db)):
    return public_setting_response(db)

@app.get('/api/admin/site-settings')
def admin_settings(user: User = Depends(require_permission('gestion.settings.read')), db: Session = Depends(get_db)):
    return setting_response(db)

@app.put('/api/admin/site-settings')
def update_settings(body: SettingValues, user: User = Depends(require_permission('gestion.settings.manage')), db: Session = Depends(get_db)):
    for key, value in body.model_dump().items():
        row = db.get(SiteSetting, key)
        if row is None:
            db.add(SiteSetting(key=key, value=value, updated_by_user_id=user.id))
        else:
            row.value, row.updated_by_user_id = value, user.id
    db.commit()
    return setting_response(db)

def mayor_response(row: Mayor | None) -> dict | None:
    if row is None:
        return None
    return {'id': str(row.id), 'name': row.name, 'title': row.title, 'welcome_title': row.welcome_title, 'message': row.message, 'photo_note': row.photo_note, 'photo': media_response(row.photo), 'is_active': row.is_active}

@app.get('/api/public/mayor')
def public_mayor(db: Session = Depends(get_db)):
    return mayor_response(db.scalar(select(Mayor).where(Mayor.is_active.is_(True)).order_by(Mayor.updated_at.desc())))

@app.get('/api/admin/mayor')
def admin_mayor(user: User = Depends(require_permission('gestion.mayor.read')), db: Session = Depends(get_db)):
    return mayor_response(db.scalar(select(Mayor).order_by(Mayor.updated_at.desc())))

@app.post('/api/admin/mayor')
def create_mayor(name: str = Form(''), title: str = Form(''), welcome_title: str = Form(''), message: str = Form(''), photo_note: str = Form(''), photo: UploadFile | None = File(default=None), user: User = Depends(require_permission('gestion.mayor.manage')), db: Session = Depends(get_db)):
    row = Mayor(name=name, title=title, welcome_title=welcome_title, message=message, photo_note=photo_note)
    if photo:
        row.photo = store_upload(photo, 'image', user.id, db)
    db.query(Mayor).update({Mayor.is_active: False})
    db.add(row)
    db.commit()
    db.refresh(row)
    return mayor_response(row)

@app.put('/api/admin/mayor/{mayor_id}')
def update_mayor(mayor_id: uuid.UUID, name: str = Form(''), title: str = Form(''), welcome_title: str = Form(''), message: str = Form(''), photo_note: str = Form(''), photo: UploadFile | None = File(default=None), user: User = Depends(require_permission('gestion.mayor.manage')), db: Session = Depends(get_db)):
    row = db.get(Mayor, mayor_id)
    if row is None:
        raise HTTPException(404, 'Alcalde no encontrado')
    row.name, row.title, row.welcome_title, row.message, row.photo_note = name, title, welcome_title, message, photo_note
    if photo:
        previous_photo = row.photo
        row.photo = store_upload(photo, 'image', user.id, db)
        supersede_media(db, previous_photo)
    row.is_active = True
    db.query(Mayor).filter(Mayor.id != row.id).update({Mayor.is_active: False})
    db.commit()
    db.refresh(row)
    return mayor_response(row)

@app.get('/api/public/institutional')
def public_institutional(db: Session = Depends(get_db)):
    row = db.scalar(select(InstitutionalContent).order_by(InstitutionalContent.created_at))
    values = db.scalars(select(InstitutionalValue).where(InstitutionalValue.is_active.is_(True)).order_by(InstitutionalValue.sort_order, InstitutionalValue.created_at)).all()
    return {'mission': row.mission if row else '', 'vision': row.vision if row else '', 'values': [{'id': str(x.id), 'value': x.value, 'sort_order': x.sort_order} for x in values]}

@app.get('/api/admin/institutional')
def admin_institutional(user: User = Depends(require_permission('gestion.institutional.read')), db: Session = Depends(get_db)):
    return public_institutional(db)

@app.put('/api/admin/institutional')
def update_institutional(body: InstitutionalPayload, user: User = Depends(require_permission('gestion.institutional.manage')), db: Session = Depends(get_db)):
    row = db.scalar(select(InstitutionalContent).order_by(InstitutionalContent.created_at))
    if row is None:
        row = InstitutionalContent()
        db.add(row)
    row.mission, row.vision, row.updated_by_user_id = body.mission, body.vision, user.id
    db.commit()
    return public_institutional(db)

@app.get('/api/admin/institutional/values')
def list_values(user: User = Depends(require_permission('gestion.institutional.read')), db: Session = Depends(get_db)):
    rows = db.scalars(select(InstitutionalValue).order_by(InstitutionalValue.sort_order, InstitutionalValue.created_at)).all()
    return [{'id': str(x.id), 'value': x.value, 'sort_order': x.sort_order, 'is_active': x.is_active} for x in rows]

@app.post('/api/admin/institutional/values')
def create_value(body: ValuePayload, user: User = Depends(require_permission('gestion.institutional.manage')), db: Session = Depends(get_db)):
    row = InstitutionalValue(**body.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return {'id': str(row.id), **body.model_dump()}

@app.put('/api/admin/institutional/values/{value_id}')
def update_value(value_id: uuid.UUID, body: ValuePayload, user: User = Depends(require_permission('gestion.institutional.manage')), db: Session = Depends(get_db)):
    row = db.get(InstitutionalValue, value_id)
    if row is None: raise HTTPException(404, 'Valor no encontrado')
    for key, value in body.model_dump().items(): setattr(row, key, value)
    db.commit(); return {'id': str(row.id), **body.model_dump()}

@app.post('/api/admin/institutional/values/{value_id}/deactivate')
def deactivate_value(value_id: uuid.UUID, user: User = Depends(require_permission('gestion.institutional.manage')), db: Session = Depends(get_db)):
    row = db.get(InstitutionalValue, value_id)
    if row is None: raise HTTPException(404, 'Valor no encontrado')
    row.is_active = False; db.commit(); return {'id': str(row.id), 'is_active': False}

def organizational_unit_response(row: OrganizationalUnit) -> dict:
    return {
        'id': str(row.id),
        'name': row.name,
        'description': row.description,
        'display_order': row.display_order,
        'is_active': row.is_active,
    }

@app.get('/api/public/organizational-units')
def public_organizational_units(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(OrganizationalUnit)
        .where(OrganizationalUnit.is_active.is_(True))
        .order_by(OrganizationalUnit.display_order, OrganizationalUnit.created_at, OrganizationalUnit.id)
    ).all()
    return [organizational_unit_response(x) for x in rows]

@app.get('/api/admin/organizational-units')
def admin_organizational_units(user: User = Depends(require_permission('gestion.organizational_units.read')), db: Session = Depends(get_db)):
    rows = db.scalars(select(OrganizationalUnit).order_by(OrganizationalUnit.display_order, OrganizationalUnit.created_at, OrganizationalUnit.id)).all()
    return [organizational_unit_response(x) for x in rows]

@app.post('/api/admin/organizational-units')
def create_organizational_unit(
    body: OrganizationalUnitPayload,
    user: User = Depends(require_permission('gestion.organizational_units.manage')),
    db: Session = Depends(get_db),
):
    row = OrganizationalUnit(**body.model_dump())
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, 'La unidad organizacional ya existe') from exc
    db.refresh(row)
    return organizational_unit_response(row)

@app.put('/api/admin/organizational-units/reorder')
def reorder_organizational_units(
    body: OrganizationalUnitReorderPayload,
    user: User = Depends(require_permission('gestion.organizational_units.manage')),
    db: Session = Depends(get_db),
):
    order_by_id = {item.id: item.display_order for item in body.items}
    if len(order_by_id) != len(body.items):
        raise HTTPException(422, 'La lista contiene unidades duplicadas')
    units = db.scalars(select(OrganizationalUnit).where(OrganizationalUnit.id.in_(order_by_id))).all()
    if len(units) != len(order_by_id):
        raise HTTPException(404, 'Unidad organizacional no encontrada')
    for unit in units:
        unit.display_order = order_by_id[unit.id]
    db.commit()
    rows = db.scalars(select(OrganizationalUnit).order_by(OrganizationalUnit.display_order, OrganizationalUnit.created_at, OrganizationalUnit.id)).all()
    return [organizational_unit_response(x) for x in rows]

@app.put('/api/admin/organizational-units/{unit_id}')
def update_organizational_unit(
    unit_id: uuid.UUID,
    body: OrganizationalUnitPayload,
    user: User = Depends(require_permission('gestion.organizational_units.manage')),
    db: Session = Depends(get_db),
):
    row = db.get(OrganizationalUnit, unit_id)
    if row is None:
        raise HTTPException(404, 'Unidad organizacional no encontrada')
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, 'La unidad organizacional ya existe') from exc
    db.refresh(row)
    return organizational_unit_response(row)

def set_organizational_unit_active(db: Session, unit_id: uuid.UUID, active: bool) -> dict:
    row = db.get(OrganizationalUnit, unit_id)
    if row is None:
        raise HTTPException(404, 'Unidad organizacional no encontrada')
    row.is_active = active
    db.commit()
    return organizational_unit_response(row)


@app.post('/api/admin/organizational-units/{unit_id}/activate')
def activate_organizational_unit(
    unit_id: uuid.UUID,
    user: User = Depends(require_permission('gestion.organizational_units.manage')),
    db: Session = Depends(get_db),
):
    return set_organizational_unit_active(db, unit_id, True)


@app.post('/api/admin/organizational-units/{unit_id}/deactivate')
def deactivate_organizational_unit(
    unit_id: uuid.UUID,
    user: User = Depends(require_permission('gestion.organizational_units.manage')),
    db: Session = Depends(get_db),
):
    return set_organizational_unit_active(db, unit_id, False)


def authority_response(row: Authority) -> dict:
    return {
        'id': str(row.id),
        'name': row.name,
        'professional_title': row.professional_title,
        'position': row.position,
        'description': row.description,
        'display_order': row.display_order,
        'is_active': row.is_active,
        'is_published': row.is_published,
        'photo': media_response(row.photo),
    }

@app.get('/api/public/authorities')
def public_authorities(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Authority)
        .where(Authority.is_active.is_(True), Authority.is_published.is_(True))
        .order_by(Authority.display_order, Authority.created_at)
    ).all()
    return [authority_response(x) for x in rows]

@app.get('/api/admin/authorities')
def admin_authorities(user: User = Depends(require_permission('gestion.authorities.read')), db: Session = Depends(get_db)):
    rows = db.scalars(select(Authority).order_by(Authority.display_order, Authority.created_at)).all()
    return [authority_response(x) for x in rows]

@app.post('/api/admin/authorities')
def create_authority(
    name: str = Form(''),
    professional_title: str = Form(''),
    position: str = Form(''),
    description: str = Form(''),
    display_order: int = Form(0),
    is_published: bool = Form(False),
    photo: UploadFile | None = File(default=None),
    user: User = Depends(require_permission('gestion.authorities.manage')),
    db: Session = Depends(get_db),
):
    row = Authority(
        name=name,
        professional_title=professional_title,
        position=position,
        description=description,
        display_order=display_order,
        is_published=is_published,
    )
    if photo:
        row.photo = store_upload(photo, 'image', user.id, db)
    db.add(row)
    db.commit()
    db.refresh(row)
    return authority_response(row)

@app.put('/api/admin/authorities/reorder')
def reorder_authorities(
    body: AuthorityReorderPayload,
    user: User = Depends(require_permission('gestion.authorities.manage')),
    db: Session = Depends(get_db),
):
    for item in body.items:
        row = db.get(Authority, item.id)
        if row is not None:
            row.display_order = item.display_order
    db.commit()
    rows = db.scalars(select(Authority).order_by(Authority.display_order, Authority.created_at)).all()
    return [authority_response(x) for x in rows]

@app.put('/api/admin/authorities/{authority_id}')
def update_authority(
    authority_id: uuid.UUID,
    name: str = Form(''),
    professional_title: str = Form(''),
    position: str = Form(''),
    description: str = Form(''),
    display_order: int = Form(0),
    is_published: bool = Form(False),
    photo: UploadFile | None = File(default=None),
    user: User = Depends(require_permission('gestion.authorities.manage')),
    db: Session = Depends(get_db),
):
    row = db.get(Authority, authority_id)
    if row is None:
        raise HTTPException(404, 'Autoridad no encontrada')
    row.name, row.professional_title, row.position = name, professional_title, position
    row.description, row.display_order, row.is_published = description, display_order, is_published
    if photo:
        previous_photo = row.photo
        row.photo = store_upload(photo, 'image', user.id, db)
        supersede_media(db, previous_photo)
    db.commit()
    db.refresh(row)
    return authority_response(row)

@app.post('/api/admin/authorities/{authority_id}/{action}')
def toggle_authority(
    authority_id: uuid.UUID,
    action: str,
    user: User = Depends(require_permission('gestion.authorities.manage')),
    db: Session = Depends(get_db),
):
    if action not in {'activate', 'deactivate', 'publish', 'unpublish'}:
        raise HTTPException(404, 'Acción no encontrada')
    row = db.get(Authority, authority_id)
    if row is None:
        raise HTTPException(404, 'Autoridad no encontrada')
    if action in {'activate', 'deactivate'}:
        row.is_active = action == 'activate'
    else:
        row.is_published = action == 'publish'
    db.commit()
    return authority_response(row)

def category_response(row: GacetaCategory) -> dict:
    return {'id': str(row.id), 'name': row.name, 'description': row.description, 'sort_order': row.sort_order, 'is_active': row.is_active}

@app.get('/api/admin/gaceta/categories')
def categories(user: User = Depends(require_permission('gestion.gaceta.read')), db: Session = Depends(get_db)):
    return [category_response(x) for x in db.scalars(select(GacetaCategory).order_by(GacetaCategory.sort_order, GacetaCategory.name)).all()]

@app.post('/api/admin/gaceta/categories')
def create_category(body: CategoryPayload, user: User = Depends(require_permission('gestion.gaceta.manage')), db: Session = Depends(get_db)):
    row = GacetaCategory(**body.model_dump()); db.add(row)
    try: db.commit()
    except Exception as exc: db.rollback(); raise HTTPException(409, 'La categoría ya existe') from exc
    db.refresh(row); return category_response(row)

@app.put('/api/admin/gaceta/categories/{category_id}')
def update_category(category_id: uuid.UUID, body: CategoryPayload, user: User = Depends(require_permission('gestion.gaceta.manage')), db: Session = Depends(get_db)):
    row = db.get(GacetaCategory, category_id)
    if row is None: raise HTTPException(404, 'Categoría no encontrada')
    for key, value in body.model_dump().items(): setattr(row, key, value)
    db.commit(); return category_response(row)

@app.post('/api/admin/gaceta/categories/{category_id}/{action}')
def toggle_category(category_id: uuid.UUID, action: str, user: User = Depends(require_permission('gestion.gaceta.manage')), db: Session = Depends(get_db)):
    if action not in {'activate', 'deactivate'}: raise HTTPException(404, 'Acción no encontrada')
    row = db.get(GacetaCategory, category_id)
    if row is None: raise HTTPException(404, 'Categoría no encontrada')
    row.is_active = action == 'activate'; db.commit(); return category_response(row)

def emitter_response(row: GacetaDocument) -> dict | None:
    if row.emitter_unit is not None:
        return {'unit_id': str(row.emitter_unit.id), 'name': row.emitter_unit.name}
    if row.emitter_label:
        return {'unit_id': None, 'name': row.emitter_label}
    return None

def document_response(row: GacetaDocument) -> dict:
    return {'id': str(row.id), 'category_id': str(row.category_id), 'category': category_response(row.category), 'number': row.number, 'title': row.title, 'description': row.description, 'published_at': row.published_at.isoformat(), 'is_published': row.is_published, 'emitter': emitter_response(row), 'pdf': media_response(row.pdf)}

def document_query(db: Session, public: bool = False, q: str | None = None, category_id: uuid.UUID | None = None):
    query = select(GacetaDocument).options(selectinload(GacetaDocument.emitter_unit)).where(GacetaDocument.deleted_at.is_(None))
    if public: query = query.where(GacetaDocument.is_published.is_(True))
    if q: query = query.where((GacetaDocument.title.ilike(f'%{q}%')) | (GacetaDocument.number.ilike(f'%{q}%')))
    if category_id: query = query.where(GacetaDocument.category_id == category_id)
    return query.order_by(GacetaDocument.published_at.desc(), GacetaDocument.created_at.desc())

@app.get('/api/public/gaceta')
def public_gaceta(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100), q: str | None = None, category: uuid.UUID | None = None, db: Session = Depends(get_db)):
    query = document_query(db, True, q, category)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return paginate([document_response(x) for x in rows], total, page, page_size)

@app.get('/api/public/gaceta/{document_id}')
def public_gaceta_detail(document_id: uuid.UUID, db: Session = Depends(get_db)):
    row = db.scalar(document_query(db, True).where(GacetaDocument.id == document_id))
    if row is None: raise HTTPException(404, 'Documento no encontrado')
    return document_response(row)

@app.get('/api/admin/gaceta')
def admin_gaceta(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100), q: str | None = None, category: uuid.UUID | None = None, user: User = Depends(require_permission('gestion.gaceta.read')), db: Session = Depends(get_db)):
    query = document_query(db, False, q, category)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return paginate([document_response(x) for x in rows], total, page, page_size)

@app.get('/api/admin/gaceta/{document_id}')
def admin_gaceta_detail(document_id: uuid.UUID, user: User = Depends(require_permission('gestion.gaceta.read')), db: Session = Depends(get_db)):
    row = db.scalar(document_query(db).where(GacetaDocument.id == document_id))
    if row is None: raise HTTPException(404, 'Documento no encontrado')
    return document_response(row)

def _parse_optional_uuid(value: str | None, label: str) -> uuid.UUID | None:
    """Acepta un identificador opcional enviado como texto.

    Los clientes web envían cadenas vacías cuando el campo no se usa; un
    valor vacío equivale a "sin referencia", no a un error de validación.
    """
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise HTTPException(422, f'{label} no es válida') from exc

def save_document(
    *,
    db: Session,
    user: User,
    category_id: uuid.UUID,
    number: str,
    title: str,
    description: str | None,
    published_at: date,
    published: bool,
    pdf: UploadFile | None,
    emitter_unit_id: uuid.UUID | None = None,
    emitter_label: str | None = None,
    clear_emitter: bool = False,
    row: GacetaDocument | None = None,
) -> GacetaDocument:
    category = db.get(GacetaCategory, category_id)
    if category is None:
        raise HTTPException(422, 'Categoría inexistente')
    # Regla de categoría inactiva:
    #  - Documento nuevo: solo se admiten categorías activas.
    #  - Documento existente: se puede conservar su categoría aunque esté inactiva.
    #  - Documento existente: cambiar a otra categoría exige que la nueva esté activa.
    if row is None:
        if not category.is_active:
            raise HTTPException(422, 'La categoría está inactiva; reactívela o elige otra')
    elif category.id != row.category_id and not category.is_active:
        raise HTTPException(422, 'La categoría está inactiva; reactívela o elige otra')
    clean_label = (emitter_label or '').strip() or None
    if (emitter_unit_id and clean_label) or (clear_emitter and (emitter_unit_id or clean_label)):
        raise HTTPException(422, 'Indique una unidad o un emisor en texto libre')
    if clean_label and len(clean_label) > 200:
        raise HTTPException(422, 'El emisor en texto no puede superar 200 caracteres')
    if emitter_unit_id is not None and (row is None or row.emitter_unit_id != emitter_unit_id):
        unit = db.get(OrganizationalUnit, emitter_unit_id)
        if unit is None or not unit.is_active:
            raise HTTPException(422, 'Seleccione una unidad organizacional activa')
    if row is None:
        if pdf is None: raise HTTPException(422, 'El PDF es obligatorio')
        row = GacetaDocument(
            category_id=category_id,
            number=number.strip(),
            title=title.strip(),
            description=description,
            published_at=published_at,
            is_published=published,
            created_by_user_id=user.id,
            emitter_unit_id=emitter_unit_id,
            emitter_label=clean_label,
            pdf=store_upload(pdf, 'pdf', user.id, db),
        )
        db.add(row)
    else:
        row.category_id, row.number, row.title, row.description, row.published_at, row.is_published = category_id, number.strip(), title.strip(), description, published_at, published
        if clear_emitter or emitter_unit_id is not None or emitter_label is not None:
            row.emitter_unit_id, row.emitter_label = emitter_unit_id, clean_label
        if pdf:
            previous_pdf = row.pdf
            row.pdf = store_upload(pdf, 'pdf', user.id, db)
            supersede_media(db, previous_pdf)
    db.commit(); db.refresh(row); return row

@app.post('/api/admin/gaceta')
def create_document(
    category_id: uuid.UUID = Form(...),
    number: str = Form(...),
    title: str = Form(...),
    description: str | None = Form(None),
    published_at: date = Form(...),
    is_published: bool = Form(False),
    emitter_unit_id: str | None = Form(None),
    emitter_label: str | None = Form(None),
    pdf: UploadFile = File(...),
    user: User = Depends(require_permission('gestion.gaceta.manage')),
    db: Session = Depends(get_db),
):
    return document_response(save_document(
        db=db,
        user=user,
        category_id=category_id,
        number=number,
        title=title,
        description=description,
        published_at=published_at,
        published=is_published,
        emitter_unit_id=_parse_optional_uuid(emitter_unit_id, 'La unidad organizacional emisora'),
        emitter_label=emitter_label,
        pdf=pdf,
    ))

@app.put('/api/admin/gaceta/{document_id}')
def update_document(
    document_id: uuid.UUID,
    category_id: uuid.UUID = Form(...),
    number: str = Form(...),
    title: str = Form(...),
    description: str | None = Form(None),
    published_at: date = Form(...),
    is_published: bool = Form(False),
    emitter_unit_id: str | None = Form(None),
    emitter_label: str | None = Form(None),
    clear_emitter: bool = Form(False),
    pdf: UploadFile | None = File(None),
    user: User = Depends(require_permission('gestion.gaceta.manage')),
    db: Session = Depends(get_db),
):
    row = db.scalar(document_query(db).where(GacetaDocument.id == document_id))
    if row is None: raise HTTPException(404, 'Documento no encontrado')
    return document_response(save_document(
        db=db,
        user=user,
        category_id=category_id,
        number=number,
        title=title,
        description=description,
        published_at=published_at,
        published=is_published,
        emitter_unit_id=_parse_optional_uuid(emitter_unit_id, 'La unidad organizacional emisora'),
        emitter_label=emitter_label,
        pdf=pdf,
        clear_emitter=clear_emitter,
        row=row,
    ))

@app.delete('/api/admin/gaceta/{document_id}')
def delete_document(document_id: uuid.UUID, user: User = Depends(require_permission('gestion.gaceta.manage')), db: Session = Depends(get_db)):
    row = db.scalar(document_query(db).where(GacetaDocument.id == document_id))
    if row is None: raise HTTPException(404, 'Documento no encontrado')
    row.deleted_at = datetime.now(timezone.utc); row.is_published = False; db.commit(); return {'id': str(row.id), 'deleted': True}

@app.post('/api/admin/gaceta/{document_id}/{action}')
def publish_document(document_id: uuid.UUID, action: str, user: User = Depends(require_permission('gestion.gaceta.publish')), db: Session = Depends(get_db)):
    if action not in {'publish', 'unpublish'}: raise HTTPException(404, 'Acción no encontrada')
    row = db.scalar(document_query(db).where(GacetaDocument.id == document_id))
    if row is None: raise HTTPException(404, 'Documento no encontrado')
    row.is_published = action == 'publish'; db.commit(); return document_response(row)

def stream_media(media_id: uuid.UUID, db: Session):
    row = db.scalar(select(Media).where(Media.id == media_id, Media.is_active.is_(True)))
    if row is None: raise HTTPException(404, 'Archivo no encontrado')
    try: payload = get_storage_service().read(row.storage_path)
    except FileNotFoundError: raise HTTPException(404, 'Archivo no encontrado en storage')
    return Response(content=payload, media_type=row.mime_type, headers={'Content-Disposition': f'inline; filename="{row.original_filename}"'})

@app.get('/api/public/media/{media_id}')
def public_media(media_id: uuid.UUID, db: Session = Depends(get_db)):
    return stream_media(media_id, db)

@app.get('/api/admin/media')
def admin_media(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    kind: str | None = None,
    q: str | None = None,
    is_active: bool | None = None,
    user: User = Depends(require_permission('gestion.media.read')),
    db: Session = Depends(get_db),
):
    query = select(Media)
    if kind:
        query = query.where(Media.kind == kind)
    if q:
        query = query.where(Media.original_filename.ilike(f'%{q}%'))
    if is_active is not None:
        query = query.where(Media.is_active.is_(is_active))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(Media.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return paginate([media_admin_response(x) for x in rows], total, page, page_size)

@app.get('/api/admin/media/{media_id}')
def admin_media_detail(
    media_id: uuid.UUID,
    user: User = Depends(require_permission('gestion.media.read')),
    db: Session = Depends(get_db),
):
    row = db.get(Media, media_id)
    if row is None:
        raise HTTPException(404, 'Archivo no encontrado')
    return media_admin_response(row)

@app.post('/api/admin/media')
def admin_media_upload(
    file: UploadFile = File(...),
    kind: str = Form('image'),
    user: User = Depends(require_permission('gestion.media.upload')),
    db: Session = Depends(get_db),
):
    if kind not in {'image', 'pdf'}:
        raise HTTPException(422, 'Tipo de archivo inválido; use image o pdf')
    row = store_upload(file, kind, user.id, db)
    db.commit()
    db.refresh(row)
    return media_admin_response(row)

@app.delete('/api/admin/media/{media_id}')
def admin_media_deactivate(
    media_id: uuid.UUID,
    user: User = Depends(require_permission('gestion.media.manage')),
    db: Session = Depends(get_db),
):
    """Baja lógica de un archivo.

    Nunca se borra el binario del disco: la auditoría municipal requiere
    conservar el histórico. Si el archivo está en uso por un documento de
    Gaceta activo o por el alcalde vigente, se rechaza la operación.
    """
    row = db.get(Media, media_id)
    if row is None:
        raise HTTPException(404, 'Archivo no encontrado')
    if not row.is_active:
        return media_admin_response(row)
    document = db.scalar(
        select(GacetaDocument).where(
            GacetaDocument.pdf_media_id == media_id,
            GacetaDocument.deleted_at.is_(None),
        )
    )
    if document is not None:
        raise HTTPException(409, 'El archivo está asociado a un documento de Gaceta vigente')
    mayor = db.scalar(
        select(Mayor).where(
            Mayor.photo_media_id == media_id,
            Mayor.is_active.is_(True),
        )
    )
    if mayor is not None:
        raise HTTPException(409, 'El archivo está asociado al alcalde vigente')
    authority = db.scalar(
        select(Authority).where(
            Authority.photo_media_id == media_id,
            Authority.is_active.is_(True),
        )
    )
    if authority is not None:
        raise HTTPException(409, 'El archivo está asociado a una autoridad vigente')
    row.is_active = False
    row.deleted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return media_admin_response(row)

@app.get('/api/public/gaceta/{document_id}/pdf')
def public_pdf(document_id: uuid.UUID, db: Session = Depends(get_db)):
    row = db.scalar(document_query(db, True).where(GacetaDocument.id == document_id))
    if row is None: raise HTTPException(404, 'Documento no encontrado')
    return stream_media(row.pdf_media_id, db)

@app.get('/api/admin/users')
def list_users(user: User = Depends(require_permission('gestion.users.read')), db: Session = Depends(get_db)):
    return [user_response(db, x) for x in db.scalars(select(User).order_by(User.username)).all()]

@app.post('/api/admin/users')
def create_user(body: UserPayload, user: User = Depends(require_permission('gestion.users.manage')), db: Session = Depends(get_db)):
    from app.core.security import hash_password
    if not body.password: raise HTTPException(422, 'La contraseña es obligatoria')
    if db.scalar(select(User).where(User.username == body.username.strip().lower())): raise HTTPException(409, 'Usuario ya existente')
    # Asignar roles exige el permiso dedicado, igual que en Correspondencia.
    if body.role_ids:
        ensure_permission(db, user, 'gestion.roles.assign')
    row = User(username=body.username.strip().lower(), email=str(body.email) if body.email else None, password_hash=hash_password(body.password), is_active=body.is_active)
    for role_id in body.role_ids:
        role = db.get(Role, role_id)
        if role: row.roles.append(role)
    db.add(row); db.commit(); db.refresh(row); return user_response(db, row)

@app.put('/api/admin/users/{user_id}')
def update_user(user_id: uuid.UUID, body: UserPayload, user: User = Depends(require_permission('gestion.users.manage')), db: Session = Depends(get_db)):
    from app.core.security import hash_password
    row = db.get(User, user_id)
    if row is None:
        raise HTTPException(404, 'Usuario no encontrado')
    row.email, row.is_active = (str(body.email) if body.email else None), body.is_active
    if body.password:
        row.password_hash = hash_password(body.password)
    # 'role_ids' omitido no significa lista vacía: solo se reasigna si viene explícito
    # y el conjunto cambia realmente.
    if 'role_ids' in body.model_fields_set:
        requested = set(body.role_ids)
        current = {role.id for role in row.roles}
        if requested != current:
            ensure_permission(db, user, 'gestion.roles.assign')
        row.roles = [role for role in (db.get(Role, role_id) for role_id in body.role_ids) if role]
    db.commit(); db.refresh(row)
    return user_response(db, row)

@app.post('/api/admin/users/{user_id}/{action}')
def toggle_user(user_id: uuid.UUID, action: str, user: User = Depends(require_permission('gestion.users.manage')), db: Session = Depends(get_db)):
    if action not in {'activate', 'deactivate'}:
        raise HTTPException(404, 'Acción no encontrada')
    row = db.get(User, user_id)
    if row is None:
        raise HTTPException(404, 'Usuario no encontrado')
    row.is_active = action == 'activate'
    db.commit()
    return user_response(db, row)

@app.get('/api/admin/roles')
def list_roles(user: User = Depends(require_permission('gestion.roles.read')), db: Session = Depends(get_db)):
    return [{'id': str(x.id), 'code': x.code, 'name': x.name, 'description': x.description, 'is_active': x.is_active, 'permission_ids': [str(p.id) for p in x.permissions]} for x in db.scalars(select(Role).order_by(Role.code)).all()]

@app.get('/api/admin/permissions')
def list_permissions(user: User = Depends(require_permission('gestion.roles.read')), db: Session = Depends(get_db)):
    return [{'id': str(x.id), 'code': x.code, 'description': x.description} for x in db.scalars(select(Permission).order_by(Permission.code)).all()]

@app.post('/api/admin/roles')
def create_role(body: RolePayload, user: User = Depends(require_permission('gestion.roles.manage')), db: Session = Depends(get_db)):
    row = Role(code=body.code.strip(), name=body.name.strip(), description=body.description, is_active=body.is_active, permissions=[x for x in (db.get(Permission, item) for item in body.permission_ids) if x])
    db.add(row); db.commit(); db.refresh(row); return {'id': str(row.id), 'code': row.code, 'name': row.name, 'description': row.description, 'is_active': row.is_active, 'permission_ids': [str(x.id) for x in row.permissions]}

@app.put('/api/admin/roles/{role_id}')
def update_role(role_id: uuid.UUID, body: RolePayload, user: User = Depends(require_permission('gestion.roles.manage')), db: Session = Depends(get_db)):
    row = db.get(Role, role_id)
    if row is None:
        raise HTTPException(404, 'Rol no encontrado')
    row.code, row.name, row.description, row.is_active = body.code.strip(), body.name.strip(), body.description, body.is_active
    row.permissions = [x for x in (db.get(Permission, item) for item in body.permission_ids) if x]
    db.commit(); db.refresh(row)
    return {'id': str(row.id), 'code': row.code, 'name': row.name, 'description': row.description, 'is_active': row.is_active, 'permission_ids': [str(x.id) for x in row.permissions]}
