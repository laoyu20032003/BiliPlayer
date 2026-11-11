from __future__ import annotations

import pytest

from bilimgr.bili.api import BiliError, normalize_video_id, parse_cookies


def test_normalize_video_id() -> None:
    assert normalize_video_id("BV1xx411c7mD") == {"bvid": "BV1xx411c7mD"}
    assert normalize_video_id("https://www.bilibili.com/video/BV1xx411c7mD?p=2") == {
        "bvid": "BV1xx411c7mD"
    }
    assert normalize_video_id("av170001") == {"aid": "170001"}
    assert normalize_video_id("170001") == {"aid": "170001"}

    with pytest.raises(BiliError):
        normalize_video_id("not-a-video")


def test_parse_cookies_filters_unknown_keys() -> None:
    url = (
        "https://passport.biligame.com/crossDomain?DedeUserID=42&SESSDATA=a%2C1%2Cb"
        "&bili_jct=csrf&gourl=https%3A%2F%2Fwww.bilibili.com"
    )
    cookies = parse_cookies(url)
    assert cookies == {"DedeUserID": "42", "SESSDATA": "a,1,b", "bili_jct": "csrf"}
