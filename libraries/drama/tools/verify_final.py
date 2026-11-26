# -*- coding: utf-8 -*-
import json
from pathlib import Path

DRAMA = Path(__file__).resolve().parents[1]
old = json.loads((DRAMA / "config.json.bak").read_text(encoding="utf-8"))
new = json.loads((DRAMA / "config.json").read_text(encoding="utf-8"))


def find(node, chain):
    for title in chain:
        node = next(a for a in node["albums"] if a["title"] == title)
    return node


old_fenlei = find(old["library"]["root"], ["吕剧", "剧目分类"])
new_fenlei = find(new["library"]["root"], ["吕剧", "剧目分类"])

print("旧剧目分类专辑数:", len(old_fenlei["albums"]), "新专辑数:", len(new_fenlei["albums"]))
new_titles = [a["title"] for a in new_fenlei["albums"] if a["title"] not in
              {x["title"] for x in old_fenlei["albums"]}]
print("新增专辑:", new_titles)

# 全局 bvid 去重检查
all_bvids, all_item_ids, all_album_ids, field_sets = [], [], [], set()


def walk(node):
    all_album_ids.append(node["id"])
    for it in node.get("items", []):
        all_bvids.append(it["bvid"])
        all_item_ids.append(it["id"])
        field_sets.add(tuple(sorted(it.keys())))
    for a in node.get("albums", []):
        walk(a)


walk(new["library"]["root"])
print("bvid总数:", len(all_bvids), "去重后:", len(set(all_bvids)),
      "无重复:", len(all_bvids) == len(set(all_bvids)))
print("item id无重复:", len(all_item_ids) == len(set(all_item_ids)))
print("album id无重复:", len(all_album_ids) == len(set(all_album_ids)))
print("条目字段集合:", field_sets)

# 除剧目分类与 meta.updatedAt 外，其余部分完全一致
old_copy, new_copy = json.loads(json.dumps(old)), json.loads(json.dumps(new))
old_lvju = find(old_copy["library"]["root"], ["吕剧"])
new_lvju = find(new_copy["library"]["root"], ["吕剧"])
old_lvju["albums"] = [a for a in old_lvju["albums"] if a["title"] != "剧目分类"]
new_lvju["albums"] = [a for a in new_lvju["albums"] if a["title"] != "剧目分类"]
old_copy["meta"].pop("updatedAt", None)
new_copy["meta"].pop("updatedAt", None)
print("其余部分完全一致:", json.dumps(old_copy, ensure_ascii=False) ==
      json.dumps(new_copy, ensure_ascii=False))
print("updatedAt:", old["meta"]["updatedAt"], "->", new["meta"]["updatedAt"])
