#!/usr/bin/env python3
"""把某个素材目录里的方形图扩充成 16:9 矩形封面，导入 covers 并生成 cover-map。

用法：
  py -3.12 tools/import_flat_covers.py --src "D:\\Doubao\\Knots\\assets\\pankou" --out pankou-cover-map.md
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[3]
KNOTS_DIR = REPO / "libraries" / "knots"

sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.assets import import_image  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="方形图 → 16:9 封面 + cover-map")
    parser.add_argument("--src", required=True, help="素材目录")
    parser.add_argument("--out", required=True, help="cover-map 文件名（写到 libraries/knots/）")
    args = parser.parse_args()

    src_dir = Path(args.src)
    files = sorted(
        p for p in src_dir.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
    )
    lines = ["# 封面映射（名称 → 封面文件）", "", "| 名称 | 封面文件 |", "| --- | --- |"]
    for source in files:
        with Image.open(source) as im:
            rgb = im.convert("RGB")
            bg = rgb.getpixel((0, 0))
            h = rgb.height
            new_w = round(h * 16 / 9)
            canvas = Image.new("RGB", (new_w, h), bg)
            canvas.paste(rgb, ((new_w - rgb.width) // 2, 0))
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            canvas.save(tmp.name, "JPEG", quality=90)
            tmp_path = Path(tmp.name)
        ref, _ = import_image(tmp_path, flavor="knots")
        tmp_path.unlink(missing_ok=True)
        lines.append(f"| {source.stem} | {ref.rsplit('/', 1)[-1]} |")

    out_path = KNOTS_DIR / args.out
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已导入 {len(files)} 张，写 {out_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
