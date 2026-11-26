#!/usr/bin/env python3
"""把 chinese_knots 的方形 PNG 扩充成 16:9 矩形封面，导入 covers 并生成 cover-map。"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[3]
KNOTS_DIR = REPO / "libraries" / "knots"
# 外部暂存目录，可用环境变量 KNOTS_STAGING 覆盖
STAGING_ROOT = Path(os.environ.get("KNOTS_STAGING", KNOTS_DIR / "_staging"))
SRC_DIR = STAGING_ROOT / "assets" / "chinese_knots"

sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.assets import import_image  # noqa: E402


def main() -> int:
    files = sorted(SRC_DIR.glob("*.png"))
    lines = ["# 中国结封面映射（名称 → 封面文件）", "", "| 名称 | 封面文件 |", "| --- | --- |"]
    for source in files:
        name = source.stem
        with Image.open(source) as im:
            rgb = im.convert("RGB")
            bg = rgb.getpixel((0, 0))  # 背景色（黑）
            h = rgb.height
            new_w = round(h * 16 / 9)
            canvas = Image.new("RGB", (new_w, h), bg)
            canvas.paste(rgb, ((new_w - rgb.width) // 2, 0))
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            canvas.save(tmp.name, "JPEG", quality=90)
            tmp_path = Path(tmp.name)
        ref, _ = import_image(tmp_path, flavor="knots")
        tmp_path.unlink(missing_ok=True)
        filename = ref.rsplit("/", 1)[-1]
        lines.append(f"| {name} | {filename} |")

    (KNOTS_DIR / "chinese-knots-cover-map.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(f"已导入 {len(files)} 张，写 chinese-knots-cover-map.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
