# -*- coding: utf-8 -*-
"""补抓白蛇传：候选 bvid 均来自真实搜索响应，view 取数后写回 qinqiang_cache.json。"""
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

CACHE_PATH = TOOLS / "qinqiang_cache.json"
NAMES = ["白蛇传", "断桥", "雷峰塔"]
OTHER = ["豫剧", "京剧", "越剧", "评剧", "黄梅戏", "昆曲", "晋剧", "蒲剧",
         "河北梆子", "山东梆子", "眉户", "碗碗腔", "曲剧", "川剧", "粤剧"]
# 5 个全本 + 3 个断桥名段，均已在真实搜索结果中核验过标题
CANDIDATES = [
    "BV1S3Ga6ME9V", "BV1fvzhYoEuT", "BV19Xjk6REoa", "BV1Zo4y1V7M1",
    "BV1Ax411G7zp", "BV14G4y1n7Di", "BV1ax411G7CF", "BV1u5wjexEFU",
]

cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
if "白蛇传" in cache["零结果"]:
    cache["零结果"].remove("白蛇传")

client = BiliClient(cookies=SessionStore().load())
items = []
try:
    for bvid in CANDIDATES:
        try:
            info = client.video_info(bvid)
        except BiliError as e:
            print("view失败", bvid, e)
            continue
        title = (info.get("baseTitle") or info["title"])
        if "秦" not in title or any(g in title for g in OTHER) or not any(n in title for n in NAMES):
            print("相关性不足，跳过:", bvid, title[:40])
            continue
        item = {
            "bvid": info["bvid"],
            "aid": info["aid"],
            "cid": info["cid"],
            "title": title[:120],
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
        print(item["bvid"], title[:50], item["durationSeconds"])
        time.sleep(0.5)
finally:
    client.close()

# 按知名度顺序重建“结果”：白蛇传位于五典坡之后、窦娥冤之前
new_result = {}
for play, vals in cache["结果"].items():
    if play == "窦娥冤":
        new_result["白蛇传"] = items
    new_result[play] = vals
cache["结果"] = new_result
CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
print("白蛇传条目:", len(items))
