# -*- coding: utf-8 -*-
"""黄梅戏缺失剧目抓取：SafeBili 防风控搜索 + 严格过滤（须含“黄梅”，排除其它剧种）。"""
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

# 按知名度排序；用户已有的 2 个（天仙配/女驸马）不在此列
PLAYS = [
    "牛郎织女", "龙女", "红楼梦", "小辞店", "孟丽君", "徽州女人",
    "罗帕记", "夫妻观灯", "打猪草", "蓝桥会", "玉堂春", "荞麦记",
    "乌金记", "春香闹学", "戏牡丹", "梁山伯与祝英台", "白蛇传", "血手印",
    "白扇记", "送香茶", "渔网会母", "双下山", "六尺巷", "无事生非",
    "徽商情缘", "朱门玉碎", "母老虎上轿", "香魂", "血泪恩仇录", "生死擂",
    "潘张玉良", "江姐", "雷雨", "公司", "祝福", "小乔初嫁",
    "大清名相", "孔雀东南飞", "二月", "家",
]

ALIASES = {
    "罗帕记": ["红罗帕"],
    "夫妻观灯": ["闹花灯", "观灯"],
    "蓝桥会": ["蓝桥汲水"],
    "春香闹学": ["闹学"],
    "梁山伯与祝英台": ["梁祝", "山伯访友"],
    "血手印": ["血掌印"],
    "六尺巷": ["六尺巷·宽"],
    "小辞店": ["辞店"],
}

OTHER_GENRE = ["京剧", "平剧", "豫剧", "评剧", "越剧", "秦腔", "昆曲", "晋剧", "蒲剧",
               "河北梆子", "山东梆子", "眉户", "碗碗腔", "川剧", "粤剧", "绍剧",
               "婺剧", "沪剧", "曲剧", "越调", "道情", "四平调", "淮剧", "吕剧",
               "评书", "评弹"]
PER_PLAY_CAP = 8
CACHE_PATH = TOOLS / "huangmei_cache.json"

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
    if "黄梅" not in title:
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
        raw = safe.search([f"黄梅戏 {play}", f"{play} 黄梅戏", play], pages=2)
        bvids = []
        for v in raw:
            if not is_relevant(play, v["title"]):
                continue
            bvid = v["bvid"]
            if bvid in existing_bvids or bvid in bvids:
                continue
            bvids.append(bvid)
            existing_bvids.add(bvid)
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
