# -*- coding: utf-8 -*-
"""
config 歌手地域归类完整审计（修正字符串口径）。
用 QQ Farea（"1"=内地, "0"=港台华裔）核对每个 config 歌手所在顶层分类。
主题桶（传奇歌手/古风歌手）不按地域判定，仅列 QQ 地区供参考。
"""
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

qq_exact = {}
qq_all = []
for a in qq.values():
    for nm in [a["name"], a.get("other_name")]:
        k = norm(nm)
        if k:
            qq_exact.setdefault(k, a)
            qq_all.append((k, a))

def match(title):
    k = norm(title)
    if k in qq_exact:
        return qq_exact[k]
    for ck, a in qq_all:
        if len(ck) >= 3 and len(k) >= 3 and (ck in k or k in ck):
            return a
    return None

singers = []
def collect(node, top):
    if node.get("description"):
        singers.append((node["title"], top))
    for x in node.get("albums", []):
        collect(x, top)
for top_album in cfg["library"]["root"]["albums"]:
    collect(top_album, top_album["title"])

AREA = {"1": "内地", "0": "港台华裔"}
conflicts, thematic, unmatched = [], [], []
for title, top in singers:
    a = match(title)
    if not a:
        unmatched.append((title, top))
        continue
    area = AREA.get(a.get("area"), a.get("area"))
    if top == "内地歌手" and area == "港台华裔":
        conflicts.append((title, top, area, a["name"]))
    elif top == "港台歌手" and area == "内地":
        conflicts.append((title, top, area, a["name"]))
    elif top == "华裔歌手" and area == "内地":
        conflicts.append((title, top, area, a["name"]))
    elif top in ("传奇歌手", "古风歌手"):
        thematic.append((title, top, area))

print(f"== 地域冲突 {len(conflicts)} ==")
for t, top, area, qn in conflicts:
    print(f"  {t}（树:{top}）QQ地区:{area} QQ名:{qn}")
print(f"\n== 主题桶（传奇/古风，不判错）共{len(thematic)} ==")
for t, top, area in thematic:
    print(f"  {t}（{top}）QQ地区:{area}")
print(f"\n== QQ 未匹配 {len(unmatched)} ==")
for t, top in unmatched:
    print(f"  {t}（{top}）")
