# -*- coding: utf-8 -*-
"""评剧缺失剧目抓取：SafeBili 防风控搜索 + 严格过滤（须含“评剧”，排除评书/评弹及其它剧种）。"""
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

# 按知名度排序；用户已有的 4 个（花为媒/杨三姐告状/秦香莲/刘巧儿）不在此列
PLAYS = [
    "小女婿", "金沙江畔", "夺印", "杜十娘", "杨八姐游春", "包公三勘蝴蝶梦",
    "对花枪", "黛诺", "井台会", "朱痕记", "桃花庵", "茶瓶记",
    "三看御妹", "乾坤带", "无双传", "半把剪刀", "谢瑶环", "小二黑结婚",
    "会计姑娘", "向阳商店", "回杯记", "王少安赶船", "马寡妇开店", "珍珠衫",
    "牧羊圈", "打金枝", "卖油郎独占花魁", "孔雀东南飞", "白蛇传", "莲花庵",
    "苦菜花", "江姐", "小院风波", "霓虹灯下的哨兵", "志愿军的未婚妻",
]

ALIASES = {
    "包公三勘蝴蝶梦": ["三勘蝴蝶梦"],
    "井台会": ["李三娘打水"],
    "茶瓶记": ["茶瓶计"],
    "牧羊圈": ["牧羊卷"],
    "卖油郎独占花魁": ["卖油郎", "独占花魁"],
    "杜十娘": ["怒沉百宝箱"],
    "白蛇传": ["断桥", "雷峰塔"],
    "三看御妹": ["御妹"],
    "回杯记": ["张廷秀"],
}

OTHER_GENRE = ["京剧", "平剧", "豫剧", "越剧", "黄梅戏", "秦腔", "昆曲", "晋剧", "蒲剧",
               "河北梆子", "山东梆子", "眉户", "碗碗腔", "川剧", "粤剧", "绍剧",
               "婺剧", "沪剧", "曲剧", "越调", "道情", "四平调", "淮剧", "吕剧",
               "评书", "评弹"]
PER_PLAY_CAP = 8
CACHE_PATH = TOOLS / "pingju_cache.json"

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
    if "评剧" not in title:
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
        raw = safe.search([f"评剧 {play}", f"{play} 评剧", play], pages=2)
        bvids = []
        for v in raw:
            if not is_relevant(play, v["title"]):
                continue
            bvid = v["bvid"]
            if bvid in existing_bvids or bvid in bvids:
                continue
            bvids.append(bvid)
            existing_bvids.add(bvid)  # 动态回写，防止跨剧目重复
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
