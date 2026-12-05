import json, hashlib, pathlib, shutil, time

BASE = pathlib.Path(r"D:\GitHub\BiliPlayer\libraries\chinesecalligraphy")
CFG = BASE / "config.json"

GROUPS = [
    ("魏晋", ["平复帖", "伯远帖", "兰亭序", "十七帖", "洛神赋十三行"]),
    ("隋唐", ["智永真草千字文册", "灵飞经", "书谱", "祭侄文稿", "自叙帖",
              "小草千字文", "古诗四帖"]),
    ("五代宋", ["韭花帖", "黄州寒食诗帖", "苕溪诗卷", "蜀素帖", "松风阁诗帖"]),
    ("元明清", ["洛神赋（赵孟頫）", "前后赤壁赋", "离骚经"]),
    ("丛帖", ["淳化阁帖"]),
]


def alb_id(title):
    return "alb_" + hashlib.md5(("fatie/mingtie/" + title).encode("utf-8")).hexdigest()[:8]


def find(node, title):
    if node.get("title") == title:
        return node
    for c in node.get("albums") or []:
        hit = find(c, title)
        if hit:
            return hit
    return None


d = json.loads(CFG.read_text(encoding="utf-8"))
root = d["library"]["root"]
fatie = find(root, "法帖")
mt = find(fatie, "名帖")
existing = mt.get("albums") or []
print("名帖现有子项:", [(a["title"], a["id"]) for a in existing])

bytitle = {a["title"]: a for a in existing}
used = set()
new_children, added = [], 0
for gname, titles in GROUPS:
    kids = []
    for t in titles:
        a = bytitle.get(t)
        if a is None:
            print("  [缺]", t)
            continue
        kids.append(a)
        used.add(t)
    if not kids:
        continue
    new_children.append({
        "id": alb_id(gname),
        "title": gname,
        "items": [],
        "albums": kids,
    })
    added += len(kids)
print("已归组:", added, " 未归组:", [t for t in bytitle if t not in used])

if added == 0:
    raise SystemExit("没有可归组的专辑，终止")

bak = CFG.with_name(CFG.name + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
shutil.copy2(CFG, bak)
mt["albums"] = new_children
CFG.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("备份:", bak.name)
print("名帖新结构:", [(g["title"], len(g["albums"])) for g in new_children])
