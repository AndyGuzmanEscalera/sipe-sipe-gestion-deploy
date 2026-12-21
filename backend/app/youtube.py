"""Validación y URLs de embed para YouTube."""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

_ALLOWED_NETLOCS = frozenset(
    {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be', 'www.youtu.be'}
)
_VIDEO_ID_RE = re.compile(r'^[a-zA-Z0-9_-]{11}$')


def extract_youtube_video_id(url: str) -> str | None:
    parsed = urlparse(url.strip())
    if parsed.netloc.lower() not in _ALLOWED_NETLOCS:
        return None
    host = parsed.netloc.lower()
    path = parsed.path or ''
    if host.endswith('youtu.be'):
        candidate = path.lstrip('/').split('/')[0]
        return candidate if _VIDEO_ID_RE.fullmatch(candidate or '') else None
    if path.startswith('/watch'):
        values = parse_qs(parsed.query).get('v', [])
        candidate = values[0] if values else ''
        return candidate if _VIDEO_ID_RE.fullmatch(candidate) else None
    for prefix in ('/embed/', '/shorts/', '/v/'):
        if path.startswith(prefix):
            candidate = path[len(prefix) :].split('/')[0]
            return candidate if _VIDEO_ID_RE.fullmatch(candidate) else None
    return None


def normalize_youtube_url(url: str | None) -> str | None:
    if url is None:
        return None
    raw = url.strip()
    if not raw:
        return None
    video_id = extract_youtube_video_id(raw)
    if video_id is None:
        raise ValueError('URL de YouTube no válida')
    return f'https://www.youtube.com/watch?v={video_id}'


def youtube_embed_url(url: str | None) -> str | None:
    if not url:
        return None
    video_id = extract_youtube_video_id(url)
    if video_id is None:
        return None
    return f'https://www.youtube-nocookie.com/embed/{video_id}'