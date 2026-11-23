#!/usr/bin/env python3
"""为播放库第一级目录生成一致风格的封面（矩形 16:9、无文字、色调统一）。

用法（在 BiliManager 目录下执行）：
  py -3.12 tools/gen_dir_covers.py
  py -3.12 tools/gen_dir_covers.py --json libraries/story/config.json
"""

from __future__ import annotations

import argparse
import colorsys
import json
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSON = PROJECT_ROOT.parent / "libraries" / "music" / "config.json"

sys.path.insert(0, str(PROJECT_ROOT))

from bilimgr.assets import import_image  # noqa: E402
from PIL import Image  # noqa: E402

W, H = 960, 540  # 16:9 矩形
_SAT = 0.52  # 统一饱和度
_ACCENT_L = 0.40  # 底部亮色明度
_DARK_L = 0.13  # 顶部暗色明度


def _rgb(hue: float, lightness: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hls_to_rgb(hue, lightness, _SAT)
    return int(r * 255), int(g * 255), int(b * 255)


def make_gradient(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    """垂直渐变：顶暗 → 底亮，无文字。"""
    column = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / (H - 1)
        color = (
            int(top[0] + (bottom[0] - top[0]) * t),
            int(top[1] + (bottom[1] - top[1]) * t),
            int(top[2] + (bottom[2] - top[2]) * t),
        )
        column.putpixel((0, y), color)
    return column.resize((W, H), Image.Resampling.BILINEAR)


def main() -> int:
    parser = argparse.ArgumentParser(description="为第一级目录生成一致风格封面")
    parser.add_argument("--json", default=str(DEFAULT_JSON))
    args = parser.parse_args()

    json_path = Path(args.json)
    if not json_path.is_file():
        print(f"找不到配置文件：{json_path}")
        return 1
    flavor = json_path.parent.name
    data = json.loads(json_path.read_text(encoding="utf-8"))
    root = data["library"]["root"]
    dirs = root.get("albums") or []
    if not dirs:
        print("第一级没有目录")
        return 1

    updated = 0
    for index, album in enumerate(dirs):
        hue = (index / len(dirs)) % 1.0  # 10 个均匀分布色相，饱和/明度统一
        accent = _rgb(hue, _ACCENT_L)
        dark = _rgb(hue, _DARK_L)
        image = make_gradient(dark, accent)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            image.save(tmp.name, "JPEG", quality=90)
            tmp_path = Path(tmp.name)
        try:
            ref, _path = import_image(tmp_path, flavor=flavor)
        finally:
            tmp_path.unlink(missing_ok=True)
        album["cover"] = ref
        updated += 1
        print(f"[OK] {album.get('title')} -> {ref}")

    json_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\n已为 {updated} 个第一级目录生成封面，写回 {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
