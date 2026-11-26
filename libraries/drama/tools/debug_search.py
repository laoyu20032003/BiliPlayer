# -*- coding: utf-8 -*-
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "BiliManager"))
import httpx
from bilimgr.bili.api import BROWSER_HEADERS, cookie_header, sign
from bilimgr.bili.session import SessionStore

session_cookies = SessionStore().load()

with httpx.Client(timeout=20, follow_redirects=True) as c:
    nav = c.get("https://api.bilibili.com/x/web-interface/nav",
                headers={**BROWSER_HEADERS, "Cookie": cookie_header(session_cookies)}).json()
    wbi = nav["data"]["wbi_img"]
    img_key = wbi["img_url"].rsplit("/", 1)[-1].split(".")[0]
    sub_key = wbi["sub_url"].rsplit("/", 1)[-1].split(".")[0]

    try:
        spi = c.get("https://api.bilibili.com/x/frontend/finger/spi").json()["data"]
    except Exception:
        spi = {}
    extra = {"buvid3": spi.get("b_3", ""), "buvid4": spi.get("b_4", ""),
             "b_nut": str(int(time.time())),
             "_uuid": "00000000-0000-0000-0000-000000000000"}

    variants = {
        "session only": {},
        "+buvid3": {"buvid3": extra["buvid3"]},
        "+buvid4": {"buvid4": extra["buvid4"]},
        "+b_nut/_uuid": {"b_nut": extra["b_nut"], "_uuid": extra["_uuid"]},
        "+all finger": extra,
    }
    for label, add in variants.items():
        cookies = dict(add)
        cookies.update(session_cookies)
        params = {"search_type": "video", "keyword": "秦腔 白蛇传",
                  "page": 1, "page_size": 10, "order": "totalrank"}
        signed = sign(params, img_key=img_key, sub_key=sub_key)
        r = c.get(f"https://api.bilibili.com/x/web-interface/wbi/search/type?{signed.full_query}",
                  headers={**BROWSER_HEADERS, "Cookie": cookie_header(cookies)})
        p = r.json()
        data = p.get("data") or {}
        print(label, "numResults:", data.get("numResults"), "条数:", len(data.get("result") or []))
        time.sleep(0.8)
