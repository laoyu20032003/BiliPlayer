# -*- coding: utf-8 -*-
"""合并旧“京剧样板戏”节点到 现代京剧（样板戏），随后删除旧节点。"""
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
# bvid -> 目标剧目（None 表示剔除）
TARGET = {
    "BV1rBbr6bEQY": "红灯记",
    "BV1WZ42187R7": "红灯记",
    "BV1DL8LzpEnp": "沙家浜",
    "BV1hgAkztEcE": "沙家浜",
    "BV1KymjB5ES5": "红色娘子军",
    "BV1K94y1B7hb": "杜鹃山",
    "BV1xYs86bEzg": "智取威虎山",
    "BV1u1bGzGEwJ": "奇袭白虎团",
    "BV15bKRzCEMd": "平原作战",
    "BV1Bo4y1R7ay": "江姐",
    "BV1ax411i7mF": "江姐",
    "BV1e7HC6KEG9": None,
    "BV1Sf9aB6Exo": None,
    "BV1VFue6CEtR": None,
}

doc = LibraryDocument.load(CONFIG_PATH)
jingju = next(a for a in doc.root["albums"] if a["title"] == "京剧")
old_node = next(a for a in jingju["albums"] if a["title"] == "京剧样板戏")
fenlei = next(a for a in jingju["albums"] if a["title"] == "剧目分类")
xiandai = next(a for a in fenlei["albums"] if "现代京剧" in a["title"])

# 目标剧目专辑索引
play_albums = {a["title"]: a for a in xiandai["albums"]}
if "江姐" not in play_albums:
    jiangjie = doc.make_album("江姐")
    xiandai["albums"].append(jiangjie)
    play_albums["江姐"] = jiangjie

moved, excluded = [], []
for item in old_node["items"]:
    target_play = TARGET.get(item["bvid"], "未标注")
    if target_play is None:
        excluded.append(item["bvid"])
        continue
    play_albums[target_play]["items"].append(item)
    moved.append((item["bvid"], target_play))

# 删除旧节点（含其空子专辑）
jingju["albums"] = [a for a in jingju["albums"] if a["title"] != "京剧样板戏"]

issues = doc.validate()
if issues:
    print("校验问题:", issues[:10])
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print(f"移动 {len(moved)} 条，剔除 {len(excluded)} 条")
for b, p in moved:
    print(" ", b, "->", p)
print("剔除:", excluded)
