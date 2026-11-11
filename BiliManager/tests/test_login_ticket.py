from __future__ import annotations

import httpx

from bilimgr.bili.api import BiliClient


def test_ticket_exchange_collects_cookies_across_redirects() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(f"{request.url.host}{request.url.path}")
        if request.url.path == "/x/passport-login/web/crossDomain":
            return httpx.Response(
                302,
                headers={
                    "location": "https://www.bilibili.com/",
                    "set-cookie": "SESSDATA=abc%2C123; Path=/; Secure",
                },
                request=request,
            )
        return httpx.Response(
            200,
            headers={"set-cookie": "bili_jct=csrf; Path=/; Secure"},
            request=request,
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    bili = BiliClient(client=client)
    cookies = bili.resolve_login_cookies(
        "https://passport.biligame.com/x/passport-login/web/crossDomain?ticket=t1&gourl=x"
    )
    assert cookies["SESSDATA"] == "abc%2C123"
    assert cookies["bili_jct"] == "csrf"
    assert seen[0].startswith("passport.biligame.com")
    assert seen[-1].startswith("www.bilibili.com")


def test_direct_cookie_url_still_supported() -> None:
    bili = BiliClient()
    cookies = bili.resolve_login_cookies(
        "https://passport.biligame.com/crossDomain?DedeUserID=42&SESSDATA=xyz&bili_jct=c"
    )
    assert cookies == {"DedeUserID": "42", "SESSDATA": "xyz", "bili_jct": "c"}

