# -*- coding: utf-8 -*-
"""秦腔剧目抓取：按知名度排序的候选单，严格过滤其他剧种，元数据来自 view 接口。"""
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

# 按知名度从高到低排列（依据：秦腔邮票、央视影像馆、二十四大本、易俗社/研究院经典）
PLAYS = [
    "三滴血", "火焰驹", "游西湖", "周仁回府", "赵氏孤儿", "铡美案", "游龟山",
    "下河东", "辕门斩子", "金沙滩", "五典坡", "白蛇传", "窦娥冤", "法门寺",
    "柜中缘", "黑叮本", "斩单童", "葫芦峪", "回荆州", "三娘教子", "杀狗劝妻",
    "打金枝", "夺锦楼", "春秋笔", "杨门女将", "串龙珠", "八件衣", "玉虎坠",
]

ALIASES = {
    "五典坡": ["五家坡"],
    "黑叮本": ["黑顶本", "大保国", "二进宫", "徐杨叮本"],
    "斩单童": ["单雄信", "斩单通"],
    "赵氏孤儿": ["八义图"],
    "游西湖": ["红梅记", "李慧娘"],
    "火焰驹": ["卖水记"],
    "周仁回府": ["忠义侠"],
    "葫芦峪": ["祭灯", "胭粉计"],
    "窦娥冤": ["六月雪"],
    "杀狗劝妻": ["杀狗"],
    "串龙珠": ["反徐州"],
}

OTHER_GENRE = ["豫剧", "京剧", "越剧", "评剧", "黄梅戏", "昆曲", "晋剧", "蒲剧",
               "蒲州梆子", "河北梆子", "山东梆子", "眉户", "碗碗腔", "华剧", "汉调",
               "曲剧", "川剧", "粤剧", "秦腔戏歌"]
PER_PLAY_CAP = 8
CACHE_PATH = TOOLS / "qinqiang_cache.json"

# 全局已存在 bvid
config = json.loads((DRAMA / "config.json").read_text(encoding="utf-8"))
existing_bvids = set()


def collect_bvids(node):
    for it in node.get("items", []):
        existing_bvids.add(it.get("bvid"))
    for a in node.get("albums", []):
        collect_bvids(a)


collect_bvids(config["library"]["root"])

if CACHE_PATH.exists():
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
else:
    cache = {"生成日期": "2026-11-26", "结果": {}, "零结果": []}


def names_for(play):
    return [play] + ALIASES.get(play, [])


def is_relevant(play, title):
    if "秦" not in title:
        return False
    if any(g in title for g in OTHER_GENRE):
        return False
    return any(n in title for n in names_for(play))


def search_bvids(client, play):
    found = []
    for q in (f"秦腔 {play}", play):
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
                if bvid in existing_bvids or bvid in found:
                    continue
                found.append(bvid)
            time.sleep(0.25)
        if found:
            break
    return found[:PER_PLAY_CAP]


client = BiliClient(cookies=SessionStore().load())
try:
    for play in PLAYS:
        if play in cache["结果"] or play in cache["零结果"]:
            print(f"[跳过] {play}")
            continue
        print(f"== {play} ==")
        bvids = search_bvids(client, play)
        if not bvids:
            cache["零结果"].append(play)
            print("  零结果")
            CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
            continue
        items = []
        for bvid in bvids:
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
        if items:
            cache["结果"][play] = items
            for it in items:
                print(" ", it["bvid"], it["title"][:40])
        else:
            cache["零结果"].append(play)
        CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
finally:
    client.close()

total = sum(len(v) for v in cache["结果"].values())
print(f"完成：有视频{len(cache['结果'])} 零结果{len(cache['零结果'])} 条目{total}")
