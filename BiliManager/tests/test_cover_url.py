from __future__ import annotations

from bilimgr.bili.api import normalize_cover_url


def test_http_cover_is_upgraded_to_https() -> None:
    assert (
        normalize_cover_url("http://i2.hdslb.com/bfs/archive/a.jpg")
        == "https://i2.hdslb.com/bfs/archive/a.jpg"
    )


def test_https_cover_is_kept() -> None:
    url = "https://i0.hdslb.com/bfs/archive/a.jpg"
    assert normalize_cover_url(url) == url


def test_empty_cover_returns_none() -> None:
    assert normalize_cover_url("") is None
    assert normalize_cover_url(None) is None
    assert normalize_cover_url("  ") is None
