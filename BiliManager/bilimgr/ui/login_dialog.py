"""扫码登录对话框：申请二维码 → 轮询 → 保存 Cookie。

要点：
- 打开对话框自动申请二维码；
- 二维码按设备像素比做整数倍渲染，不做平滑缩放（否则高分屏上会糊、手机读错码）；
- 刷新时用 generation 丢弃旧请求的回调，避免旧二维码的“已过期”覆盖新二维码。
"""

from __future__ import annotations

import io
from collections.abc import Callable
from typing import Any

import segno
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap, QShowEvent
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..bili.api import BiliClient
from ..bili.session import SessionError, SessionStore

RunTask = Callable[[Callable[[], Any], Callable[[Any], None], Callable[[str], None]], None]

QR_LABEL_SIZE = 320
QR_TARGET_SIZE = 300


class LoginDialog(QDialog):
    def __init__(
        self,
        run_task: RunTask,
        client: BiliClient,
        store: SessionStore,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.run_task = run_task
        self.client = client
        self.store = store
        self.profile: dict[str, Any] | None = None

        self._key: str | None = None
        self._polling = False
        self._requested = False
        self._generation = 0

        self._timer = QTimer(self)
        self._timer.setInterval(800)
        self._timer.timeout.connect(self._poll)

        self.setWindowTitle("登录哔哩哔哩")
        self.setModal(True)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("扫码登录")
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        hint = QLabel("打开手机哔哩哔哩 App → 扫一扫。二维码约 3 分钟有效，过期请点刷新。")
        hint.setStyleSheet("color: #777;")
        hint.setWordWrap(True)

        self.qr_label = QLabel("正在申请二维码…")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setFixedSize(QR_LABEL_SIZE, QR_LABEL_SIZE)
        self.qr_label.setStyleSheet(
            "background: #FFFFFF; border-radius: 12px; color: #333;"
        )

        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet("color: #777;")

        self.refresh_button = QPushButton("刷新二维码")
        self.refresh_button.clicked.connect(self.start)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.cancel_button)

        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.qr_label, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.status_label)
        layout.addLayout(buttons)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._requested:
            self.start()

    # ------------------------------------------------------------------ 流程
    def start(self) -> None:
        self._requested = True
        self._generation += 1
        generation = self._generation
        self._timer.stop()
        self._timer.setInterval(800)
        self._key = None
        self.qr_label.setText("正在申请二维码…")
        self.qr_label.setPixmap(QPixmap())
        self.status_label.setStyleSheet("color: #777;")
        self.status_label.setText("正在申请二维码…")
        self.refresh_button.setEnabled(False)
        self.run_task(
            self.client.request_qr,
            lambda data: self._on_qr(data, generation),
            lambda message: self._on_error(message, generation),
        )

    def _on_qr(self, data: Any, generation: int) -> None:
        if generation != self._generation:
            return
        self._key = str(data["qrcode_key"])
        dpr = self.devicePixelRatioF()
        pixmap = _render_qr_pixmap(str(data["url"]), int(QR_TARGET_SIZE * dpr))
        if pixmap is not None:
            pixmap.setDevicePixelRatio(dpr)
            self.qr_label.setPixmap(pixmap)
        else:
            self.qr_label.setText("二维码生成失败，请刷新")
        self.status_label.setText("等待扫码")
        self.refresh_button.setEnabled(True)
        self._timer.start()

    def _poll(self) -> None:
        if self._polling or not self._key:
            return
        self._polling = True
        generation = self._generation
        key = self._key
        self.run_task(
            lambda: self.client.poll_qr(key),
            lambda result: self._on_poll(result, generation, key),
            lambda message: self._on_poll_error(message, generation, key),
        )

    def _on_poll(self, result: Any, generation: int, key: str) -> None:
        self._polling = False
        if generation != self._generation or key != self._key:
            return
        if result.status == "confirmed":
            self._timer.stop()
            cookies = result.cookies or {}
            if not cookies:
                self._on_error("登录成功但未拿到 Cookie，请刷新二维码重试", generation)
                return
            try:
                self.store.save(cookies)
            except SessionError as exc:
                self._on_error(f"凭据保存失败：{exc}", generation)
                return
            self.client.set_cookies(cookies)
            self.status_label.setStyleSheet("color: #777;")
            self.status_label.setText("登录成功，正在读取用户信息…")
            self.run_task(
                self.client.nav,
                self._on_nav,
                lambda message: self._on_error(message, generation),
            )
            return
        if result.status == "expired":
            self._timer.stop()
            self.status_label.setStyleSheet("color: #C04040;")
            self.status_label.setText("二维码已失效，请点「刷新二维码」重新获取")
            return
        if result.status == "scanned":
            self._timer.setInterval(300)
        else:
            self._timer.setInterval(800)
        self.status_label.setText(result.message or "等待扫码")

    def _on_nav(self, data: Any) -> None:
        self.profile = {
            "mid": data.get("mid"),
            "uname": data.get("uname"),
            "face": data.get("face"),
            "vipStatus": data.get("vipStatus", 0),
        }
        self.accept()

    def _on_error(self, message: str, generation: int) -> None:
        if generation != self._generation:
            return
        self._polling = False
        self._timer.stop()
        self.status_label.setStyleSheet("color: #C04040;")
        self.status_label.setText(message)
        self.refresh_button.setEnabled(True)

    def _on_poll_error(self, message: str, generation: int, key: str) -> None:
        if generation != self._generation or key != self._key:
            return
        # 单次轮询失败不终止登录，继续等下一次。
        self._polling = False
        self.status_label.setStyleSheet("color: #B08030;")
        self.status_label.setText(f"网络波动：{message}")

    def done(self, result: int) -> None:
        self._generation += 1
        self._timer.stop()
        super().done(result)


def _render_qr_pixmap(text: str, target_px: int) -> QPixmap | None:
    """按整数倍模块渲染，保证每个模块都是完整像素，避免缩放糊掉。"""
    try:
        qr = segno.make(text, error="q")
        module_count = qr.symbol_size(border=4)[0]
        scale = max(1, target_px // module_count)
        buffer = io.BytesIO()
        qr.save(
            buffer,
            kind="png",
            scale=scale,
            border=4,
            dark="#000000",
            light="#FFFFFF",
        )
        pixmap = QPixmap()
        if not pixmap.loadFromData(buffer.getvalue()):
            return None
        return pixmap
    except Exception:  # noqa: BLE001 - 二维码内容异常时保持占位
        return None
