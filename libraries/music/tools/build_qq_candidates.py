# -*- coding: utf-8 -*-
"""
基于 QQ 歌手池生成可挂 music 树的候选清单（不修改 config.json）。
归类：
  Farea=1 -> 内地；Farea=0 -> 港台华裔
  source_key: cn_man -> 男；cn_woman -> 女；cn_team -> 组合
每条标注 in_config（按归一化名称匹配现有 config 歌手）。
输出 data/qq_candidates.json（分桶）与 data/qq_candidates.csv（扁平）。
"""
import csv
import json
import re
from pathlib import Path

base = Path(r"D:\GitHub\BiliPlayer\libraries\music")
qq = json.loads((base / "data" / "qq_singer_catalog.json").read_text(encoding="utf-8"))["artists"]
cfg = json.loads((base / "config.json").read_text(encoding="utf-8"))

def norm(s):
    if not s:
        return None
    s = re.sub(r"[（(].*?[)）]", "", s)
    s = re.sub(r"[\s•・·\.\-—_&（）()]", "", s)
    s = s.lower().strip()
    return s or None

# config 现有歌手归一化名集合
cfg_norm = set()
def collect(node):
    if node.get("description"):
        k = norm(node["title"])
        if k:
            cfg_norm.add(k)
    for x in node.get("albums", []):
        collect(x)
collect(cfg["library"]["root"])

REGION = {"1": "内地", "0": "港台华裔"}
GROUP = {"cn_man_all": "男", "cn_woman_all": "女", "cn_team_all": "组合"}

buckets = {"内地": {"男": [], "女": [], "组合": []},
           "港台华裔": {"男": [], "女": [], "组合": []}}
flat = []
for a in qq.values():
    region = REGION.get(a.get("area"), "未知")
    group = GROUP.get(a.get("source_key"), "未知")
    nm = norm(a["name"])
    in_cfg = nm in cfg_norm
    entry = {"name": a["name"], "mid": a.get("singer_mid"),
             "other_name": a.get("other_name") or "", "index": a.get("index") or "",
             "hotness": a.get("sort"), "in_config": in_cfg}
    buckets[region][group].append(entry)
    flat.append({"region": region, "group": group, "name": a["name"],
                 "mid": a.get("singer_mid"), "other_name": a.get("other_name") or "",
                 "index": a.get("index") or "", "hotness": a.get("sort"),
                 "in_config": in_cfg})

# 桶内按热度升序（1=最热），无热度排末尾
def hot_key(e):
    h = e["hotness"]
    return (h is None, h if h is not None else 1 << 30, e["name"])
for rg in buckets:
    for gp in buckets[rg]:
        buckets[rg][gp].sort(key=hot_key)

meta = {"total": len(qq),
        "in_config": sum(1 for r in flat if r["in_config"]),
        "new": sum(1 for r in flat if not r["in_config"]),
        "note": "hotness=QQ平台Fsort热度名次，数值越小越热；无平台评分",
        "counts": {rg: {gp: len(buckets[rg][gp]) for gp in buckets[rg]} for rg in buckets}}
out_json = {"meta": meta, "buckets": buckets}
(base / "data" / "qq_candidates.json").write_text(
    json.dumps(out_json, ensure_ascii=False, indent=1), encoding="utf-8")

flat.sort(key=lambda r: (r["region"], r["group"], hot_key(r)))
with (base / "data" / "qq_candidates.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(flat[0].keys()))
    w.writeheader()
    w.writerows(flat)

print(json.dumps(meta, ensure_ascii=False, indent=1))
