#!/usr/bin/env python3
"""把 3D 绳结的 SVG 图标转成两种色调的封面，导入并映射到 knots config。

- 应用场景（categories）→ 浅蓝调
- 结的类型（types）→ 浅琥珀调
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QGuiApplication, QImage, QPainter, QColor
from PyQt6.QtSvg import QSvgRenderer

REPO = Path(__file__).resolve().parents[3]  # 仓库根（脚本在 libraries/knots/tools/）
# 外部暂存目录（含 knot_config.json 与 assets），可用环境变量 KNOTS_STAGING 覆盖
STAGING_ROOT = Path(os.environ.get("KNOTS_STAGING", KNOTS_DIR / "_staging"))
SRC_DIR = STAGING_ROOT / "assets"
SRC_CONFIG = STAGING_ROOT / "knots_config.json"
KNOTS_DIR = REPO / "libraries" / "knots"

sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.assets import import_image  # noqa: E402

TONE = {
    "category": QColor("#D6E8F5"),  # 应用场景：浅蓝
    "type": QColor("#FAE6C3"),      # 结的类型：浅琥珀
}
ICON_COLOR = "#263238"  # 深色，替换 SVG 里的白色，保证在浅底上对比度


def render_icon(svg_path: Path, size: int = 400) -> QImage:
    text = svg_path.read_text(encoding="utf-8")
    for white in ("#ffffff", "#FFFFFF", "#fff", "#FFF", "white"):
        text = text.replace(f'fill="{white}"', f'fill="{ICON_COLOR}"')
        text = text.replace(f'fill:{white}', f'fill:{ICON_COLOR}')
    renderer = QSvgRenderer(QByteArray(text.encode("utf-8")))
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    renderer.render(painter)
    painter.end()
    return img


def make_cover(svg_path: Path, tone: str, w: int = 960, h: int = 540) -> QImage:
    icon = render_icon(svg_path, 380)
    cover = QImage(w, h, QImage.Format.Format_RGB32)
    cover.fill(TONE[tone])
    painter = QPainter(cover)
    painter.drawImage((w - icon.width()) // 2, (h - icon.height()) // 2, icon)
    painter.end()
    return cover


def main() -> int:
    app = QGuiApplication([])

    src = json.loads(SRC_CONFIG.read_text(encoding="utf-8"))
    # icon 文件名 -> (name, tone)
    icon_map: dict[str, tuple[str, str]] = {}
    for c in src.get("categories") or []:
        if c.get("icon"):
            icon_map[Path(c["icon"]).name] = (c["name"], "category")
    for t in src.get("types") or []:
        if t.get("icon"):
            icon_map[Path(t["icon"]).name] = (t["name"], "type")

    print(f"共 {len(icon_map)} 个图标（category + type）")

    # 1. 转换 + 导入 + 记录 name -> (filename, tone)
    name_ref: dict[str, tuple[str, str]] = {}
    for svg_name, (name, tone) in sorted(icon_map.items(), key=lambda kv: kv[1][0]):
        svg_path = SRC_DIR / svg_name
        if not svg_path.is_file():
            print(f"  缺失 SVG: {svg_name}")
            continue
        cover = make_cover(svg_path, tone)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            cover.save(tmp.name, "JPEG", 90)
            tmp_path = Path(tmp.name)
        ref, _ = import_image(tmp_path, flavor="knots")
        tmp_path.unlink(missing_ok=True)
        filename = ref.rsplit("/", 1)[-1]
        name_ref[name] = (filename, tone)

    # 2. 写 cover-map
    lines = ["# 封面映射（名称 → 封面文件）", "", "| 名称 | 封面文件 | 色调 |", "| --- | --- | --- |"]
    for name, (filename, tone) in sorted(name_ref.items()):
        tone_label = "应用场景" if tone == "category" else "结的类型"
        lines.append(f"| {name} | {filename} | {tone_label} |")
    (KNOTS_DIR / "cover-map.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"cover-map: {len(name_ref)} 条")

    # 3. 映射到 config.json
    cfg_path = KNOTS_DIR / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    root = cfg["library"]["root"]

    def _norm(s: str) -> str:
        return (
            s.replace("与", "")
            .replace("系列", "")
            .replace("·", "")
            .replace("(", "")
            .replace(")", "")
            .replace("（", "")
            .replace("）", "")
        )

    # 名称对不上的手动映射
    OVERRIDES = {"戏剧影视": "戏剧与电影"}

    def find_icon(name: str) -> str | None:
        """按名称模糊匹配 source 图标。"""
        key = OVERRIDES.get(name, name)
        target = _norm(key)
        for src_name, (filename, _tone) in name_ref.items():
            base = _norm(src_name)
            if target == base or target in base or base in target:
                return filename
        return None

    mapped = 0
    unmapped: list[str] = []

    # 先清除 activity/type 子树里已有的 cover，避免上次残留的错误映射
    for top in root.get("albums") or []:
        if top.get("id") in ("activity", "type"):

            def clear(node: dict) -> None:
                node.pop("cover", None)
                for child in node.get("albums") or []:
                    clear(child)

            clear(top)

    def apply_cover(node: dict, title: str) -> None:
        nonlocal mapped
        filename = find_icon(title)
        if filename:
            node["cover"] = f"asset://assets/knots/{filename}"
            mapped += 1
        else:
            unmapped.append(title)

    for top in root.get("albums") or []:
        if top.get("id") == "type":
            # 结构类型：映射子目录（套结/环状结/…）
            for sub in top.get("albums") or []:
                apply_cover(sub, str(sub.get("title") or ""))
        elif top.get("id") == "activity":
            # 活动场景：映射「组 → 叶子」层（户外→露营、攀岩·登山…）
            for group in top.get("albums") or []:
                for leaf in group.get("albums") or []:
                    apply_cover(leaf, str(leaf.get("title") or ""))

    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已映射 {mapped} 个目录封面")
    if unmapped:
        print(f"未映射 {len(unmapped)} 个：")
        for t in unmapped:
            print("  -", t)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
