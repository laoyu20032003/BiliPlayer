# -*- coding: utf-8 -*-
"""越剧写入后的最终核验：只允许越剧节点与 meta.updatedAt 变化。"""
import json
from pathlib import Path

DRAMA = Path(__file__).resolve().parents[1]
old = json.loads((DRAMA / "config.json.bak-20261126-2").read_text(encoding="utf-8"))
new = json.loads((DRAMA / "config.json").read_text(encoding="utf-8"))

old_albums = {a["title"]: a for a in old["library"]["root"]["albums"]}
new_albums = {a["title"]: a for a in new["library"]["root"]["albums"]}
assert set(old_albums) == set(new_albums)
for t in old_albums:
    if t != "越剧":
        assert old_albums[t] == new_albums[t], f"{t} 发生意外变化"
print("其余剧种专辑：完全一致")

old_y = old_albums["越剧"]
new_y = new_albums["越剧"]
old_sub = {a["title"]: a for a in old_y["albums"]}
new_sub = {a["title"]: a for a in new_y["albums"]}
assert set(old_sub) <= set(new_sub) and "剧目分类" in new_sub
for t in old_sub:
    assert old_sub[t] == new_sub[t], f"越剧/{t} 发生意外变化"
print("越剧原有子节点：完全一致")

fenlei = new_sub["剧目分类"]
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
print("bvid 条目数:", len(bvids), "唯一:", len(bvids) == len(set(bvids)))
print("updatedAt:", old["meta"]["updatedAt"], "->", new["meta"]["updatedAt"])
