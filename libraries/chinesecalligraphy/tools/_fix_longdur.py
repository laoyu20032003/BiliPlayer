"""把超长（>86400s，实为多 P 合集）的单视频条目改成 videoGroup 目录。"""
import json, pathlib, sys
from datetime import datetime, timezone

REPO = pathlib.Path(r"D:\GitHub\BiliPlayer")
BASE = REPO / "libraries" / "chinesecalligraphy"
CFG = BASE / "config.json"
sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.bili.api import BiliClient  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402
import secrets  # noqa: E402

d = json.loads(CFG.read_text(encoding="utf-8"))
root = d["library"]["root"]


def all_ids(n, out=None):
    out = out if out is not None else set()
    if n.get("id"):
        out.add(n["id"])
    for c in n.get("albums") or []:
        all_ids(c, out)
    for i in n.get("items") or []:
        if i.get("id"):
            out.add(i["id"])
    return out


client = BiliClient(cookies=dict(SessionStore().load()))
fixed = 0
for album in root["albums"][5]["albums"]:
    keep = []
    for it in album.get("items") or []:
        dur = int(it.get("durationSeconds") or 0)
        if dur <= 86400:
            keep.append(it)
            continue
        data = client._get("https://api.bilibili.com/x/web-interface/view", {"bvid": it["bvid"]})
        pages = data.get("pages") or []
        used = all_ids(root)
        while True:
            nid = "alb_" + secrets.token_hex(4)
            if nid not in used:
                break
        node = {
            "id": nid,
            "title": str(data.get("title") or it["title"])[:40],
            "albums": [],
            "items": [],
            "cover": "https://" + str(data.get("pic") or it.get("cover") or "")[len("https://"):]
                     if str(data.get("pic") or "").startswith("https://") else
                     ("https://" + str(data["pic"])[7:] if str(data.get("pic") or "").startswith("http://") else it.get("cover")),
            "source": {
                "kind": "videoGroup",
                "bvid": it["bvid"],
                "title": str(data.get("title") or it["title"])[:80],
                "pages": len(pages),
                "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        }
        album.setdefault("albums", []).insert(0, node)
        fixed += 1
        print("→ 视频组:", album["title"], "|", node["title"], "| 分P", len(pages))
    album["items"] = keep

client.close()
CFG.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("已转换", fixed, "条")
