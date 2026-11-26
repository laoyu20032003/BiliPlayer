# -*- coding: utf-8 -*-
"""豫剧写入后的最终核验：只允许豫剧节点与 meta.updatedAt 变化。"""
import json
from pathlib import Path

DRAMA = Path(__file__).resolve().parents[1]
old = json.loads((DRAMA / "config.json.bak-20261126-3").read_text(encoding="utf-8"))
new = json.loads((DRAMA / "config.json").read_text(encoding="utf-8"))

old_albums = {a["title"]: a for a in old["library"]["root"]["albums"]}
new_albums = {a["title"]: a for a in new["library"]["root"]["albums"]}
assert set(old_albums) == set(new_albums)
for t in old_albums:
    if t != "豫剧":
        assert old_albums[t] == new_albums[t], f"{t} 发生意外变化"
print("其余剧种专辑：完全一致")

old_y, new_y = old_albums["豫剧"], new_albums["豫剧"]
old_sub = {a["title"]: a for a in old_y["albums"]}
new_sub = {a["title"]: a for a in new_y["albums"]}
assert set(old_sub) <= set(new_sub)
for t in old_sub:
    if t != "剧目分类":
        assert old_sub[t] == new_sub[t], f"豫剧/{t} 发生意外变化"
print("豫剧原有子节点（剧目分类除外）：完全一致")

# 剧目分类内原有 6 个专辑须原样保留
old_fenlei = old_sub["剧目分类"]
new_fenlei = new_sub["剧目分类"]
old_play_titles = {a["title"] for a in old_fenlei["albums"]}
new_play_nodes = {a["title"]: a for a in new_fenlei["albums"]}
for t in old_play_titles:
    assert old_fenlei and new_play_nodes[t] == next(a for a in old_fenlei["albums"] if a["title"] == t)
print("剧目分类内原有专辑：原样保留")

fenlei = new_fenlei
print("剧目分类专辑数:", len(fenlei["albums"]))
print("顺序:", " / ".join(a["title"] for a in fenlei["albums"]))

all_ids, bvids = [], []


def walk(node):
    if "id" in node:
        all_ids.append(node["id"])
    for it in node.get("items", []):
        all_ids.append(it["id"])
        bvids.append(it["bvid"])
    for a in node.get("albums", []):
        walk(a)


walk(new["library"]["root"])
print("全部 id 唯一:", len(all_ids) == len(set(all_ids)), f"({len(all_ids)} 个)")
print("bvid 条目数:", len(bvids))
print("updatedAt:", old["meta"]["updatedAt"], "->", new["meta"]["updatedAt"])
