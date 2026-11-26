# -*- coding: utf-8 -*-
"""越剧剧目抓取：SafeBili 防风控搜索 + 严格相关性过滤 + view 接口取元数据。"""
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

# 按知名度排序：四大经典领衔，其后按流派代表剧目与传播度排列
PLAYS = [
    "红楼梦", "梁山伯与祝英台", "西厢记", "祥林嫂", "碧玉簪", "追鱼", "情探",
    "何文秀", "盘夫索夫", "盘妻索妻", "柳毅传书", "孔雀东南飞", "五女拜寿",
    "沙漠王子", "玉堂春", "血手印", "王老虎抢亲", "珍珠塔", "北地王", "春香传",
    "西园记", "打金枝", "三看御妹", "孟丽君", "九斤姑娘", "李娃传", "杜十娘",
    "沉香扇", "玉蜻蜓", "胭脂", "卖油郎", "陆游与唐婉",
]

ALIASES = {
    "梁山伯与祝英台": ["梁祝", "梁祝哀史"],
    "祥林嫂": ["祝福"],
    "情探": ["焚香记"],
    "盘夫索夫": ["盘夫"],
    "盘妻索妻": ["盘妻"],
    "玉堂春": ["苏三"],
    "三看御妹": ["御妹"],
    "九斤姑娘": ["箍桶记"],
    "李娃传": ["绣襦记"],
    "杜十娘": ["百宝箱"],
    "卖油郎": ["独占花魁"],
    "陆游与唐婉": ["钗头凤"],
}

OTHER_GENRE = ["京剧", "豫剧", "黄梅戏", "评剧", "秦腔", "昆曲", "晋剧", "蒲剧",
               "河北梆子", "山东梆子", "眉户", "碗碗腔", "曲剧", "川剧", "粤剧",
               "绍剧", "婺剧", "沪剧", "姚剧", "淮剧"]
PER_PLAY_CAP = 8
CACHE_PATH = TOOLS / "yueju_cache.json"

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
    if "越" not in title:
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
        raw = safe.search([f"越剧 {play}", play], pages=2)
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
