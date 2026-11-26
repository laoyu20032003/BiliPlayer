# -*- coding: utf-8 -*-
"""把 27 个秦腔剧目按知名度顺序写入 秦腔->剧目分类，仅改动该区域。"""
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "qinqiang_cache.json").read_text(encoding="utf-8"))
# 知名度顺序以候选 PLAYS 为准（与抓取脚本一致）
PLAYS = [
    "三滴血", "火焰驹", "游西湖", "周仁回府", "赵氏孤儿", "铡美案", "游龟山",
    "下河东", "辕门斩子", "金沙滩", "五典坡", "白蛇传", "窦娥冤", "法门寺",
    "柜中缘", "黑叮本", "斩单童", "葫芦峪", "回荆州", "三娘教子", "杀狗劝妻",
    "打金枝", "夺锦楼", "春秋笔", "杨门女将", "串龙珠", "八件衣", "玉虎坠",
]

doc = LibraryDocument.load(CONFIG_PATH)
root = doc.root

qinqiang = next(a for a in root["albums"] if a["title"] == "秦腔")
fenlei = next(a for a in qinqiang["albums"] if a["title"] == "剧目分类")
assert not fenlei["albums"], "剧目分类应为空，停止以免重复写入"

added_albums, added_items = 0, 0
for play in PLAYS:
    items = CACHE["结果"].get(play)
    if not items:
        continue
    album = doc.make_album(play)
    for raw in items:
        album["items"].append(doc.make_item(dict(raw)))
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
