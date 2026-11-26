# -*- coding: utf-8 -*-
"""秦腔写入后的最终核验：只允许秦腔节点与 meta.updatedAt 变化，全局 ID 唯一。"""
import json
from pathlib import Path

DRAMA = Path(__file__).resolve().parents[1]
old = json.loads((DRAMA / "config.json.bak-20261126").read_text(encoding="utf-8"))
new = json.loads((DRAMA / "config.json").read_text(encoding="utf-8"))


def find(node, title):
    return next(a for a in node["albums"] if a["title"] == title)


# 1. 除秦腔外其余专辑完全一致
old_albums = {a["title"]: a for a in old["library"]["root"]["albums"]}
new_albums = {a["title"]: a for a in new["library"]["root"]["albums"]}
assert set(old_albums) == set(new_albums)
for t in old_albums:
    if t != "秦腔":
        assert old_albums[t] == new_albums[t], f"{t} 发生了意外变化"
print("其余剧种专辑：完全一致")

# 2. 秦腔除剧目分类外其余子节点一致
old_q = find(old["library"]["root"], "秦腔")
new_q = find(new["library"]["root"], "秦腔")
old_sub = {a["title"]: a for a in old_q["albums"]}
new_sub = {a["title"]: a for a in new_q["albums"]}
assert set(old_sub) == set(new_sub)
for t in old_sub:
    if t != "剧目分类":
        assert old_sub[t] == new_sub[t], f"秦腔/{t} 发生了意外变化"
print("秦腔其余子节点：完全一致")

fenlei = find(new_q, "剧目分类")
print("剧目分类专辑数:", len(fenlei["albums"]))
print("顺序:", " / ".join(a["title"] for a in fenlei["albums"]))

# 3. 全局唯一性（album id 与 item id 共用同一 ID 空间，合并检查）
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
print("bvid 唯一:", len(bvids) == len(set(bvids)), f"({len(bvids)} 条)")

# 4. updatedAt 已更新
print("updatedAt:", old["meta"]["updatedAt"], "->", new["meta"]["updatedAt"])
