"""清掉明显跑偏的条目（戏曲/综艺/演出、以及标题过泛的合集）。"""
import json, pathlib, re

BASE = pathlib.Path(r"D:\GitHub\BiliPlayer\libraries\chinesecalligraphy")
CFG = BASE / "config.json"
BAD = re.compile(r"京剧|蒲剧|越剧|话剧|电视剧|歌剧|合唱|艺术节|音乐剧|舞蹈|春晚|剧本|朗诵|演唱会|开幕式")
VAGUE = {"书法", "书法作品", "书法欣赏", "书法家", "书画"}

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


sf2 = find(root, "书法家2")
dropped = 0
for a in sf2["albums"]:
    keep = []
    for it in a.get("items") or []:
        if BAD.search(str(it.get("title") or "")):
            dropped += 1
            continue
        keep.append(it)
    a["items"] = keep
    ka = []
    for al in a.get("albums") or []:
        if str(al.get("title") or "").strip() in VAGUE:
            dropped += 1
            continue
        ka.append(al)
    a["albums"] = ka

CFG.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
low = [(a["title"], len(a["items"]) + len(a["albums"])) for a in sf2["albums"]
       if len(a["items"]) + len(a["albums"]) < 10]
print("剔除", dropped, "条；低于 10 的：", low)
