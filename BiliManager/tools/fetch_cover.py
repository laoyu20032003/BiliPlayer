#!/usr/bin/env python3
"""抓取单个歌手的封面并记录映射（歌手名 → 封面文件）。

不自动设置目录（歌手可能嵌套在任意层级，由用户手动挂封面）；
只负责：搜 → 下载 → 导入 → 追加映射到 libraries/<flavor>/cover-map.md。

用法（在 BiliManager 目录下执行）：
  py -3.12 tools/fetch_cover.py --flavor music --name 蔡琴
  py -3.12 tools/fetch_cover.py --flavor music --name "Alicia Keys 艾丽西亚·凯斯" --source netease
  py -3.12 tools/fetch_cover.py --flavor story --name 单田芳 --source baike
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]  # BiliManager
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # tools（fetch_covers 所在）

from bilimgr.assets import AssetError, import_image  # noqa: E402
from fetch_covers import (  # noqa: E402
    FLAVOR_SOURCE,
    SINGER_OVERRIDES,
    STORY_OVERRIDES,
    USER_AGENT,
    _prepare_image,
    search_artist_portrait,
    search_baike_portrait,
    search_bili_cover,
)


def _search(source: str, name: str) -> tuple[str | None, str]:
    if source == "netease":
        return search_artist_portrait(SINGER_OVERRIDES.get(name, name)), "网易云"
    key = STORY_OVERRIDES.get(name, name)
    url = search_baike_portrait(key)
    if url:
        return url, "百科"
    return search_bili_cover(key), "B站"


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取单个歌手封面并记录映射")
    parser.add_argument("--flavor", required=True, help="flavor 名（music/story/drama/dance）")
    parser.add_argument("--name", required=True, help="歌手名（原样字符串）")
    parser.add_argument("--source", choices=["netease", "baike"], help="覆盖默认来源")
    parser.add_argument("--dry-run", action="store_true", help="只搜不下载")
    args = parser.parse_args()

    flavor = args.flavor
    source = args.source or FLAVOR_SOURCE.get(flavor, "baike")
    name = args.name.strip()

    url, src_label = _search(source, name)
    if not url:
        print(f"搜不到封面：{name}")
        return 1
    if args.dry_run:
        print(f"[dry-run] {name} ({src_label}) -> {url}")
        return 0

    resp = httpx.get(
        url, headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True
    )
    resp.raise_for_status()
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
        tmp.write(_prepare_image(resp.content))
        tmp_path = Path(tmp.name)
    try:
        ref, _ = import_image(tmp_path, flavor=flavor)
    except AssetError as exc:
        print(f"导入失败：{exc}")
        return 1
    finally:
        tmp_path.unlink(missing_ok=True)

    filename = ref.rsplit("/", 1)[-1]

    map_path = PROJECT_ROOT.parent / "libraries" / flavor / "cover-map.md"
    map_path.parent.mkdir(parents=True, exist_ok=True)
    if not map_path.is_file():
        map_path.write_text(
            "# 封面映射（目录 → 封面文件）\n\n"
            "| 目录 | 封面文件 |\n"
            "| --- | --- |\n",
            encoding="utf-8",
        )
    with map_path.open("a", encoding="utf-8") as handle:
        handle.write(f"| {name} | {filename} |\n")

    print(f"{name} -> {filename}（{src_label}）")
    print(f"引用：asset://assets/{flavor}/{filename}")
    print(f"已追加映射：{map_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
