# -*- coding: utf-8 -*-
"""去除京剧新写入条目中的 3 个跨剧目重复（保留主专辑中的副本）。"""
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
# (子专辑, 剧目, 要删除的 bvid)
REMOVALS = [
    ("传统京剧", "拾玉镯", "BV132FWzuE6K"),
    ("传统京剧", "借东风", "BV1TW411u7Le"),
    ("传统京剧", "借东风", "BV1Vb411z7Lw"),
]

doc = LibraryDocument.load(CONFIG_PATH)
jingju = next(a for a in doc.root["albums"] if a["title"] == "京剧")
fenlei = next(a for a in jingju["albums"] if a["title"] == "剧目分类")
groups = {a["title"]: a for a in fenlei["albums"]}

removed = 0
for group_title, play, bvid in REMOVALS:
    album = next(a for a in groups[group_title]["albums"] if a["title"] == play)
    before = len(album["items"])
    album["items"] = [it for it in album["items"] if it["bvid"] != bvid]
    assert len(album["items"]) == before - 1, f"{play}/{bvid} 未找到"
    removed += 1
    print(f"已从 {play} 移除 {bvid}，剩 {len(album['items'])} 条")

issues = doc.validate()
if issues:
    print("校验问题:", issues[:10])
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print("完成，移除条目:", removed)
