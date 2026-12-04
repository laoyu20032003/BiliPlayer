"""增加内容对话框：单个视频 / 单个合集 / 从合集平铺多个子项。"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ..bili.urls import BiliUrlError, parse_bilibili_url

_MODE_TEXT = {
    "video": {
        "title": "增加单个视频",
        "hint": "只添加这一个视频；即使它属于某个合集，也不会展开合集。\n"
        "支持视频链接、BV 号 / av 号、分 P。",
        "placeholder": "https://www.bilibili.com/video/BV…   或 BV 号 / av 号",
    },
    "collection_live": {
        "title": "增加单个合集",
        "hint": "必须是合集链接；只创建一个合集节点，内容可在右键菜单「刷新合集」跟随更新。",
        "placeholder": "https://space.bilibili.com/…/channel/collectiondetail?sid=…",
    },
    "collection_flat": {
        "title": "从合集中添加多个子项",
        "hint": "必须是合集链接；把合集里的子项（视频 / 分P视频组）平铺追加到当前目录。\n"
        "这是快照：合集以后新增的内容不会自动出现。",
        "placeholder": "https://space.bilibili.com/…/channel/collectiondetail?sid=…",
    },
    "user": {
        "title": "增加用户视频",
        "hint": "输入用户视频列表链接（list/<mid> 或 space.bilibili.com/<mid>），创建一个「用户全部视频」节点，双击展开全部视频。",
        "placeholder": "https://www.bilibili.com/list/<mid>   或 https://space.bilibili.com/<mid>",
    },
}


class AddContentDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, mode: str = "video") -> None:
        super().__init__(parent)
        if mode == "collection":  # 兼容旧调用
            mode = "collection_flat"
        if mode not in _MODE_TEXT:
            mode = "video"
        self.mode = mode
        text = _MODE_TEXT[mode]
        self.setWindowTitle(text["title"])
        self.setMinimumWidth(500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        title = QLabel(text["title"])
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        hint = QLabel(text["hint"])
        hint.setStyleSheet("color: #777;")
        hint.setWordWrap(True)

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(text["placeholder"])
        self.url_edit.returnPressed.connect(self._on_accept)

        self.type_label = QLabel("识别为：—")
        self.type_label.setStyleSheet("color: #888;")

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("增加")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.buttons.accepted.connect(self._on_accept)
        self.buttons.rejected.connect(self.reject)
        self.url_edit.textChanged.connect(self._update_ok_state)

        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.url_edit)
        layout.addWidget(self.type_label)
        layout.addWidget(self.buttons)

    def value(self) -> str:
        return self.url_edit.text().strip()

    def _update_ok_state(self) -> None:
        ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        raw = self.value()
        if not raw:
            ok_button.setEnabled(False)
            self.type_label.setText("识别为：—")
            self.type_label.setStyleSheet("color: #888;")
            return
        try:
            target = parse_bilibili_url(raw)
        except BiliUrlError as exc:
            ok_button.setEnabled(False)
            self.type_label.setText(f"无法识别：{exc}")
            self.type_label.setStyleSheet("color: #C04040;")
            return

        if self.mode == "video":
            if target.kind != "video":
                ok_button.setEnabled(False)
                self.type_label.setText(
                    "这是合集链接；请用「增加单个合集」或「从合集中添加多个子项」"
                )
                self.type_label.setStyleSheet("color: #C04040;")
                return
            ok_button.setEnabled(True)
            self.type_label.setText(f"识别为：{target.label}")
            self.type_label.setStyleSheet("color: #2E7D32;")
            return

        if self.mode == "user":
            if target.kind != "user":
                ok_button.setEnabled(False)
                self.type_label.setText("这里需要用户视频链接（list/<mid> 或 space.bilibili.com/<mid>）")
                self.type_label.setStyleSheet("color: #C04040;")
                return
            ok_button.setEnabled(True)
            self.type_label.setText(f"识别为：{target.label}（将创建可刷新节点）")
            self.type_label.setStyleSheet("color: #2E7D32;")
            return

        if target.kind != "collection":
            ok_button.setEnabled(False)
            self.type_label.setText("这里需要合集链接；单个视频请用「增加单个视频」")
            self.type_label.setStyleSheet("color: #C04040;")
            return
        ok_button.setEnabled(True)
        suffix = (
            "将创建可刷新节点"
            if self.mode == "collection_live"
            else "将平铺为子项（视频 / 视频组）"
        )
        self.type_label.setText(f"识别为：合集（{suffix}）")
        self.type_label.setStyleSheet("color: #2E7D32;")

    def _on_accept(self) -> None:
        ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button.isEnabled() and self.value():
            self.accept()
