#!/usr/bin/env python3
"""为 chinesecalligraphy flavor 生成「书」启动图标（各密度 mipmap）+ app_name。"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter

BASE = (
    Path(__file__).resolve().parents[3]
    / "BiliPlayer"
    / "android"
    / "app"
    / "src"
    / "chinesecalligraphy"
    / "res"
)
SIZES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
BG = QColor("#FB7299")   # 主色（B 站粉，来自 config branding.accentColor）
FG = QColor("#FFFFFF")   # 白色「书」


def main() -> int:
    app = QGuiApplication([])
    QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\msyhbd.ttc")
    for density, size in SIZES.items():
        img = QImage(size, size, QImage.Format.Format_ARGB32)
        img.fill(BG)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Microsoft YaHei", int(size * 0.6), QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(FG)
        painter.drawText(img.rect(), Qt.AlignmentFlag.AlignCenter, "书")
        painter.end()
        out = BASE / f"mipmap-{density}" / "ic_launcher.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(out))
        print(f"{density}: {size}x{size} -> {out}")

    strings = BASE / "values" / "strings.xml"
    strings.parent.mkdir(parents=True, exist_ok=True)
    strings.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<resources>\n'
        '    <string name="app_name">中国书法</string>\n'
        '</resources>\n',
        encoding="utf-8",
    )
    print("app_name ->", strings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
