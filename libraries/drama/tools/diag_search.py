# -*- coding: utf-8 -*-
"""诊断 API 搜索软空响应：原始 payload、cookie、响应头。"""
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
REPO = TOOLS.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

import json  # noqa: E402
from bili_safe import SafeBili  # noqa: E402
from bilimgr.bili.api import cookie_header  # noqa: E402
from bilimgr.bili.wbi import sign  # noqa: E402

s = SafeBili()
try:
    s.prewarm()
    print("cookie 名称:", sorted(s.cookies.keys()))
    for kw in ["昆曲 牡丹亭", "京剧", "test"]:
        params = {"search_type": "video", "keyword": kw, "page": 1,
                  "page_size": 20, "order": "totalrank"}
        signed = sign(params, img_key=s._keys[0], sub_key=s._keys[1])
        resp = s._client.get(
            f"https://api.bilibili.com/x/web-interface/wbi/search/type?{signed.full_query}",
            headers={"Cookie": cookie_header(s.cookies)},
        )
        payload = resp.json()
        data = payload.get("data") or {}
        print(f"\n== {kw} ==")
        print("HTTP", resp.status_code, "code:", payload.get("code"),
              "message:", payload.get("message"))
        print("data keys:", list(data.keys()))
        print("numResults:", data.get("numResults"), "result条数:",
              len(data.get("result") or []))
        print("响应 set-cookie:", resp.headers.get("set-cookie", "(无)")[:200])
finally:
    s.close()
