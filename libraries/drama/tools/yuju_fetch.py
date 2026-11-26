# -*- coding: utf-8 -*-
"""豫剧缺失剧目抓取：SafeBili 防风控搜索 + 严格过滤（含曲剧/越调等河南本地剧种）。"""
import json
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bili_safe import SafeBili  # noqa: E402
from bilimgr.bili.api import BiliClient, BiliError  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

# 按知名度排序；用户已有的 6 个（朝阳沟/打金枝/七品芝麻官/花木兰/杨家将/铡美案）不在此列
PLAYS = [
    "穆桂英挂帅", "抬花轿", "大祭桩", "三哭殿", "花枪缘", "花打朝", "梵王宫",
    "宇宙锋", "秦雪梅", "白蛇传", "下陈州", "血溅乌纱", "桃花庵", "卖苗郎",
    "三上轿", "程婴救孤", "清风亭", "春秋配", "红娘", "破洪州", "南阳关",
    "辕门斩子", "杨八姐游春", "白莲花", "对绣鞋", "五世请缨", "倒霉大叔的婚事", "蝴蝶杯",
]

ALIASES = {
    "抬花轿": ["香囊记"],
    "大祭桩": ["火焰驹"],
    "花枪缘": ["对花枪"],
    "梵王宫": ["洛阳桥", "叶含嫣"],
    "白蛇传": ["断桥", "雷峰塔"],
    "秦雪梅": ["秦雪梅吊孝"],
    "红娘": ["拷红"],
    "白莲花": ["白莲花临凡"],
    "倒霉大叔的婚事": ["倒霉大叔"],
    "蝴蝶杯": ["藏舟"],
}

# 注意：曲剧（卷席筒等）、越调（收姜维等）是独立剧种，必须排除
OTHER_GENRE = ["京剧", "越剧", "黄梅戏", "评剧", "秦腔", "昆曲", "晋剧", "蒲剧",
               "河北梆子", "山东梆子", "眉户", "碗碗腔", "川剧", "粤剧", "绍剧",
               "婺剧", "沪剧", "曲剧", "越调", "道情", "四平调", "淮剧", "吕剧"]
PER_PLAY_CAP = 8
CACHE_PATH = TOOLS / "yuju_cache.json"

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
    if "豫" not in title:
        return False
    if any(g in title for g in OTHER_GENRE):
        return False
    return any(n in title for n in names_for(play))


safe = SafeBili()
safe.prewarm()
client = BiliClient(cookies=SessionStore().load())
try:
    for play in PLAYS:
        if play in cache["结果"] or play in cache["零结果"]:
            print(f"[跳过] {play}")
            continue
        print(f"== {play} ==")
        raw = safe.search([f"豫剧 {play}", play], pages=2)
        bvids = []
        for v in raw:
            if not is_relevant(play, v["title"]):
                continue
            bvid = v["bvid"]
            if bvid in existing_bvids or bvid in bvids:
                continue
            bvids.append(bvid)
        bvids = bvids[:PER_PLAY_CAP]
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
    safe.close()

total = sum(len(v) for v in cache["结果"].values())
print(f"完成：有视频{len(cache['结果'])} 零结果{len(cache['零结果'])} 条目{total}")
