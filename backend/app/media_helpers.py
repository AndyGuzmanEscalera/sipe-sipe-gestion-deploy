from datetime import datetime, timezone
from pathlib import Path
import hashlib
import re
import uuid

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.storage import get_storage_service
from app.models import Media

settings = get_settings()


def media_url(media_id: uuid.UUID | None) -> str | None:
    return f'{settings.public_base_url}/api/public/media/{media_id}' if media_id else None


def media_response(row: Media | None) -> dict | None:
    if row is None:
        return None
    return {
        'id': str(row.id),
        'original_filename': row.original_filename,
        'mime_type': row.mime_type,
        'size_bytes': row.size_bytes,
        'sha256': row.sha256,
        'kind': row.kind,
        'url': media_url(row.id),
    }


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
    if kind == 'image' and not (
        payload.startswith(b'\xff\xd8\xff')
        or payload.startswith(b'\x89PNG')
        or payload.startswith(b'RIFF')
    ):
        raise HTTPException(422, 'El archivo no contiene una imagen válida')
    name = Path(upload.filename or 'archivo').name
    safe = re.sub(r'[^A-Za-z0-9._-]+', '_', name).strip('._')[:200] or 'archivo'
    row_id = uuid.uuid4()
    extension = Path(safe).suffix.lower() or ('.pdf' if kind == 'pdf' else '.bin')
    key = f'{"gaceta" if kind == "pdf" else "media"}/{datetime.now().year}/{row_id}/{row_id}{extension}'
    get_storage_service().put(key, payload)
    row = Media(
        id=row_id,
        original_filename=safe,
        mime_type=mime,
        size_bytes=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        storage_path=key,
        kind=kind,
        uploaded_by_user_id=owner_id,
    )
    db.add(row)
    db.flush()
    return row