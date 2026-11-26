# -*- coding: utf-8 -*-
"""把 28 个豫剧新剧目追加到 豫剧->剧目分类，保留用户已有 6 个专辑及其顺序。"""
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "yuju_cache.json").read_text(encoding="utf-8"))
PLAYS = [
    "穆桂英挂帅", "抬花轿", "大祭桩", "三哭殿", "花枪缘", "花打朝", "梵王宫",
    "宇宙锋", "秦雪梅", "白蛇传", "下陈州", "血溅乌纱", "桃花庵", "卖苗郎",
    "三上轿", "程婴救孤", "清风亭", "春秋配", "红娘", "破洪州", "南阳关",
    "辕门斩子", "杨八姐游春", "白莲花", "对绣鞋", "五世请缨", "倒霉大叔的婚事", "蝴蝶杯",
]

doc = LibraryDocument.load(CONFIG_PATH)
yuju = next(a for a in doc.root["albums"] if a["title"] == "豫剧")
fenlei = next(a for a in yuju["albums"] if a["title"] == "剧目分类")

existing_titles = {a["title"] for a in fenlei["albums"]}
added_items = 0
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

issues = doc.validate()
if issues:
    print("校验问题:")
    for i in issues[:20]:
        print(" ", i)
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print(f"完成：新增专辑{len(PLAYS) - len(existing_titles & set(PLAYS))} 新增条目{added_items}")
