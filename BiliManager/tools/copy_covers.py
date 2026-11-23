#!/usr/bin/env python3
"""把播放库 JSON 里引用的封面（asset://assets/...）复制到打包目录。

只复制该库实际用到的封面，避免每个 flavor 的 APK 都带上全部封面。

用法：
  py -3.12 tools/copy_covers.py --json BiliPlayerData/MusicLibrary.json --dest BiliPlayer/assets
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SRC = PROJECT_ROOT / "assets"  # BiliManager/assets（封面仓库）

PREFIX = "asset://assets/"


def collect_refs(obj: object, refs: set[str]) -> None:
    if isinstance(obj, str):
        if obj.startswith(PREFIX):
            refs.add(obj[len(PREFIX):])
    elif isinstance(obj, dict):
        for value in obj.values():
            collect_refs(value, refs)
    elif isinstance(obj, list):
        for item in obj:
            collect_refs(item, refs)


def main() -> int:
    parser = argparse.ArgumentParser(description="只复制 JSON 引用的封面")
    parser.add_argument("--json", required=True, help="播放库 JSON 路径")
    parser.add_argument("--src", default=str(DEFAULT_SRC), help="封面仓库目录")
    parser.add_argument("--dest", required=True, help="目标目录（Flutter assets）")
    args = parser.parse_args()

    data = json.loads(Path(args.json).read_text(encoding="utf-8"))
    refs: set[str] = set()
    collect_refs(data, refs)

    src_dir = Path(args.src)
    dest_dir = Path(args.dest)
    dest_dir.mkdir(parents=True, exist_ok=True)

    # 清掉目标目录里旧的封面，只保留本库的
    for old in dest_dir.glob("cover-*"):
        if old.is_file():
            old.unlink()

    copied = 0
    missing: list[str] = []
    for rel in sorted(refs):
        src = src_dir / rel
        if not src.is_file():
            missing.append(rel)
            continue
        dest = dest_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied += 1

    msg = f"已复制 {copied} 张封面"
    if missing:
        msg += f"，缺失 {len(missing)} 张"
    print(msg)
    for rel in missing[:10]:
        print("  缺失:", rel)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
