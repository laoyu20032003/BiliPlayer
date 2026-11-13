"""选择 UP 主视频对话框：Cards 流式布局（cover + 标题 + 发布日期），分页多选，带去重。"""

from __future__ import annotations

import re
from typing import Any

from PyQt6.QtCore import QPoint, QRect, QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from ..bili.api import USER_AGENT, BiliClient, BiliError

_USER_RE = re.compile(r"space\.bilibili\.com/(\d+)")

PAGE_SIZE = 40
CARD_WIDTH = 168
COVER_HEIGHT = 94


def _thumb(url: str) -> str:
    if url and url.startswith("https://") and "@" not in url:
        return f"{url}@480w_270h_1c_1s.webp"
    return url


class FlowLayout(QLayout):
    """按可用宽度自动换行的流式布局（卡片流）。"""

    def __init__(self, parent: QWidget | None = None, spacing: int = 10) -> None:
        super().__init__(parent)
        self._items: list[Any] = []
        self._spacing = spacing
        self.setSpacing(spacing)

    def addItem(self, item: Any) -> None:  # noqa: ANN401
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> Any:  # noqa: ANN401
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> Any:  # noqa: ANN401
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size + QSize(0, 0)

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        x = rect.x()
        y = rect.y()
        line_height = 0
        right = rect.right()
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._spacing
            if next_x - self._spacing > right and line_height > 0:
                x = rect.x()
                y = y + line_height + self._spacing
                next_x = x + hint.width() + self._spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y()


class _VideoCard(QFrame):
    def __init__(
        self,
        info: dict[str, Any],
        existing: bool,
        checked: bool,
        dialog: "UserVideosDialog",
    ) -> None:
        super().__init__()
        self.info = info
        self.bvid = str(info.get("bvid") or "")
        self.dialog = dialog
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFixedWidth(CARD_WIDTH)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        self.cover_label = QLabel("封面")
        self.cover_label.setFixedHeight(COVER_HEIGHT)
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_label.setStyleSheet(
            "background:#242424;border-radius:6px;color:#666;font-size:11px;"
        )

        cover_host = QWidget()
        cover_layout = QVBoxLayout(cover_host)
        cover_layout.setContentsMargins(0, 0, 0, 0)
        cover_layout.addWidget(self.cover_label)

        overlay = QWidget()
        overlay_layout = QHBoxLayout(overlay)
        overlay_layout.setContentsMargins(2, 2, 0, 0)
        self.checkbox = QCheckBox()
        self.checkbox.setEnabled(not existing)
        self.checkbox.setChecked(checked)
        self.checkbox.toggled.connect(self._on_toggle)
        overlay_layout.addWidget(self.checkbox, 0, Qt.AlignmentFlag.AlignLeft)
        overlay_layout.addStretch(1)

        stack = QStackedLayout()
        stack.setStackingMode(QStackedLayout.StackingMode.StackAll)
        stack.addWidget(cover_host)
        stack.addWidget(overlay)
        layout.addLayout(stack)

        title = str(info.get("title") or "")
        if existing:
            title = f"[已存在] {title}"
        self.title_label = QLabel(title)
        self.title_label.setWordWrap(True)
        self.title_label.setMaximumHeight(38)
        layout.addWidget(self.title_label)

        published = str(info.get("publishedAt") or "")[:10]
        self.date_label = QLabel(published)
        self.date_label.setStyleSheet("color:#888;font-size:11px;")
        layout.addWidget(self.date_label)

        if existing:
            self.title_label.setStyleSheet("color:#999;")
            self.date_label.setStyleSheet("color:#777;font-size:11px;")
            self.cover_label.setStyleSheet(
                "background:#1a1a1a;border-radius:6px;color:#555;font-size:11px;"
            )

        cover = str(info.get("cover") or "")
        if cover and not existing:
            self.dialog._load_cover(_thumb(cover), self.cover_label)

        # 让文字/封面标签不拦截鼠标，点击卡片任意位置都能切换勾选
        for label in (self.cover_label, self.title_label, self.date_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def mousePressEvent(self, event) -> None:  # noqa: ANN001, N802
        if self.checkbox.isEnabled():
            self.checkbox.setChecked(not self.checkbox.isChecked())
        super().mousePressEvent(event)

    def _on_toggle(self, checked: bool) -> None:
        self.dialog._toggle(self.bvid, self.info, checked)

    def set_checked(self, checked: bool) -> None:
        self.checkbox.setChecked(checked)


class UserVideosDialog(QDialog):
    itemsToImport = pyqtSignal(list)

    def __init__(
        self,
        parent: QWidget | None,
        client: BiliClient,
        existing_bvids: set[str],
        page_size: int = PAGE_SIZE,
    ) -> None:
        super().__init__(parent)
        self.client = client
        self.existing = existing_bvids
        self.page_size = page_size
        self.mid: int | None = None
        self.page = 1
        self.total = 0
        self.current: list[dict[str, Any]] = []
        self.selected: dict[str, dict[str, Any]] = {}
        self._cards: list[_VideoCard] = []

        self._nam = QNetworkAccessManager(self)
        self._cover_cache: dict[str, QPixmap] = {}
        self._cover_pending: dict[str, list[QLabel]] = {}

        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        self.setWindowTitle("选择用户视频")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.resize(760, 620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        hint = QLabel(
            "输入 UP 主空间链接（或纯数字 mid），例如：\n"
            "https://space.bilibili.com/354325143 或 …/upload/video"
        )
        hint.setStyleSheet("color: #777;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://space.bilibili.com/…")
        self.url_edit.returnPressed.connect(self._load)
        self.load_button = QPushButton("加载")
        self.load_button.clicked.connect(self._load)
        row.addWidget(self.url_edit, 1)
        row.addWidget(self.load_button)
        layout.addLayout(row)

        self.status_label = QLabel("输入链接后点「加载」。")
        self.status_label.setStyleSheet("color: #888;")
        layout.addWidget(self.status_label)

        # 卡片流（滚动区）
        self.flow_container = QWidget()
        self.flow = FlowLayout(self.flow_container)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.flow_container)
        layout.addWidget(scroll, 1)

        nav = QHBoxLayout()
        self.prev_button = QPushButton("上一页")
        self.prev_button.setEnabled(False)
        self.prev_button.clicked.connect(lambda: self._fetch_page(self.page - 1))
        self.select_all_button = QPushButton("全选")
        self.select_all_button.setEnabled(False)
        self.select_all_button.clicked.connect(self._select_all_page)
        self.clear_button = QPushButton("取消选择")
        self.clear_button.setEnabled(False)
        self.clear_button.clicked.connect(self._clear_selection)
        self.page_label = QLabel("")
        self.next_button = QPushButton("下一页")
        self.next_button.setEnabled(False)
        self.next_button.clicked.connect(lambda: self._fetch_page(self.page + 1))
        nav.addWidget(self.prev_button)
        nav.addWidget(self.select_all_button)
        nav.addWidget(self.clear_button)
        nav.addWidget(self.page_label, 1)
        nav.addWidget(self.next_button)
        layout.addLayout(nav)

        buttons_row = QHBoxLayout()
        buttons_row.addStretch(1)
        self.import_button = QPushButton("导入选中")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self._import_clicked)
        self.close_button = QPushButton("关闭")
        self.close_button.clicked.connect(self.reject)
        buttons_row.addWidget(self.import_button)
        buttons_row.addWidget(self.close_button)
        layout.addLayout(buttons_row)

    # ------------------------------------------------------------------ 逻辑
    @staticmethod
    def _parse_mid(text: str) -> int | None:
        match = _USER_RE.search(text)
        if match:
            return int(match.group(1))
        if text.strip().isdigit():
            return int(text.strip())
        return None

    def _load(self) -> None:
        mid = self._parse_mid(self.url_edit.text())
        if not mid:
            self.status_label.setText("无法识别用户链接，请输入 space.bilibili.com/… 或纯数字 mid")
            self.status_label.setStyleSheet("color: #C04040;")
            return
        self.mid = mid
        self.selected.clear()
        self._fetch_page(1)

    def _fetch_page(self, page: int) -> None:
        if self.mid is None:
            return
        try:
            result = self.client.fetch_user_videos(
                self.mid, page=page, page_size=self.page_size
            )
        except BiliError as exc:
            self.status_label.setText(f"加载失败：{exc}")
            self.status_label.setStyleSheet("color: #C04040;")
            return
        self.current = result.get("items") or []
        self.total = int(result.get("total") or 0)
        self.page = page
        self._render()

    def _render(self) -> None:
        # 清空旧卡片
        while self.flow.count():
            item = self.flow.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._cards.clear()

        for info in self.current:
            bvid = str(info.get("bvid") or "")
            card = _VideoCard(info, bvid in self.existing, bvid in self.selected, self)
            self._cards.append(card)
            self.flow.addWidget(card)

        self.flow_container.adjustSize()
        self._update_page_label()
        self.prev_button.setEnabled(self.page > 1)
        self.next_button.setEnabled(self.page * self.page_size < self.total)
        self.select_all_button.setEnabled(any(not (c.bvid in self.existing) for c in self._cards))
        self.clear_button.setEnabled(bool(self.selected))
        self.status_label.setText("已加载。")
        self.status_label.setStyleSheet("color: #888;")
        self._update_ok_state()

    def _toggle(self, bvid: str, info: dict[str, Any], checked: bool) -> None:
        if checked:
            self.selected[bvid] = info
        else:
            self.selected.pop(bvid, None)
        self._update_page_label()
        self._update_ok_state()

    def _select_all_page(self) -> None:
        for card in self._cards:
            if card.bvid in self.existing:
                continue
            self.selected[card.bvid] = card.info
            card.set_checked(True)
        self._update_page_label()
        self._update_ok_state()

    def _clear_selection(self) -> None:
        self.selected.clear()
        for card in self._cards:
            if not (card.bvid in self.existing):
                card.set_checked(False)
        self._update_page_label()
        self._update_ok_state()

    def _update_page_label(self) -> None:
        total_pages = (self.total + self.page_size - 1) // self.page_size
        self.page_label.setText(
            f"第 {self.page} / {max(total_pages, 1)} 页"
            f"（共 {self.total} 个视频，已选 {len(self.selected)} 个）"
        )
        self.clear_button.setEnabled(bool(self.selected))

    def _import_clicked(self) -> None:
        items = self.selected_items()
        if not items:
            return
        self.itemsToImport.emit(items)
        for item in items:
            self.existing.add(str(item.get("bvid") or ""))
        self.selected.clear()
        self._render()
        self.status_label.setText(f"已导入 {len(items)} 个视频，可继续翻页选择。")
        self.status_label.setStyleSheet("color: #2E7D32;")

    def _update_ok_state(self) -> None:
        self.import_button.setEnabled(bool(self.selected))

    # ------------------------------------------------------------------ 封面
    def _load_cover(self, ref: str, label: QLabel) -> None:
        cached = self._cover_cache.get(ref)
        if cached is not None:
            label.setPixmap(cached)
            label.setText("")
            return
        pending = self._cover_pending.setdefault(ref, [])
        if label not in pending:
            pending.append(label)
        if len(pending) > 1:
            return
        request = QNetworkRequest(QUrl(ref))
        request.setRawHeader(b"Referer", b"https://www.bilibili.com/")
        request.setRawHeader(b"User-Agent", USER_AGENT.encode("utf-8"))
        request.setTransferTimeout(12000)
        reply = self._nam.get(request)

        def done() -> None:
            data = bytes(reply.readAll())
            reply.deleteLater()
            pixmap = QPixmap()
            pixmap.loadFromData(data)
            labels = self._cover_pending.pop(ref, [])
            if pixmap.isNull():
                return
            scaled = pixmap.scaled(
                CARD_WIDTH - 16,
                COVER_HEIGHT,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._cover_cache[ref] = scaled
            for target in labels:
                try:
                    target.setPixmap(scaled)
                    target.setText("")
                except RuntimeError:
                    pass

        reply.finished.connect(done)

    def selected_items(self) -> list[dict[str, Any]]:
        return list(self.selected.values())
