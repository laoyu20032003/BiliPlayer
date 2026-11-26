#!/usr/bin/env python3
"""给每个绳结目录加一条「本地演示」视频条目（localVideo），指向 libraries/knots/assets/<id>.mp4。"""

from __future__ import annotations

import json
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KNOTS_DIR = REPO / "libraries" / "knots"
CFG = KNOTS_DIR / "config.json"
# 外部暂存目录（含 knot_config.json），可用环境变量 KNOTS_STAGING 覆盖
STAGING_ROOT = Path(os.environ.get("KNOTS_STAGING", KNOTS_DIR / "_staging"))
SRC_CONFIG = STAGING_ROOT / "knots_config.json"


def main() -> int:
    src = json.loads(SRC_CONFIG.read_text(encoding="utf-8"))
    name_to_id: dict[str, str] = {}
    for group in src["categories"] + src["types"]:
        for knot in group["knots"]:
            name_to_id[knot["name"]] = knot["id"]

    data = json.loads(CFG.read_text(encoding="utf-8"))

    # 收集已有 id，避免重复
    used_ids: set[str] = set()

    def collect(node: object) -> None:
        if isinstance(node, dict):
            nid = node.get("id")
            if isinstance(nid, str):
                used_ids.add(nid)
            for value in node.values():
                collect(value)
        elif isinstance(node, list):
            for item in node:
                collect(item)

    collect(data)

    added = 0
    skipped = 0
    missing_mp4: list[str] = []

    def walk(node: object) -> None:
        nonlocal added, skipped
        if isinstance(node, dict):
            kids = node.get("albums") or []
            if not kids and isinstance(node.get("items"), list):
                title = node.get("title")
                src_id = name_to_id.get(title)
                if src_id:
                    mp4 = f"{src_id}.mp4"
                    if not (KNOTS_DIR / "assets" / mp4).is_file():
                        missing_mp4.append(mp4)
                    else:
                        base = "vid_local_" + src_id.lower()
                        uid = base
                        n = 2
                        while uid in used_ids:
                            uid = f"{base}_{n}"
                            n += 1
                        used_ids.add(uid)
                        node["items"].insert(
                            0,
                            {"id": uid, "kind": "video", "title": "本地演示", "localVideo": mp4},
                        )
                        added += 1
                else:
                    skipped += 1
            for child in kids:
                walk(child)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data["library"]["root"])
    CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"添加本地演示条目: {added}")
    print(f"无对应 source 的叶目录（跳过）: {skipped}")
    if missing_mp4:
        print(f"缺失 mp4 文件: {len(missing_mp4)}")
        for name in missing_mp4[:5]:
            print("  -", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
