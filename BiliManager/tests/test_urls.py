from __future__ import annotations

import pytest

from bilimgr.bili.urls import BiliUrlError, parse_bilibili_url


def test_parse_single_video_url() -> None:
    target = parse_bilibili_url("https://www.bilibili.com/video/BV1HtJe6DEyF?t=7.1")
    assert target.kind == "video"
    assert target.bvid == "BV1HtJe6DEyF"
    assert target.video_id == "BV1HtJe6DEyF"


def test_parse_video_page() -> None:
    target = parse_bilibili_url("https://www.bilibili.com/video/BV1HtJe6DEyF?p=2")
    assert target.kind == "video"
    assert target.page == 2


def test_parse_raw_ids() -> None:
    assert parse_bilibili_url("BV1HtJe6DEyF").bvid == "BV1HtJe6DEyF"
    assert parse_bilibili_url("av170001").aid == 170001
    assert parse_bilibili_url("170001").aid == 170001


def test_parse_collection_channel_url() -> None:
    target = parse_bilibili_url(
        "https://space.bilibili.com/385339128/channel/collectiondetail"
        "?sid=1315379&spm_id_from=333.788.0.0"
    )
    assert target.kind == "collection"
    assert target.mid == 385339128
    assert target.season_id == 1315379


def test_parse_collection_alternate_urls() -> None:
    a = parse_bilibili_url("https://www.bilibili.com/list/385339128?sid=1315379")
    b = parse_bilibili_url("https://space.bilibili.com/385339128/lists/1315379?type=season")
    assert (a.kind, a.mid, a.season_id) == ("collection", 385339128, 1315379)
    assert (b.kind, b.mid, b.season_id) == ("collection", 385339128, 1315379)


@pytest.mark.parametrize(
    "url",
    [
        "https://b23.tv/abc123",
        "https://space.bilibili.com/385339128/channel/seriesdetail?sid=1",
        "https://example.com/video/BV1HtJe6DEyF",
        "not a url",
        "",
    ],
)
def test_unsupported_urls_raise(url: str) -> None:
    with pytest.raises(BiliUrlError):
        parse_bilibili_url(url)
