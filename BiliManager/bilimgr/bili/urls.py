"""B 站链接解析：单个视频 / 视频合集（collection）/ 用户全部视频（user）。

支持：
- https://www.bilibili.com/video/BV…（可带 ?p=2）
- https://www.bilibili.com/video/av123
- BV… / av123 / 纯数字 aid
- https://space.bilibili.com/<mid>/channel/collectiondetail?sid=<season_id>
- https://www.bilibili.com/list/<mid>?sid=<season_id>
- https://space.bilibili.com/<mid>/lists/<season_id>?type=season
- https://www.bilibili.com/list/<mid>（无 sid，或带 oid/bvid 等参数）→ 用户全部视频
- https://space.bilibili.com/<mid>（或 /upload/video）→ 用户全部视频
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

BV_RE = re.compile(r"BV[0-9A-Za-z]{10}")
AV_RE = re.compile(r"av(\d+)", re.IGNORECASE)
VIDEO_PATH_RE = re.compile(r"/video/(BV[0-9A-Za-z]{10}|av\d+)", re.IGNORECASE)
MID_LISTS_RE = re.compile(r"^/(\d+)/lists/(\d+)/?$")
LIST_MID_RE = re.compile(r"^/list/(\d+)/?$")
SPACE_MID_RE = re.compile(r"^/(\d+)/?(upload/video)?/?$")


class BiliUrlError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedTarget:
    kind: str  # video | collection | user
    bvid: str | None = None
    aid: int | None = None
    page: int | None = None
    mid: int | None = None
    season_id: int | None = None
    series_id: int | None = None

    @property
    def video_id(self) -> str:
        if self.bvid:
            return self.bvid
        if self.aid:
            return f"av{self.aid}"
        return ""

    @property
    def label(self) -> str:
        if self.kind == "video":
            return "单个视频"
        if self.kind == "user":
            return f"用户视频（mid={self.mid}）"
        if self.series_id:
            return f"系列（series_id={self.series_id}）"
        return f"合集（season_id={self.season_id}）"


def parse_bilibili_url(text: str) -> ParsedTarget:
    raw = (text or "").strip()
    if not raw:
        raise BiliUrlError("请输入 B 站视频或合集链接")

    if BV_RE.fullmatch(raw):
        return ParsedTarget(kind="video", bvid=raw)
    av_match = AV_RE.fullmatch(raw)
    if av_match:
        return ParsedTarget(kind="video", aid=int(av_match.group(1)))
    if raw.isdigit():
        return ParsedTarget(kind="video", aid=int(raw))

    if not raw.lower().startswith(("http://", "https://")):
        raise BiliUrlError("无法识别：请输入完整链接，或 BV 号 / av 号")

    parsed = urlparse(raw)
    host = parsed.netloc.lower()
    if host == "b23.tv" or host.endswith(".b23.tv"):
        raise BiliUrlError("暂不支持 b23.tv 短链，请粘贴跳转后的完整链接")
    if not (host == "bilibili.com" or host.endswith(".bilibili.com")):
        raise BiliUrlError(f"不是 B 站链接：{host}")

    path = parsed.path or ""
    query = parse_qs(parsed.query)

    video_match = VIDEO_PATH_RE.search(path)
    if video_match:
        value = video_match.group(1)
        page = _positive_int(query.get("p", [None])[0])
        if value.lower().startswith("av"):
            return ParsedTarget(kind="video", aid=int(value[2:]), page=page)
        return ParsedTarget(kind="video", bvid=value, page=page)

    if path.rstrip("/").endswith("/channel/collectiondetail"):
        season_id = _positive_int(query.get("sid", [None])[0])
        mid = _first_path_int(path)
        return _collection(mid, season_id)

    list_match = LIST_MID_RE.match(path)
    if list_match:
        mid = int(list_match.group(1))
        season_id = _positive_int(query.get("sid", [None])[0])
        if season_id:
            return _collection(mid, season_id)
        # 无 sid：list/<mid> 是「用户全部视频」页（oid/bvid 等参数忽略）
        return _user(mid)

    lists_match = MID_LISTS_RE.match(path)
    if lists_match:
        mid = int(lists_match.group(1))
        list_id = int(lists_match.group(2))
        list_type = (query.get("type", [None])[0] or "").lower()
        if list_type == "series":
            return _series(mid, list_id)
        return _collection(mid, list_id)

    space_match = SPACE_MID_RE.match(path)
    if space_match:
        return _user(int(space_match.group(1)))

    if "seriesdetail" in path:
        raise BiliUrlError("暂不支持系列（series），目前支持单个视频与视频合集（collection）")

    raise BiliUrlError("无法识别的链接：目前支持视频页和频道合集页")


def _collection(mid: int | None, season_id: int | None) -> ParsedTarget:
    if not mid:
        raise BiliUrlError("合集链接缺少 mid（UP 主 ID）")
    if not season_id:
        raise BiliUrlError("合集链接缺少 sid（合集 ID）")
    return ParsedTarget(kind="collection", mid=mid, season_id=season_id)


def _series(mid: int | None, series_id: int | None) -> ParsedTarget:
    if not mid:
        raise BiliUrlError("系列链接缺少 mid（UP 主 ID）")
    if not series_id:
        raise BiliUrlError("系列链接缺少 id（系列 ID）")
    return ParsedTarget(kind="collection", mid=mid, series_id=series_id)


def _user(mid: int | None) -> ParsedTarget:
    if not mid:
        raise BiliUrlError("用户视频链接缺少 mid（用户 ID）")
    return ParsedTarget(kind="user", mid=mid)


def _positive_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _first_path_int(path: str) -> int | None:
    for part in path.split("/"):
        if part.isdigit():
            return int(part)
    return None
