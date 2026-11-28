# -*- coding: utf-8 -*-
"""试搜 B站，校准补视频的相关性。"""
import sys
from pathlib import Path
sys.path.insert(0, r"D:\GitHub\BiliPlayer\BiliManager")

from bilimgr.bili.api import BiliClient  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

client = BiliClient(cookies=SessionStore().load())
res = client.search_videos("窦唯", page_size=20, order="totalrank")
print("total:", res["total"], "返回:", len(res["items"]))
for v in res["items"]:
    print(f"{v['bvid']} | {v['durationSeconds']:>5}s | UP:{v['upName']} | {v['title'][:48]}")
client.close()
