"""法帖：清掉过泛的合集节点、去同题重复；保证每个作品仍 ≥5 个条目。"""
import json, pathlib

BASE = pathlib.Path(r"D:\GitHub\BiliPlayer\libraries\chinesecalligraphy")
CFG = BASE / "config.json"
BLAND = {"书法", "书法艺术", "书法教学", "书法示范指导", "名家讲书法", "李松书法",
         "软笔书法学习", "字帖闲聊", "字帖相关", "字帖印本推荐", "书法随谈"}

d = json.loads(CFG.read_text(encoding="utf-8"))
root = d["library"]["root"]


def find(n, t):
    if n.get("title") == t:
        return n
    for c in n.get("albums") or []:
        h = find(c, t)
        if h:
            return h
    return None


ft = find(root, "法帖")
removed, deduped = 0, 0
for kind in ("名碑", "名帖"):
    for grp in find(ft, kind)["albums"]:
        for w in grp["albums"]:
            albums = list(w.get("albums") or [])
            total = len(albums) + len(w.get("items") or [])
            seen_titles, keep = set(), []
            for al in albums:
                t = str(al.get("title") or "").strip()
                if t in seen_titles:
                    deduped += 1
                    total -= 1
                    continue
                if t in BLAND and total - 1 >= 5:
                    removed += 1
                    total -= 1
                    continue
                seen_titles.add(t)
                keep.append(al)
            w["albums"] = keep

CFG.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
lows = []
for kind in ("名碑", "名帖"):
    for grp in find(ft, kind)["albums"]:
        for w in grp["albums"]:
            n = len(w.get("albums") or []) + len(w.get("items") or [])
            if n < 10:
                lows.append((w["title"], n))
print("删除泛合集", removed, "去重", deduped)
print("低于 10 的作品", len(lows), lows)
