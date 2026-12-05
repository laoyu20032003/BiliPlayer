"""列出法帖下所有 collection 节点，按“是否与作品/书家相关”分类，便于人工取舍。"""
import json, pathlib
from collections import Counter

BASE = pathlib.Path(r"D:\GitHub\BiliPlayer\libraries\chinesecalligraphy")
d = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
root = d["library"]["root"]


def find(n, t):
    if n.get("title") == t:
        return n
    for c in n.get("albums") or []:
        h = find(c, t)
        if h:
            return h
    return None


COLS = Counter()
where = {}
ft = find(root, "法帖")
for kind in ("名碑", "名帖"):
    for grp in find(ft, kind)["albums"]:
        for w in grp["albums"]:
            for al in w.get("albums") or []:
                if (al.get("source") or {}).get("kind") == "collection":
                    COLS[al["title"]] += 1
                    where.setdefault(al["title"], []).append(w["title"])
for t, c in COLS.most_common():
    print(c, "|", t, "|", ",".join(where[t][:3]))
print("合集节点总数", sum(COLS.values()), "唯一", len(COLS))
