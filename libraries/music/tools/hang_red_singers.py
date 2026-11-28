# -*- coding: utf-8 -*-
"""
把红色标记的新歌手挂到 music 树（不碰已有节点）。
- 写前备份 config.json
- 新节点 id 用 alb_<8hex>（secrets，避开全局已有 id）
- circularCover=true（圆形封面）；cover 留给 fetch_covers 填充
- 按 region 挂到顶层桶：内地->内地歌手，港台华裔->港台歌手
幂等：已存在同名节点则跳过。
"""
import json
import secrets
import shutil
from pathlib import Path

base = Path(r"D:\GitHub\BiliPlayer\libraries\music")
cfg_path = base / "config.json"
backup = base / "config.backup-before-red.json"
shutil.copy2(cfg_path, backup)
print("backup ->", backup.name)

red = json.loads((base / "data" / "red_marked.json").read_text(encoding="utf-8"))["artists"]
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

REGION_TOP = {"内地": "内地歌手", "港台华裔": "港台歌手"}

# 全局已有 id 与各桶节点
all_ids = set()
existing_titles = set()
def index(node):
    all_ids.add(node["id"])
    existing_titles.add(node["title"])
    for a in node.get("albums", []):
        index(a)
    for it in node.get("items", []):
        all_ids.add(it["id"])
index(cfg["library"]["root"])

tops = {a["title"]: a for a in cfg["library"]["root"]["albums"]}

def gen_id():
    while True:
        cid = "alb_" + secrets.token_hex(4)
        if cid not in all_ids:
            return cid

added, skipped = [], []
for r in red:
    name = r["name"]
    if r.get("in_config") or name in existing_titles:
        skipped.append((name, "已在树"))
        continue
    top = tops[REGION_TOP[r["region"]]]
    cid = gen_id()
    node = {"id": cid, "title": name, "circularCover": True, "albums": [], "items": []}
    top["albums"].append(node)
    all_ids.add(cid)
    existing_titles.add(name)
    added.append((name, top["title"], cid))

cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"新增 {len(added)}，跳过 {len(skipped)}")
for name, top, cid in added:
    print(f"  + {name} -> {top} ({cid})")
for name, why in skipped:
    print(f"  · {name}（{why}）")
