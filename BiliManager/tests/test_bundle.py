from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from bilimgr.bundle import BundleError, export_bundle
from bilimgr.document import LibraryDocument


def _doc_with_asset(tmp_path: Path) -> LibraryDocument:
    doc = LibraryDocument.new()
    cover_dir = tmp_path / "libraries" / "test" / "covers"
    cover_dir.mkdir(parents=True)
    (cover_dir / "cover.png").write_bytes(b"fake-png-bytes")
    (cover_dir / "unused.jpg").write_bytes(b"unused-bytes")
    doc.add_album("root", "目录")
    doc.add_item(
        "root",
        {
            "title": "带封面视频",
            "bvid": "BV1xx411c7mD",
            "cover": "asset://assets/test/cover.png",
        },
    )
    return doc


def test_export_manifest_and_checksums(tmp_path: Path) -> None:
    doc = _doc_with_asset(tmp_path)
    out = tmp_path / "library.bilicfg"
    result = export_bundle(doc.config, out, root=tmp_path)

    assert result.path == out
    assert out.is_file()
    with zipfile.ZipFile(out) as archive:
        names = set(archive.namelist())
        assert names == {"manifest.json", "config.json", "assets/test/cover.png"}
        assert "assets/test/unused.jpg" not in names
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["format"] == "bilicfg"
        assert manifest["formatVersion"] == 1
        assert manifest["schemaVersion"] == "1.0"
        assert manifest["bundleVersion"] == "0.1.0"
        for entry in manifest["files"]:
            data = archive.read(entry["path"])
            assert len(data) == entry["bytes"]
            assert hashlib.sha256(data).hexdigest() == entry["sha256"]


def test_missing_asset_blocks_export(tmp_path: Path) -> None:
    doc = LibraryDocument.new()
    doc.add_item(
        "root",
        {
            "title": "缺图视频",
            "bvid": "BV1xx411c7mD",
            "cover": "asset://assets/test/missing.png",
        },
    )
    with pytest.raises(BundleError):
        export_bundle(doc.config, tmp_path / "bad.bilicfg", root=tmp_path)
