#!/usr/bin/env python3
"""把 calligraphers.json 里的「一句话定位 + 代表作」写进 config.json 的专辑 description。

- 只改 `书法` / `书法家` 组下、且 title 与 calligraphers.json 的 dir 完全一致的专辑。
- 不新增、不删除专辑（DROPPED 里的专辑会被移除，见下）。
- 写入前自动备份 config.json。

用法（任意目录）：
  py -3.12 tools/apply_intros.py --dry-run
  py -3.12 tools/apply_intros.py
"""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

FLAVOR = Path(__file__).resolve().parents[1]
CFG = FLAVOR / "config.json"
SRC = FLAVOR / "tools" / "calligraphers.json"
GROUP = "书法家"

# 明确要从「书法家」目录移出的条目（空目录，无 items/albums）
DROPPED = {"齐白石（1864-1957）", "范曾 1938"}


def build_description(entry: dict) -> str:
    role = str(entry.get("role") or "").strip()
    works = [str(w).strip() for w in (entry.get("works") or []) if str(w).strip()]
    if not role:
        return ""
    if not works:
        return role
    return f"{role} 代表作：{'、'.join(works[:4])}。"


def main() -> int:
    ap = argparse.ArgumentParser(description="写入书法家简介")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    data = json.loads(CFG.read_text(encoding="utf-8"))
    src = json.loads(SRC.read_text(encoding="utf-8"))
    by_dir = {c["dir"]: c for c in src["calligraphers"]}

    group = next((a for a in data["library"]["root"]["albums"] if a.get("title") == GROUP), None)
    if group is None:
        print(f"找不到目录：{GROUP}")
        return 1

    before = len(group["albums"])
    removed = [a["title"] for a in group["albums"] if a.get("title") in DROPPED]
    if not args.dry_run:
        group["albums"] = [a for a in group["albums"] if a.get("title") not in DROPPED]

    hit, miss = 0, []
    for album in group["albums"]:
        entry = by_dir.get(album.get("title") or "")
        if entry is None:
            miss.append(album.get("title") or "")
            continue
        desc = build_description(entry)
        if desc:
            album["description"] = desc
            hit += 1

    print(f"移出：{removed or '无'}（原 {before} 条 → 现 {len(group['albums'])} 条）")
    print(f"写入简介：{hit} 条；未匹配：{len(miss)} 条")
    for t in miss:
        print(f"  [未匹配] {t}")
    if args.dry_run:
        print("\n[dry-run] 未写盘")
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = CFG.with_name(f"config.json.bak-{stamp}")
    shutil.copy2(CFG, backup)
    CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n已写回 {CFG}\n备份：{backup.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
