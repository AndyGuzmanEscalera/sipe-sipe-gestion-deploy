import uuid
from datetime import date, datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text, BigInteger
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = 'users'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    roles: Mapped[list['Role']] = relationship(secondary='user_roles', back_populates='users')

class Role(Base):
    __tablename__ = 'roles'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    users: Mapped[list[User]] = relationship(secondary='user_roles', back_populates='roles')
    permissions: Mapped[list['Permission']] = relationship(secondary='role_permissions', back_populates='roles')

class Permission(Base):
    __tablename__ = 'permissions'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(150), unique=True)
    description: Mapped[str] = mapped_column(Text)
    roles: Mapped[list[Role]] = relationship(secondary='role_permissions', back_populates='permissions')

class UserRole(Base):
    __tablename__ = 'user_roles'
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('roles.id', ondelete='CASCADE'), primary_key=True)

class RolePermission(Base):
    __tablename__ = 'role_permissions'
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('roles.id', ondelete='CASCADE'), primary_key=True)
    permission_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('permissions.id', ondelete='CASCADE'), primary_key=True)

class AuthSession(Base):
    __tablename__ = 'auth_sessions'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

class SiteSetting(Base):
    __tablename__ = 'site_settings'
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default='')
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

class InstitutionalContent(Base):
    __tablename__ = 'institutional_content'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    mission: Mapped[str] = mapped_column(Text, default='')
    vision: Mapped[str] = mapped_column(Text, default='')
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

class InstitutionalValue(Base):
    __tablename__ = 'institutional_values'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    value: Mapped[str] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

class Media(Base):
    __tablename__ = 'media'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(Text, unique=True)
    kind: Mapped[str] = mapped_column(String(30))
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Marca el archivo como reemplazado por una versión posterior.
    # El binario se conserva en disco para auditoría; solo deja de servirse.
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Baja lógica solicitada por un administrador.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class Mayor(Base):
    __tablename__ = 'mayors'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), default='')
    title: Mapped[str] = mapped_column(String(200), default='')
    welcome_title: Mapped[str] = mapped_column(String(300), default='')
    message: Mapped[str] = mapped_column(Text, default='')
    photo_media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    photo_note: Mapped[str] = mapped_column(Text, default='')
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    photo: Mapped[Media | None] = relationship()

class Authority(Base):
    __tablename__ = 'authorities'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), default='')
    professional_title: Mapped[str] = mapped_column(String(200), default='')
    position: Mapped[str] = mapped_column(String(200), default='')
    description: Mapped[str] = mapped_column(Text, default='')
    photo_media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    photo: Mapped[Media | None] = relationship()

class GacetaCategory(Base):
    __tablename__ = 'gaceta_categories'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

class OrganizationalUnit(Base):
    """Unidad organizacional del municipio.

    Es el catálogo de emisores de los documentos de Gaceta y la estructura
    institucional que muestra la página pública.
    """
    __tablename__ = 'organizational_units'
    __table_args__ = (
        CheckConstraint('display_order >= 0', name='ck_organizational_units_display_order'),
        Index('uq_organizational_units_name', 'name', unique=True),
        Index('ix_organizational_units_active', 'is_active', 'display_order'),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

class GacetaDocument(Base):
    __tablename__ = 'gaceta_documents'
    __table_args__ = (
        CheckConstraint('emitter_unit_id IS NULL OR emitter_label IS NULL', name='ck_gaceta_emitter_choice'),
        Index('ix_gaceta_documents_emitter_unit', 'emitter_unit_id'),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('gaceta_categories.id'))
    number: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[date] = mapped_column(Date)
    pdf_media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('media.id'))
    # Emisor del documento. Normalmente es una unidad organizacional; el texto
    # libre cubre emisores excepcionales que aún no están catalogados.
    # No son obligatorios: puede haber uno u otro, o ninguno.
    emitter_unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('organizational_units.id', ondelete='SET NULL'))
    emitter_label: Mapped[str | None] = mapped_column(String(200))
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    category: Mapped[GacetaCategory] = relationship()
    pdf: Mapped[Media] = relationship(foreign_keys=[pdf_media_id])
    emitter_unit: Mapped[OrganizationalUnit | None] = relationship()


class NewsArticle(Base):
    __tablename__ = 'news_articles'
    __table_args__ = (Index('uq_news_articles_slug', 'slug', unique=True),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500))
    slug: Mapped[str] = mapped_column(String(200))
    excerpt: Mapped[str] = mapped_column(Text, default='')
    body: Mapped[str] = mapped_column(Text, default='')
    category: Mapped[str | None] = mapped_column(String(120))
    author: Mapped[str | None] = mapped_column(String(200))
    cover_media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    video_url: Mapped[str | None] = mapped_column(String(500))
    published_at: Mapped[date] = mapped_column(Date)
    featured: Mapped[bool] = mapped_column(Boolean, default=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cover: Mapped[Media | None] = relationship()


class MunicipalEvent(Base):
    __tablename__ = 'municipal_events'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text, default='')
    location: Mapped[str] = mapped_column(String(300), default='')
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    video_url: Mapped[str | None] = mapped_column(String(500))
    featured: Mapped[bool] = mapped_column(Boolean, default=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    media: Mapped[Media | None] = relationship()


class PublicNotice(Base):
    __tablename__ = 'public_notices'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500))
    tag: Mapped[str] = mapped_column(String(80), default='Aviso')
    description: Mapped[str] = mapped_column(Text, default='')
    link_url: Mapped[str] = mapped_column(String(500), default='')
    cover_media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    video_url: Mapped[str | None] = mapped_column(String(500))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cover: Mapped[Media | None] = relationship(foreign_keys=[cover_media_id])


class GalleryItem(Base):
    __tablename__ = 'gallery_items'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('media.id'))
    title: Mapped[str] = mapped_column(String(300), default='')
    caption: Mapped[str] = mapped_column(Text, default='')
    credit: Mapped[str] = mapped_column(Text, default='')
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    video_url: Mapped[str | None] = mapped_column(String(500))
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    media: Mapped[Media] = relationship()


class MunicipalProcedure(Base):
    __tablename__ = 'municipal_procedures'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default='')
    requirements: Mapped[str] = mapped_column(Text, default='')
    cost_label: Mapped[str] = mapped_column(String(120), default='')
    hours_label: Mapped[str] = mapped_column(String(200), default='')
    unit_name: Mapped[str] = mapped_column(String(200), default='')
    duration_days: Mapped[int | None] = mapped_column(Integer)
    media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    video_url: Mapped[str | None] = mapped_column(String(500))
    links_json: Mapped[str] = mapped_column(Text, default='[]')
    documents_json: Mapped[str] = mapped_column(Text, default='[]')
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    media: Mapped[Media | None] = relationship()


class TourismSpot(Base):
    __tablename__ = 'tourism_spots'
    __table_args__ = (Index('uq_tourism_spots_slug', 'slug', unique=True),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(300))
    slug: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text, default='')
    location_label: Mapped[str] = mapped_column(String(300), default='')
    distance_km: Mapped[str | None] = mapped_column(String(40))
    extra_info: Mapped[str] = mapped_column(Text, default='')
    media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    video_url: Mapped[str | None] = mapped_column(String(500))
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    media: Mapped[Media | None] = relationship()


class TransparencyItem(Base):
    __tablename__ = 'transparency_items'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default='')
    url: Mapped[str] = mapped_column(String(500), default='')
    media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    item_type: Mapped[str] = mapped_column(String(80), default='link')
    icon: Mapped[str] = mapped_column(String(40), default='document')
    video_url: Mapped[str | None] = mapped_column(String(500))
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    media: Mapped[Media | None] = relationship()


class CouncilMember(Base):
    __tablename__ = 'council_members'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200), default='')
    block: Mapped[str] = mapped_column(String(200), default='')
    commission: Mapped[str] = mapped_column(String(200), default='')
    description: Mapped[str] = mapped_column(Text, default='')
    photo_media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('media.id'))
    video_url: Mapped[str | None] = mapped_column(String(500))
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    photo: Mapped[Media | None] = relationship()


class CouncilSettings(Base):
    __tablename__ = 'council_settings'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    president_name: Mapped[str] = mapped_column(String(200), default='')
    session_schedule: Mapped[str] = mapped_column(Text, default='')
    supplementary_info: Mapped[str] = mapped_column(Text, default='')
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)


class SiteStat(Base):
    __tablename__ = 'site_stats'
    __table_args__ = (Index('uq_site_stats_key', 'stat_key', unique=True),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    stat_key: Mapped[str | None] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(200))
    value: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(80), default='')
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)


class EditorialLink(Base):
    __tablename__ = 'editorial_links'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    section: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(200))
    href: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text, default='')
    icon: Mapped[str] = mapped_column(String(40), default='')
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    open_in_new_tab: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContactMessage(Base):
    __tablename__ = 'contact_messages'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(300))
    message: Mapped[str] = mapped_column(Text)
    client_ip: Mapped[str | None] = mapped_column(String(64))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
