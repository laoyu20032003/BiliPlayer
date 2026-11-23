#!/usr/bin/env python3
"""把本地图片按「目录标题」匹配到播放库，设为封面。

用于批量给歌手/艺人补封面：给一张本地图 + 一个目录标题，脚本自动
import_image 导入并设置 cover。

用法（在 BiliManager 目录下执行）：
  # 单条
  py -3.12 tools/match_covers.py --title 郭美美 --image "C:\\...\\郭美美.jpg"
  # 批量（manifest 文件，每行「标题=图片路径」，# 开头为注释）
  py -3.12 tools/match_covers.py --manifest covers.txt
  # 指定库
  py -3.12 tools/match_covers.py --json libraries/story/config.json --manifest covers.txt
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSON = PROJECT_ROOT.parent / "libraries" / "music" / "config.json"

sys.path.insert(0, str(PROJECT_ROOT))

from bilimgr.assets import AssetError, import_image  # noqa: E402


def find_album_by_title(node: dict, title: str) -> dict | None:
    for child in node.get("albums") or []:
        if (child.get("title") or "") == title or (child.get("displayName") or "") == title:
            return child
        found = find_album_by_title(child, title)
        if found is not None:
            return found
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="把本地图片按目录标题匹配设为封面")
    parser.add_argument("--json", default=str(DEFAULT_JSON), help="配置文件路径")
    parser.add_argument("--title", help="目录标题（单条匹配）")
    parser.add_argument("--image", help="图片路径（单条匹配）")
    parser.add_argument("--manifest", help="清单文件，每行「标题=图片路径」")
    args = parser.parse_args()

    pairs: list[tuple[str, str]] = []
    if args.title and args.image:
        pairs.append((args.title, args.image))
    if args.manifest:
        path = Path(args.manifest)
        if not path.is_file():
            print(f"找不到清单文件：{path}")
            return 1
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                print(f"跳过无法解析的行：{line}")
                continue
            title, image = line.split("=", 1)
            pairs.append((title.strip(), image.strip()))
    if not pairs:
        print("需要 --title+--image 或 --manifest")
        return 1

    json_path = Path(args.json)
    if not json_path.is_file():
        print(f"找不到配置文件：{json_path}")
        return 1
    flavor = json_path.parent.name
    data = json.loads(json_path.read_text(encoding="utf-8"))
    root = data["library"]["root"]

    updated = 0
    skipped: list[tuple[str, str]] = []
    for title, image in pairs:
        album = find_album_by_title(root, title)
        if album is None:
            skipped.append((title, "目录不存在"))
            print(f"[跳过] {title}: 目录不存在")
            continue
        try:
            ref, _path = import_image(image, flavor=flavor)
        except AssetError as exc:
            skipped.append((title, f"导入失败：{exc}"))
            print(f"[导入失败] {title}: {exc}")
            continue
        album["cover"] = ref
        updated += 1
        print(f"[OK] {title} -> {ref}")

    if updated:
        json_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\n已更新 {updated} 个封面，写回 {json_path}")

    if skipped:
        print(f"\n跳过 {len(skipped)} 个：")
        for title, reason in skipped:
            print(f"  - {title}: {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
