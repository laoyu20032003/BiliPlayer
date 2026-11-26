# -*- coding: utf-8 -*-
"""京剧剧目抓取：传统/现代两组，SafeBili 防风控，严格过滤其他剧种。"""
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

GROUPS = {
    "传统京剧": [
        "霸王别姬", "贵妃醉酒", "空城计", "四郎探母", "龙凤呈祥", "群英会", "借东风",
        "红鬃烈马", "武家坡", "玉堂春", "白蛇传", "铡美案", "锁麟囊", "定军山",
        "长坂坡", "挑滑车", "闹天宫", "打渔杀家", "野猪林", "宇宙锋", "文昭关",
        "四进士", "乌龙院", "望江亭", "状元媒", "杨门女将", "赵氏孤儿", "凤还巢",
        "穆桂英挂帅", "二进宫", "法门寺", "徐策跑城", "萧何月下追韩信", "狸猫换太子",
        "曹操与杨修", "赤桑镇", "钓金龟", "三岔口", "洛神", "生死恨", "春闺梦",
        "红娘", "辕门斩子", "李陵碑", "洪羊洞", "战太平", "击鼓骂曹", "捉放曹",
        "华容道", "单刀会", "吕布与貂蝉", "连环套", "锁五龙", "姚期", "探阴山",
        "铁弓缘", "拾玉镯", "梅龙镇", "汾河湾", "三打白骨精", "审头刺汤",
        "三娘教子", "苏武牧羊", "春草闯堂",
    ],
    "现代京剧": [
        "智取威虎山", "红灯记", "沙家浜", "杜鹃山", "奇袭白虎团", "海港",
        "龙江颂", "平原作战", "红色娘子军", "白毛女", "洪湖赤卫队", "节振国",
    ],
}

ALIASES = {
    "霸王别姬": ["虞姬", "别姬"], "贵妃醉酒": ["百花亭"], "空城计": ["失空斩", "失街亭", "斩马谡"],
    "四郎探母": ["坐宫", "见娘"], "龙凤呈祥": ["甘露寺", "回荆州"], "群英会": ["蒋干盗书", "草船借箭"],
    "借东风": ["南屏山"], "红鬃烈马": ["薛平贵", "王宝钏"], "武家坡": ["跑坡"],
    "玉堂春": ["苏三起解", "女起解"], "白蛇传": ["断桥", "雷峰塔", "祭塔"],
    "铡美案": ["秦香莲"], "锁麟囊": ["春秋亭", "朱楼"], "定军山": ["斩渊"],
    "长坂坡": ["单骑救主"], "挑滑车": ["挑华车"], "闹天宫": ["安天会", "大闹天宫"],
    "打渔杀家": ["庆顶珠"], "野猪林": ["林冲", "鲁智深"], "宇宙锋": ["装疯"],
    "文昭关": ["昭关"], "四进士": ["宋士杰"], "乌龙院": ["坐楼杀惜", "活捉"],
    "望江亭": ["谭记儿"], "状元媒": ["柴郡主"], "杨门女将": ["百岁挂帅"],
    "赵氏孤儿": ["八义图"], "凤还巢": ["丑配"], "穆桂英挂帅": ["挂帅"],
    "二进宫": ["大保国"], "徐策跑城": ["跑城"], "萧何月下追韩信": ["追韩信"],
    "狸猫换太子": ["陈琳", "寇珠"], "曹操与杨修": ["杨修"], "赤桑镇": ["包公赔情"],
    "钓金龟": ["训子"], "吕布与貂蝉": ["凤仪亭", "貂蝉"], "连环套": ["盗御马", "拜山"],
    "锁五龙": ["斩雄信"], "姚期": ["草桥关"], "探阴山": ["铡判官"],
    "铁弓缘": ["英杰烈"], "拾玉镯": ["买雄鸡"], "梅龙镇": ["游龙戏凤"],
    "三打白骨精": ["白骨精"], "审头刺汤": ["一捧雪", "刺汤"], "三娘教子": ["双官诰"],
    "春草闯堂": ["闯堂"], "徐九经升官记": ["徐九经"],
    "智取威虎山": ["杨子荣", "打虎上山"], "红灯记": ["李玉和", "李铁梅"],
    "沙家浜": ["阿庆嫂", "智斗"], "杜鹃山": ["柯湘", "乱云飞"],
    "奇袭白虎团": ["严伟才"], "海港": ["方海珍"], "龙江颂": ["江水英"],
    "平原作战": ["赵勇刚"], "红色娘子军": ["吴清华", "琼花"], "白毛女": ["喜儿", "杨白劳"],
    "洪湖赤卫队": ["韩英"],
}

OTHER_GENRE = ["豫剧", "越剧", "黄梅戏", "评剧", "秦腔", "昆曲", "晋剧", "蒲剧",
               "河北梆子", "山东梆子", "曲剧", "越调", "川剧", "粤剧", "绍剧",
               "婺剧", "沪剧", "淮剧", "吕剧", "汉剧", "徽剧", "滇剧", "桂剧",
               "眉户", "碗碗腔", "道情", "四平调"]
PER_PLAY_CAP = 8
CACHE_PATH = TOOLS / "jingju_cache.json"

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
    cache = {g: {"结果": {}, "零结果": []} for g in GROUPS}


def is_relevant(play, title):
    if not ("京剧" in title or "京戏" in title):
        return False
    if any(g in title for g in OTHER_GENRE):
        return False
    return any(n in title for n in [play] + ALIASES.get(play, []))


safe = SafeBili()
safe.prewarm()
client = BiliClient(cookies=SessionStore().load())
try:
    for group, plays in GROUPS.items():
        gcache = cache[group]
        for play in plays:
            if play in gcache["结果"] or play in gcache["零结果"]:
                print(f"[跳过] {group}/{play}")
                continue
            print(f"== {group}/{play} ==")
            raw = safe.search([f"京剧 {play}", play], pages=2)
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
                gcache["零结果"].append(play)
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
                    "bvid": info["bvid"], "aid": info["aid"], "cid": info["cid"],
                    "title": (info.get("baseTitle") or info["title"])[:120],
                    "cover": info["cover"], "durationSeconds": info["durationSeconds"],
                    "upName": info["upName"], "upMid": info["upMid"],
                    "publishedAt": info["publishedAt"], "kind": "video",
                }
                if len(info.get("pages") or []) > 1:
                    item["x-page"] = len(info["pages"])
                items.append(item)
                time.sleep(0.4)
            if items:
                gcache["结果"][play] = items
                for it in items:
                    print(" ", it["bvid"], it["title"][:40])
            else:
                gcache["零结果"].append(play)
            CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
finally:
    client.close()
    safe.close()

for g in GROUPS:
    t = sum(len(v) for v in cache[g]["结果"].values())
    print(f"{g}: 有视频{len(cache[g]['结果'])} 零结果{len(cache[g]['零结果'])} 条目{t}")
