# -*- coding: utf-8 -*-
"""把严格筛选出的 9 个剧目专辑写入吕剧->剧目分类，仅改动该区域。"""
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "strict_fetch_cache.json").read_text(encoding="utf-8"))

doc = LibraryDocument.load(CONFIG_PATH)
root = doc.root

lvju = next(a for a in root["albums"] if a["title"] == "吕剧")
fenlei = next(a for a in lvju["albums"] if a["title"] == "剧目分类")

existing_titles = {a["title"] for a in fenlei["albums"]}

added_albums, added_items = 0, 0
for play, items in CACHE["结果"].items():
    if play in existing_titles:
        print(f"[跳过已存在] {play}")
        continue
    album = doc.make_album(play)
    for raw in items:
        payload = dict(raw)
        album["items"].append(doc.make_item(payload))
        added_items += 1
    fenlei["albums"].append(album)
    added_albums += 1
    print(f"[新增] {play} 条目{len(items)}")

issues = doc.validate()
if issues:
    print("校验问题:")
    for i in issues[:20]:
        print(" ", i)
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print(f"完成：新增专辑{added_albums} 新增条目{added_items}")
