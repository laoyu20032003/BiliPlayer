from __future__ import annotations

import json
from pathlib import Path

import pytest

from bilimgr.document import DocumentError, LibraryDocument


def test_new_document_is_valid() -> None:
    doc = LibraryDocument.new("测试库")
    assert doc.validate() == []
    assert doc.root["id"] == "root"
    assert doc.dirty is False


def test_add_album_and_item_roundtrip(tmp_path: Path) -> None:
    doc = LibraryDocument.new()
    tech = doc.add_album("root", "科技")
    programming = doc.add_album(str(tech["id"]), "编程")
    item = doc.add_item(str(programming["id"]), {"title": "示例视频", "bvid": "BV1xx411c7mD"})
    doc.add_item("root", {"title": "根级视频", "bvid": "BV1ab411c7xY"})

    ids = doc.all_ids()
    assert len(ids) == len(set(ids)) == 5
    assert item["id"].startswith("vid_")
    assert programming["id"].startswith("alb_")

    found = doc.find(str(item["id"]))
    assert found is not None
    assert found[2] == "item"
    assert found[1]["id"] == programming["id"]

    target = tmp_path / "library.json"
    doc.save(target)
    assert not doc.dirty

    reloaded = LibraryDocument.load(target)
    assert reloaded.count_items() == 2
    assert reloaded.count_albums() == 3
    assert reloaded.validate() == []
    assert json.loads(target.read_text(encoding="utf-8"))["meta"]["updatedAt"]


def test_move_within_siblings() -> None:
    doc = LibraryDocument.new()
    first = doc.add_album("root", "第一")
    second = doc.add_album("root", "第二")
    assert doc.move(str(second["id"]), -1) is True
    assert [a["id"] for a in doc.root["albums"]] == [second["id"], first["id"]]
    assert doc.move(str(second["id"]), -1) is False


def test_remove_node_and_root_guard() -> None:
    doc = LibraryDocument.new()
    album = doc.add_album("root", "待删除")
    doc.add_item(str(album["id"]), {"title": "视频", "bvid": "BV1xx411c7mD"})
    assert doc.remove(str(album["id"])) is True
    assert doc.find(str(album["id"])) is None
    with pytest.raises(DocumentError):
        doc.remove("root")


def test_duplicate_id_rejected() -> None:
    doc = LibraryDocument.new()
    doc.add_item("root", {"id": "vid_fixed", "title": "A", "bvid": "BV1xx411c7mD"})
    with pytest.raises(DocumentError):
        doc.add_item("root", {"id": "vid_fixed", "title": "B", "bvid": "BV1ab411c7xY"})


def test_validation_reports_duplicate_node_id() -> None:
    doc = LibraryDocument.new()
    doc.add_album("root", "目录")
    doc.config["library"]["root"]["albums"][0]["items"] = [
        {"id": doc.root["albums"][0]["id"], "kind": "video", "title": "冲突", "bvid": "BV1xx411c7mD"}
    ]
    codes = {issue.code for issue in doc.validate()}
    assert "E_DUP_NODE_ID" in codes

