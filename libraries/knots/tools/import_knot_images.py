#!/usr/bin/env python3
"""把 3D 绳结的单个绳结图片（webp）导入到 knots covers 并生成映射。"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]  # 仓库根（脚本在 libraries/knots/tools/）
# 外部暂存目录（含 knot_config.json 与 assets），可用环境变量 KNOTS_STAGING 覆盖
STAGING_ROOT = Path(os.environ.get("KNOTS_STAGING", KNOTS_DIR / "_staging"))
SRC_CONFIG = STAGING_ROOT / "knots_config.json"
SRC_KNOTS = STAGING_ROOT / "assets" / "knots"
KNOTS_DIR = REPO / "libraries" / "knots"

sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.assets import import_image  # noqa: E402


def main() -> int:
    src = json.loads(SRC_CONFIG.read_text(encoding="utf-8"))

    # name -> image 文件名（按名字去重）
    knots: dict[str, str] = {}
    for group in list(src.get("categories") or []) + list(src.get("types") or []):
        for k in group.get("knots") or []:
            if k.get("name") and k.get("image"):
                knots[k["name"]] = Path(k["image"]).name
    print(f"唯一绳结数: {len(knots)}")

    # 导入 + 记录 name -> cover 文件名
    name_ref: dict[str, str] = {}
    missing: list[str] = []
    for name, image in sorted(knots.items(), key=lambda kv: kv[0]):
        p = SRC_KNOTS / image
        if not p.is_file():
            missing.append(image)
            continue
        ref, _ = import_image(p, flavor="knots")
        name_ref[name] = ref.rsplit("/", 1)[-1]

    # 写 knots-cover-map.md
    lines = ["# 绳结封面映射（绳结名 → 封面文件）", "", "| 绳结 | 封面文件 |", "| --- | --- |"]
    for name, filename in sorted(name_ref.items()):
        lines.append(f"| {name} | {filename} |")
    (KNOTS_DIR / "knots-cover-map.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"已导入 {len(name_ref)} 张，写 knots-cover-map.md")
    if missing:
        print(f"缺失 {len(missing)} 张:", missing[:5])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
