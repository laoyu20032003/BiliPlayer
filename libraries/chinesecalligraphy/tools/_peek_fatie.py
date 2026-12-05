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


ft = find(root, "法帖")
want = sys.argv[1:]
for kind in ("名碑", "名帖"):
    for grp in find(ft, kind)["albums"]:
        for w in grp["albums"]:
            if want and not any(x in w["title"] for x in want):
                continue
            print("\n===", kind, grp["title"], w["title"], "| 条目",
                  len(w.get("items") or []) + len(w.get("albums") or []))
            for al in w.get("albums") or []:
                print("  [集]", al["title"], "|", (al.get("source") or {}).get("kind"), "|", al.get("x-total"))
            for it in (w.get("items") or [])[:10]:
                print("   -", it.get("title", "")[:48])
