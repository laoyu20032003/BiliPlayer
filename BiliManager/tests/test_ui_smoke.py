from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QListWidget, QMessageBox, QSplitter, QToolBar, QTreeWidgetItemIterator  # noqa: E402

from bilimgr.bili.api import BiliError  # noqa: E402

from bilimgr.ui.main_window import MainWindow  # noqa: E402
from bilimgr.ui.preview_pane import PreviewRow  # noqa: E402


@pytest.fixture(scope="module")
def app(qapp):
    return qapp


def test_main_window_loads_sample(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        assert window.tree.topLevelItemCount() == 1
        root = window.tree.topLevelItem(0)
        assert root is not None
        assert root.text(0) == "我的播放库"
        assert root.childCount() >= 1
        assert window.doc is not None
        assert window.doc.validate() == []
        assert window.tree.topLevelItem(0).text(1) == "2 目录 · 5 视频"
        alignment = window.tree.headerItem().textAlignment(2)
        assert alignment & Qt.AlignmentFlag.AlignHCenter
        assert window.property_panel.width() == 400
        assert window.preview.phone.width() == 380
        assert window.preview.mode == "directory"
        assert window.preview.directory_list.count() == 3
        window._select_node("alb_tech")
        assert window.preview.directory_list.count() == 2

        central_layout = window.centralWidget().layout()
        assert central_layout.count() == 2
        splitter = central_layout.itemAt(0).widget()
        assert isinstance(splitter, QSplitter)
        assert splitter.orientation() == Qt.Orientation.Horizontal
        assert splitter.count() == 2
        toolbar = window.findChild(QToolBar)
        assert toolbar is not None
        assert window.act_login not in toolbar.actions()
        for action in (window.act_add_album, window.act_add_single_video, window.act_delete):
            assert action not in toolbar.actions()
        window.doc.root["albums"][0].pop("cover", None)
        window._rebuild_tree(select_id="alb_tech")
        assert window.preview.title_label.text() == "科技"
        album_item = window.tree.currentItem()
        assert album_item is not None
        assert album_item.text(2) == "无"
        assert window.tree.topLevelItem(0).text(2) == "—"

        window.doc.root["albums"][0]["cover"] = "https://example.com/cover.jpg"
        window._rebuild_tree(select_id="alb_tech")
        assert window.tree.currentItem().text(2) == "有"

        window._select_node("vid_flutter_01")
        assert window.tree.currentItem().text(2) == "无"
    finally:
        window.close()


def test_inspector_shows_item_fields(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._select_node("vid_flutter_01")
        assert window.item_box.isVisibleTo(window)
        assert window.bvid_edit.text() == "BV1xx411c7mD"
        assert window.kind_combo.currentText() == "video"
        assert window.title_edit.isReadOnly() is True
        assert window.cover_edit.isReadOnly() is True
        assert window.bvid_edit.isReadOnly() is True
        assert window.name_edit.isEnabled() is True
        assert window.preview.mode == "player"
        assert "Flutter" in window.preview.player_title.text()
    finally:
        window.close()


def test_bili_link_in_inspector(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._run_task = lambda fn, ok, err: None  # 选中合集时不自动联网
        # 视频：属性栏显示可复制的链接 + 可用的浏览器打开按钮
        window._select_node("vid_flutter_01")
        assert window.bili_link_row.isVisibleTo(window) is True
        assert window.bili_link_value.text() == "https://www.bilibili.com/video/BV1xx411c7mD"
        assert window.bili_open_button.isEnabled() is True

        # 普通目录：无 B 站链接，整行隐藏
        window._select_node("alb_tech")
        assert window.bili_link_row.isVisibleTo(window) is False
        assert window.bili_open_button.isEnabled() is False

        # 链接构造逻辑
        assert window._node_link(
            {"kind": "video", "bvid": "BV1ab411c7xY"}, "item"
        ) == "https://www.bilibili.com/video/BV1ab411c7xY"
        assert window._node_link(
            {"kind": "video", "bvid": "BV1HHeC62E4w", "x-page": 5}, "item"
        ) == "https://www.bilibili.com/video/BV1HHeC62E4w?p=5"
        assert window._node_link(
            {"kind": "video", "aid": 170001}, "item"
        ) == "https://www.bilibili.com/video/av170001"
        assert window._node_link(
            {"kind": "bangumi", "epId": 123}, "item"
        ) == "https://www.bilibili.com/bangumi/play/ep123"
        assert window._node_link(
            {"kind": "live", "roomId": 888}, "item"
        ) == "https://live.bilibili.com/888"
        assert window._node_link({"id": "root"}, "album") is None

        # 合集：优先 source.url，否则用 mid/seasonId 重建
        assert window._node_link(
            {
                "id": "alb_col",
                "source": {"kind": "collection", "mid": 385339128, "seasonId": 1315379},
            },
            "album",
        ) == "https://space.bilibili.com/385339128/channel/collectiondetail?sid=1315379"
        assert window._node_link(
            {
                "id": "alb_col",
                "source": {
                    "kind": "collection",
                    "mid": 1,
                    "seasonId": 2,
                    "url": "https://space.bilibili.com/1/channel/collectiondetail?sid=2",
                },
            },
            "album",
        ) == "https://space.bilibili.com/1/channel/collectiondetail?sid=2"

        # 选中合集节点后走同一套 UI
        window.doc.root.setdefault("albums", []).append(
            {
                "id": "alb_col_test",
                "title": "合集",
                "source": {"kind": "collection", "mid": 1, "seasonId": 2},
                "albums": [],
                "items": [],
            }
        )
        window._rebuild_tree()
        window._select_node("alb_col_test")
        assert window.bili_link_row.isVisibleTo(window) is True
        assert window.bili_link_value.text() == "https://space.bilibili.com/1/channel/collectiondetail?sid=2"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_legacy_multipart_video_link_resolves_page(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window.doc.root.setdefault("items", []).append(
            {
                "id": "vid_legacy_p3",
                "kind": "video",
                "title": "长篇评书 - 白眉大侠003",
                "bvid": "BV1HHeC62E4w",
                "cid": 41989964011,
            }
        )

        class _LegacyClient:
            def video_info(self, ident: str):
                return {
                    "bvid": ident,
                    "pages": [
                        {"page": 1, "cid": 111, "title": "长篇评书 - 白眉大侠001", "durationSeconds": 1},
                        {"page": 2, "cid": 222, "title": "长篇评书 - 白眉大侠002", "durationSeconds": 1},
                        {"page": 3, "cid": 41989964011, "title": "长篇评书 - 白眉大侠003", "durationSeconds": 1},
                    ],
                }

        window.client = _LegacyClient()
        window._run_task = lambda fn, ok, err: ok(fn())
        window._rebuild_tree()
        window._select_node("vid_legacy_p3")
        assert window.bili_link_value.text() == "https://www.bilibili.com/video/BV1HHeC62E4w?p=3"
    finally:
        window.undo_stack.setClean()
        window.close()


class _FakeStore:
    def __init__(self, cookies: dict[str, str]) -> None:
        self.cookies = dict(cookies)
        self.cleared = False

    def load(self):
        return dict(self.cookies)

    def save(self, cookies) -> None:
        self.cookies = dict(cookies)

    def clear(self) -> None:
        self.cookies = {}
        self.cleared = True


class _OkClient:
    def __init__(self) -> None:
        self.cookies = {}

    def set_cookies(self, cookies) -> None:
        self.cookies = dict(cookies)

    def nav(self):
        return {"mid": 42, "uname": "测试用户", "face": "", "vipStatus": 0}


class _ExpiredClient(_OkClient):
    def nav(self):
        raise BiliError("账号未登录", code=-101)


def test_auto_login_restores_session(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window.client = _OkClient()
        window.store = _FakeStore({"SESSDATA": "x"})
        window._run_task = lambda fn, ok, err: ok(fn())
        window._restore_session()
        assert window.login_label.text() == "已登录：测试用户"
        assert window.act_logout.isEnabled()
    finally:
        window.close()


def test_expired_session_clears_and_disables_logout(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._relogin_prompted = True
        window.client = _ExpiredClient()
        window.store = _FakeStore({"SESSDATA": "x"})
        window._run_task = lambda fn, ok, err: ok(fn())
        window._restore_session()
        assert "过期" in window.login_label.text()
        assert window.store.cleared is True
        assert window.act_logout.isEnabled() is False
    finally:
        window.close()


def test_display_name_overrides_tree_title_and_is_undoable(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._select_node("vid_flutter_01")
        window.name_edit.setText("我的视频名称")
        window._apply_changes()
        assert window.tree.currentItem().text(0) == "我的视频名称"
        assert window.doc.find("vid_flutter_01")[0]["title"] == "Flutter 布局从入门到精通"

        window.undo_stack.undo()
        assert window.tree.currentItem().text(0) == "Flutter 布局从入门到精通"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_normal_album_keeps_remote_editing_rules(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._select_node("alb_tech")
        assert window.title_edit.isReadOnly() is False
        assert window.cover_edit.isReadOnly() is False
        assert window.name_edit.isEnabled() is False
    finally:
        window.undo_stack.setClean()
        window.close()


def test_preview_single_column_rows_and_player_controls(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._select_node("alb_tech")
        entry = window.preview.directory_list.item(0)
        row = window.preview.directory_list.itemWidget(entry)
        assert isinstance(row, PreviewRow)
        assert "编程" in row.title_label.text()
        assert "个视频" in row.meta_label.text()

        window._select_node("vid_flutter_01")
        assert window.preview.mode == "player"
        assert window.preview.play_button.text() == "播放"
        assert window.preview.fullscreen_button.text() == "全屏"
        assert window.preview.progress.maximum() == 0

        window.preview._toggle_fullscreen()
        assert window.preview.phone.width() == 520
        assert window.preview.fullscreen_button.text() == "退出全屏"
        window.preview._toggle_fullscreen()
        assert window.preview.phone.width() == 380
        assert window.preview.fullscreen_button.text() == "全屏"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_preview_device_modes(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        preview = window.preview
        assert preview.device_combo.count() == 3
        assert preview.phone.width() == 380  # 默认手机

        # 平板（2200:1440 = 55:36，横屏，固定高）
        preview.device_combo.setCurrentIndex(1)
        assert preview._device == "pad"
        assert preview.phone.width() == 825
        assert preview.phone.maximumHeight() == 540
        assert preview.directory_list.viewMode() == QListWidget.ViewMode.IconMode

        # 电视（16:9 横屏，固定高）
        preview.device_combo.setCurrentIndex(2)
        assert preview._device == "tv"
        assert preview.phone.width() == 832
        assert preview.phone.maximumHeight() == 468
        assert preview.fullscreen_button.isHidden()

        # 切回手机，恢复全屏按钮
        preview.device_combo.setCurrentIndex(0)
        assert preview.phone.width() == 380
        assert not preview.fullscreen_button.isHidden()
    finally:
        window.undo_stack.setClean()
        window.close()


def test_tree_search_selects_matches(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._on_search_text_changed('Flutter')
        selected = window.tree.selectedItems()
        assert len(selected) == 1
        assert 'Flutter' in selected[0].text(0)
        # 清空后无选中
        window._on_search_text_changed('')
        assert window.tree.selectedItems() == []
    finally:
        window.undo_stack.setClean()
        window.close()


def test_tree_link_node_renders_green_and_clears(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        root = window.doc.root
        children = root.get("albums") or []
        assert len(children) >= 2
        src, tgt = children[0], children[1]
        src_id = src["id"]
        src["link"] = {"target": tgt["id"]}
        src["albums"] = []
        src["items"] = []
        window._after_command(select_id=src_id)
        item = window._find_tree_item(src_id)
        assert item is not None
        assert item.text(1).startswith("→ ")
        assert item.foreground(0).color().name() == "#2e7d32"
        assert window.doc.validate() == []
        # 清除连接
        window._clear_link(src_id)
        assert window.doc.find(src_id)[0].get("link") is None
    finally:
        window.undo_stack.setClean()
        window.close()


def test_preview_rows_do_not_flash_top_level_windows(app) -> None:
    from bilimgr.ui.preview_pane import PreviewRow

    before = {(type(w).__name__, w.windowTitle()) for w in app.topLevelWidgets() if w.isVisible()}
    rows = [
        PreviewRow(title=f"视频 {i}", description="UP 主", meta="1:00", badge="1")
        for i in range(20)
    ]
    app.processEvents()
    after = {(type(w).__name__, w.windowTitle()) for w in app.topLevelWidgets() if w.isVisible()}
    assert after == before
    assert rows[0].isVisible() is False
    assert rows[0].badge.parent() is rows[0].cover
    assert rows[0].description_label.parent() is rows[0]
    assert rows[0].meta_label.parent() is rows[0]


def test_snapshot_action_writes_cache_without_touching_document(app, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("BILIMGR_CACHE_DIR", str(tmp_path / "cache"))
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        before = window.doc.config["meta"]["updatedAt"]
        window._save_snapshot()
        files = sorted((tmp_path / "cache").glob("*.json"))
        assert len(files) == 1
        assert files[0].name.startswith("demo-")
        assert files[0].name.endswith("-001.json")
        assert window.doc.config["meta"]["updatedAt"] == before
        assert window.undo_stack.isClean() is True
        assert window.act_snapshot.shortcut().toString() == "Ctrl+Alt+S"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_availability_column_targets_and_updates(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        assert window.tree.columnCount() == 4
        assert window.tree.headerItem().text(3) == "可用性"
        root_item = window.tree.topLevelItem(0)
        assert root_item.text(3) == "—"

        window._select_node("vid_flutter_01")
        assert window.tree.currentItem().text(3) == "未检查"

        targets = window._availability_targets()
        assert len(targets) == 5
        assert all(kind in {"video", "collection"} for _id, kind, _node in targets)

        window._availability["vid_flutter_01"] = {"state": "ok", "message": ""}
        window._update_availability_item("vid_flutter_01")
        assert window.tree.currentItem().text(3) == "正常"

        window._clear_availability()
        assert window.tree.currentItem().text(3) == "未检查"
        assert window.act_check_availability.shortcut().toString() == "F5"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_root_background_audio_setting(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._select_node("root")
        assert window.background_audio.isVisibleTo(window) is True
        assert window.background_audio.isChecked() is False

        window.background_audio.setChecked(True)
        window._apply_changes()
        assert window.doc.config["playback"]["backgroundAudio"] is True

        window.undo_stack.undo()
        assert window.doc.config.get("playback", {}).get("backgroundAudio") is not True
    finally:
        window.undo_stack.setClean()
        window.close()


def test_multi_p_payloads_are_clean(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        info = {
            "bvid": "BV1ZY4y1L7Qy",
            "aid": 1,
            "cid": 222,
            "title": "视频 P2",
            "baseTitle": "视频",
            "page": 2,
            "pages": [
                {"page": 1, "cid": 111, "title": "视频 P1", "durationSeconds": 10},
                {"page": 2, "cid": 222, "title": "视频 P2", "durationSeconds": 20},
            ],
        }
        payload = window._page_payload(info, info["pages"][1])
        assert payload["cid"] == 222
        assert payload["durationSeconds"] == 20
        assert payload["title"] == "视频 P2"
        assert payload["x-page"] == 2
        assert "pages" not in payload
        assert "baseTitle" not in payload
    finally:
        window.undo_stack.setClean()
        window.close()


def test_move_single_item_between_directories(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._on_tree_nodes_dropped(["vid_flutter_01"], "alb_hardware")
        found = window.doc.find("vid_flutter_01")
        assert found is not None
        assert found[1]["id"] == "alb_hardware"
        window.undo_stack.undo()
        assert window.doc.find("vid_flutter_01")[1]["id"] == "alb_programming"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_move_multiple_items_keeps_order(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._on_tree_nodes_dropped(
            ["vid_flutter_01", "vid_flutter_02"], "alb_hardware"
        )
        parent = window.doc.find("alb_hardware")[0]
        assert [item["id"] for item in parent["items"]][-2:] == [
            "vid_flutter_01",
            "vid_flutter_02",
        ]
        window.undo_stack.undo()
        assert len(window.doc.find("alb_hardware")[0]["items"]) == 1
    finally:
        window.undo_stack.setClean()
        window.close()


def test_move_album_between_directories(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        window._on_tree_nodes_dropped(["alb_programming"], "alb_music")
        assert window.doc.find("alb_programming")[1]["id"] == "alb_music"
        window.undo_stack.undo()
        assert window.doc.find("alb_programming")[1]["id"] == "alb_tech"
    finally:
        window.undo_stack.setClean()
        window.close()


def test_reject_move_album_into_descendant(app, monkeypatch) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        warnings: list[str] = []
        monkeypatch.setattr(
            QMessageBox, "warning", lambda *args, **kwargs: warnings.append(args[2])
        )
        window._on_tree_nodes_dropped(["alb_tech"], "alb_programming")
        assert warnings
        assert window.doc.find("alb_programming")[1]["id"] == "alb_tech"
    finally:
        window.undo_stack.setClean()
        window.close()


def _tree_item(window: MainWindow, node_id: str):
    iterator = QTreeWidgetItemIterator(window.tree)
    while iterator.value() is not None:
        item = iterator.value()
        if item.data(0, Qt.ItemDataRole.UserRole) == node_id:
            return item
        iterator += 1
    return None


def test_add_delete_preserves_other_expansion(app) -> None:
    from bilimgr.commands import AddAlbumCommand, DeleteNodesCommand

    window = MainWindow(load_sample=True, restore_session=False)
    try:
        _tree_item(window, "alb_music").setExpanded(False)
        _tree_item(window, "alb_tech").setExpanded(True)
        window._select_node("alb_tech")

        window.undo_stack.push(AddAlbumCommand(window, "alb_tech", "新目录"))
        assert _tree_item(window, "alb_music").isExpanded() is False
        assert _tree_item(window, "alb_tech").isExpanded() is True
        new_album = window.doc.find("alb_tech")[0]["albums"][-1]
        new_id = new_album["id"]
        assert _tree_item(window, new_id).isExpanded() is False

        window.undo_stack.push(DeleteNodesCommand(window, [new_id]))
        assert _tree_item(window, "alb_music").isExpanded() is False
        assert _tree_item(window, "alb_tech").isExpanded() is True
    finally:
        window.undo_stack.setClean()
        window.close()


def test_move_preserves_unrelated_expansion(app) -> None:
    window = MainWindow(load_sample=True, restore_session=False)
    try:
        _tree_item(window, "alb_music").setExpanded(False)
        _tree_item(window, "alb_programming").setExpanded(True)
        window._on_tree_nodes_dropped(["vid_flutter_01"], "alb_hardware")
        assert _tree_item(window, "alb_music").isExpanded() is False
        assert _tree_item(window, "alb_programming").isExpanded() is True
    finally:
        window.undo_stack.setClean()
        window.close()
