from __future__ import annotations

import httpx

from bilimgr.bili.api import BiliClient


def test_duplicate_cookie_names_across_domains_do_not_crash() -> None:
    """ticket 换 Cookie 时 SESSDATA 会同时存在于多个域，不能触发 CookieConflict。"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/x/passport-login/web/crossDomain":
            return httpx.Response(
                302,
                headers={
                    "location": "https://www.bilibili.com/",
                    "set-cookie": "SESSDATA=first; Path=/; Secure",
                },
                request=request,
            )
        return httpx.Response(
            200,
            headers={
                "set-cookie": "SESSDATA=second; Domain=.bilibili.com; Path=/; Secure",
            },
            request=request,
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    bili = BiliClient(client=client)
    cookies = bili.resolve_login_cookies(
        "https://passport.biligame.com/x/passport-login/web/crossDomain?ticket=t2"
    )
    assert cookies["SESSDATA"] in {"first", "second"}
    assert list(cookies).count("SESSDATA") == 1
