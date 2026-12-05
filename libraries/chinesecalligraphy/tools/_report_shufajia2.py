import json, pathlib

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
rows, tot_i, tot_a = [], 0, 0
for a in sf2["albums"]:
    i = len(a.get("items") or [])
    al = len(a.get("albums") or [])
    tot_i += i
    tot_a += al
    rows.append("| {} | {} | {} 合集/视频组 + {} 单视频 |".format(a["title"], i + al, al, i))
ok = sum(1 for a in sf2["albums"]
         if len(a.get("items") or []) + len(a.get("albums") or []) >= 10)
head = [
    "# 书法家2 填充记录", "",
    "共 {} 位书法家，达标（≥10 条目）{} 位；合计 {} 条单视频 + {} 个合集/视频组。".format(
        len(sf2["albums"]), ok, tot_i, tot_a),
    "", "| 书法家 | 条目 | 构成 |", "|---|---|---|",
]
(BASE / "tools" / "shufajia2_report.md").write_text("\n".join(head + rows) + "\n", encoding="utf-8")
print("达标", ok, "/", len(rows), "| 单视频", tot_i, "| 合集/视频组", tot_a)
