#!/usr/bin/env python3
"""把 config 引用的本地视频（localVideo 字段）复制到 Android assets/videos/。

用法：
  py -3.12 tools/copy_local_videos.py --config libraries/knots/config.json --dest BiliPlayer/android/app/src/main/assets/videos
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def collect_local_videos(node: object, out: set[str]) -> None:
    if isinstance(node, dict):
        lv = node.get("localVideo")
        if isinstance(lv, str) and lv:
            out.add(lv)
        for value in node.values():
            collect_local_videos(value, out)
    elif isinstance(node, list):
        for item in node:
            collect_local_videos(item, out)


def main() -> int:
    parser = argparse.ArgumentParser(description="复制配置引用的本地视频到 Android assets")
    parser.add_argument("--config", required=True, help="libraries/<flavor>/config.json")
    parser.add_argument("--dest", required=True, help="android/app/src/main/assets/videos")
    args = parser.parse_args()

    config_path = Path(args.config)
    flavor = config_path.parent.name
    data = json.loads(config_path.read_text(encoding="utf-8"))

    videos: set[str] = set()
    collect_local_videos(data, videos)

    src_dir = config_path.parent / "assets"  # libraries/<flavor>/assets（视频源）
    dest_dir = Path(args.dest)
    dest_dir.mkdir(parents=True, exist_ok=True)

    # 清掉旧 mp4，只保留本次引用的
    for old in dest_dir.glob("*.mp4"):
        old.unlink(missing_ok=True)

    copied = 0
    missing: list[str] = []
    for name in sorted(videos):
        src = src_dir / name
        if not src.is_file():
            missing.append(name)
            continue
        shutil.copy2(src, dest_dir / name)
        copied += 1

    msg = f"[{flavor}] 已复制 {copied} 个本地视频"
    if missing:
        msg += f"，缺失 {len(missing)} 个"
    print(msg)
    for name in missing[:5]:
        print("  缺失:", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
