#!/usr/bin/env python3
"""补充 DanceLibrary.json 里空分类：用 UP 主的单视频/多P视频组填充。"""

from __future__ import annotations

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

# (leaf 路径, UP mid 列表, 相关词)
FILL = [
    ("民族舞/蒙古族", [487524791, 27616741, 25079941], ["蒙古", "蒙族", "鸿雁"]),
    ("民族舞/西藏舞", [1960032367], ["西藏", "藏舞", "锅庄"]),
    ("芭蕾", [3546868864780494, 6611582, 6972481], ["芭蕾", "基训"]),
    ("现代舞·当代舞", [320712669, 102668839], ["现代舞", "当代", "现代"]),
    ("网红舞蹈", [208121733, 372053713, 3634099214113696], ["网红", "手势舞", "编舞", "抖音", "抖舞", "摇"]),
]


def _relevant(title: str, words: list[str]) -> bool:
    text = (title or "").lower()
    return any(w.lower() in text for w in words)


def find_leaf(root: dict, path: str) -> dict:
    node = root
    for part in path.split("/"):
        target = None
        for child in node.get("albums") or []:
            if child.get("title") == part:
                target = child
                break
        if target is None:
            raise RuntimeError(f"找不到目录 {path} @ {part}")
        node = target
    return node


def main() -> int:
    doc = LibraryDocument.load(JSON_PATH)
    root = doc.root
    client = BiliClient(cookies=SessionStore().load())
    added = 0
    try:
        for leaf_path, mids, words in FILL:
            leaf = find_leaf(root, leaf_path)
            if leaf.get("albums"):
                continue  # 已有内容
            print(f"\n== {leaf_path} ==")
            for mid in mids:
                try:
                    vids = client.fetch_user_videos(int(mid), page_size=6)
                except BiliError as exc:
                    print(f"  [失败] mid={mid}: {exc}")
                    continue
                for item in (vids.get("items") or []):
                    title = item.get("title") or ""
                    if not _relevant(title, words):
                        continue
                    bvid = item.get("bvid")
                    if not bvid or bvid in {str(c.get("bvid")) for c in (leaf.get("albums") or []) + (leaf.get("items") or [])}:
                        continue
                    # 判断多P：拉 video_info
                    try:
                        info = client.video_info(str(bvid))
                    except BiliError:
                        info = {}
                    pages = info.get("pages") or []
                    if len(pages) > 1:
                        # 视频组
                        album = doc.make_album(title[:40])
                        album["source"] = {
                            "kind": "videoGroup",
                            "bvid": str(bvid),
                            "title": title[:80],
                            "pages": len(pages),
                            "updatedAt": utc_now(),
                        }
                        if item.get("cover"):
                            album["cover"] = item["cover"]
                        album["items"] = []
                        leaf.setdefault("albums", []).append(album)
                        print(f"  [视频组] {title[:30]} ({len(pages)}P)")
                    else:
                        payload = {
                            "id": doc.make_item({})["id"],
                            "kind": "video",
                            "title": title[:120],
                            "bvid": str(bvid),
                        }
                        if item.get("cover"):
                            payload["cover"] = item["cover"]
                        if item.get("durationSeconds"):
                            payload["durationSeconds"] = int(item["durationSeconds"])
                        if pages and pages[0].get("cid"):
                            payload["cid"] = int(pages[0]["cid"])
                        leaf.setdefault("items", []).append(payload)
                        print(f"  [单视频] {title[:30]}")
                    added += 1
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
    print(f"\n共补充 {added} 条，已保存 {JSON_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
