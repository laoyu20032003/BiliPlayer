#!/usr/bin/env python3
"""给 chinesecalligraphy 的「书法家」目录批量抓百度百科肖像封面。

- 古人：百科主图通常是历代肖像画/插图（符合「不用影视剧照、用古代插画」要求）。
- 近现代：百科主图是真实照片。

用法（在 BiliManager 目录下执行）：
  py -3.12 ../libraries/chinesecalligraphy/tools/fetch_calligrapher_covers.py --dry-run
  py -3.12 ../libraries/chinesecalligraphy/tools/fetch_calligrapher_covers.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[3]
BILI_MGR = REPO / "BiliManager"
sys.path.insert(0, str(BILI_MGR))
sys.path.insert(0, str(BILI_MGR / "tools"))

from bilimgr.assets import AssetError, import_image  # noqa: E402
from fetch_covers import USER_AGENT, _prepare_image, search_baike_portrait  # noqa: E402

FLAVOR = "chinesecalligraphy"
GROUP_DIR = "书法家"

# 目录名与实际检索词不一致时在此指定。
OVERRIDES = {
    "赵佶（宋徽宗）": "宋徽宗",
    "李叔同": "弘一法师",
}


def clean_name(title: str) -> str:
    name = OVERRIDES.get(title, title)
    # 去掉「（...）」（生卒年 / 别名）
    name = re.sub(r"[（(][^）)]*[）)]", "", name)
    # 去掉结尾「空格 + 年份」这种格式（如「沈鹏 1931」）
    name = re.sub(r"\s+\d{4}$", "", name)
    return name.strip()


def find_group(root: dict) -> dict | None:
    for child in root.get("albums") or []:
        if (child.get("title") or "") == GROUP_DIR:
            return child
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取书法家百科肖像封面")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不下载不写")
    parser.add_argument("--only", help="只处理某个目录名（含生卒年原样匹配）")
    parser.add_argument("--limit", type=int, default=0, help="最多处理 N 个")
    parser.add_argument("--delay", type=float, default=0.4, help="每个请求间隔秒数")
    args = parser.parse_args()

    cfg = REPO / "libraries" / FLAVOR / "config.json"
    data = json.loads(cfg.read_text(encoding="utf-8"))
    root = data["library"]["root"]
    group = find_group(root)
    if group is None:
        print(f"找不到目录：{GROUP_DIR}")
        return 1

    calligraphers = [a for a in (group.get("albums") or []) if not (a.get("cover") or "").strip()]
    if args.only:
        calligraphers = [a for a in calligraphers if (a.get("title") or "") == args.only]
    if args.limit:
        calligraphers = calligraphers[: args.limit]

    print(f"待处理书法家：{len(calligraphers)} 个\n")

    updated = 0
    skipped: list[tuple[str, str]] = []
    for album in calligraphers:
        title = str(album.get("title") or "")
        name = clean_name(title)
        url = search_baike_portrait(name)
        if not url:
            skipped.append((title, f"搜不到（检索词：{name}）"))
            print(f"[跳过] {title}")
            time.sleep(args.delay)
            continue
        if args.dry_run:
            print(f"[dry-run] {title} -> {name} -> {url[:100]}")
            updated += 1
            time.sleep(args.delay)
            continue
        try:
            resp = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)
            resp.raise_for_status()
        except Exception as exc:
            skipped.append((title, f"下载失败：{exc}"))
            print(f"[下载失败] {title}: {exc}")
            time.sleep(args.delay)
            continue
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(_prepare_image(resp.content))
            tmp_path = Path(tmp.name)
        try:
            ref, _ = import_image(tmp_path, flavor=FLAVOR)
        except AssetError as exc:
            skipped.append((title, f"导入失败：{exc}"))
            print(f"[导入失败] {title}: {exc}")
            tmp_path.unlink(missing_ok=True)
            time.sleep(args.delay)
            continue
        tmp_path.unlink(missing_ok=True)
        album["cover"] = ref
        updated += 1
        print(f"[OK] {title} ({name}) -> {ref}")
        time.sleep(args.delay)

    if not args.dry_run and updated:
        cfg.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\n已更新 {updated} 个封面，写回 {cfg}")

    if skipped:
        print(f"\n待人工核对 {len(skipped)} 个：")
        for title, reason in skipped:
            print(f"  - {title}: {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
