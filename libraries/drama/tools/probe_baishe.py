# -*- coding: utf-8 -*-
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.bili.api import BiliClient
from bilimgr.bili.session import SessionStore

NAMES = ["白蛇传", "断桥", "雷峰塔"]
OTHER = ["豫剧", "京剧", "越剧", "评剧", "黄梅戏", "昆曲", "晋剧", "蒲剧",
         "河北梆子", "山东梆子", "眉户", "碗碗腔", "曲剧", "川剧", "粤剧"]

client = BiliClient(cookies=SessionStore().load())
try:
    found = []
    for q in ("白蛇传", "断桥", "雷峰塔"):
        for page in range(1, 7):
            res = client.search_videos(q, page=page, page_size=20)
            for it in res["items"]:
                t = it["title"]
                if "秦" not in t:
                    continue
                if any(g in t for g in OTHER):
                    continue
                if not any(n in t for n in NAMES):
                    continue
                if it["bvid"] not in found:
                    found.append(it["bvid"])
                    print(it["bvid"], t[:60])
            time.sleep(0.5)
    print("命中:", len(found))
finally:
    client.close()
