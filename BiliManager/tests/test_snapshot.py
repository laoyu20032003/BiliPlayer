from __future__ import annotations

import json
from datetime import datetime

from bilimgr.snapshot import save_snapshot


def _config() -> dict:
    return {
        "schemaVersion": "1.0",
        "meta": {"id": "x", "name": "x", "updatedAt": "2026-11-11T00:00:00Z"},
        "library": {"root": {"id": "root", "title": "root"}},
    }


def test_snapshot_uses_same_stem_date_sequence(tmp_path) -> None:
    now = datetime(2026, 11, 11, 20, 0, 0)
    first = save_snapshot(_config(), tmp_path / "library.json", cache=tmp_path / "cache", now=now)
    second = save_snapshot(_config(), tmp_path / "library.json", cache=tmp_path / "cache", now=now)
    third = save_snapshot(_config(), tmp_path / "library.json", cache=tmp_path / "cache", now=now)

    assert first.name == "library-20261111-001.json"
    assert second.name == "library-20261111-002.json"
    assert third.name == "library-20261111-003.json"
    assert json.loads(first.read_text(encoding="utf-8"))["library"] == json.loads(
        second.read_text(encoding="utf-8")
    )["library"]


def test_snapshot_does_not_overwrite_and_keeps_source(tmp_path) -> None:
    source = tmp_path / "library.json"
    source.write_text('{"old": true}\n', encoding="utf-8")
    cache = tmp_path / "cache"
    path = save_snapshot(_config(), source, cache=cache)
    assert source.read_text(encoding="utf-8") == '{"old": true}\n'
    assert json.loads(path.read_text(encoding="utf-8"))["library"]["root"]["id"] == "root"


def test_snapshot_unsaved_uses_library_stem(tmp_path) -> None:
    now = datetime(2026, 11, 11, 20, 0, 0)
    path = save_snapshot(_config(), None, cache=tmp_path / "cache", now=now)
    assert path.name == "library-20261111-001.json"
