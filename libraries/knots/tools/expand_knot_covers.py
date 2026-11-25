#!/usr/bin/env python3
"""把 knots covers 里的方形图（1:1）扩充成 16:9：左右用背景色填充，替换原图并更新映射。"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[3]  # 仓库根
KNOTS_DIR = REPO / "libraries" / "knots"
COVERS_DIR = KNOTS_DIR / "covers"

sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.assets import import_image  # noqa: E402


def main() -> int:
    # 找出方形图（宽高相等）
    square: list[Path] = []
    for p in COVERS_DIR.glob("*.jpg"):
        with Image.open(p) as im:
            if im.width == im.height:
                square.append(p)

    old_to_new: dict[str, str] = {}
    for p in square:
        with Image.open(p) as im:
            rgb = im.convert("RGB")
            bg = rgb.getpixel((0, 0))  # 背景色（取左上角）
            h = rgb.height
            new_w = round(h * 16 / 9)
            canvas = Image.new("RGB", (new_w, h), bg)
            canvas.paste(rgb, ((new_w - rgb.width) // 2, 0))
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            canvas.save(tmp.name, "JPEG", quality=90)
            tmp_path = Path(tmp.name)
        ref, _ = import_image(tmp_path, flavor="knots")
        tmp_path.unlink(missing_ok=True)
        new_name = ref.rsplit("/", 1)[-1]
        old_to_new[p.name] = new_name
        p.unlink()  # 删除旧图

    print(f"扩充 {len(old_to_new)} 张方形图")

    # 更新 knots-cover-map.md
    km = KNOTS_DIR / "knots-cover-map.md"
    if km.is_file():
        text = km.read_text(encoding="utf-8")
        for old, new in old_to_new.items():
            text = re.sub(rf"\b{re.escape(old)}\b", new, text)
        km.write_text(text, encoding="utf-8")
        print("已更新 knots-cover-map.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
