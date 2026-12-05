import json, pathlib, sys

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


sf2 = find(root, "书法家2")
sf = find(root, "书法家")
print("书法家原树：人数", len(sf["albums"]), "items", sum(len(a.get("items") or []) for a in sf["albums"]))
want = sys.argv[1:] or ["索靖", "卫夫人", "颜真卿"]
for a in sf2["albums"]:
    if not any(w in a["title"] for w in want):
        continue
    print("\n=====", a["title"])
    for al in a["albums"]:
        print("  [集]", al["title"], "|", (al.get("source") or {}).get("kind"), "|", al.get("x-total"))
    for it in a["items"][:12]:
        print("   -", it.get("title", "")[:52], "|", it.get("upName"), "|", it.get("durationSeconds"))
