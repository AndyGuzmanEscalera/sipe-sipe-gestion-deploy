"""Smoke de utilidades relacionadas con ordenamiento."""
from app.safe_url import normalize_https_url


def test_https_still_valid():
    assert normalize_https_url('https://example.com') == 'https://example.com'