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
            "添加本地视频…",
            "选择用户视频…",
            "增加单个合集…",
            "增加用户视频…",
            "从合集中添加多个子项…",
            "检查可用性",
            "重新统计视频数",
            "展开所有子目录",
            "收起所有子目录",
        ]
        assert window._context_menu_labels("alb_tech") == [
            "添加目录…",
            "增加单个视频…",
            "添加本地视频…",
            "选择用户视频…",
            "增加单个合集…",
            "增加用户视频…",
            "从合集中添加多个子项…",
            "检查可用性",
            "排序",
            "展开所有子目录",
            "收起所有子目录",
            "设为连接…",
            "设为圆形封面",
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


def test_sort_children_sorts_albums_then_items(app) -> None:
    from bilimgr.ui.main_window import _natural_sort_key

    # 自然排序键：数字按数值、中文按拼音
    assert sorted(["第10集", "第2集", "第1集"], key=_natural_sort_key) == [
        "第1集",
        "第2集",
        "第10集",
    ]
    assert sorted(["陈奕迅", "安室奈美惠", "贝多芬"], key=_natural_sort_key) == [
        "安室奈美惠",
        "贝多芬",
        "陈奕迅",
    ]

    window = MainWindow(load_sample=True, restore_session=False)
    try:
        tech = window.doc.find("alb_tech")[0]
        tech["albums"] = [
            window.doc.make_album("陈奕迅"),
            window.doc.make_album("安室奈美惠"),
        ]
        tech["items"] = [
            window.doc.make_item({"title": "第10集"}),
            window.doc.make_item({"title": "第2集"}),
        ]

        window._sort_children("alb_tech")

        tech = window.doc.find("alb_tech")[0]
        assert [a["title"] for a in tech["albums"]] == ["安室奈美惠", "陈奕迅"]
        assert [i["title"] for i in tech["items"]] == ["第2集", "第10集"]
        # 目录仍在文件之前（albums 列表排在 items 列表之前）
        assert [a["title"] for a in tech["albums"]] == ["安室奈美惠", "陈奕迅"]
    finally:
        window.undo_stack.setClean()
        window.close()


def test_set_circular_cover_flag(app) -> None:
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QTreeWidgetItemIterator

    window = MainWindow(load_sample=True, restore_session=False)
    try:
        tech = window.doc.find("alb_tech")[0]
        assert "circularCover" not in tech

        iterator = QTreeWidgetItemIterator(window.tree)
        while iterator.value() is not None:
            item = iterator.value()
            if item.data(0, Qt.ItemDataRole.UserRole) == "alb_tech":
                item.setSelected(True)
                window.tree.setCurrentItem(item)
                break
            iterator += 1

        window._set_circular_cover(True)
        tech = window.doc.find("alb_tech")[0]
        assert tech.get("circularCover") is True

        window._set_circular_cover(False)
        tech = window.doc.find("alb_tech")[0]
        assert "circularCover" not in tech
    finally:
        window.undo_stack.setClean()
        window.close()


def test_parse_user_mid() -> None:
    from bilimgr.ui.user_videos_dialog import UserVideosDialog

    assert UserVideosDialog._parse_mid("https://space.bilibili.com/354325143") == 354325143
    assert (
        UserVideosDialog._parse_mid("https://space.bilibili.com/354325143/upload/video")
        == 354325143
    )
    assert UserVideosDialog._parse_mid("354325143") == 354325143
    assert UserVideosDialog._parse_mid("https://www.bilibili.com/video/BV1xx411c7mD") is None
    assert UserVideosDialog._parse_mid("") is None


def test_import_collection_with_tabs(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        result = {
            "title": "测试合集",
            "total": 2,
            "sections": [
                {
                    "title": "TabA",
                    "episodes": [
                        {"bvid": "BV1xx411c7mD", "title": "视频A", "durationSeconds": 100}
                    ],
                },
                {
                    "title": "TabB",
                    "episodes": [
                        {"bvid": "BV1xx411c7mE", "title": "视频B", "durationSeconds": 200}
                    ],
                },
            ],
        }
        window._import_collection_with_tabs(result, "alb_tech")

        tech = window.doc.find("alb_tech")[0]
        colls = [a for a in tech["albums"] if a["title"] == "测试合集"]
        assert len(colls) == 1
        coll = colls[0]
        assert [a["title"] for a in coll["albums"]] == ["TabA", "TabB"]
        tab_a = coll["albums"][0]
        tab_b = coll["albums"][1]
        assert [i["title"] for i in tab_a["items"]] == ["视频A"]
        assert [i["title"] for i in tab_b["items"]] == ["视频B"]

        # 撤销整个宏
        window.undo_stack.undo()
        tech = window.doc.find("alb_tech")[0]
        assert not [a for a in tech["albums"] if a["title"] == "测试合集"]
    finally:
        window.undo_stack.setClean()
        window.close()


def test_video_group_album(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        info = {
            "bvid": "BV1xx411c7mD",
            "aid": 123,
            "baseTitle": "主标题",
            "title": "主标题 - P2",
            "cover": "https://i0.hdslb.com/bfs/archive/x.jpg",
            "durationSeconds": 200,
            "pages": [
                {"page": 1, "cid": 111, "durationSeconds": 100},
                {"page": 2, "cid": 222, "durationSeconds": 200},
            ],
            "upName": "UP主",
        }
        album = window._video_group_album(info)
        assert album["source"]["kind"] == "videoGroup"
        assert album["source"]["bvid"] == "BV1xx411c7mD"
        assert album["source"]["pages"] == 2
        assert album["title"] == "主标题"
        assert album["items"] == []

        ep_album = window._episode_video_group_album(
            {"bvid": "BV1xx411c7mD", "title": "分集", "x-pages": 3, "cover": None}
        )
        assert ep_album["source"]["kind"] == "videoGroup"
        assert ep_album["source"]["pages"] == 3
    finally:
        window.undo_stack.setClean()
        window.close()
