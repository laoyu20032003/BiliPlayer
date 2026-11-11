from __future__ import annotations

import os
from pathlib import Path

import pytest

from bilimgr.bili.session import SessionStore, protect, unprotect

pytestmark = pytest.mark.skipif(os.name != "nt", reason="DPAPI 仅 Windows")


def test_dpapi_roundtrip() -> None:
    payload = "SESSDATA=secret; bili_jct=csrf".encode()
    protected = protect(payload)
    assert protected != payload
    assert unprotect(protected) == payload


def test_session_store_roundtrip(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "session.bin")
    assert store.load() == {}

    cookies = {"SESSDATA": "abc", "bili_jct": "def"}
    store.save(cookies)
    assert store.path.is_file()
    assert store.load() == cookies

    store.clear()
    assert store.load() == {}
