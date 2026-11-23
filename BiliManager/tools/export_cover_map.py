#!/usr/bin/env python3
"""从 config.json 扫描所有本地封面引用，重新生成 cover-map.md（目录 → 封面文件）。

用法（在 BiliManager 目录下执行）：
  py -3.12 tools/export_cover_map.py
  py -3.12 tools/export_cover_map.py --flavors music,story,drama
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]  # BiliManager


def collect(album: dict, path: str, prefix: str, rows: list[tuple[str, str]]) -> None:
    title = str(album.get("displayName") or album.get("title") or "")
    p = f"{path}/{title}" if path else title
    cover = album.get("cover") or ""
    if cover.startswith(prefix):
        rows.append((p, cover.rsplit("/", 1)[-1]))
    for child in album.get("albums") or []:
        collect(child, p, prefix, rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="重新生成 cover-map.md")
    parser.add_argument("--flavors", default="music,story", help="逗号分隔的 flavor 名")
    args = parser.parse_args()

    for flavor in [f.strip() for f in args.flavors.split(",") if f.strip()]:
        cfg = PROJECT_ROOT.parent / "libraries" / flavor / "config.json"
        if not cfg.is_file():
            print(f"跳过 {flavor}：无 config.json")
            continue
        data = json.loads(cfg.read_text(encoding="utf-8"))
        rows: list[tuple[str, str]] = []
        collect(data["library"]["root"], "", f"asset://assets/{flavor}/", rows)

        seen: set[tuple[str, str]] = set()
        uniq: list[tuple[str, str]] = []
        for row in rows:
            if row not in seen:
                seen.add(row)
                uniq.append(row)

        out = PROJECT_ROOT.parent / "libraries" / flavor / "cover-map.md"
        lines = ["# 封面映射（目录 → 封面文件）", "", "| 目录 | 封面文件 |", "| --- | --- |"]
        for path, filename in uniq:
            lines.append(f"| {path} | {filename} |")
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{flavor}: {len(uniq)} 条映射 -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
