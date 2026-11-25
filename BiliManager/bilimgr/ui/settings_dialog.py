"""应用设置对话框：集中放置编辑器的可配置项，后续可继续追加。"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QSpinBox,
)

from ..settings import app_settings, set_app_setting


class SettingsDialog(QDialog):
    def __init__(self, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setModal(True)

        current = app_settings()
        layout = QFormLayout(self)

        # 可用性检查间隔
        self.delay_spin = QDoubleSpinBox(self)
        self.delay_spin.setRange(0.0, 10.0)
        self.delay_spin.setSingleStep(0.05)
        self.delay_spin.setDecimals(2)
        self.delay_spin.setSuffix(" 秒")
        self.delay_spin.setValue(float(current.get("availabilityDelay", 0.3)))
        self.delay_spin.setToolTip(
            "可用性检查每个请求的基线间隔；越大越不容易触发 B 站风控（-352 / -412）"
        )
        layout.addRow("可用性检查间隔", self.delay_spin)

        # 每批请求数量
        self.batch_spin = QSpinBox(self)
        self.batch_spin.setRange(1, 10000)
        self.batch_spin.setSuffix(" 个")
        self.batch_spin.setValue(int(current.get("availabilityBatchSize", 150)))
        self.batch_spin.setToolTip("每检查这么多项就主动停一会儿，避免同 IP 在窗口内累积过多请求")
        layout.addRow("每批检查数量", self.batch_spin)

        # 批间冷却
        self.cooldown_spin = QSpinBox(self)
        self.cooldown_spin.setRange(0, 3600)
        self.cooldown_spin.setSuffix(" 秒")
        self.cooldown_spin.setValue(int(current.get("availabilityBatchCooldown", 90)))
        self.cooldown_spin.setToolTip("批间冷却时长，用于排空 B 站风控的累积窗口")
        layout.addRow("批间冷却", self.cooldown_spin)

        # 撞墙长停
        self.long_pause_spin = QSpinBox(self)
        self.long_pause_spin.setRange(0, 7200)
        self.long_pause_spin.setSuffix(" 秒")
        self.long_pause_spin.setValue(int(current.get("availabilityLongPause", 600)))
        self.long_pause_spin.setToolTip("遇到 -352/-412/-799 风控后的长停时长，等窗口排空后继续")
        layout.addRow("风控长停", self.long_pause_spin)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def apply(self) -> None:
        set_app_setting("availabilityDelay", self.delay_spin.value())
        set_app_setting("availabilityBatchSize", self.batch_spin.value())
        set_app_setting("availabilityBatchCooldown", self.cooldown_spin.value())
        set_app_setting("availabilityLongPause", self.long_pause_spin.value())
