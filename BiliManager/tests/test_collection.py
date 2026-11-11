from __future__ import annotations

from typing import Any

from bilimgr.bili.api import BiliClient


class _FakeClient(BiliClient):
    def __init__(self, pages: list[dict[str, Any]]) -> None:
        super().__init__()
        self.pages = pages
        self.calls: list[dict[str, Any]] = []

    def _get(self, url: str, params: dict[str, Any] | None = None) -> Any:  # type: ignore[override]
        self.calls.append(dict(params or {}))
        index = len(self.calls) - 1
        return self.pages[index] if index < len(self.pages) else {"archives": []}


def _archive(bvid: str, aid: int, duration: int, pic: str = "http://i0.hdslb.com/a.jpg") -> dict[str, Any]:
    return {
        "bvid": bvid,
        "aid": aid,
        "title": f"视频 {bvid}",
        "pic": pic,
        "duration": duration,
        "pubdate": 1700000000,
    }


def test_fetch_collection_normalizes_items() -> None:
    client = _FakeClient(
        [
            {
                "meta": {
                    "mid": 385339128,
                    "name": "合集UP",
                    "title": "测试合集",
                    "total": 2,
                },
                "archives": [
                    _archive("BV1HtJe6DEyF", 1, 120),
                    _archive("BV1AdWu6FEL5", 2, 300, pic="https://i0.hdslb.com/b.jpg"),
                ],
            }
        ]
    )
    result = client.fetch_collection(385339128, 1315379)
    assert result["title"] == "测试合集"
    assert result["total"] == 2
    assert len(result["items"]) == 2
    assert result["truncated"] is False

    first = result["items"][0]
    assert first["bvid"] == "BV1HtJe6DEyF"
    assert first["aid"] == 1
    assert first["cover"] == "https://i0.hdslb.com/a.jpg"
    assert first["durationSeconds"] == 120
    assert first["upName"] == "合集UP"
    assert first["upMid"] == 385339128


def test_fetch_collection_paginates_and_dedupes() -> None:
    first_page = [_archive(f"BV{i:010d}"[:12], i, 60) for i in range(1, 101)]
    second_page = [_archive("BV1HtJe6DEyF", 101, 60)]
    client = _FakeClient(
        [
            {"meta": {"total": 101, "name": "UP"}, "archives": first_page},
            {"meta": {"total": 101, "name": "UP"}, "archives": second_page},
        ]
    )
    result = client.fetch_collection(1, 2)
    assert len(result["items"]) == 101
    assert len(client.calls) == 2
    assert client.calls[1]["page_num"] == 2


def test_fetch_collection_respects_max_items() -> None:
    client = _FakeClient(
        [
            {
                "meta": {"total": 200, "name": "UP"},
                "archives": [_archive(f"BV{i:010d}"[:12], i, 60) for i in range(1, 101)],
            }
        ]
    )
    result = client.fetch_collection(1, 2, max_items=50)
    assert len(result["items"]) == 50
    assert result["truncated"] is True


def test_collection_info_is_metadata_only() -> None:
    client = _FakeClient(
        [
            {
                "meta": {"title": "空合集", "total": 0, "cover": "http://i0.hdslb.com/c.jpg"},
                "archives": [_archive("BV1HtJe6DEyF", 1, 120)],
            }
        ]
    )
    result = client.collection_info(385339128, 903347)
    assert result["title"] == "空合集"
    assert result["total"] == 0
    assert result["cover"] == "https://i0.hdslb.com/c.jpg"
    assert "archives" not in result
    assert client.calls[0]["page_size"] == 1
