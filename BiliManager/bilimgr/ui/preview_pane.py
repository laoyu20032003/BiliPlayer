"""多设备预览：手机竖屏 / 平板 / 电视；目录单列行 / 合集分集 / 视频播放与控制。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

from PyQt6.QtCore import QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..assets import asset_path
from ..playback.proxy import StreamProxy


def format_duration(seconds: int | None) -> str:
    if not seconds or seconds <= 0:
        return ""
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def display_title(node: dict[str, Any]) -> str:
    return str(node.get("displayName") or node.get("title") or "未命名")


class PreviewRow(QWidget):
    """单列内容行：左侧 16:9 封面，右侧多行信息。

    注意：所有子控件必须在 setVisible/show 前设置父窗口。
    无父 QLabel 先显示会被 Qt 当成顶层窗口，造成闪窗。
    """

    def __init__(
        self,
        *,
        title: str,
        description: str = "",
        meta: str = "",
        badge: str = "",
    ) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 7, 8, 7)
        layout.setSpacing(10)

        self.cover = QLabel(self)
        self.cover.setFixedSize(96, 54)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover.setStyleSheet("background: #242424; border-radius: 8px; color: #666;")
        self.cover.setText("封面")
        self.badge = QLabel(badge, self.cover)
        self.badge.setStyleSheet(
            "background: rgba(0,0,0,0.65); color: white; font-size: 9px;"
            "border-radius: 4px; padding: 1px 4px;"
        )
        self.badge.setVisible(bool(badge))

        cover_box = QWidget(self)
        cover_layout = QVBoxLayout(cover_box)
        cover_layout.setContentsMargins(0, 0, 0, 0)
        cover_layout.addWidget(self.cover)
        self.badge.move(60, 38)
        self.badge.raise_()

        text_box = QVBoxLayout()
        text_box.setSpacing(3)
        self.title_label = QLabel(title, self)
        self.title_label.setStyleSheet("color: #F2F2F2; font-size: 12px; font-weight: 600;")
        self.title_label.setWordWrap(True)
        self.title_label.setMaximumHeight(34)
        self.description_label = QLabel(description, self)
        self.description_label.setStyleSheet("color: #9A9A9A; font-size: 10px;")
        self.description_label.setWordWrap(True)
        self.description_label.setMaximumHeight(28)
        self.description_label.setVisible(bool(description))
        self.meta_label = QLabel(meta, self)
        self.meta_label.setStyleSheet("color: #7E7E7E; font-size: 9px;")
        self.meta_label.setVisible(bool(meta))
        text_box.addWidget(self.title_label)
        text_box.addWidget(self.description_label)
        text_box.addWidget(self.meta_label)

        layout.addWidget(cover_box)
        layout.addLayout(text_box, 1)

    def set_cover(self, pixmap: QPixmap) -> None:
        scaled = pixmap.scaled(
            96,
            54,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.cover.setText("")
        self.cover.setPixmap(scaled)
        self.badge.raise_()


class PreviewCard(QWidget):
    """横向卡：左封面 + 右文字（标题/元信息）。手机/平板/电视统一用横向卡。"""

    def __init__(self, *, title: str, meta: str = "", badge: str = "") -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(8)

        self.cover = QLabel(self)
        self.cover.setFixedSize(72, 50)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover.setStyleSheet("background: #242424; border-radius: 6px; color: #666;")
        self.cover.setText("封面")
        self.cover.setScaledContents(True)
        self.badge = QLabel(badge, self.cover)
        self.badge.setStyleSheet(
            "background: rgba(0,0,0,0.65); color: white; font-size: 9px;"
            "border-radius: 4px; padding: 1px 4px;"
        )
        self.badge.setVisible(bool(badge))

        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        self.title_label = QLabel(title, self)
        self.title_label.setStyleSheet("color: #F2F2F2; font-size: 11px; font-weight: 600;")
        self.title_label.setWordWrap(True)
        self.title_label.setMaximumHeight(30)
        self.meta_label = QLabel(meta, self)
        self.meta_label.setStyleSheet("color: #7E7E7E; font-size: 9px;")
        self.meta_label.setVisible(bool(meta))
        text_box.addWidget(self.title_label)
        text_box.addWidget(self.meta_label)
        text_box.addStretch(1)

        layout.addWidget(self.cover)
        layout.addLayout(text_box, 1)

    def set_cover(self, pixmap: QPixmap) -> None:
        self.cover.setText("")
        self.cover.setPixmap(pixmap)
        self.badge.raise_()


# 设备模式：width（固定宽）、height（None=自适应竖屏，否则固定高）、全屏横屏尺寸、网格列数。
# 平板 2200:1440 = 55:36；电视 16:9。按比例缩小到可放下的预览尺寸（当前约 1.5x）。
DEVICE_CONFIG: dict[str, dict[str, Any]] = {
    "phone": {"width": 380, "height": None, "name": "手机竖屏", "full": (520, 340), "columns": 1},
    "pad": {"width": 825, "height": 540, "name": "平板横屏 2200:1440", "full": None, "columns": 3},
    "tv": {"width": 832, "height": 468, "name": "电视横屏 16:9", "full": None, "columns": 3},
}


class PreviewPane(QWidget):
    albumActivated = pyqtSignal(str)
    itemActivated = pyqtSignal(str)
    playbackRequested = pyqtSignal(object)
    collectionItemActivated = pyqtSignal(object)  # 点击合集内的“视频组”
    collectionBackRequested = pyqtSignal()        # 返回合集列表

    def __init__(self, parent: QWidget | None = None, player_enabled: bool | None = None) -> None:
        super().__init__(parent)
        self._player_enabled = (
            player_enabled
            if player_enabled is not None
            else os.environ.get("QT_QPA_PLATFORM") != "offscreen"
        )
        self._images_enabled = os.environ.get("QT_QPA_PLATFORM") != "offscreen"
        self._player = None
        self._audio = None
        self._video = None
        self._proxy: StreamProxy | None = None
        self._current_url: str | None = None
        self._browser_url: str | None = None
        self._mode = "empty"
        self._device = "phone"
        self._collection_showing_parts = False
        self._fullscreen = False
        self._album_snapshot: tuple[dict[str, Any], list[dict[str, Any]] | None] | None = None
        self._collection_snapshot: tuple[dict[str, Any], list[dict[str, Any]] | None] | None = None
        self._parts_snapshot: tuple[str, list[dict[str, Any]]] | None = None
        self._grid_cell: tuple[int, int] | None = None
        self._asset_root: Path | None = None
        self._nam: QNetworkAccessManager | None = None
        self._cover_cache: dict[str, QPixmap] = {}
        self._cover_pending: dict[str, list[Any]] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(6)
        header = QHBoxLayout()
        self.caption = QLabel("预览（手机竖屏）")
        self.caption.setStyleSheet("color: #8A8A8A; font-size: 12px;")
        self.device_combo = QComboBox()
        self.device_combo.addItems(["手机", "平板", "电视"])
        self.device_combo.setFixedWidth(84)
        header.addWidget(self.caption)
        header.addStretch(1)
        header.addWidget(self.device_combo)
        outer.addLayout(header)

        row = QHBoxLayout()
        self.phone = QFrame()
        self.phone.setObjectName("phoneFrame")
        self.phone.setFixedWidth(380)
        self.phone.setStyleSheet(
            """
            QFrame#phoneFrame {
                background: #121212;
                border: 8px solid #2B2B2B;
                border-radius: 28px;
            }
            """
        )
        phone_layout = QVBoxLayout(self.phone)
        phone_layout.setContentsMargins(14, 18, 14, 14)
        phone_layout.setSpacing(8)

        self.title_label = QLabel("未选择")
        self.title_label.setStyleSheet("color: #FFFFFF; font-size: 15px; font-weight: 600;")
        self.title_label.setWordWrap(True)
        self.subtitle_label = QLabel("")
        self.subtitle_label.setStyleSheet("color: #8A8A8A; font-size: 11px;")
        self.subtitle_label.setWordWrap(True)

        phone_layout.addWidget(self.title_label)
        phone_layout.addWidget(self.subtitle_label)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_directory_page())
        self.stack.addWidget(self._build_collection_page())
        self.stack.addWidget(self._build_player_page())
        phone_layout.addWidget(self.stack, 1)

        row.addStretch(1)
        row.addWidget(self.phone)
        row.addStretch(1)
        outer.addLayout(row, 1)

        # 设备选择：在页面构建完成后再连接，避免 addItems 触发时控件尚未创建
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)

    # ------------------------------------------------------------------ 构建
    def _build_directory_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.directory_list = QListWidget()
        self._style_list(self.directory_list)
        self.directory_list.itemClicked.connect(self._on_directory_clicked)
        layout.addWidget(self.directory_list)
        return page

    def _build_collection_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.collection_back_button = QPushButton("← 返回合集", page)
        self.collection_back_button.clicked.connect(self._on_collection_back_clicked)
        self.collection_back_button.hide()
        layout.addWidget(self.collection_back_button)
        self.collection_list = QListWidget()
        self._style_list(self.collection_list)
        self.collection_list.itemClicked.connect(self._on_collection_clicked)
        layout.addWidget(self.collection_list)
        return page

    def _build_player_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.player_back_button = QPushButton("← 返回分P列表", page)
        self.player_back_button.clicked.connect(self._on_player_back_clicked)
        self.player_back_button.hide()

        self.player_title = QLabel("")
        self.player_title.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 600;")
        self.player_title.setWordWrap(True)
        self.player_meta = QLabel("")
        self.player_meta.setStyleSheet("color: #8A8A8A; font-size: 11px;")

        self.player_holder = QFrame()
        self.player_holder.setMinimumHeight(200)
        self.player_holder.setStyleSheet("background: #000000; border-radius: 8px;")
        holder_layout = QVBoxLayout(self.player_holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        self.player_placeholder = QLabel("正在准备播放器…")
        self.player_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.player_placeholder.setStyleSheet("color: #8A8A8A; font-size: 12px;")
        self.player_placeholder.setWordWrap(True)
        holder_layout.addWidget(self.player_placeholder)

        self.progress = QSlider(Qt.Orientation.Horizontal)
        self.progress.setRange(0, 0)
        self.progress.sliderMoved.connect(self._seek)
        self.progress.setStyleSheet(
            """
            QSlider::groove:horizontal { height: 3px; background: #3A3A3A; border-radius: 2px; }
            QSlider::sub-page:horizontal { background: #FB7299; border-radius: 2px; }
            QSlider::handle:horizontal { width: 10px; height: 10px; margin: -4px 0; border-radius: 5px; background: #FFFFFF; }
            """
        )
        self.time_label = QLabel("0:00 / 0:00")
        self.time_label.setStyleSheet("color: #AAAAAA; font-size: 10px;")
        self.play_button = QPushButton("播放")
        self.play_button.clicked.connect(self._toggle_play)
        self.fullscreen_button = QPushButton("全屏")
        self.fullscreen_button.clicked.connect(self._toggle_fullscreen)
        self.reload_button = QPushButton("重载")
        self.reload_button.clicked.connect(self._reload_player)
        self.browser_button = QPushButton("浏览器")
        self.browser_button.clicked.connect(self._open_in_browser)

        progress_row = QHBoxLayout()
        progress_row.setSpacing(6)
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.time_label)

        control_row = QHBoxLayout()
        control_row.setSpacing(4)
        control_row.addWidget(self.play_button)
        control_row.addWidget(self.fullscreen_button)
        control_row.addStretch(1)
        control_row.addWidget(self.reload_button)
        control_row.addWidget(self.browser_button)

        layout.addWidget(self.player_back_button)
        layout.addWidget(self.player_title)
        layout.addWidget(self.player_meta)
        layout.addWidget(self.player_holder, 1)
        layout.addLayout(progress_row)
        layout.addLayout(control_row)
        return page

    @staticmethod
    def _style_list(widget: QListWidget) -> None:
        widget.setStyleSheet(
            """
            QListWidget {
                background: #181818;
                border: none;
                border-radius: 10px;
            }
            QListWidget::item { border-bottom: 1px solid #232323; }
            QListWidget::item:selected { background: #2A2A2A; }
            """
        )
        widget.setSpacing(0)

    # ------------------------------------------------------------------ 数据
    def set_asset_root(self, root: Path | str | None) -> None:
        self._asset_root = Path(root) if root else None

    def show_album(self, album: dict[str, Any], ancestors: list[dict[str, Any]] | None = None) -> None:
        self._stop_playback()
        self._album_snapshot = (album, ancestors)
        self._mode = "directory"
        self.title_label.setText(display_title(album))
        if ancestors:
            self.subtitle_label.setText(
                " / ".join(display_title(a) for a in ancestors + [album])
            )
        else:
            self.subtitle_label.setText(str(album.get("description") or ""))

        self.directory_list.clear()
        for child in album.get("albums") or []:
            count = _count_items(child)
            self._add_row(
                self.directory_list,
                {"type": "album", "node": child},
                title=display_title(child),
                description=str(child.get("description") or ""),
                meta=f"{count} 个视频",
                badge=str(count),
                cover=str(child.get("cover") or ""),
            )
        for item in album.get("items") or []:
            duration = format_duration(item.get("durationSeconds"))
            self._add_row(
                self.directory_list,
                {"type": "item", "node": item},
                title=display_title(item),
                description=str(item.get("upName") or ""),
                meta=" · ".join(
                    part for part in (duration, str(item.get("bvid") or "")) if part
                ),
                badge=duration,
                cover=str(item.get("cover") or ""),
            )

        if self.directory_list.count() == 0:
            entry = QListWidgetItem("这个目录还没有内容")
            entry.setFlags(Qt.ItemFlag.NoItemFlags)
            self.directory_list.addItem(entry)
        self.stack.setCurrentIndex(0)

    def show_collection(self, album: dict[str, Any], items: list[dict[str, Any]] | None = None) -> None:
        self._stop_playback()
        self._collection_snapshot = (album, items)
        self._mode = "collection"
        self._collection_showing_parts = False
        self.collection_back_button.setVisible(False)
        self.title_label.setText(display_title(album))
        items = items if items is not None else (album.get("items") or [])
        self.collection_list.clear()
        if items:
            self.subtitle_label.setText(f"合集 · {len(items)} 个视频")
            for index, item in enumerate(items, start=1):
                self._add_row(
                    self.collection_list,
                    item,
                    title=f"{index}. {display_title(item)}",
                    description=str(item.get("upName") or ""),
                    meta=format_duration(item.get("durationSeconds")),
                    badge="",
                    cover=str(item.get("cover") or ""),
                )
        else:
            self.subtitle_label.setText("合集 · 未加载")
            entry = QListWidgetItem("点击属性栏「加载合集内容」从 B 站拉取")
            entry.setFlags(Qt.ItemFlag.NoItemFlags)
            self.collection_list.addItem(entry)
        self.stack.setCurrentIndex(1)

    def show_collection_parts(self, group_title: str, parts: list[dict[str, Any]]) -> None:
        self._parts_snapshot = (group_title, parts)
        self._mode = "collection"
        self._collection_showing_parts = True
        self.collection_back_button.setVisible(True)
        self.subtitle_label.setText(f"{group_title} · {len(parts)} 分P")
        self.collection_list.clear()
        for index, item in enumerate(parts, start=1):
            self._add_row(
                self.collection_list,
                item,
                title=f"{index}. {display_title(item)}",
                description=str(item.get("upName") or ""),
                meta=format_duration(item.get("durationSeconds")),
                badge="",
                cover=str(item.get("cover") or ""),
            )
        self.stack.setCurrentIndex(1)

    def show_item(self, item: dict[str, Any]) -> None:
        self._mode = "player"
        self.stack.setCurrentIndex(2)
        self._play_item(item)

    def clear(self) -> None:
        self._mode = "empty"
        self.title_label.setText("未选择")
        self.subtitle_label.clear()
        self.directory_list.clear()
        self.collection_list.clear()
        self._stop_playback()
        self.stack.setCurrentIndex(0)

    def _add_row(
        self,
        widget: QListWidget,
        payload: Any,
        *,
        title: str,
        description: str,
        meta: str,
        badge: str,
        cover: str,
    ) -> None:
        entry = QListWidgetItem()
        entry.setData(Qt.ItemDataRole.UserRole, payload)
        if self._grid_cell is not None:
            card_w, card_h = self._grid_cell
            entry.setSizeHint(QSize(card_w, card_h))
            widget.addItem(entry)
            card = PreviewCard(title=title, meta=(meta or description), badge=badge)
            widget.setItemWidget(entry, card)
            self._load_cover(cover, card)
        else:
            entry.setSizeHint(QSize(0, 76))
            widget.addItem(entry)
            row = PreviewRow(title=title, description=description, meta=meta, badge=badge)
            widget.setItemWidget(entry, row)
            self._load_cover(cover, row)

    # ------------------------------------------------------------------ 封面
    def _load_cover(self, ref: str, row: Any) -> None:
        if not ref:
            return
        if ref.startswith("asset://"):
            path = asset_path(ref)
            if path is not None and path.exists():
                row.set_cover(QPixmap(str(path)))
            return
        if not ref.startswith("https://"):
            return
        # 请求 480x270 缩略图，显著减少下载量（原图约 44KB，缩略图约 17KB）
        if "@" not in ref:
            ref = f"{ref}@480w_270h_1c_1s.webp"
        cached = self._cover_cache.get(ref)
        if cached is not None:
            row.set_cover(cached)
            return
        if not self._images_enabled:
            return
        if self._nam is None:
            self._nam = QNetworkAccessManager(self)
        pending = self._cover_pending.setdefault(ref, [])
        if row not in pending:
            pending.append(row)
        if len(pending) > 1:
            return
        self._fetch_cover(ref, attempt=0)

    def _fetch_cover(self, ref: str, attempt: int) -> None:
        request = QNetworkRequest(QUrl(ref))
        request.setRawHeader(b"Referer", b"https://www.bilibili.com/")
        request.setRawHeader(
            b"User-Agent",
            b"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            b"(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        )
        request.setTransferTimeout(12000)
        reply = self._nam.get(request)

        def done() -> None:
            data = bytes(reply.readAll())
            reply.deleteLater()
            pixmap = QPixmap()
            pixmap.loadFromData(data)
            rows = self._cover_pending.pop(ref, [])
            if pixmap.isNull():
                if attempt == 0:
                    # 失败/超时：稍后重试一次
                    QTimer.singleShot(800, lambda: self._retry_cover(ref, rows))
                return
            self._cover_cache[ref] = pixmap
            for target in rows:
                try:
                    target.set_cover(pixmap)
                except RuntimeError:
                    pass

        reply.finished.connect(done)

    def _retry_cover(self, ref: str, rows: list["PreviewRow"]) -> None:
        if ref in self._cover_cache or not rows:
            if ref in self._cover_cache:
                pixmap = self._cover_cache[ref]
                for target in rows:
                    try:
                        target.set_cover(pixmap)
                    except RuntimeError:
                        pass
            return
        pending = self._cover_pending.setdefault(ref, [])
        for target in rows:
            if target not in pending:
                pending.append(target)
        if len(pending) > 1:
            return
        self._fetch_cover(ref, attempt=1)

    # ------------------------------------------------------------------ 点击
    def _on_directory_clicked(self, entry: QListWidgetItem) -> None:
        payload = entry.data(Qt.ItemDataRole.UserRole) or {}
        if payload.get("type") == "album":
            node = payload.get("node") or {}
            if node.get("id"):
                self.albumActivated.emit(str(node["id"]))
        elif payload.get("type") == "item":
            node = payload.get("node") or {}
            self._play_item(node)
            if node.get("id"):
                self.itemActivated.emit(str(node["id"]))

    def _on_collection_clicked(self, entry: QListWidgetItem) -> None:
        node = entry.data(Qt.ItemDataRole.UserRole) or {}
        if not isinstance(node, dict):
            return
        if self._collection_showing_parts:
            # 正在看某个“视频组”的分 P：点击直接播放该分 P
            self._play_item(node)
        else:
            # 正在看合集列表：点击“视频组”交给主窗口展开/播放
            self.collectionItemActivated.emit(node)

    def _on_collection_back_clicked(self, _checked: bool = False) -> None:
        self.collectionBackRequested.emit()

    def _on_player_back_clicked(self, _checked: bool = False) -> None:
        self._stop_playback()
        if self._collection_showing_parts:
            self.stack.setCurrentIndex(1)

    # ------------------------------------------------------------------ 播放
    def _browser_url_for(self, item: dict[str, Any]) -> str | None:
        kind = str(item.get("kind") or "video")
        if kind == "video" and item.get("bvid"):
            return f"https://www.bilibili.com/video/{item['bvid']}"
        if kind == "bangumi" and item.get("epId"):
            return f"https://www.bilibili.com/bangumi/play/ep{item['epId']}"
        if kind == "live" and item.get("roomId"):
            return f"https://live.bilibili.com/{item['roomId']}"
        return None

    def _play_item(self, item: dict[str, Any]) -> None:
        self._mode = "player"
        self.stack.setCurrentIndex(2)
        self.player_back_button.setVisible(self._collection_showing_parts)
        self._stop_playback()
        is_local = bool(item.get("localVideo"))
        self.title_label.setText(display_title(item))
        self.subtitle_label.setText(
            str(item.get("upName") or item.get("bvid") or ("本地视频" if is_local else "预览播放"))
        )
        self.player_title.setText(display_title(item))
        self.player_meta.setText(
            " · ".join(
                part
                for part in (
                    str(item.get("upName") or ""),
                    format_duration(item.get("durationSeconds")),
                    str(
                        item.get("localVideo")
                        or item.get("bvid")
                        or item.get("epId")
                        or item.get("roomId")
                        or ""
                    ),
                )
                if part
            )
        )
        self._browser_url = self._browser_url_for(item)
        self.player_placeholder.setText("正在解析播放地址…")
        self.player_placeholder.show()
        if not self._player_enabled:
            self.player_placeholder.setText("无界面/测试模式：播放器已禁用")
            return
        if is_local:
            # 本地视频：不依赖 bvid/epId/roomId，直接请求播放
            self.playbackRequested.emit(item)
            return
        if not self._browser_url:
            self.player_placeholder.setText("无法生成播放地址（缺少 bvid/epId/roomId）")
            return
        self.playbackRequested.emit(item)

    def start_playback(self, item: dict[str, Any], source: dict[str, Any]) -> None:
        """由主窗口解析出 MP4 直链后调用。"""
        if not self._player_enabled:
            return
        player = self._ensure_player()
        if player is None:
            self.player_placeholder.setText("QtMultimedia 初始化失败")
            self.player_placeholder.show()
            return
        try:
            local_file = source.get("localFile")
            if local_file:
                # 本地视频：直接播放文件，不走 B 站代理
                self._proxy = None
                self._current_url = str(local_file)
                self.player_placeholder.hide()
                self._video.show()
                player.setSource(QUrl.fromLocalFile(str(local_file)))
                player.play()
                return
            proxy = StreamProxy(str(source["url"]), dict(source.get("headers") or {}))
            local_url = proxy.start()
        except Exception as exc:  # noqa: BLE001
            self.show_playback_error(f"本地代理启动失败：{exc}")
            return
        self._proxy = proxy
        self._current_url = str(source["url"])
        self.player_placeholder.hide()
        self._video.show()
        player.setSource(QUrl(local_url))
        player.play()

    def show_playback_error(self, message: str) -> None:
        self.player_placeholder.setText(message)
        self.player_placeholder.show()

    def _ensure_player(self):
        if not self._player_enabled:
            return None
        try:
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PyQt6.QtMultimediaWidgets import QVideoWidget
        except Exception:  # noqa: BLE001
            self._player_enabled = False
            return None
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._audio = QAudioOutput(self)
            self._audio.setVolume(0.8)
            self._player.setAudioOutput(self._audio)
            self._video = QVideoWidget(self.player_holder)
            self.player_holder.layout().addWidget(self._video)
            self._player.setVideoOutput(self._video)
            self._player.errorOccurred.connect(self._on_player_error)
            self._player.positionChanged.connect(self._on_position)
            self._player.durationChanged.connect(self._on_duration)
            self._player.playbackStateChanged.connect(self._on_playback_state)
        return self._player

    def _on_player_error(self, error, message: str) -> None:
        if message:
            self.show_playback_error(f"播放失败：{message}")

    def _on_position(self, position: int) -> None:
        if not self.progress.isSliderDown():
            self.progress.setValue(position)
        self.time_label.setText(
            f"{format_duration(position // 1000)} / "
            f"{format_duration(self._player.duration() // 1000) if self._player else '0:00'}"
        )

    def _on_duration(self, duration: int) -> None:
        self.progress.setRange(0, max(0, duration))

    def _on_playback_state(self, state) -> None:
        playing = state == self._player.PlaybackState.PlayingState
        self.play_button.setText("暂停" if playing else "播放")

    def _seek(self, position: int) -> None:
        if self._player is not None:
            self._player.setPosition(position)

    def _toggle_play(self) -> None:
        if self._player is None:
            return
        if self._player.playbackState() == self._player.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def _apply_frame(self) -> None:
        """设置预览框尺寸/标题/全屏按钮（不重新填充列表）。"""
        self._fullscreen = False
        self.fullscreen_button.setText("全屏")
        self.title_label.show()
        self.subtitle_label.show()
        self.player_title.show()
        self.player_meta.show()
        config = DEVICE_CONFIG[self._device]
        self.phone.setFixedWidth(config["width"])
        if config["height"] is not None:
            self.phone.setFixedHeight(config["height"])
        else:
            self.phone.setMinimumHeight(0)
            self.phone.setMaximumHeight(16777215)
        self.caption.setText(f"预览（{config['name']}）")
        self.fullscreen_button.setVisible(config["full"] is not None)

    def _apply_grid_mode(self) -> None:
        """横屏（平板/电视）用多列横向卡片，竖屏（手机）用单列行。"""
        config = DEVICE_CONFIG[self._device]
        columns = int(config.get("columns", 1))
        if columns > 1:
            frame_w = config["width"]
            card_w = (frame_w - 28 - 8 * (columns - 1)) // columns
            card_h = 60  # 横向卡：封面 50 + 上下边距
            self._grid_cell = (card_w, card_h)
            for lst in (self.directory_list, self.collection_list):
                lst.setViewMode(QListWidget.ViewMode.IconMode)
                lst.setFlow(QListWidget.Flow.LeftToRight)
                lst.setWrapping(True)
                lst.setResizeMode(QListWidget.ResizeMode.Fixed)
                lst.setGridSize(QSize(card_w, card_h))
                lst.setSpacing(8)
                lst.setUniformItemSizes(True)
        else:
            self._grid_cell = None
            for lst in (self.directory_list, self.collection_list):
                lst.setViewMode(QListWidget.ViewMode.ListMode)
                lst.setFlow(QListWidget.Flow.TopToBottom)
                lst.setWrapping(False)
                lst.setResizeMode(QListWidget.ResizeMode.Fixed)
                lst.setGridSize(QSize())
                lst.setSpacing(0)
                lst.setUniformItemSizes(False)

    def _refresh_current_view(self) -> None:
        """设备切换后按当前模式重新填充列表（行/卡片布局重排）。"""
        if self._mode == "directory" and self._album_snapshot is not None:
            album, ancestors = self._album_snapshot
            self.show_album(album, ancestors)
        elif self._mode == "collection":
            if self._collection_showing_parts and self._parts_snapshot is not None:
                group_title, parts = self._parts_snapshot
                self.show_collection_parts(group_title, parts)
            elif self._collection_snapshot is not None:
                album, items = self._collection_snapshot
                self.show_collection(album, items)

    def _apply_device(self) -> None:
        """按当前设备模式设置预览框尺寸、网格布局并重新填充。"""
        self._apply_frame()
        self._apply_grid_mode()
        self._refresh_current_view()

    def _on_device_changed(self, index: int) -> None:
        self._device = ("phone", "pad", "tv")[index]
        self._apply_device()

    def _toggle_fullscreen(self) -> None:
        full = DEVICE_CONFIG[self._device]["full"]
        if full is None:
            return
        self._fullscreen = not self._fullscreen
        if self._fullscreen:
            self.phone.setFixedWidth(full[0])
            self.phone.setFixedHeight(full[1])
            self.player_holder.setMinimumHeight(200)
            self.title_label.hide()
            self.subtitle_label.hide()
            self.player_title.hide()
            self.player_meta.hide()
            self.caption.setText("预览（横屏全屏模拟）")
            self.fullscreen_button.setText("退出全屏")
        else:
            self._apply_frame()
            self.fullscreen_button.setText("全屏")

    def _stop_playback(self) -> None:
        if self._player is not None:
            self._player.stop()
            self._player.setSource(QUrl())
        if self._proxy is not None:
            self._proxy.stop()
            self._proxy = None
        if self._video is not None:
            self._video.hide()
        self.progress.setValue(0)
        self.time_label.setText("0:00 / 0:00")
        self.play_button.setText("播放")
        self.player_placeholder.show()
        if self._fullscreen:
            self._toggle_fullscreen()

    def _reload_player(self) -> None:
        if self._player is not None and self._player.source().isValid():
            self._player.setPosition(0)
            self._player.play()

    def _open_in_browser(self) -> None:
        if self._browser_url:
            QDesktopServices.openUrl(QUrl(self._browser_url))

    def shutdown(self) -> None:
        self._stop_playback()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._stop_playback()
        super().closeEvent(event)

    # ------------------------------------------------------------------ 测试辅助
    @property
    def mode(self) -> str:
        return self._mode


def _count_items(album: dict[str, Any]) -> int:
    total = len(album.get("items") or [])
    for child in album.get("albums") or []:
        total += _count_items(child)
    return total
