"""Carga idempotente de contenido demo del portal (solo si las tablas están vacías)."""
from datetime import date, datetime, timezone

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models import EditorialLink, NewsArticle, PublicNotice, SiteStat


def main() -> None:
    db = SessionLocal()
    try:
        if db.scalar(select(func.count()).select_from(NewsArticle)) == 0:
            db.add(
                NewsArticle(
                    title='Bienvenida al portal municipal',
                    slug='bienvenida-portal',
                    excerpt='El contenido editorial se administra desde Sipe Sipe Gestión.',
                    body='Este es un artículo inicial. Sustitúyalo con noticias reales desde el panel.',
                    category='Institucional',
                    author='Unidad de Comunicación',
                    published_at=date.today(),
                    is_published=True,
                )
            )
        if db.scalar(select(func.count()).select_from(PublicNotice)) == 0:
            db.add(
                PublicNotice(
                    title='Portal en línea: revise avisos oficiales aquí',
                    tag='Aviso',
                    description='Los avisos vigentes se muestran en inicio.',
                    link_url='/noticias/',
                    start_date=date.today(),
                    priority=10,
                    is_published=True,
                )
            )
        if db.scalar(select(func.count()).select_from(SiteStat)) == 0:
            defaults = [
                ('inhabitants', 'Habitantes', '41.280', '', 0),
                ('altitude', 'Altitud', '2.850', 'm s.n.m.', 1),
                ('communities', 'Comunidades', '27', '', 2),
                ('area', 'Territorio', '498', 'km²', 3),
            ]
            for key, label, value, unit, order in defaults:
                db.add(
                    SiteStat(
                        stat_key=key,
                        label=label,
                        value=value,
                        unit=unit,
                        display_order=order,
                        is_active=True,
                    )
                )
        if db.scalar(select(func.count()).select_from(EditorialLink)) == 0:
            shortcuts = [
                ('hero_shortcut', 'Trámites', '/tramites/', 'document', 0),
                ('hero_shortcut', 'Gaceta', '/gaceta/', 'building', 1),
                ('hero_shortcut', 'Concejo', '/concejo/', 'users', 2),
                ('hero_shortcut', 'Noticias', '/noticias/', 'newspaper', 3),
                ('hero_shortcut', 'Agenda', '/eventos/', 'calendar', 4),
                ('hero_shortcut', 'Turismo', '/turismo/', 'pin', 5),
            ]
            for section, label, href, icon, order in shortcuts:
                db.add(
                    EditorialLink(
                        section=section,
                        label=label,
                        href=href,
                        icon=icon,
                        display_order=order,
                        is_active=True,
                        is_published=True,
                    )
                )
        db.commit()
        print('Contenido demo del portal verificado/cargado.')
    finally:
        db.close()


if __name__ == '__main__':
    main()