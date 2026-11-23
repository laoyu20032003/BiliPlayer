#!/usr/bin/env python3
"""把某个 flavor 引用的封面复制到打包目录（只复制该 flavor 自己的封面）。

用法：
  py -3.12 tools/copy_covers.py --config libraries/music/config.json --dest BiliPlayer/assets
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]  # BiliManager
sys.path.insert(0, str(PROJECT_ROOT))

from bilimgr.assets import collect_asset_refs, covers_dir, libraries_root, split_asset_ref  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="只复制该 flavor 引用的封面")
    parser.add_argument("--config", required=True, help="libraries/<flavor>/config.json")
    parser.add_argument("--dest", required=True, help="目标目录（Flutter assets）")
    args = parser.parse_args()

    config_path = Path(args.config)
    flavor = config_path.parent.name
    data = json.loads(config_path.read_text(encoding="utf-8"))
    refs = collect_asset_refs(data)

    dest_root = Path(args.dest)
    dest_root.mkdir(parents=True, exist_ok=True)
    # 清掉旧封面（含顶层旧格式 + 各 flavor 子目录），只保留本次 flavor 的
    for old in dest_root.rglob("cover-*"):
        if old.is_file():
            old.unlink()
    # 创建所有 flavor 子目录（空目录也保留，避免 pubspec 里 assets/<flavor>/ 声明缺失）
    libs = libraries_root() / "libraries"
    if libs.is_dir():
        for child in libs.iterdir():
            if child.is_dir() and (child / "config.json").is_file():
                (dest_root / child.name).mkdir(parents=True, exist_ok=True)

    copied = 0
    missing: list[str] = []
    for ref in refs:
        parsed = split_asset_ref(ref)
        if parsed is None:
            continue
        _flavor, filename = parsed
        src = covers_dir(_flavor) / filename
        if not src.is_file():
            missing.append(ref)
            continue
        dest = dest_root / _flavor / filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied += 1

    msg = f"[{flavor}] 已复制 {copied} 张封面"
    if missing:
        msg += f"，缺失 {len(missing)} 张"
    print(msg)
    for ref in missing[:5]:
        print("  缺失:", ref)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
