# -*- coding: utf-8 -*-
"""核对红色歌手涉及的组合在 config / 共识池中的存在情况。"""
import json
import re
from pathlib import Path

base = Path(r"D:\GitHub\BiliPlayer\libraries\music")
cons = json.loads((base / "data" / "consensus_annotated.json").read_text(encoding="utf-8"))["artists"]
cfg = json.loads((base / "config.json").read_text(encoding="utf-8"))

def norm(s):
    if not s:
        return None
    s = re.sub(r"[（(].*?[)）]", "", s)
    s = re.sub(r"[\s•・·\.\-—_&（）()]", "", s).lower()
    return s or None

# config 全部标题（含无 description 的节点）
cfg_titles = {}
def walk(n, top):
    cfg_titles.setdefault(norm(n["title"]), (n["title"], top))
    for x in n.get("albums", []):
        walk(x, top)
for t in cfg["library"]["root"]["albums"]:
    walk(t, t["title"])

cons_idx = {norm(a["name"]): a for a in cons}

# 成员 -> 相关组（人工梳理的明确关系）
relations = {
    "易烊千玺": ["TFBOYS"],
    "王俊凯": ["TFBOYS"],
    "大张伟": ["花儿乐队"],
    "窦唯": ["黑豹乐队"],
    "金润吉": ["阿里郎"],
    "付笛声": ["付笛声&任静"],
    "任静": ["付笛声&任静"],
    "苏打绿": ["吴青峰"],   # 反向：吴青峰是苏打绿主唱
}
for member, groups in relations.items():
    print(f"\n● {member}")
    for g in groups:
        k = norm(g)
        in_cfg = cfg_titles.get(k)
        in_cons = cons_idx.get(k)
        print(f"   相关「{g}」: config={in_cfg} | 共识={'有' if in_cons else '无'}")
