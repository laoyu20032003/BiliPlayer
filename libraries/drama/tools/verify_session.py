# -*- coding: utf-8 -*-
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.bili.api import BiliClient
from bilimgr.bili.session import SessionStore

cookies = SessionStore().load()
print("cookie 名称:", sorted(cookies.keys()))

client = BiliClient(cookies=cookies)
try:
    nav = client.nav()
    print("登录态:", nav.get("isLogin"), "等级:", nav.get("level_info", {}).get("current_level"))

    res = client.search_videos("吕剧 借亲", page_size=10)
    print("搜索返回:", len(res["items"]), "total:", res["total"])
    for it in res["items"][:5]:
        print(" ", it["bvid"], it["title"], it["upName"], it["durationSeconds"], it["publishedAt"])
finally:
    client.close()
