# -*- coding: utf-8 -*-
"""把黄梅戏新剧目追加到 黄梅戏->剧目分类，保留用户已有 2 个专辑；零结果剧目不建目录。"""
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

import json  # noqa: E402
from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "huangmei_cache.json").read_text(encoding="utf-8"))
PLAYS = [
    "牛郎织女", "龙女", "红楼梦", "小辞店", "孟丽君", "徽州女人",
    "罗帕记", "夫妻观灯", "打猪草", "蓝桥会", "玉堂春", "荞麦记",
    "乌金记", "春香闹学", "戏牡丹", "梁山伯与祝英台", "白蛇传", "血手印",
    "白扇记", "送香茶", "渔网会母", "双下山", "六尺巷", "无事生非",
    "徽商情缘", "朱门玉碎", "母老虎上轿", "香魂", "血泪恩仇录", "生死擂",
    "潘张玉良", "江姐", "雷雨", "公司", "祝福", "小乔初嫁",
    "大清名相", "孔雀东南飞", "二月", "家",
]

doc = LibraryDocument.load(CONFIG_PATH)
huangmei = next(a for a in doc.root["albums"] if a["title"] == "黄梅戏")
fenlei = next(a for a in huangmei["albums"] if a["title"] == "剧目分类")

existing_titles = {a["title"] for a in fenlei["albums"]}
added_albums = added_items = 0
for play in PLAYS:
    if play in existing_titles:
        print(f"[跳过已存在] {play}")
        continue
    items = CACHE["结果"].get(play)
    if not items:
        print(f"[跳过零结果] {play}")
        continue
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
