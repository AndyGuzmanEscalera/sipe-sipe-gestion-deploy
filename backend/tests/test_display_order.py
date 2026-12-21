"""Smoke de utilidades relacionadas con ordenamiento."""
from app.content_routes import _clean_editorial_href
from app.safe_url import normalize_https_url


def test_https_still_valid():
    assert normalize_https_url('https://example.com') == 'https://example.com'


def test_correspondence_query_href_in_hero_shortcut():
    href = _clean_editorial_href('correspondence-query', section='hero_shortcut', open_in_new_tab=True)
    assert href == 'correspondence-query'