#!/usr/bin/env python3
"""按用户给链接「上溯」填充舞蹈库：视频 -> 该 UP 主的合集；UP 主空间 -> 直接拉合集。"""

from __future__ import annotations

import re
import time
from pathlib import Path

FLAVOR_DIR = Path(__file__).resolve().parents[1]  # libraries/dance
REPO_ROOT = FLAVOR_DIR.parents[1]  # 仓库根
BILI_MGR = REPO_ROOT / "BiliManager"

import sys  # noqa: E402

sys.path.insert(0, str(BILI_MGR))

from bilimgr.bili.api import BiliClient, BiliError  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402
from bilimgr.document import LibraryDocument, utc_now  # noqa: E402

JSON_PATH = FLAVOR_DIR / "config.json"

# (分类, 链接或 mid 列表)
LINKS: list[tuple[str, list[str]]] = [
    (
        "民族舞/蒙古族",
        [
            "https://www.bilibili.com/video/BV1tv411675J?t=5.8&p=2",
            "https://www.bilibili.com/video/BV18x4y197U3?t=599.3",
            "https://www.bilibili.com/video/BV17F411X7dY?t=99.5",
        ],
    ),
    (
        "民族舞/藏族",
        [
            "https://www.bilibili.com/video/BV1ku4y1n7sB?t=9.8",
            "https://space.bilibili.com/25818079",
            "https://space.bilibili.com/434283879",
            "https://www.bilibili.com/video/BV1w7421N73j?t=13.3",
        ],
    ),
]

KEYWORDS = {
    "民族舞/蒙古族": ["蒙古", "蒙族", "鸿雁", "安代", "筷子舞", "盅碗舞", "草原"],
    "民族舞/藏族": ["藏族", "藏舞", "锅庄", "弦子", "踢踏", "卓舞", "格桑", "民族"],
}


def _relevant(category: str, title: str) -> bool:
    text = (title or "").lower()
    return any(k.lower() in text for k in KEYWORDS.get(category, []))


def find_leaf(root: dict, path: str) -> dict:
    node = root
    for part in path.split("/"):
        node = next(x for x in node["albums"] if x.get("title") == part)
    return node


def add_video(doc: LibraryDocument, leaf: dict, info: dict, cover: str | None) -> str:
    bvid = str(info.get("bvid") or "")
    title = str(info.get("baseTitle") or info.get("title") or bvid)
    pages = info.get("pages") or []
    if len(pages) > 1:
        album = doc.make_album(title[:40])
        album["source"] = {
            "kind": "videoGroup",
            "bvid": bvid,
            "title": title[:80],
            "pages": len(pages),
            "updatedAt": utc_now(),
        }
        if cover:
            album["cover"] = cover
        album["items"] = []
        leaf.setdefault("albums", []).append(album)
        return f"视频组 {len(pages)}P"
    payload = {
        "id": doc.make_item({})["id"],
        "kind": "video",
        "title": title[:120],
        "bvid": bvid,
    }
    if cover:
        payload["cover"] = cover
    if info.get("durationSeconds"):
        payload["durationSeconds"] = int(info["durationSeconds"])
    if pages and pages[0].get("cid"):
        payload["cid"] = int(pages[0]["cid"])
    leaf.setdefault("items", []).append(payload)
    return "单视频"


def main() -> int:
    doc = LibraryDocument.load(JSON_PATH)
    root = doc.root
    client = BiliClient(cookies=SessionStore().load())
    added = 0
    seen_season: set[int] = set()
    seen_bvid: set[str] = {
        str((c.get("source") or {}).get("bvid")) for c in _all_albums(root)
    }
    try:
        for category, urls in LINKS:
            leaf = find_leaf(root, category)
            print(f"\n== {category} ==")
            for url in urls:
                m = re.search(r"BV[0-9A-Za-z]{10}", url)
                if m:
                    bvid = m.group(0)
                    if bvid in seen_bvid:
                        print(f"  [跳过已存在] {bvid}")
                        continue
                    try:
                        info = client.video_info(bvid)
                    except BiliError as exc:
                        print(f"  [视频失败] {bvid}: {exc}")
                        continue
                    kind = add_video(doc, leaf, info, info.get("cover"))
                    seen_bvid.add(bvid)
                    added += 1
                    print(f"  [{kind}] {info.get('baseTitle') or info.get('title') or bvid} ({bvid})")
                    mid = int(info.get("upMid") or 0)
                    if not mid:
                        continue
                    time.sleep(0.2)
                    # 上溯：拉该 UP 主合集
                    try:
                        cols = client.fetch_user_collections(mid)
                    except BiliError as exc:
                        print(f"    [合集失败] {exc}")
                        continue
                    for s in (cols.get("seasons") or []):
                        sid = s.get("seasonId")
                        if not sid or sid in seen_season:
                            continue
                        if not _relevant(category, s.get("title") or ""):
                            continue
                        seen_season.add(int(sid))
                        title = str(s.get("title") or f"合集 {sid}")
                        album = doc.make_album(title[:40])
                        album["source"] = {
                            "kind": "collection",
                            "mid": mid,
                            "seasonId": int(sid),
                            "title": title[:80],
                            "updatedAt": utc_now(),
                        }
                        if s.get("cover"):
                            album["cover"] = s["cover"]
                        album["items"] = []
                        if s.get("total"):
                            album["x-total"] = int(s["total"])
                        leaf.setdefault("albums", []).append(album)
                        added += 1
                        print(f"    [合集] {title[:30]} ({s.get('total')} 集)")
                else:
                    mm = re.search(r"space\.bilibili\.com/(\d+)", url)
                    if not mm:
                        print(f"  [无法识别] {url}")
                        continue
                    mid = int(mm.group(1))
                    try:
                        cols = client.fetch_user_collections(mid)
                    except BiliError as exc:
                        print(f"  [合集失败] mid={mid}: {exc}")
                        continue
                    for s in (cols.get("seasons") or []):
                        sid = s.get("seasonId")
                        if not sid or sid in seen_season:
                            continue
                        if not _relevant(category, s.get("title") or ""):
                            continue
                        seen_season.add(int(sid))
                        title = str(s.get("title") or f"合集 {sid}")
                        album = doc.make_album(title[:40])
                        album["source"] = {
                            "kind": "collection",
                            "mid": mid,
                            "seasonId": int(sid),
                            "title": title[:80],
                            "updatedAt": utc_now(),
                        }
                        if s.get("cover"):
                            album["cover"] = s["cover"]
                        album["items"] = []
                        if s.get("total"):
                            album["x-total"] = int(s["total"])
                        leaf.setdefault("albums", []).append(album)
                        added += 1
                        print(f"  [合集] {title[:30]} ({s.get('total')} 集)")
                    time.sleep(0.2)
    finally:
        client.close()

    issues = doc.validate()
    if issues:
        print("校验问题：")
        for issue in issues[:20]:
            print("  ", issue)
        return 1
    doc.save(JSON_PATH)
    print(f"\n共添加 {added} 条，已保存 {JSON_PATH}")
    return 0


def _all_albums(node: dict) -> list[dict]:
    out = [node]
    for child in node.get("albums") or []:
        out.extend(_all_albums(child))
    return out


if __name__ == "__main__":
    raise SystemExit(main())
