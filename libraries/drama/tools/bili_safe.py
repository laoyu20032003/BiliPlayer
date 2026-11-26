# -*- coding: utf-8 -*-
"""防风控搜索封装（依据 bilibili-API-collect-fork 的建议）。

要点：
1. 搜索前先 GET https://www.bilibili.com/ 预热，拿到自然下发的 buvid3/b_nut 等 cookie；
2. 使用浏览器 UA（不得含 "python" 字样），带登录 SESSDATA + WBI 签名；
3. code=0 但数据为空属于“软限流”，按 5/15/30s 退避重试，并轮换关键词变体；
4. 所有变体与重试都失败后才判定零结果，避免单次空响应误判。
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[2]
sys.path.insert(0, str(REPO / "BiliManager"))

import httpx  # noqa: E402
from bilimgr.bili.api import BROWSER_HEADERS, cookie_header  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402
from bilimgr.bili.wbi import sign  # noqa: E402

BACKOFF = (5, 15, 30)
TAG_RE = re.compile(r"<[^>]+>")


class SafeBili:
    def __init__(self) -> None:
        # 登录 cookie 为权威凭据
        self.cookies: dict[str, str] = dict(SessionStore().load())
        self._client = httpx.Client(
            headers=BROWSER_HEADERS,
            timeout=httpx.Timeout(20.0, connect=10.0),
            follow_redirects=True,
        )
        self._keys: tuple[str, str] | None = None

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "SafeBili":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def prewarm(self) -> None:
        """首页预热：服务端自然下发风控 cookie，补入但不覆盖登录凭据。"""
        self._client.get("https://www.bilibili.com/")
        for cookie in self._client.cookies.jar:
            if cookie.name not in self.cookies and cookie.value:
                self.cookies[cookie.name] = cookie.value
        # 再请求一次 nav，确认登录态并刷新 WBI
        nav = self._client.get(
            "https://api.bilibili.com/x/web-interface/nav",
            headers={"Cookie": cookie_header(self.cookies)},
        ).json()["data"]
        assert nav.get("isLogin"), "预热后登录态失效"
        wbi = nav["wbi_img"]
        self._keys = (
            wbi["img_url"].rsplit("/", 1)[-1].split(".")[0],
            wbi["sub_url"].rsplit("/", 1)[-1].split(".")[0],
        )

    def _request(self, keyword: str, page: int) -> tuple[int | None, list[dict[str, Any]]]:
        assert self._keys, "请先 prewarm()"
        params = {
            "search_type": "video", "keyword": keyword, "page": page,
            "page_size": 20, "order": "totalrank",
        }
        signed = sign(params, img_key=self._keys[0], sub_key=self._keys[1])
        resp = self._client.get(
            f"https://api.bilibili.com/x/web-interface/wbi/search/type?{signed.full_query}",
            headers={"Cookie": cookie_header(self.cookies)},
        )
        payload = resp.json()
        if payload.get("code") not in (0, None):
            raise RuntimeError(f"搜索错误 code={payload.get('code')} {payload.get('message')}")
        data = payload.get("data") or {}
        items = []
        for v in data.get("result") or []:
            items.append({
                "bvid": v.get("bvid"),
                "title": TAG_RE.sub("", str(v.get("title") or "")),
                "author": v.get("author"),
                "duration": v.get("duration"),
            })
        return data.get("numResults"), items

    def search(self, variants: list[str], pages: int = 2) -> list[dict[str, Any]]:
        """按关键词变体依次搜索，软空响应退避重试，结果按 bvid 去重。"""
        found: dict[str, dict[str, Any]] = {}
        for kw in variants:
            for page in range(1, pages + 1):
                for attempt, wait_s in enumerate((0, *BACKOFF)):
                    if wait_s:
                        time.sleep(wait_s)
                    num, items = self._request(kw, page)
                    if num is not None and items:
                        for v in items:
                            found.setdefault(v["bvid"], v)
                        break  # 本页成功，进入下一页
                    # 软限流，重试
                else:
                    # 重试用尽，放弃该页（继续下一个变体）
                    break
        return list(found.values())


if __name__ == "__main__":
    with SafeBili() as s:
        print("预热中...")
        s.prewarm()
        print("cookie 数:", len(s.cookies))
        res = s.search(["秦腔 白蛇传", "白蛇传 秦腔", "秦腔白蛇传"], pages=1)
        print("返回:", len(res))
        for v in res[:12]:
            print(" ", v["bvid"], v["title"][:55])
