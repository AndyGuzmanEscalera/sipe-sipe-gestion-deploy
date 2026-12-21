"""Validación de URLs externas seguras (https)."""
from __future__ import annotations

from urllib.parse import urlparse

_BLOCKED_SCHEMES = frozenset({'javascript', 'data', 'vbscript', 'file'})


def normalize_https_url(url: str | None) -> str | None:
    if url is None:
        return None
    raw = url.strip()
    if not raw:
        return None
    parsed = urlparse(raw)
    scheme = (parsed.scheme or '').lower()
    if scheme in _BLOCKED_SCHEMES:
        return None
    if scheme != 'https':
        return None
    if not parsed.netloc:
        return None
    return raw