#!/usr/bin/env python3
"""规范化 knots config.json 里的播放条目，修复 schema 违规。

- kind: collection / videoGroup -> video
- id: 转小写（BV 号等大写）
- cover: http:// -> https://
- durationSeconds: None -> 移除
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CFG = REPO / "libraries" / "knots" / "config.json"


def fix_item(item: dict) -> None:
    kind = item.get("kind")
    if kind in ("collection", "videoGroup"):
        item["kind"] = "video"
    nid = item.get("id")
    if isinstance(nid, str):
        item["id"] = nid.lower()
    cover = item.get("cover")
    if isinstance(cover, str) and cover.startswith("http://"):
        item["cover"] = "https://" + cover[len("http://"):]
    if item.get("durationSeconds") is None:
        item.pop("durationSeconds", None)


def main() -> int:
    data = json.loads(CFG.read_text(encoding="utf-8"))
    fixed = 0

    def walk(node: object) -> None:
        nonlocal fixed
        if isinstance(node, dict):
            if isinstance(node.get("items"), list):
                for item in node["items"]:
                    if isinstance(item, dict):
                        fix_item(item)
                        fixed += 1
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"规范化 {fixed} 个条目")

    import sys

    sys.path.insert(0, str(REPO / "BiliManager"))
    from bilimgr.document import LibraryDocument

    doc = LibraryDocument.load(CFG)
    issues = doc.validate()
    print("剩余校验问题数:", len(issues))
    for i in issues[:8]:
        print("  ", i)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
