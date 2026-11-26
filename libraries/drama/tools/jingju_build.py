# -*- coding: utf-8 -*-
"""京剧写入：剧目分类 -> 传统京剧 / 现代京剧（样板戏），各剧目按知名度排序。"""
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "jingju_cache.json").read_text(encoding="utf-8"))
GROUP_TITLES = {"传统京剧": "传统京剧", "现代京剧": "现代京剧（样板戏）"}

doc = LibraryDocument.load(CONFIG_PATH)
jingju = next(a for a in doc.root["albums"] if a["title"] == "京剧")
assert "剧目分类" not in [a["title"] for a in jingju["albums"]], "剧目分类已存在"

fenlei = doc.make_album("剧目分类")
total_items = 0
for group_key, group_title in GROUP_TITLES.items():
    group_node = doc.make_album(group_title)
    for play, raw_items in CACHE[group_key]["结果"].items():
        album = doc.make_album(play)
        for raw in raw_items:
            album["items"].append(doc.make_item(dict(raw)))
            total_items += 1
        group_node["albums"].append(album)
    fenlei["albums"].append(group_node)

jingju["albums"].insert(0, fenlei)

issues = doc.validate()
if issues:
    print("校验问题:")
    for i in issues[:20]:
        print(" ", i)
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print(f"完成：剧目分类 2 子目录 76 专辑 条目{total_items}")
