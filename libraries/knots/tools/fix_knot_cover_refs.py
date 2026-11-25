#!/usr/bin/env python3
"""修复 knots config.json 里引用的旧绳结封面（扩充 16:9 后文件名变了）。"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]  # 仓库根
KNOTS_DIR = REPO / "libraries" / "knots"
CFG = KNOTS_DIR / "config.json"


def main() -> int:
    # 绳结名 -> 新封面文件名（来自 knots-cover-map.md）
    name_to_new: dict[str, str] = {}
    km = KNOTS_DIR / "knots-cover-map.md"
    for line in km.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| (.+?) \| (cover-[0-9a-f]+\.\w+) \|", line)
        if m:
            name_to_new[m.group(1).strip()] = m.group(2)

    data = json.loads(CFG.read_text(encoding="utf-8"))
    updated = 0
    stale: list[str] = []

    def walk(node: object) -> None:
        nonlocal updated
        if isinstance(node, dict):
            title = node.get("title")
            cover = node.get("cover")
            if isinstance(title, str) and isinstance(cover, str) and cover.startswith("asset://assets/knots/"):
                new = name_to_new.get(title.strip())
                if new and not cover.endswith(new):
                    node["cover"] = f"asset://assets/knots/{new}"
                    updated += 1
                elif not new:
                    stale.append(title)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"更新 {updated} 个绳结封面引用")
    if stale:
        print(f"标题未匹配到 knots-cover-map 的 {len(stale)} 个：")
        for t in stale[:10]:
            print("  -", t)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
