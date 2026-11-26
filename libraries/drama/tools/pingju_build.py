# -*- coding: utf-8 -*-
"""把 35 个评剧新剧目追加到 评剧->剧目分类，保留用户已有 4 个专辑及其顺序。"""
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

import json  # noqa: E402
from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "pingju_cache.json").read_text(encoding="utf-8"))
PLAYS = [
    "小女婿", "金沙江畔", "夺印", "杜十娘", "杨八姐游春", "包公三勘蝴蝶梦",
    "对花枪", "黛诺", "井台会", "朱痕记", "桃花庵", "茶瓶记",
    "三看御妹", "乾坤带", "无双传", "半把剪刀", "谢瑶环", "小二黑结婚",
    "会计姑娘", "向阳商店", "回杯记", "王少安赶船", "马寡妇开店", "珍珠衫",
    "牧羊圈", "打金枝", "卖油郎独占花魁", "孔雀东南飞", "白蛇传", "莲花庵",
    "苦菜花", "江姐", "小院风波", "霓虹灯下的哨兵", "志愿军的未婚妻",
]

doc = LibraryDocument.load(CONFIG_PATH)
pingju = next(a for a in doc.root["albums"] if a["title"] == "评剧")
fenlei = next(a for a in pingju["albums"] if a["title"] == "剧目分类")

existing_titles = {a["title"] for a in fenlei["albums"]}
added_albums = added_items = 0
for play in PLAYS:
    if play in existing_titles:
        print(f"[跳过已存在] {play}")
        continue
    items = CACHE["结果"].get(play)
    assert items, f"{play} 缺少缓存"
    album = doc.make_album(play)
    for raw in items:
        album["items"].append(doc.make_item(dict(raw)))
        added_items += 1
    fenlei["albums"].append(album)
    added_albums += 1

issues = doc.validate()
if issues:
    print("校验问题:")
    for i in issues[:20]:
        print(" ", i)
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print(f"完成：新增专辑{added_albums} 新增条目{added_items}")
