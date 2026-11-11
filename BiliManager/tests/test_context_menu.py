from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from unittest.mock import patch  # noqa: E402

from PyQt6.QtWidgets import QApplication, QDialogButtonBox, QInputDialog  # noqa: E402

from bilimgr.ui.add_content_dialog import AddContentDialog  # noqa: E402
from bilimgr.ui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def app(qapp):
    return qapp


def test_context_menu_labels_by_node_type(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        assert window._context_menu_labels("root") == [
            "添加目录…",
            "增加单个视频…",
            "增加单个合集…",
            "从合集中添加多个视频…",
        ]
        assert window._context_menu_labels("alb_tech") == [
            "添加目录…",
            "增加单个视频…",
            "增加单个合集…",
            "从合集中添加多个视频…",
            "删除",
        ]
        assert window._context_menu_labels("vid_flutter_01") == ["删除"]
        assert window._context_menu_labels("missing") == []
    finally:
        window.undo_stack.setClean()
        window.close()


def test_add_content_dialog_requires_input(app) -> None:
    dialog = AddContentDialog()
    ok_button = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_button.isEnabled() is False

    dialog.url_edit.setText("https://www.bilibili.com/video/BV1xx411c7mD")
    assert ok_button.isEnabled() is True
    assert dialog.value() == "https://www.bilibili.com/video/BV1xx411c7mD"

    dialog.url_edit.setText(
        "https://space.bilibili.com/385339128/channel/collectiondetail?sid=1315379"
    )
    assert ok_button.isEnabled() is False
    assert "合集" in dialog.type_label.text()

    dialog.url_edit.setText("https://example.com/not-bilibili")
    assert ok_button.isEnabled() is False
    assert "无法识别" in dialog.type_label.text()

    dialog.url_edit.clear()
    assert ok_button.isEnabled() is False
    dialog.close()


def test_collection_dialog_requires_collection(app) -> None:
    dialog = AddContentDialog(mode="collection_live")
    ok_button = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)

    dialog.url_edit.setText("https://www.bilibili.com/video/BV1HtJe6DEyF")
    assert ok_button.isEnabled() is False
    assert "需要合集" in dialog.type_label.text()

    dialog.url_edit.setText(
        "https://space.bilibili.com/385339128/channel/collectiondetail?sid=1315379"
    )
    assert ok_button.isEnabled() is True
    assert "合集" in dialog.type_label.text()
    dialog.close()


def test_add_album_to_context_target(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        tech = window.doc.find("alb_tech")[0]
        before = len(tech["albums"])
        with patch.object(QInputDialog, "getText", return_value=("右键新建目录", True)):
            window._add_album_to("alb_tech")
        tech = window.doc.find("alb_tech")[0]
        assert len(tech["albums"]) == before + 1
        assert tech["albums"][-1]["title"] == "右键新建目录"

        window.undo_stack.undo()
        assert len(window.doc.find("alb_tech")[0]["albums"]) == before
    finally:
        window.undo_stack.setClean()
        window.close()


def test_flat_collection_dialog_requires_collection(app) -> None:
    dialog = AddContentDialog(mode="collection_flat")
    ok_button = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
    dialog.url_edit.setText("https://www.bilibili.com/video/BV1HtJe6DEyF")
    assert ok_button.isEnabled() is False
    assert "需要合集" in dialog.type_label.text()

    dialog.url_edit.setText(
        "https://space.bilibili.com/385339128/lists/903347?type=season"
    )
    assert ok_button.isEnabled() is True
    assert "平铺" in dialog.type_label.text()
    dialog.close()
