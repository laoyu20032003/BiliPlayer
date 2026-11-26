# -*- coding: utf-8 -*-
"""把 32 个越剧剧目按知名度顺序写入 越剧->剧目分类（新建，置于子专辑首位）。"""
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "yueju_cache.json").read_text(encoding="utf-8"))
PLAYS = [
    "红楼梦", "梁山伯与祝英台", "西厢记", "祥林嫂", "碧玉簪", "追鱼", "情探",
    "何文秀", "盘夫索夫", "盘妻索妻", "柳毅传书", "孔雀东南飞", "五女拜寿",
    "沙漠王子", "玉堂春", "血手印", "王老虎抢亲", "珍珠塔", "北地王", "春香传",
    "西园记", "打金枝", "三看御妹", "孟丽君", "九斤姑娘", "李娃传", "杜十娘",
    "沉香扇", "玉蜻蜓", "胭脂", "卖油郎", "陆游与唐婉",
]

doc = LibraryDocument.load(CONFIG_PATH)
yueju = next(a for a in doc.root["albums"] if a["title"] == "越剧")
assert "剧目分类" not in [a["title"] for a in yueju["albums"]], "剧目分类已存在"

fenlei = doc.make_album("剧目分类")
added_items = 0
for play in PLAYS:
    items = CACHE["结果"].get(play)
    assert items, f"{play} 缺少缓存"
    album = doc.make_album(play)
    for raw in items:
        album["items"].append(doc.make_item(dict(raw)))
        added_items += 1
    fenlei["albums"].append(album)

# 置于子专辑首位，与其他剧种一致
yueju["albums"].insert(0, fenlei)

issues = doc.validate()
if issues:
    print("校验问题:")
    for i in issues[:20]:
        print(" ", i)
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print(f"完成：新增剧目分类（专辑{len(PLAYS)}）条目{added_items}")
