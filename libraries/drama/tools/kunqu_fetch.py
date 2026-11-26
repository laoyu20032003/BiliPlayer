# -*- coding: utf-8 -*-
"""昆曲缺失剧目抓取：SafeBili 防风控搜索 + 严格过滤（须含“昆”，排除其它剧种）。"""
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

# 按知名度排序；用户已有的牡丹亭不在此列
PLAYS = [
    "长生殿", "桃花扇", "西厢记", "十五贯", "浣纱记", "琵琶记",
    "玉簪记", "邯郸记", "南柯记", "紫钗记", "雷峰塔", "义侠记",
    "荆钗记", "白兔记", "拜月亭", "杀狗记", "绣襦记", "红梨记",
    "渔家乐", "风筝误", "一捧雪", "清忠谱", "占花魁", "天下乐",
    "虎囊弹", "宝剑记", "连环记", "千忠戮", "铁冠图", "焚香记",
    "彩楼记", "烂柯山", "孽海记", "牧羊记", "单刀会", "惊鸿记",
    "西楼记", "燕子笺",
]

# 以折子闻名的本戏，用折子名作别名
ALIASES = {
    "玉簪记": ["琴挑", "偷诗", "问病", "秋江"],
    "雷峰塔": ["断桥", "水斗", "盗草"],
    "义侠记": ["打虎", "杀嫂", "武松"],
    "拜月亭": ["幽闺记", "踏伞"],
    "白兔记": ["出猎", "回猎", "咬脐郎"],
    "荆钗记": ["见娘", "投江"],
    "红梨记": ["亭会", "醉皂"],
    "渔家乐": ["藏舟", "相梁", "刺梁"],
    "一捧雪": ["搜杯", "刺汤"],
    "清忠谱": ["五人义"],
    "占花魁": ["湖楼", "受吐", "独占"],
    "天下乐": ["嫁妹", "钟馗嫁妹"],
    "虎囊弹": ["山门", "醉打山门"],
    "宝剑记": ["夜奔", "林冲夜奔"],
    "连环记": ["小宴", "梳妆", "掷戟"],
    "千忠戮": ["千钟禄", "惨睹"],
    "铁冠图": ["刺虎", "别母", "乱箭"],
    "焚香记": ["阳告", "阴告"],
    "彩楼记": ["评雪辨踪", "泼粥"],
    "烂柯山": ["痴梦", "泼水", "马前泼水"],
    "孽海记": ["思凡", "下山"],
    "牧羊记": ["望乡", "苏武牧羊"],
    "单刀会": ["刀会"],
    "惊鸿记": ["太白醉写"],
    "西厢记": ["佳期", "拷红", "长亭"],
    "浣纱记": ["寄子"],
    "琵琶记": ["吃糠", "描容", "扫松", "卖发"],
    "十五贯": ["访鼠", "测字", "见都"],
    "绣襦记": ["莲花", "剔目"],
    "邯郸记": ["扫花", "三醉"],
    "紫钗记": ["折柳", "阳关"],
    "长生殿": ["惊变", "闻铃", "哭像", "弹词", "酒楼"],
    "桃花扇": ["却奁", "寄扇", "沉江"],
}

OTHER_GENRE = ["京剧", "平剧", "豫剧", "评剧", "越剧", "黄梅戏", "秦腔", "晋剧", "蒲剧",
               "河北梆子", "山东梆子", "眉户", "碗碗腔", "川剧", "粤剧", "绍剧",
               "婺剧", "沪剧", "曲剧", "越调", "道情", "四平调", "淮剧", "吕剧",
               "评书", "评弹"]
PER_PLAY_CAP = 8
CACHE_PATH = TOOLS / "kunqu_cache.json"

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
    if "昆" not in title:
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
        raw = safe.search([f"昆曲 {play}", f"{play} 昆曲", play], pages=2)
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
