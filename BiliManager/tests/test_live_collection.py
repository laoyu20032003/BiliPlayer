from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from bilimgr.ui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def app(qapp):
    return qapp


def _result(title: str = "测试合集", count: int = 2, season_id: int = 1315379) -> dict:
    items = [
        {
            "bvid": f"BV{i:010d}"[:12],
            "aid": i,
            "title": f"视频 {i}",
            "cover": "https://example.com/cover.jpg",
            "durationSeconds": 60,
        }
        for i in range(1, count + 1)
    ]
    return {
        "kind": "collection",
        "title": title,
        "description": "合集简介",
        "cover": "https://example.com/collection.jpg",
        "mid": 385339128,
        "seasonId": season_id,
        "total": count,
        "items": items,
        "truncated": False,
    }


def test_live_collection_creates_refreshable_album(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        before = len(window.doc.root["albums"])
        window._on_live_collection_loaded(
            _result(), "root", "https://space.bilibili.com/385339128/channel/collectiondetail?sid=1315379"
        )
        assert len(window.doc.root["albums"]) == before + 1
        album = window.doc.root["albums"][-1]
        assert album["title"] == "测试合集"
        assert album["source"]["kind"] == "collection"
        assert album["source"]["seasonId"] == 1315379
        assert len(album["items"]) == 2
        assert "刷新合集" in window._context_menu_labels(album["id"])

        window._select_node(album["id"])
        tree_item = window.tree.currentItem()
        assert tree_item is not None
        assert tree_item.childCount() == 0
        assert tree_item.data(0, Qt.ItemDataRole.UserRole + 2) == "collection"
        assert window.collection_box.isHidden() is False
        assert window.collection_list.count() == 2
        assert window.preview.mode == "collection"
        assert window.preview.collection_list.count() == 2

        first_entry = window.preview.collection_list.item(0)
        window.preview.collection_list.itemClicked.emit(first_entry)
        assert window.preview.mode == "player"
        assert window.title_edit.isReadOnly() is True
        assert window.desc_edit.isReadOnly() is True
        assert window.cover_edit.isReadOnly() is True
        assert window.name_edit.isEnabled() is True

        window.name_edit.setText("我的合集名称")
        window._apply_changes()
        assert window.tree.currentItem().text(0) == "我的合集名称"
        assert window.doc.find(album["id"])[0]["title"] == "测试合集"

        window.undo_stack.undo()
        assert window.doc.find(album["id"])[0].get("displayName") is None
        window.undo_stack.undo()
        assert len(window.doc.root["albums"]) == before
        window.undo_stack.redo()
        assert len(window.doc.root["albums"]) == before + 1
    finally:
        window.undo_stack.setClean()
        window.close()


def test_adding_same_collection_refreshes_instead_of_duplicate(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._on_live_collection_loaded(_result(count=2), "root", "")
        before = len(window.doc.root["albums"])
        window._on_live_collection_loaded(_result(count=3), "root", "")
        assert len(window.doc.root["albums"]) == before
        album = window.doc.root["albums"][-1]
        assert len(album["items"]) == 3
    finally:
        window.undo_stack.setClean()
        window.close()


def test_refresh_replaces_items_and_is_undoable(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._on_live_collection_loaded(_result(count=2), "root", "")
        album = window.doc.root["albums"][-1]
        album_id = album["id"]

        first_id = album["items"][0]["id"]
        window._apply_collection_refresh(album_id, _result(title="测试合集（新）", count=3))
        refreshed = window.doc.find(album_id)[0]
        assert refreshed["title"] == "测试合集（新）"
        assert len(refreshed["items"]) == 3
        assert refreshed["items"][0]["id"] == first_id

        window.undo_stack.undo()
        restored = window.doc.find(album_id)[0]
        assert len(restored["items"]) == 2
        assert restored["title"] == "测试合集"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_flat_collection_add_expands_target(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._on_collection_loaded(_result(count=2), "alb_programming")
        current = window.tree.currentItem()
        assert current is not None
        assert current.data(0, Qt.ItemDataRole.UserRole + 1) == "item"
        parent = current.parent()
        assert parent is not None
        assert parent.isExpanded() is True
        assert parent.data(0, Qt.ItemDataRole.UserRole) == "alb_programming"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_tree_node_type_markers(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._select_node("alb_tech")
        assert window.tree.currentItem().data(0, Qt.ItemDataRole.UserRole + 2) == "album"
        window._select_node("vid_flutter_01")
        assert window.tree.currentItem().data(0, Qt.ItemDataRole.UserRole + 2) == "item"
    finally:
        window.undo_stack.setClean()
        window.close()
