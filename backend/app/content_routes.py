"""Rutas CMS: noticias, eventos, avisos y demás contenido editorial."""
from __future__ import annotations

import json
import re
import time
import unicodedata
import uuid
from datetime import date, datetime, timezone
from typing import Any

from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.auth import require_permission
from app.common.schemas import paginate
from app.core.database import get_db
from app.dates import subtract_one_calendar_month
from app.media_helpers import media_response
from app.display_order import (
    EditorialReorderPayload,
    ReorderIdsPayload,
    assert_display_order_available,
    next_display_order,
    reorder_by_ids,
)
from app.safe_url import normalize_https_url
from app.youtube import normalize_youtube_url, youtube_embed_url
from app.models import (
    ContactMessage,
    CouncilMember,
    CouncilSettings,
    EditorialLink,
    GalleryItem,
    MunicipalEvent,
    MunicipalProcedure,
    NewsArticle,
    PublicNotice,
    SiteStat,
    TourismSpot,
    TransparencyItem,
    User,
)

_COUNCIL_SETTINGS_ID = uuid.UUID('00000000-0000-0000-0000-000000000001')
_CONTACT_BUCKETS: dict[str, list[float]] = {}
_CONTACT_WINDOW = 3600
_CONTACT_LIMIT = 5


def slugify(value: str) -> str:
    normalized = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode('ascii')
    slug = re.sub(r'[^a-zA-Z0-9]+', '-', normalized.lower()).strip('-')
    return (slug[:200] if slug else 'item')


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def _notice_active(notice: PublicNotice, today: date) -> bool:
    if notice.end_date and notice.end_date < today:
        return False
    return notice.start_date <= today


def _clean_video_url(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    try:
        return normalize_youtube_url(str(value))
    except ValueError as exc:
        raise HTTPException(422, 'URL de YouTube no válida') from exc


def _editorial_fields(body: BaseModel, *, exclude: set[str] | None = None) -> dict[str, Any]:
    data = body.model_dump(exclude=exclude or set())
    if 'video_url' in data:
        data['video_url'] = _clean_video_url(data.get('video_url'))
    return data


def _parse_json_list(raw: str) -> list:
    try:
        data = json.loads(raw or '[]')
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


# --- Pydantic payloads ---


class NewsPayload(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    slug: str | None = Field(default=None, max_length=200)
    excerpt: str = ''
    body: str = ''
    category: str | None = None
    author: str | None = None
    cover_media_id: uuid.UUID | None = None
    video_url: str | None = None
    published_at: date
    featured: bool = False
    is_published: bool = False


class EventPayload(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str = ''
    location: str = ''
    starts_at: datetime
    ends_at: datetime | None = None
    media_id: uuid.UUID | None = None
    video_url: str | None = None
    featured: bool = False
    is_published: bool = False

    @model_validator(mode='after')
    def end_not_before_start(self) -> 'EventPayload':
        if self.ends_at is not None and self.ends_at < self.starts_at:
            raise ValueError('La fecha de fin debe ser igual o posterior al inicio.')
        return self


class NoticePayload(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    tag: str = 'Aviso'
    description: str = ''
    link_url: str = ''
    cover_media_id: uuid.UUID | None = None
    video_url: str | None = None
    start_date: date
    end_date: date | None = None

    @model_validator(mode='after')
    def end_not_before_start(self) -> 'NoticePayload':
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError('La fecha de fin debe ser igual o posterior al inicio.')
        return self
    priority: int = 0
    is_published: bool = False


class GalleryPayload(BaseModel):
    media_id: uuid.UUID
    title: str = Field(default='', max_length=500)
    caption: str = Field(default='', max_length=2000)
    credit: str = Field(default='', max_length=300)
    display_order: int = Field(default=0, ge=0)
    video_url: str | None = None
    is_published: bool = False


class ProcedurePayload(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    description: str = Field(default='', max_length=10000)
    requirements: str = Field(default='', max_length=10000)
    cost_label: str = Field(default='', max_length=200)
    hours_label: str = Field(default='', max_length=200)
    unit_name: str = Field(default='', max_length=200)
    duration_days: int | None = Field(default=None, ge=0, le=9999)
    media_id: uuid.UUID | None = None
    video_url: str | None = None
    links_json: str = '[]'
    documents_json: str = '[]'
    display_order: int = Field(default=0, ge=0)
    is_published: bool = False


class TourismPayload(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    slug: str | None = Field(default=None, max_length=200)
    summary: str = Field(default='', max_length=10000)
    location_label: str = Field(default='', max_length=300)
    distance_km: str | None = Field(default=None, max_length=80)
    extra_info: str = Field(default='', max_length=5000)
    media_id: uuid.UUID | None = None
    video_url: str | None = None
    display_order: int = Field(default=0, ge=0)
    is_published: bool = False


class TransparencyPayload(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default='', max_length=5000)
    url: str = Field(default='', max_length=500)
    media_id: uuid.UUID | None = None
    item_type: str = Field(default='link', pattern=r'^(link|document|page)$')
    icon: str = Field(default='document', max_length=40)
    video_url: str | None = None
    display_order: int = Field(default=0, ge=0)
    is_published: bool = False


class CouncilMemberPayload(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    block: str = Field(default='', max_length=200)
    commission: str = Field(default='', max_length=200)
    description: str = Field(default='', max_length=5000)
    photo_media_id: uuid.UUID | None = None
    video_url: str | None = None
    display_order: int = Field(default=0, ge=0)
    is_active: bool = True
    is_published: bool = False


class CouncilSettingsPayload(BaseModel):
    president_name: str = Field(default='', max_length=200)
    session_schedule: str = Field(default='', max_length=5000)
    supplementary_info: str = Field(default='', max_length=5000)


class SiteStatPayload(BaseModel):
    stat_key: str | None = Field(default=None, max_length=80)
    label: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1, max_length=120)
    unit: str = Field(default='', max_length=80)
    display_order: int = Field(default=0, ge=0)
    is_active: bool = True


_EXTERNAL_LINK_SECTIONS = frozenset({'external', 'correspondence_query', 'services'})
_CORRESPONDENCE_QUERY_HREF = 'correspondence-query'


def _clean_editorial_href(href: str, *, section: str, open_in_new_tab: bool) -> str:
    raw = href.strip()
    if section == 'hero_shortcut' and raw.lower() in {_CORRESPONDENCE_QUERY_HREF, 'correspondence://query'}:
        return _CORRESPONDENCE_QUERY_HREF
    if raw.lower().startswith('http://') or raw.lower().startswith('https://'):
        safe = normalize_https_url(raw)
        if safe is None:
            raise HTTPException(400, 'La URL externa debe usar HTTPS y un dominio válido')
        return safe
    if section in _EXTERNAL_LINK_SECTIONS or open_in_new_tab:
        raise HTTPException(400, 'Este enlace debe ser una URL HTTPS completa')
    if raw.startswith('javascript:') or raw.startswith('data:'):
        raise HTTPException(400, 'URL no permitida')
    return raw


class EditorialLinkPayload(BaseModel):
    section: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=200)
    href: str = Field(min_length=1, max_length=500)
    description: str = ''
    icon: str = ''
    display_order: int = 0
    open_in_new_tab: bool = False
    is_active: bool = True
    is_published: bool = False


class ContactPayload(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    subject: str = Field(min_length=3, max_length=300)
    message: str = Field(min_length=10, max_length=5000)


# --- Serializers ---


def news_response(row: NewsArticle) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'title': row.title,
        'slug': row.slug,
        'excerpt': row.excerpt,
        'body': row.body,
        'category': row.category,
        'author': row.author,
        'cover': media_response(row.cover),
        'video_url': row.video_url,
        'video_embed_url': youtube_embed_url(row.video_url),
        'published_at': row.published_at.isoformat(),
        'featured': row.featured,
        'is_published': row.is_published,
    }


def event_response(row: MunicipalEvent) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'title': row.title,
        'description': row.description,
        'location': row.location,
        'starts_at': row.starts_at.isoformat(),
        'ends_at': row.ends_at.isoformat() if row.ends_at else None,
        'media': media_response(row.media),
        'video_url': row.video_url,
        'video_embed_url': youtube_embed_url(row.video_url),
        'featured': row.featured,
        'is_published': row.is_published,
    }


def notice_response(row: PublicNotice) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'title': row.title,
        'tag': row.tag,
        'description': row.description,
        'link_url': row.link_url,
        'cover': media_response(row.cover),
        'video_url': row.video_url,
        'video_embed_url': youtube_embed_url(row.video_url),
        'start_date': row.start_date.isoformat(),
        'end_date': row.end_date.isoformat() if row.end_date else None,
        'priority': row.priority,
        'is_published': row.is_published,
    }


def gallery_response(row: GalleryItem) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'title': row.title,
        'caption': row.caption,
        'credit': row.credit,
        'display_order': row.display_order,
        'video_url': row.video_url,
        'video_embed_url': youtube_embed_url(row.video_url),
        'is_published': row.is_published,
        'media': media_response(row.media),
    }


def procedure_response(row: MunicipalProcedure) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'name': row.name,
        'description': row.description,
        'requirements': row.requirements,
        'cost_label': row.cost_label,
        'hours_label': row.hours_label,
        'unit_name': row.unit_name,
        'duration_days': row.duration_days,
        'media': media_response(row.media),
        'video_url': row.video_url,
        'video_embed_url': youtube_embed_url(row.video_url),
        'links': _parse_json_list(row.links_json),
        'documents': _parse_json_list(row.documents_json),
        'display_order': row.display_order,
        'is_published': row.is_published,
    }


def tourism_response(row: TourismSpot) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'name': row.name,
        'slug': row.slug,
        'summary': row.summary,
        'location_label': row.location_label,
        'distance_km': row.distance_km,
        'extra_info': row.extra_info,
        'media': media_response(row.media),
        'video_url': row.video_url,
        'video_embed_url': youtube_embed_url(row.video_url),
        'display_order': row.display_order,
        'is_published': row.is_published,
    }


def transparency_response(row: TransparencyItem) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'title': row.title,
        'description': row.description,
        'url': row.url,
        'item_type': row.item_type,
        'icon': row.icon,
        'display_order': row.display_order,
        'video_url': row.video_url,
        'video_embed_url': youtube_embed_url(row.video_url),
        'is_published': row.is_published,
        'media': media_response(row.media),
    }


def council_member_response(row: CouncilMember) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'name': row.name,
        'role': row.role,
        'block': row.block,
        'commission': row.commission,
        'description': row.description,
        'photo': media_response(row.photo),
        'video_url': row.video_url,
        'video_embed_url': youtube_embed_url(row.video_url),
        'display_order': row.display_order,
        'is_active': row.is_active,
        'is_published': row.is_published,
    }


def stat_response(row: SiteStat) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'key': row.stat_key,
        'label': row.label,
        'value': row.value,
        'unit': row.unit,
        'display_order': row.display_order,
        'is_active': row.is_active,
    }


def link_response(row: EditorialLink) -> dict[str, Any]:
    return {
        'id': str(row.id),
        'section': row.section,
        'label': row.label,
        'href': row.href,
        'description': row.description,
        'icon': row.icon,
        'display_order': row.display_order,
        'open_in_new_tab': row.open_in_new_tab,
        'is_active': row.is_active,
        'is_published': row.is_published,
    }


def _ensure_unique_slug(db: Session, model, slug: str, row_id: uuid.UUID | None = None) -> str:
    base = slug
    counter = 2
    while True:
        query = select(model).where(model.slug == slug, model.deleted_at.is_(None))
        existing = db.scalar(query)
        if existing is None or (row_id and existing.id == row_id):
            return slug
        slug = f'{base}-{counter}'
        counter += 1


def register_content_routes(app) -> None:
    """Registra rutas públicas y de administración del CMS."""

    # ---------- Noticias ----------

    @app.get('/api/public/news')
    def public_news(
        page: int = Query(1, ge=1),
        page_size: int = Query(10, ge=1, le=50),
        featured: bool | None = None,
        db: Session = Depends(get_db),
    ):
        query = (
            select(NewsArticle)
            .options(selectinload(NewsArticle.cover))
            .where(NewsArticle.deleted_at.is_(None), NewsArticle.is_published.is_(True))
            .order_by(NewsArticle.published_at.desc(), NewsArticle.created_at.desc())
        )
        if featured is not None:
            query = query.where(NewsArticle.featured.is_(featured))
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
        return paginate([news_response(x) for x in rows], total, page, page_size)

    @app.get('/api/public/news/by-slug/{slug}')
    def public_news_by_slug(slug: str, db: Session = Depends(get_db)):
        row = db.scalar(
            select(NewsArticle)
            .options(selectinload(NewsArticle.cover))
            .where(
                NewsArticle.slug == slug,
                NewsArticle.deleted_at.is_(None),
                NewsArticle.is_published.is_(True),
            )
        )
        if row is None:
            raise HTTPException(404, 'Noticia no encontrada')
        return news_response(row)

    @app.get('/api/admin/news')
    def admin_news_list(
        user: User = Depends(require_permission('gestion.news.read')),
        db: Session = Depends(get_db),
    ):
        rows = db.scalars(
            select(NewsArticle)
            .options(selectinload(NewsArticle.cover))
            .where(NewsArticle.deleted_at.is_(None))
            .order_by(NewsArticle.published_at.desc())
        ).all()
        return [news_response(x) for x in rows]

    @app.post('/api/admin/news')
    def admin_news_create(
        body: NewsPayload,
        user: User = Depends(require_permission('gestion.news.manage')),
        db: Session = Depends(get_db),
    ):
        slug = _ensure_unique_slug(db, NewsArticle, slugify(body.slug or body.title))
        row = NewsArticle(**_editorial_fields(body, exclude={'slug'}), slug=slug)
        db.add(row)
        db.commit()
        db.refresh(row)
        return news_response(row)

    @app.put('/api/admin/news/{item_id}')
    def admin_news_update(
        item_id: uuid.UUID,
        body: NewsPayload,
        user: User = Depends(require_permission('gestion.news.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(NewsArticle, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Noticia no encontrada')
        slug = slugify(body.slug or body.title)
        row.slug = _ensure_unique_slug(db, NewsArticle, slug, row.id)
        for key, value in _editorial_fields(body, exclude={'slug'}).items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return news_response(row)

    @app.post('/api/admin/news/{item_id}/{action}')
    def admin_news_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.news.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(NewsArticle, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Noticia no encontrada')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'feature':
            row.featured = True
        elif action == 'unfeature':
            row.featured = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return news_response(row)

    # ---------- Eventos ----------

    def events_visible_from(today: date | None = None) -> date:
        return subtract_one_calendar_month(today or _utc_today())

    @app.get('/api/public/events')
    def public_events(
        page: int = Query(1, ge=1),
        page_size: int = Query(10, ge=1, le=50),
        featured: bool | None = None,
        include_past: bool = False,
        db: Session = Depends(get_db),
    ):
        cutoff = events_visible_from()
        query = (
            select(MunicipalEvent)
            .options(selectinload(MunicipalEvent.media))
            .where(MunicipalEvent.deleted_at.is_(None), MunicipalEvent.is_published.is_(True))
        )
        if not include_past:
            query = query.where(MunicipalEvent.starts_at >= datetime.combine(cutoff, datetime.min.time(), tzinfo=timezone.utc))
        if featured is not None:
            query = query.where(MunicipalEvent.featured.is_(featured))
        query = query.order_by(MunicipalEvent.starts_at.asc())
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
        return paginate([event_response(x) for x in rows], total, page, page_size)

    @app.get('/api/admin/events')
    def admin_events(user: User = Depends(require_permission('gestion.events.read')), db: Session = Depends(get_db)):
        rows = db.scalars(
            select(MunicipalEvent)
            .options(selectinload(MunicipalEvent.media))
            .where(MunicipalEvent.deleted_at.is_(None))
            .order_by(MunicipalEvent.starts_at.desc())
        ).all()
        return [event_response(x) for x in rows]

    @app.post('/api/admin/events')
    def admin_events_create(
        body: EventPayload,
        user: User = Depends(require_permission('gestion.events.manage')),
        db: Session = Depends(get_db),
    ):
        row = MunicipalEvent(**_editorial_fields(body))
        db.add(row)
        db.commit()
        db.refresh(row)
        return event_response(row)

    @app.put('/api/admin/events/{item_id}')
    def admin_events_update(
        item_id: uuid.UUID,
        body: EventPayload,
        user: User = Depends(require_permission('gestion.events.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(MunicipalEvent, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Evento no encontrado')
        for key, value in _editorial_fields(body).items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return event_response(row)

    @app.post('/api/admin/events/{item_id}/{action}')
    def admin_events_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.events.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(MunicipalEvent, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Evento no encontrado')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return event_response(row)

    # ---------- Avisos ----------

    @app.get('/api/public/notices')
    def public_notices(active_only: bool = True, db: Session = Depends(get_db)):
        today = _utc_today()
        rows = db.scalars(
            select(PublicNotice)
            .options(selectinload(PublicNotice.cover))
            .where(PublicNotice.deleted_at.is_(None), PublicNotice.is_published.is_(True))
            .order_by(PublicNotice.priority.desc(), PublicNotice.start_date.desc())
        ).all()
        items = [notice_response(x) for x in rows if not active_only or _notice_active(x, today)]
        return items

    @app.get('/api/admin/notices')
    def admin_notices(user: User = Depends(require_permission('gestion.notices.read')), db: Session = Depends(get_db)):
        rows = db.scalars(
            select(PublicNotice).where(PublicNotice.deleted_at.is_(None)).order_by(PublicNotice.start_date.desc())
        ).all()
        return [notice_response(x) for x in rows]

    @app.post('/api/admin/notices')
    def admin_notices_create(
        body: NoticePayload,
        user: User = Depends(require_permission('gestion.notices.manage')),
        db: Session = Depends(get_db),
    ):
        row = PublicNotice(**_editorial_fields(body))
        db.add(row)
        db.commit()
        db.refresh(row)
        return notice_response(row)

    @app.put('/api/admin/notices/{item_id}')
    def admin_notices_update(
        item_id: uuid.UUID,
        body: NoticePayload,
        user: User = Depends(require_permission('gestion.notices.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(PublicNotice, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Aviso no encontrado')
        for key, value in _editorial_fields(body).items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return notice_response(row)

    @app.post('/api/admin/notices/{item_id}/{action}')
    def admin_notices_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.notices.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(PublicNotice, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Aviso no encontrado')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return notice_response(row)

    # ---------- Galería ----------

    def _gallery_query(public: bool):
        query = (
            select(GalleryItem)
            .options(selectinload(GalleryItem.media))
            .where(GalleryItem.deleted_at.is_(None))
            .order_by(GalleryItem.display_order.asc(), GalleryItem.created_at.desc())
        )
        if public:
            query = query.where(GalleryItem.is_published.is_(True))
        return query

    @app.get('/api/public/gallery')
    def public_gallery(db: Session = Depends(get_db)):
        rows = db.scalars(_gallery_query(True)).all()
        return [gallery_response(x) for x in rows]

    @app.get('/api/admin/gallery')
    def admin_gallery(user: User = Depends(require_permission('gestion.gallery.read')), db: Session = Depends(get_db)):
        rows = db.scalars(_gallery_query(False)).all()
        return [gallery_response(x) for x in rows]

    @app.post('/api/admin/gallery')
    def admin_gallery_create(
        body: GalleryPayload,
        user: User = Depends(require_permission('gestion.gallery.manage')),
        db: Session = Depends(get_db),
    ):
        row = GalleryItem(**_editorial_fields(body))
        db.add(row)
        db.commit()
        db.refresh(row)
        return gallery_response(row)

    @app.put('/api/admin/gallery/{item_id}')
    def admin_gallery_update(
        item_id: uuid.UUID,
        body: GalleryPayload,
        user: User = Depends(require_permission('gestion.gallery.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(GalleryItem, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Elemento no encontrado')
        for key, value in _editorial_fields(body).items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return gallery_response(row)

    @app.post('/api/admin/gallery/{item_id}/{action}')
    def admin_gallery_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.gallery.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(GalleryItem, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Elemento no encontrado')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return gallery_response(row)

    # ---------- Trámites ----------

    def _procedure_query(public: bool):
        query = (
            select(MunicipalProcedure)
            .where(MunicipalProcedure.deleted_at.is_(None))
            .order_by(MunicipalProcedure.display_order.asc(), MunicipalProcedure.name.asc())
        )
        if public:
            query = query.where(MunicipalProcedure.is_published.is_(True))
        return query

    @app.get('/api/public/procedures')
    def public_procedures(db: Session = Depends(get_db)):
        rows = db.scalars(_procedure_query(True)).all()
        return [procedure_response(x) for x in rows]

    @app.get('/api/admin/procedures')
    def admin_procedures(user: User = Depends(require_permission('gestion.procedures.read')), db: Session = Depends(get_db)):
        rows = db.scalars(_procedure_query(False)).all()
        return [procedure_response(x) for x in rows]

    @app.post('/api/admin/procedures')
    def admin_procedures_create(
        body: ProcedurePayload,
        user: User = Depends(require_permission('gestion.procedures.manage')),
        db: Session = Depends(get_db),
    ):
        row = MunicipalProcedure(**_editorial_fields(body))
        db.add(row)
        db.commit()
        db.refresh(row)
        return procedure_response(row)

    @app.put('/api/admin/procedures/{item_id}')
    def admin_procedures_update(
        item_id: uuid.UUID,
        body: ProcedurePayload,
        user: User = Depends(require_permission('gestion.procedures.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(MunicipalProcedure, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Trámite no encontrado')
        for key, value in _editorial_fields(body).items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return procedure_response(row)

    @app.post('/api/admin/procedures/{item_id}/{action}')
    def admin_procedures_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.procedures.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(MunicipalProcedure, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Trámite no encontrado')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return procedure_response(row)

    # ---------- Turismo ----------

    @app.get('/api/public/tourism')
    def public_tourism(db: Session = Depends(get_db)):
        rows = db.scalars(
            select(TourismSpot)
            .options(selectinload(TourismSpot.media))
            .where(TourismSpot.deleted_at.is_(None), TourismSpot.is_published.is_(True))
            .order_by(TourismSpot.display_order.asc())
        ).all()
        return [tourism_response(x) for x in rows]

    @app.get('/api/admin/tourism')
    def admin_tourism(user: User = Depends(require_permission('gestion.tourism.read')), db: Session = Depends(get_db)):
        rows = db.scalars(
            select(TourismSpot)
            .options(selectinload(TourismSpot.media))
            .where(TourismSpot.deleted_at.is_(None))
            .order_by(TourismSpot.display_order.asc())
        ).all()
        return [tourism_response(x) for x in rows]

    @app.post('/api/admin/tourism')
    def admin_tourism_create(
        body: TourismPayload,
        user: User = Depends(require_permission('gestion.tourism.manage')),
        db: Session = Depends(get_db),
    ):
        slug = _ensure_unique_slug(db, TourismSpot, slugify(body.slug or body.name))
        row = TourismSpot(**_editorial_fields(body, exclude={'slug'}), slug=slug)
        db.add(row)
        db.commit()
        db.refresh(row)
        return tourism_response(row)

    @app.put('/api/admin/tourism/{item_id}')
    def admin_tourism_update(
        item_id: uuid.UUID,
        body: TourismPayload,
        user: User = Depends(require_permission('gestion.tourism.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(TourismSpot, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Lugar no encontrado')
        row.slug = _ensure_unique_slug(db, TourismSpot, slugify(body.slug or body.name), row.id)
        for key, value in _editorial_fields(body, exclude={'slug'}).items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return tourism_response(row)

    @app.post('/api/admin/tourism/{item_id}/{action}')
    def admin_tourism_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.tourism.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(TourismSpot, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Lugar no encontrado')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return tourism_response(row)

    # ---------- Transparencia ----------

    @app.get('/api/public/transparency')
    def public_transparency(db: Session = Depends(get_db)):
        rows = db.scalars(
            select(TransparencyItem)
            .options(selectinload(TransparencyItem.media))
            .where(TransparencyItem.deleted_at.is_(None), TransparencyItem.is_published.is_(True))
            .order_by(TransparencyItem.display_order.asc())
        ).all()
        return [transparency_response(x) for x in rows]

    @app.get('/api/admin/transparency')
    def admin_transparency(user: User = Depends(require_permission('gestion.transparency.read')), db: Session = Depends(get_db)):
        rows = db.scalars(
            select(TransparencyItem)
            .options(selectinload(TransparencyItem.media))
            .where(TransparencyItem.deleted_at.is_(None))
            .order_by(TransparencyItem.display_order.asc())
        ).all()
        return [transparency_response(x) for x in rows]

    @app.post('/api/admin/transparency')
    def admin_transparency_create(
        body: TransparencyPayload,
        user: User = Depends(require_permission('gestion.transparency.manage')),
        db: Session = Depends(get_db),
    ):
        row = TransparencyItem(**_editorial_fields(body))
        db.add(row)
        db.commit()
        db.refresh(row)
        return transparency_response(row)

    @app.put('/api/admin/transparency/{item_id}')
    def admin_transparency_update(
        item_id: uuid.UUID,
        body: TransparencyPayload,
        user: User = Depends(require_permission('gestion.transparency.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(TransparencyItem, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Elemento no encontrado')
        for key, value in _editorial_fields(body).items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return transparency_response(row)

    @app.post('/api/admin/transparency/{item_id}/{action}')
    def admin_transparency_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.transparency.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(TransparencyItem, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Elemento no encontrado')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return transparency_response(row)

    # ---------- Concejo ----------

    def _council_settings(db: Session) -> CouncilSettings:
        row = db.get(CouncilSettings, _COUNCIL_SETTINGS_ID)
        if row is None:
            row = CouncilSettings(id=_COUNCIL_SETTINGS_ID)
            db.add(row)
            db.commit()
            db.refresh(row)
        return row

    @app.get('/api/public/council')
    def public_council(db: Session = Depends(get_db)):
        settings = _council_settings(db)
        members = db.scalars(
            select(CouncilMember)
            .options(selectinload(CouncilMember.photo))
            .where(
                CouncilMember.deleted_at.is_(None),
                CouncilMember.is_published.is_(True),
                CouncilMember.is_active.is_(True),
            )
            .order_by(CouncilMember.display_order.asc())
        ).all()
        return {
            'president_name': settings.president_name,
            'session_schedule': settings.session_schedule,
            'supplementary_info': settings.supplementary_info,
            'members': [council_member_response(x) for x in members],
        }

    @app.get('/api/admin/council/members')
    def admin_council_members(user: User = Depends(require_permission('gestion.council.read')), db: Session = Depends(get_db)):
        rows = db.scalars(
            select(CouncilMember)
            .options(selectinload(CouncilMember.photo))
            .where(CouncilMember.deleted_at.is_(None))
            .order_by(CouncilMember.display_order.asc())
        ).all()
        return [council_member_response(x) for x in rows]

    @app.get('/api/admin/council/settings')
    def admin_council_settings(user: User = Depends(require_permission('gestion.council.read')), db: Session = Depends(get_db)):
        row = _council_settings(db)
        return {
            'president_name': row.president_name,
            'session_schedule': row.session_schedule,
            'supplementary_info': row.supplementary_info,
        }

    @app.put('/api/admin/council/settings')
    def admin_council_settings_update(
        body: CouncilSettingsPayload,
        user: User = Depends(require_permission('gestion.council.manage')),
        db: Session = Depends(get_db),
    ):
        row = _council_settings(db)
        row.president_name = body.president_name
        row.session_schedule = body.session_schedule
        row.supplementary_info = body.supplementary_info
        db.commit()
        return {
            'president_name': row.president_name,
            'session_schedule': row.session_schedule,
            'supplementary_info': row.supplementary_info,
        }

    @app.post('/api/admin/council/members')
    def admin_council_member_create(
        body: CouncilMemberPayload,
        user: User = Depends(require_permission('gestion.council.manage')),
        db: Session = Depends(get_db),
    ):
        row = CouncilMember(**_editorial_fields(body))
        db.add(row)
        db.commit()
        db.refresh(row)
        return council_member_response(row)

    @app.put('/api/admin/council/members/{item_id}')
    def admin_council_member_update(
        item_id: uuid.UUID,
        body: CouncilMemberPayload,
        user: User = Depends(require_permission('gestion.council.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(CouncilMember, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Concejal no encontrado')
        for key, value in _editorial_fields(body).items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return council_member_response(row)

    @app.post('/api/admin/council/members/{item_id}/{action}')
    def admin_council_member_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.council.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(CouncilMember, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Concejal no encontrado')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'activate':
            row.is_active = True
        elif action == 'deactivate':
            row.is_active = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return council_member_response(row)

    # ---------- Indicadores ----------

    @app.get('/api/public/site-stats')
    def public_site_stats(db: Session = Depends(get_db)):
        rows = db.scalars(
            select(SiteStat)
            .where(SiteStat.is_active.is_(True))
            .order_by(SiteStat.display_order.asc())
        ).all()
        return [stat_response(x) for x in rows]

    @app.get('/api/admin/site-stats')
    def admin_site_stats(user: User = Depends(require_permission('gestion.stats.read')), db: Session = Depends(get_db)):
        rows = db.scalars(select(SiteStat).order_by(SiteStat.display_order.asc())).all()
        return [stat_response(x) for x in rows]

    @app.post('/api/admin/site-stats')
    def admin_site_stats_create(
        body: SiteStatPayload,
        user: User = Depends(require_permission('gestion.stats.manage')),
        db: Session = Depends(get_db),
    ):
        row = SiteStat(
            stat_key=body.stat_key,
            label=body.label,
            value=body.value,
            unit=body.unit,
            display_order=body.display_order,
            is_active=body.is_active,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return stat_response(row)

    @app.put('/api/admin/site-stats/{item_id}')
    def admin_site_stats_update(
        item_id: uuid.UUID,
        body: SiteStatPayload,
        user: User = Depends(require_permission('gestion.stats.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(SiteStat, item_id)
        if row is None:
            raise HTTPException(404, 'Indicador no encontrado')
        for key, value in body.model_dump().items():
            setattr(row, key, value)
        db.commit()
        db.refresh(row)
        return stat_response(row)

    @app.post('/api/admin/site-stats/{item_id}/{action}')
    def admin_site_stats_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.stats.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(SiteStat, item_id)
        if row is None:
            raise HTTPException(404, 'Indicador no encontrado')
        if action == 'activate':
            row.is_active = True
        elif action == 'deactivate':
            row.is_active = False
        elif action == 'delete':
            db.delete(row)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return stat_response(row) if row in db else {'deleted': True}

    # ---------- Enlaces editoriales ----------

    @app.get('/api/public/editorial-links')
    def public_editorial_links(section: str | None = None, db: Session = Depends(get_db)):
        query = select(EditorialLink).where(
            EditorialLink.deleted_at.is_(None),
            EditorialLink.is_published.is_(True),
            EditorialLink.is_active.is_(True),
        )
        if section:
            query = query.where(EditorialLink.section == section)
        rows = db.scalars(query.order_by(EditorialLink.display_order.asc())).all()
        return [link_response(x) for x in rows]

    @app.get('/api/admin/editorial-links')
    def admin_editorial_links(user: User = Depends(require_permission('gestion.links.read')), db: Session = Depends(get_db)):
        rows = db.scalars(
            select(EditorialLink).where(EditorialLink.deleted_at.is_(None)).order_by(EditorialLink.section, EditorialLink.display_order)
        ).all()
        return [link_response(x) for x in rows]

    def _editorial_scope(section: str):
        return select(EditorialLink).where(EditorialLink.deleted_at.is_(None), EditorialLink.section == section)

    def _resolve_editorial_order(db: Session, *, section: str, requested: int, exclude_id: uuid.UUID | None) -> int:
        scope = _editorial_scope(section)
        order = requested
        if exclude_id is None and order <= 0:
            order = next_display_order(db, EditorialLink, scope)
        if order < 0:
            raise HTTPException(422, 'El orden debe ser un entero mayor o igual a cero.')
        assert_display_order_available(
            db,
            EditorialLink,
            order_attr='display_order',
            order_value=order,
            scope=scope,
            exclude_id=exclude_id,
        )
        return order

    @app.post('/api/admin/editorial-links')
    def admin_editorial_links_create(
        body: EditorialLinkPayload,
        user: User = Depends(require_permission('gestion.links.manage')),
        db: Session = Depends(get_db),
    ):
        data = body.model_dump()
        data['href'] = _clean_editorial_href(data['href'], section=data['section'], open_in_new_tab=data['open_in_new_tab'])
        data['display_order'] = _resolve_editorial_order(
            db, section=data['section'], requested=data['display_order'], exclude_id=None
        )
        row = EditorialLink(**data)
        db.add(row)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, 'Ya existe un enlace con la misma posición en esta sección.') from exc
        db.refresh(row)
        return link_response(row)

    @app.put('/api/admin/editorial-links/{item_id}')
    def admin_editorial_links_update(
        item_id: uuid.UUID,
        body: EditorialLinkPayload,
        user: User = Depends(require_permission('gestion.links.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(EditorialLink, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Enlace no encontrado')
        data = body.model_dump()
        data['href'] = _clean_editorial_href(data['href'], section=data['section'], open_in_new_tab=data['open_in_new_tab'])
        data['display_order'] = _resolve_editorial_order(
            db, section=data['section'], requested=data['display_order'], exclude_id=row.id
        )
        for key, value in data.items():
            setattr(row, key, value)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, 'Ya existe un enlace con la misma posición en esta sección.') from exc
        db.refresh(row)
        return link_response(row)

    @app.post('/api/admin/editorial-links/{item_id}/{action}')
    def admin_editorial_links_action(
        item_id: uuid.UUID,
        action: str,
        user: User = Depends(require_permission('gestion.links.manage')),
        db: Session = Depends(get_db),
    ):
        row = db.get(EditorialLink, item_id)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'Enlace no encontrado')
        if action == 'publish':
            row.is_published = True
        elif action == 'unpublish':
            row.is_published = False
        elif action == 'activate':
            row.is_active = True
        elif action == 'deactivate':
            row.is_active = False
        elif action == 'delete':
            row.deleted_at = datetime.now(timezone.utc)
        else:
            raise HTTPException(404, 'Acción no encontrada')
        db.commit()
        return link_response(row)

    @app.put('/api/admin/gallery/reorder')
    def admin_gallery_reorder(
        body: ReorderIdsPayload,
        user: User = Depends(require_permission('gestion.gallery.manage')),
        db: Session = Depends(get_db),
    ):
        reorder_by_ids(
            db,
            GalleryItem,
            body.ids,
            scope=select(GalleryItem).where(GalleryItem.deleted_at.is_(None), GalleryItem.id.in_(body.ids)),
        )
        return {'ok': True}

    @app.put('/api/admin/procedures/reorder')
    def admin_procedures_reorder(
        body: ReorderIdsPayload,
        user: User = Depends(require_permission('gestion.procedures.manage')),
        db: Session = Depends(get_db),
    ):
        reorder_by_ids(
            db,
            MunicipalProcedure,
            body.ids,
            scope=select(MunicipalProcedure).where(
                MunicipalProcedure.deleted_at.is_(None), MunicipalProcedure.id.in_(body.ids)
            ),
        )
        return {'ok': True}

    @app.put('/api/admin/tourism/reorder')
    def admin_tourism_reorder(
        body: ReorderIdsPayload,
        user: User = Depends(require_permission('gestion.tourism.manage')),
        db: Session = Depends(get_db),
    ):
        reorder_by_ids(
            db,
            TourismSpot,
            body.ids,
            scope=select(TourismSpot).where(TourismSpot.deleted_at.is_(None), TourismSpot.id.in_(body.ids)),
        )
        return {'ok': True}

    @app.put('/api/admin/transparency/reorder')
    def admin_transparency_reorder(
        body: ReorderIdsPayload,
        user: User = Depends(require_permission('gestion.transparency.manage')),
        db: Session = Depends(get_db),
    ):
        reorder_by_ids(
            db,
            TransparencyItem,
            body.ids,
            scope=select(TransparencyItem).where(
                TransparencyItem.deleted_at.is_(None), TransparencyItem.id.in_(body.ids)
            ),
        )
        return {'ok': True}

    @app.put('/api/admin/site-stats/reorder')
    def admin_site_stats_reorder(
        body: ReorderIdsPayload,
        user: User = Depends(require_permission('gestion.stats.manage')),
        db: Session = Depends(get_db),
    ):
        reorder_by_ids(db, SiteStat, body.ids, scope=select(SiteStat).where(SiteStat.id.in_(body.ids)))
        return {'ok': True}

    @app.put('/api/admin/council/members/reorder')
    def admin_council_members_reorder(
        body: ReorderIdsPayload,
        user: User = Depends(require_permission('gestion.council.manage')),
        db: Session = Depends(get_db),
    ):
        reorder_by_ids(
            db,
            CouncilMember,
            body.ids,
            scope=select(CouncilMember).where(CouncilMember.deleted_at.is_(None), CouncilMember.id.in_(body.ids)),
        )
        return {'ok': True}

    @app.put('/api/admin/editorial-links/reorder')
    def admin_editorial_links_reorder(
        body: EditorialReorderPayload,
        user: User = Depends(require_permission('gestion.links.manage')),
        db: Session = Depends(get_db),
    ):
        scope = (
            select(EditorialLink)
            .where(
                EditorialLink.deleted_at.is_(None),
                EditorialLink.section == body.section,
                EditorialLink.id.in_(body.ids),
            )
        )
        reorder_by_ids(db, EditorialLink, body.ids, scope=scope)
        return {'ok': True}

    # ---------- Contacto ----------

    @app.post('/api/public/contact', status_code=201)
    def public_contact(body: ContactPayload, request: Request, db: Session = Depends(get_db)):
        ip = request.client.host if request.client else 'unknown'
        now = time.time()
        bucket = [stamp for stamp in _CONTACT_BUCKETS.get(ip, []) if now - stamp < _CONTACT_WINDOW]
        if len(bucket) >= _CONTACT_LIMIT:
            raise HTTPException(429, 'Demasiados mensajes; intente más tarde')
        bucket.append(now)
        _CONTACT_BUCKETS[ip] = bucket
        row = ContactMessage(
            name=body.name.strip(),
            email=str(body.email),
            subject=body.subject.strip(),
            message=body.message.strip(),
            client_ip=ip,
        )
        db.add(row)
        db.commit()
        return {'status': 'received', 'id': str(row.id)}

    @app.get('/api/admin/contact-messages')
    def admin_contact_messages(
        user: User = Depends(require_permission('gestion.contact.read')),
        db: Session = Depends(get_db),
    ):
        rows = db.scalars(select(ContactMessage).order_by(ContactMessage.created_at.desc()).limit(200)).all()
        return [
            {
                'id': str(x.id),
                'name': x.name,
                'email': x.email,
                'subject': x.subject,
                'message': x.message,
                'client_ip': x.client_ip,
                'is_read': x.is_read,
                'read_at': x.read_at.isoformat() if x.read_at else None,
                'created_at': x.created_at.isoformat(),
            }
            for x in rows
        ]

    @app.post('/api/admin/contact-messages/{message_id}/read')
    def admin_contact_mark_read(
        message_id: uuid.UUID,
        user: User = Depends(require_permission('gestion.contact.read')),
        db: Session = Depends(get_db),
    ):
        row = db.get(ContactMessage, message_id)
        if row is None:
            raise HTTPException(404, 'Mensaje no encontrado')
        row.is_read = True
        row.read_at = datetime.now(timezone.utc)
        db.commit()
        return {'id': str(row.id), 'is_read': True, 'read_at': row.read_at.isoformat()}