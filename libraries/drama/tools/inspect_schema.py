# -*- coding: utf-8 -*-
import json
import re
from pathlib import Path

CFG = Path(__file__).resolve().parents[1] / "config.json"
d = json.loads(CFG.read_text(encoding="utf-8"))
root = d["library"]["root"]
lvju = next(a for a in root["albums"] if a["title"] == "吕剧")
fenlei = next(a for a in lvju["albums"] if a["title"] == "剧目分类")

# 完整 item 样例
sample_album = fenlei["albums"][0]
print("专辑键:", list(sample_album.keys()))
print("完整条目样例:")
print(json.dumps(sample_album["items"][0], ensure_ascii=False, indent=2))

# 收集所有 id，检查格式
album_ids, item_ids, bvids = [], [], set()
field_sets = set()


def walk(node):
    album_ids.append(node["id"])
    for it in node["items"]:
        item_ids.append(it["id"])
        bvids.add(it["bvid"])
        field_sets.add(tuple(sorted(it.keys())))
    for a in node["albums"]:
        walk(a)


walk(root)
print("专辑id格式样例:", album_ids[:3], "数量", len(album_ids))
print("条目id格式样例:", item_ids[:3], "数量", len(item_ids))
print("条目字段集合:", field_sets)
print("alb正则:", bool(re.fullmatch(r"alb_[0-9a-f]{8}", album_ids[0])))
print("vid正则:", bool(re.fullmatch(r"vid_[0-9a-f]{8}", item_ids[0])))
print("bvid去重数:", len(bvids), "条目总数:", len(item_ids))
# kind 取值
kinds = set()
def collect_kind(node):
    for it in node["items"]:
        kinds.add(it.get("kind"))
    for a in node["albums"]:
        collect_kind(a)
collect_kind(root)
print("kind取值:", kinds)
