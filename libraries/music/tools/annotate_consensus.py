# -*- coding: utf-8 -*-
"""
标注双平台共识歌手与现有 config 的在树状态（不修改 config.json）。
输出 data/consensus_annotated.json / .csv：
  in_config / config_top / config_title，按 地区-分组-热度 排序。
"""
import csv
import json
import re
from collections import Counter
from pathlib import Path

base = Path(r"D:\GitHub\BiliPlayer\libraries\music")
cons = json.loads((base / "data" / "consensus_singers.json").read_text(encoding="utf-8"))["artists"]
cfg = json.loads((base / "config.json").read_text(encoding="utf-8"))

def norm(s):
    if not s:
        return None
    s = re.sub(r"[（(].*?[)）]", "", s)
    s = re.sub(r"[\s•・·\.\-—_&（）()]", "", s)
    s = s.lower().strip()
    return s or None

# config: norm -> (title, top)，精确表 + 小表（用于包含兜底）
cfg_exact = {}
cfg_all = []
def collect(node, top):
    if node.get("description"):
        k = norm(node["title"])
        if k:
            cfg_exact.setdefault(k, (node["title"], top))
            cfg_all.append((k, node["title"], top))
    for x in node.get("albums", []):
        collect(x, top)
for top_album in cfg["library"]["root"]["albums"]:
    collect(top_album, top_album["title"])

annotated = []
for c in cons:
    k = norm(c["name"])
    hit = cfg_exact.get(k)
    if not hit:
        for ck, title, top in cfg_all:  # 仅 376，包含兜底很快
            if len(ck) >= 3 and len(k) >= 3 and (ck in k or k in ck):
                hit = (title, top)
                break
    in_cfg = hit is not None
    annotated.append({**c,
                      "in_config": in_cfg,
                      "config_top": hit[1] if hit else "",
                      "config_title": hit[0] if hit else ""})

def sort_key(r):
    h = r["hotness"]
    return (r["region"], r["group"], h is None, h if h is not None else 1 << 30, r["name"])
annotated.sort(key=sort_key)

in_n = sum(1 for r in annotated if r["in_config"])
new_n = len(annotated) - in_n
summary = {"total": len(annotated), "in_config": in_n, "new": new_n,
           "new_by_bucket": {f"{rg}-{gp}": n for (rg, gp), n in
                             Counter((r["region"], r["group"]) for r in annotated if not r["in_config"]).items()}}
(base / "data" / "consensus_annotated.json").write_text(
    json.dumps({"summary": summary, "artists": annotated}, ensure_ascii=False, indent=1),
    encoding="utf-8")
with (base / "data" / "consensus_annotated.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(annotated[0].keys()))
    w.writeheader()
    w.writerows(annotated)

print(json.dumps(summary, ensure_ascii=False, indent=1))
