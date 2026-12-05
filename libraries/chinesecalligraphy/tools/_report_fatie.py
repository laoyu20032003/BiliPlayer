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


ft = find(root, "法帖")
lines = ["# 法帖（名碑 / 名帖）内容补充记录", ""]
tot = 0
for kind in ("名碑", "名帖"):
    node = find(ft, kind)
    lines += [f"## {kind}", "", "| 朝代 | 作品 | 条目 | 合集/视频组 | 单视频 |", "|---|---|---|---|---|"]
    for grp in node["albums"]:
        for w in grp["albums"]:
            i = len(w.get("items") or [])
            a = len(w.get("albums") or [])
            tot += i + a
            lines.append(f"| {grp['title']} | {w['title']} | {i + a} | {a} | {i} |")
    lines.append("")
lines.append(f"名碑+名帖 55 个作品，条目合计 **{tot}**。")
BASE.joinpath("tools", "fatie_fill_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("总条目", tot)
