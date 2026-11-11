from __future__ import annotations

import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from bilimgr.commands import (  # noqa: E402
    AddAlbumCommand,
    AddItemsCommand,
    DeleteNodesCommand,
    EditNodeCommand,
    MoveNodeCommand,
)
from bilimgr.ui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def app(qapp):
    return qapp


def _window() -> MainWindow:
    return MainWindow(load_sample=True, restore_session=False)


def _close(window: MainWindow) -> None:
    window.undo_stack.setClean()
    window.close()


def test_add_album_undo_redo(app) -> None:
    window = _window()
    try:
        before = len(window.doc.root["albums"])
        window.undo_stack.push(AddAlbumCommand(window, "root", "新目录"))
        assert len(window.doc.root["albums"]) == before + 1
        album_id = window.doc.root["albums"][-1]["id"]

        window.undo_stack.undo()
        assert len(window.doc.root["albums"]) == before
        assert window.doc.find(album_id) is None

        window.undo_stack.redo()
        assert window.doc.find(album_id) is not None
    finally:
        _close(window)


def test_add_items_batch_undo(app) -> None:
    window = _window()
    try:
        album = window.doc.root["albums"][0]
        before = len(album.get("items") or [])
        window.undo_stack.push(
            AddItemsCommand(
                window,
                album["id"],
                [
                    {"title": "A", "bvid": "BV1xx411c7mD"},
                    {"title": "B", "bvid": "BV1ab411c7xY"},
                ],
                "批量添加 2 个视频",
            )
        )
        assert len(album.get("items") or []) == before + 2
        window.undo_stack.undo()
        assert len(album.get("items") or []) == before
        window.undo_stack.redo()
        assert len(album.get("items") or []) == before + 2
    finally:
        _close(window)


def test_delete_album_restores_subtree(app) -> None:
    window = _window()
    try:
        album = window.doc.root["albums"][0]
        album_id = album["id"]
        child_count = len(album.get("albums") or [])
        assert child_count > 0

        window.undo_stack.push(DeleteNodesCommand(window, [album_id]))
        assert window.doc.find(album_id) is None

        window.undo_stack.undo()
        restored = window.doc.find(album_id)
        assert restored is not None
        assert restored[0]["title"] == album["title"]
        assert len(restored[0]["albums"]) == child_count
    finally:
        _close(window)


def test_batch_delete_items_undo(app) -> None:
    window = _window()
    try:
        album = window.doc.find("alb_programming")[0]
        ids = [item["id"] for item in album["items"][:2]]
        assert len(ids) == 2

        window.undo_stack.push(DeleteNodesCommand(window, ids))
        assert all(window.doc.find(node_id) is None for node_id in ids)

        window.undo_stack.undo()
        assert all(window.doc.find(node_id) is not None for node_id in ids)
    finally:
        _close(window)


def test_move_node_undo(app) -> None:
    window = _window()
    try:
        albums = window.doc.root["albums"]
        first_id = albums[0]["id"]
        second_id = albums[1]["id"]
        window.undo_stack.push(MoveNodeCommand(window, first_id, 1))
        assert window.doc.root["albums"][0]["id"] == second_id

        window.undo_stack.undo()
        assert window.doc.root["albums"][0]["id"] == first_id
    finally:
        _close(window)


def test_edit_properties_undo(app) -> None:
    window = _window()
    try:
        node = window.doc.find("alb_tech")[0]
        before = copy.deepcopy(node)
        after = copy.deepcopy(node)
        after["title"] = "科技（改）"
        after["description"] = "新简介"

        window.undo_stack.push(
            EditNodeCommand(window, node["id"], before, after, "修改属性")
        )
        assert window.doc.find("alb_tech")[0]["title"] == "科技（改）"

        window.undo_stack.undo()
        assert window.doc.find("alb_tech")[0] == before
    finally:
        _close(window)


def test_clean_state_follows_undo_stack(app) -> None:
    window = _window()
    try:
        assert window.undo_stack.isClean()
        window.undo_stack.push(AddAlbumCommand(window, "root", "临时"))
        assert not window.undo_stack.isClean()
        window.undo_stack.undo()
        assert window.undo_stack.isClean()
    finally:
        _close(window)
