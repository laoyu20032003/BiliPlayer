# -*- coding: utf-8 -*-
"""严格重筛：标题必须含剧名（或别名）、含吕、排除其他剧种；新发现 bvid 再调 view。"""
import json
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.bili.api import BiliClient, BiliError  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

PLAYS = [
    "后娘打孩子", "审青杨", "三打四劝", "王天保下苏州", "空棺记",
    "光棍哭妻", "小寡妇上坟", "借亲", "蓝桥会", "闹房", "丁奎杀楼",
    "秦雪梅观画", "打金枝", "拾玉镯", "玩会跳船", "三看御妹",
    "温凉盏", "五女兴唐", "金鞭记", "孟丽君", "珍珠塔", "包公案", "金镯玉环记",
]

# 每个剧目的扩展关键词（标题命中任一即视为相关）
EXTRA_KW = {
    "后娘打孩子": ["后娘"],
    "审青杨": ["青杨"],
    "三打四劝": ["四劝"],
    "王天保下苏州": ["王天保"],
    "空棺记": ["空棺"],
    "光棍哭妻": ["哭妻"],
    "小寡妇上坟": ["上坟"],
    "蓝桥会": ["蓝桥"],
    "丁奎杀楼": ["杀楼", "丁奎"],
    "秦雪梅观画": ["秦雪梅", "雪梅吊孝"],
    "三看御妹": ["御妹"],
    "五女兴唐": ["兴唐"],
    "金鞭记": ["金鞭"],
    "孟丽君": ["丽君"],
    "珍珠塔": ["方卿"],
    "包公案": ["包公", "包拯"],
    "金镯玉环记": ["玉环记", "金镯"],
}

OTHER_GENRE = ["京剧", "豫剧", "越剧", "黄梅戏", "评剧", "秦腔", "昆曲", "梆子",
               "柳琴", "茂腔", "扽腔", "川剧", "粤剧", "晋剧", "沪剧", "曲剧"]
PER_PLAY_CAP = 8

# 旧缓存里已取过 view 的条目，直接复用，减少请求
old_cache = json.loads((TOOLS / "missing_fetch_cache.json").read_text(encoding="utf-8"))
view_cache = {}
for items in old_cache["结果"].values():
    for it in items:
        view_cache[it["bvid"]] = it

# 现有 config 已存在的 bvid
config = json.loads((DRAMA / "config.json").read_text(encoding="utf-8"))
existing_bvids = set()


def collect_bvids(node):
    for it in node.get("items", []):
        existing_bvids.add(it.get("bvid"))
    for a in node.get("albums", []):
        collect_bvids(a)


collect_bvids(config["library"]["root"])


def keywords_for(play):
    return [play] + EXTRA_KW.get(play, [])


def is_relevant(play, title):
    if "吕" not in title:
        return False
    if any(g in title for g in OTHER_GENRE):
        return False
    return any(k in title for k in keywords_for(play))


def search_all(client, play):
    bvids = []
    queries = [f"吕剧 {play}", play]
    for q in queries:
        for page in (1, 2):
            try:
                res = client.search_videos(q, page=page, page_size=20)
            except BiliError as e:
                print(f"  搜索失败 {q} p{page}: {e}")
                continue
            for it in res["items"]:
                title = str(it["title"] or "")
                if not is_relevant(play, title):
                    continue
                bvid = it["bvid"]
                if bvid in existing_bvids or bvid in bvids:
                    continue
                bvids.append(bvid)
            time.sleep(0.25)
        if bvids:
            break
    return bvids[:PER_PLAY_CAP]


strict = {"生成日期": "2026-11-26", "结果": {}, "零结果": []}
client = BiliClient(cookies=SessionStore().load())
try:
    for play in PLAYS:
        print(f"== {play} ==")
        bvids = search_all(client, play)
        if not bvids:
            strict["零结果"].append(play)
            print("  零结果")
            continue
        items = []
        for bvid in bvids:
            if bvid in view_cache:
                items.append(view_cache[bvid])
                continue
            try:
                info = client.video_info(bvid)
            except BiliError as e:
                print(f"  view失败 {bvid}: {e}")
                continue
            item = {
                "bvid": info["bvid"],
                "aid": info["aid"],
                "cid": info["cid"],
                "title": (info.get("baseTitle") or info["title"])[:120],
                "cover": info["cover"],
                "durationSeconds": info["durationSeconds"],
                "upName": info["upName"],
                "upMid": info["upMid"],
                "publishedAt": info["publishedAt"],
                "kind": "video",
            }
            if len(info.get("pages") or []) > 1:
                item["x-page"] = len(info["pages"])
            items.append(item)
            time.sleep(0.4)
        strict["结果"][play] = items
        for it in items:
            print(" ", it["bvid"], it["title"][:42])
finally:
    client.close()

out = TOOLS / "strict_fetch_cache.json"
out.write_text(json.dumps(strict, ensure_ascii=False, indent=2), encoding="utf-8")
total = sum(len(v) for v in strict["结果"].values())
print(f"严格筛选完成：有视频{len(strict['结果'])} 零结果{len(strict['零结果'])} 条目{total}")
