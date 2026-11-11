from __future__ import annotations

import pytest
from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDropEvent

from bilimgr.ui.drop_urls import extract_drop_url

VIDEO = "https://www.bilibili.com/video/BV1HtJe6DEyF?spm_id_from=333.1007"


def test_extract_from_uri_list() -> None:
    mime = QMimeData()
    mime.setUrls([QUrl(VIDEO)])
    assert extract_drop_url(mime) == VIDEO


def test_extract_from_plain_text_with_title() -> None:
    mime = QMimeData()
    mime.setData("text/plain", f"【标题】 视频 - 哔哩哔哩\n{VIDEO}".encode("utf-8"))
    assert extract_drop_url(mime) == VIDEO


def test_extract_from_html_anchor() -> None:
    mime = QMimeData()
    mime.setData(
        "text/html",
        f'<a href="{VIDEO.replace("&", "&amp;")}">视频</a>'.encode("utf-8"),
    )
    assert extract_drop_url(mime) == VIDEO


def test_extract_raw_bvid() -> None:
    mime = QMimeData()
    mime.setData("text/plain", b"BV1HtJe6DEyF")
    assert extract_drop_url(mime) == "BV1HtJe6DEyF"


def test_ignore_non_bilibili() -> None:
    mime = QMimeData()
    mime.setData("text/plain", b"https://example.com/video/1")
    assert extract_drop_url(mime) is None


def test_drop_handler_adds_video_to_target(qapp, monkeypatch) -> None:
    from bilimgr.ui.main_window import MainWindow

    window = MainWindow(load_sample=True, restore_session=False)
    try:
        before = len(window.doc.find("alb_programming")[0]["items"])

        def fake_run(_fn, on_ok, _on_error):
            on_ok(
                {
                    "bvid": "BV1HtJe6DEyF",
                    "aid": 1,
                    "title": "拖入视频",
                    "durationSeconds": 120,
                    "cid": 100,
                }
            )

        monkeypatch.setattr(window, "_run_task", fake_run)
        window._on_tree_url_dropped(VIDEO, "alb_programming")
        assert len(window.doc.find("alb_programming")[0]["items"]) == before + 1
        assert window.doc.find("alb_programming")[0]["items"][-1]["bvid"] == "BV1HtJe6DEyF"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_tree_accepts_external_drag_and_drop(qapp, monkeypatch) -> None:
    from PyQt6.QtWidgets import QTreeWidgetItemIterator

    from bilimgr.ui.main_window import MainWindow

    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window.show()
        qapp.processEvents()
        iterator = QTreeWidgetItemIterator(window.tree)
        target = None
        while iterator.value() is not None:
            if iterator.value().data(0, Qt.ItemDataRole.UserRole) == "alb_programming":
                target = iterator.value()
                break
            iterator += 1
        assert target is not None
        pos = window.tree.visualItemRect(target).center()
        mime = QMimeData()
        mime.setUrls([QUrl(VIDEO)])
        enter = QDragEnterEvent(
            pos,
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        window.tree.dragEnterEvent(enter)
        assert enter.isAccepted() is True

        def fake_run(_fn, on_ok, _on_error):
            on_ok({"bvid": "BV1HtJe6DEyF", "aid": 1, "title": "拖入视频", "durationSeconds": 120})

        monkeypatch.setattr(window, "_run_task", fake_run)
        drop = QDropEvent(
            QPointF(pos),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        window.tree.dropEvent(drop)
        assert window.doc.find("alb_programming")[0]["items"][-1]["bvid"] == "BV1HtJe6DEyF"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_extract_windows_native_url_and_utf16() -> None:
    fmt = 'application/x-qt-windows-mime;value="UniformResourceLocatorW"'
    mime = QMimeData()
    mime.setData(fmt, VIDEO.encode("utf-16-le"))
    assert extract_drop_url(mime) == VIDEO

    mime2 = QMimeData()
    mime2.setData("text/plain", VIDEO.encode("utf-16-le"))
    assert extract_drop_url(mime2) == VIDEO


def test_drop_collection_adds_single_collection_node(qapp, monkeypatch) -> None:
    from bilimgr.ui.main_window import MainWindow

    window = MainWindow(load_sample=True, restore_session=False)
    try:
        before = len(window.doc.find("alb_tech")[0]["albums"])
        result = {
            "kind": "collection",
            "title": "拖入合集",
            "mid": 666971647,
            "seasonId": 6442634,
            "cover": "",
            "items": [
                {"bvid": "BV1HtJe6DEyF", "aid": 1, "title": "视频 1", "durationSeconds": 60},
                {"bvid": "BV1AdWu6FEL5", "aid": 2, "title": "视频 2", "durationSeconds": 90},
            ],
        }

        def fake_run(_fn, on_ok, _on_error):
            on_ok(result)

        monkeypatch.setattr(window, "_run_task", fake_run)
        window._on_tree_url_dropped(
            "https://space.bilibili.com/666971647/lists/6442634?type=season",
            "alb_tech",
        )
        children = window.doc.find("alb_tech")[0]["albums"]
        assert len(children) == before + 1
        assert children[-1]["source"]["seasonId"] == 6442634
        assert len(children[-1]["items"]) == 2
    finally:
        window.undo_stack.setClean()
        window.close()


def test_tree_rejects_video_and_blank_drop_targets(qapp) -> None:
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QTreeWidgetItemIterator

    from bilimgr.ui.main_window import MainWindow

    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window.show()
        qapp.processEvents()
        items = {}
        iterator = QTreeWidgetItemIterator(window.tree)
        while iterator.value() is not None:
            item = iterator.value()
            node_id = item.data(0, Qt.ItemDataRole.UserRole)
            if node_id in {"alb_programming", "vid_flutter_01"}:
                items[node_id] = item
            iterator += 1

        album_pos = window.tree.visualItemRect(items["alb_programming"]).center()
        video_pos = window.tree.visualItemRect(items["vid_flutter_01"]).center()
        assert window.tree._album_at(album_pos) == "alb_programming"
        assert window.tree._album_at(video_pos) == "alb_programming"
        assert window.tree._album_at(QPoint(-1, -1)) is None
    finally:
        window.undo_stack.setClean()
        window.close()


def test_payload_accepts_any_drag_data_but_parses_lazily() -> None:
    from bilimgr.ui.drop_urls import has_drop_payload

    opaque = QMimeData()
    opaque.setData('application/x-qt-windows-mime;value="DragContext"', b"x")
    assert has_drop_payload(opaque) is True

    text = QMimeData()
    text.setData("text/plain", VIDEO.encode("utf-8"))
    assert has_drop_payload(text) is True
