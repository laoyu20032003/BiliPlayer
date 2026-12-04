"""B 站只读客户端（骨架）：扫码登录、nav、稿件信息。"""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .wbi import sign

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
BROWSER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Referer": "https://www.bilibili.com/",
    "Origin": "https://www.bilibili.com",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

COOKIE_WHITELIST = {
    "SESSDATA",
    "bili_jct",
    "DedeUserID",
    "DedeUserID__ckMd5",
    "sid",
    "buvid3",
    "buvid4",
}

BV_PATTERN = re.compile(r"BV[0-9A-Za-z]{10}")
AV_PATTERN = re.compile(r"(?:^|[^a-zA-Z0-9])(av(\d+))", re.IGNORECASE)


class BiliError(Exception):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class QrPoll:
    status: str  # waiting | scanned | expired | confirmed
    cookies: dict[str, str] | None = None
    message: str | None = None


def parse_cookies(callback_url: str) -> dict[str, str]:
    try:
        params = httpx.URL(callback_url).params
    except Exception:  # noqa: BLE001 - 非法 URL 直接返回空
        return {}
    return {key: value for key, value in params.multi_items() if key in COOKIE_WHITELIST}


def cookie_header(cookies: dict[str, str]) -> str:
    return "; ".join(f"{key}={value}" for key, value in cookies.items())


def _wbi_key(url: str) -> str:
    if not url:
        return ""
    name = url.rsplit("/", 1)[-1]
    return name.split(".")[0]


def _iso_from_timestamp(value: Any) -> str | None:
    if not isinstance(value, (int, float)) or value <= 0:
        return None
    return (
        datetime.fromtimestamp(value, tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _duration_seconds(value: Any) -> int | None:
    """把 B 站 space 接口的时长（如 \"05:32\" 或整数秒）转成秒。"""
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str) and ":" in value:
        parts = value.split(":")
        try:
            if len(parts) == 2:
                return int(parts[0]) * 60 + int(parts[1])
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        except ValueError:
            return None
    return None


def normalize_cover_url(value: str | None) -> str | None:
    """view 接口的 pic 常见为 http:// 或协议相对 //，配置只允许 https 或 asset://。"""
    text = (value or "").strip()
    if not text:
        return None
    if text.startswith("http://"):
        return "https://" + text[len("http://") :]
    if text.startswith("//"):
        return "https:" + text
    return text


def normalize_video_id(raw: str) -> dict[str, str]:
    """从 BV 号、av 号或完整链接中解析出 view 接口参数。"""
    text = raw.strip()
    bv = BV_PATTERN.search(text)
    if bv:
        return {"bvid": bv.group(0)}
    av = AV_PATTERN.search(text)
    if av:
        return {"aid": av.group(2)}
    if text.isdigit():
        return {"aid": text}
    raise BiliError(f"无法识别的视频 ID：{raw}")


class BiliClient:
    def __init__(
        self,
        cookies: dict[str, str] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.cookies: dict[str, str] = dict(cookies or {})
        self._finger: dict[str, str] | None = None
        self._client = client or httpx.Client(
            headers=BROWSER_HEADERS,
            timeout=httpx.Timeout(15.0, connect=10.0),
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def set_cookies(self, cookies: dict[str, str]) -> None:
        self.cookies = dict(cookies)

    def _get(self, url: str, params: dict[str, Any] | None = None) -> Any:
        headers = {"Cookie": cookie_header(self.cookies)} if self.cookies else None
        try:
            response = self._client.get(url, params=params, headers=headers)
        except httpx.HTTPError as exc:
            raise BiliError(f"网络错误：{exc}") from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise BiliError(f"响应不是 JSON（HTTP {response.status_code}）") from exc
        code = payload.get("code", -1)
        if code != 0:
            raise BiliError(payload.get("message") or "请求失败", code=code)
        return payload.get("data")

    # ------------------------------------------------------------------ 登录
    def request_qr(self) -> dict[str, str]:
        """申请登录二维码。只带风控 Cookie（buvid3 等），不带登录 Cookie，避免被风控拒绝。"""
        cookies = self._finger_cookies()
        headers = {"Cookie": cookie_header(cookies)} if cookies else None
        try:
            response = self._client.get(
                "https://passport.bilibili.com/x/passport-login/web/qrcode/generate",
                params={"source": "main-fe"},
                headers=headers,
            )
        except httpx.HTTPError as exc:
            raise BiliError(f"网络错误：{exc}") from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise BiliError(f"响应不是 JSON（HTTP {response.status_code}）") from exc
        code = payload.get("code", -1)
        if code != 0:
            raise BiliError(payload.get("message") or "请求失败", code=code)
        data = payload.get("data")
        if not isinstance(data, dict) or not data.get("url") or not data.get("qrcode_key"):
            raise BiliError("二维码申请失败：响应缺少 url/qrcode_key")
        return {"url": str(data["url"]), "qrcode_key": str(data["qrcode_key"])}

    def poll_qr(self, qrcode_key: str) -> QrPoll:
        data = self._get(
            "https://passport.bilibili.com/x/passport-login/web/qrcode/poll",
            {"qrcode_key": qrcode_key, "source": "main-fe"},
        )
        if not isinstance(data, dict):
            raise BiliError("扫码状态响应异常")
        code = int(data.get("code", -1))
        if code == 0:
            cookies = self.resolve_login_cookies(str(data.get("url", "")))
            return QrPoll(status="confirmed", cookies=cookies)
        if code == 86090:
            return QrPoll(status="scanned", message="已扫码，请在手机上确认")
        if code == 86038:
            return QrPoll(status="expired", message="二维码已失效")
        return QrPoll(status="waiting")

    def resolve_login_cookies(self, callback_url: str) -> dict[str, str]:
        """回调 URL 可能只带 ticket，需要访问并跟随跳转，从 Cookie Jar 里取凭据。"""
        direct = parse_cookies(callback_url)
        if direct:
            return direct
        if not callback_url:
            return {}
        try:
            self._client.get(callback_url, follow_redirects=True)
        except httpx.HTTPError as exc:
            raise BiliError(f"登录回调换取 Cookie 失败：{exc}") from exc
        # 注意：不能遍历 cookies.items()，同名 Cookie 在多个域下会抛
        # CookieConflict（Multiple cookies exist with name=SESSDATA）。
        result: dict[str, str] = {}
        for cookie in self._client.cookies.jar:
            if cookie.name in COOKIE_WHITELIST and cookie.value:
                result.setdefault(cookie.name, cookie.value)
        return result

    def nav(self) -> dict[str, Any]:
        data = self._get("https://api.bilibili.com/x/web-interface/nav")
        if not isinstance(data, dict) or not data.get("isLogin"):
            raise BiliError("登录态无效", code=-101)
        return data

    # ------------------------------------------------------------------ 预览播放
    def wbi_keys(self) -> tuple[str, str]:
        cookies = self._combined_cookies()
        response = self._client.get(
            "https://api.bilibili.com/x/web-interface/nav",
            headers={"Cookie": cookie_header(cookies)} if cookies else None,
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise BiliError("nav 响应不是 JSON") from exc
        data = payload.get("data") or {}
        wbi = data.get("wbi_img") or {}
        img = _wbi_key(str(wbi.get("img_url") or ""))
        sub = _wbi_key(str(wbi.get("sub_url") or ""))
        if not img or not sub:
            raise BiliError("无法获取 WBI key")
        return img, sub

    def fetch_mp4(
        self,
        *,
        cid: int,
        bvid: str | None = None,
        aid: int | None = None,
        qn: int = 32,
    ) -> dict[str, Any]:
        """取 360P/480P 的 MP4 直链（durl），供桌面预览播放。"""
        if not bvid and not aid:
            raise BiliError("缺少 bvid/aid")
        img_key, sub_key = self.wbi_keys()
        params: dict[str, Any] = {
            "cid": cid,
            "qn": qn,
            "fnval": 1,
            "fourk": 0,
        }
        if bvid:
            params["bvid"] = bvid
        else:
            params["aid"] = aid
        signed = sign(params, img_key=img_key, sub_key=sub_key)
        data = self._get(
            f"https://api.bilibili.com/x/player/wbi/playurl?{signed.full_query}"
        )
        if not isinstance(data, dict):
            raise BiliError("playurl 响应异常")
        durl = data.get("durl") or []
        if not durl:
            raise BiliError("该稿件没有 MP4 直链（可能只有 DASH）")
        first = durl[0]
        url = str(first.get("url") or "")
        if not url:
            raise BiliError("MP4 直链为空")
        return {
            "url": url,
            "backupUrls": [str(item) for item in (first.get("backup_url") or [])],
            "quality": int(data.get("quality") or qn),
            "headers": {
                "User-Agent": USER_AGENT,
                "Referer": "https://www.bilibili.com/",
                "Origin": "https://www.bilibili.com",
            },
        }

    # ------------------------------------------------------------------ 合集
    def fetch_collection(
        self,
        mid: int,
        season_id: int,
        max_items: int = 5000,
    ) -> dict[str, Any]:
        """取频道合集（collection）的全部视频，按合集顺序返回。"""
        url = "https://api.bilibili.com/x/polymer/web-space/seasons_archives_list"
        archives: list[dict[str, Any]] = []
        meta: dict[str, Any] = {}
        page = 1
        while len(archives) < max_items:
            data = self._get(
                url,
                {
                    "mid": mid,
                    "season_id": season_id,
                    "sort_reverse": "false",
                    "page_num": page,
                    "page_size": 100,
                },
            )
            if not isinstance(data, dict):
                break
            batch = data.get("archives") or []
            meta = data.get("meta") or meta
            page_info = data.get("page") or {}
            for archive in batch:
                if len(archives) >= max_items:
                    break
                archives.append(archive)
            total = int(page_info.get("total") or meta.get("total") or 0)
            # 注意：合集接口某些页会返回 99 条（去重），不能按「不足 100 条」判断最后一页；
            # 只按累计 >= total 或空页停止。
            if not batch or (total and len(archives) >= total):
                break
            page += 1

        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for archive in archives:
            bvid = str(archive.get("bvid") or "")
            if not bvid or bvid in seen:
                continue
            seen.add(bvid)
            items.append(
                {
                    "bvid": bvid,
                    "aid": int(archive.get("aid") or 0) or None,
                    "title": str(archive.get("title") or ""),
                    "cover": normalize_cover_url(str(archive.get("pic") or "")),
                    "durationSeconds": int(archive.get("duration") or 0),
                    "publishedAt": _iso_from_timestamp(archive.get("pubdate")),
                    "upName": str(meta.get("name") or "") or None,
                    "upMid": int(meta.get("mid") or 0) or mid,
                }
            )

        title = str(meta.get("title") or meta.get("name") or f"合集 {season_id}")
        return {
            "kind": "collection",
            "title": title,
            "description": str(meta.get("description") or "") or None,
            "cover": normalize_cover_url(str(meta.get("cover") or "")),
            "mid": mid,
            "seasonId": season_id,
            "total": int(meta.get("total") or len(items)),
            "items": items,
            "truncated": len(archives) >= max_items,
        }

    def fetch_collection_sections(self, mid: int, season_id: int) -> dict[str, Any]:
        """取合集的 tab 分组（sections）：每个 tab 下是一组视频。

        通过 view 接口的 ugc_season.sections 拿完整分组；没有分组时 sections 为空。
        """
        data = self._get(
            "https://api.bilibili.com/x/polymer/web-space/seasons_archives_list",
            {
                "mid": mid,
                "season_id": season_id,
                "sort_reverse": "false",
                "page_num": 1,
                "page_size": 1,
            },
        )
        if not isinstance(data, dict):
            raise BiliError("合集响应异常")
        archives = data.get("archives") or []
        meta = data.get("meta") or {}
        title = str(meta.get("title") or meta.get("name") or "")
        total = int(meta.get("total") or 0)
        if not archives:
            return {"title": title, "total": total, "sections": []}
        first_bvid = str(archives[0].get("bvid") or "")
        if not first_bvid:
            return {"title": title, "total": total, "sections": []}

        view = self._get(
            "https://api.bilibili.com/x/web-interface/view", {"bvid": first_bvid}
        )
        ugc = (view or {}).get("ugc_season") or {}
        sections: list[dict[str, Any]] = []
        for sec in ugc.get("sections") or []:
            episodes: list[dict[str, Any]] = []
            for ep in sec.get("episodes") or []:
                arc = ep.get("arc") or {}
                page_info = ep.get("page")
                page: int | None = None
                if isinstance(page_info, dict):
                    page = int(page_info.get("page") or 0) or None
                all_pages = ep.get("pages")
                pages_count = len(all_pages) if isinstance(all_pages, list) else 0
                episodes.append(
                    {
                        "bvid": str(ep.get("bvid") or ""),
                        "aid": int(ep.get("aid") or arc.get("aid") or 0) or None,
                        "cid": int(ep.get("cid") or 0) or None,
                        "title": str(ep.get("title") or arc.get("title") or ""),
                        "cover": normalize_cover_url(str(arc.get("pic") or "")),
                        "durationSeconds": int(arc.get("duration") or 0) or None,
                        "publishedAt": _iso_from_timestamp(arc.get("pubdate")),
                        "page": page,
                        "x-pages": pages_count if pages_count > 1 else None,
                    }
                )
            sections.append(
                {"title": str(sec.get("title") or ""), "episodes": episodes}
            )
        return {
            "title": str(ugc.get("title") or title),
            "total": total,
            "sections": sections,
        }

    def collection_info(self, mid: int, season_id: int) -> dict[str, Any]:
        """只检查合集链接/元数据是否存在，不遍历或校验分集。"""
        data = self._get(
            "https://api.bilibili.com/x/polymer/web-space/seasons_archives_list",
            {
                "mid": mid,
                "season_id": season_id,
                "sort_reverse": "false",
                "page_num": 1,
                "page_size": 1,
            },
        )
        if not isinstance(data, dict):
            raise BiliError("合集信息响应异常")
        meta = data.get("meta") or {}
        if not meta:
            raise BiliError("合集不存在或无法访问")
        return {
            "title": str(meta.get("title") or meta.get("name") or ""),
            "total": int(meta.get("total") or 0),
            "cover": normalize_cover_url(str(meta.get("cover") or "")),
        }

    def series_info(self, mid: int, series_id: int) -> dict[str, Any]:
        """只检查系列（series）链接/元数据是否存在，不遍历分集。"""
        data = self._get(
            "https://api.bilibili.com/x/series/series",
            {"series_id": series_id},
        )
        if not isinstance(data, dict):
            raise BiliError("系列信息响应异常")
        meta = data.get("meta") or {}
        if not meta:
            raise BiliError("系列不存在或无法访问")
        cover = None
        try:
            arch = self._get(
                "https://api.bilibili.com/x/series/archives",
                {"mid": mid, "series_id": series_id, "page_num": 1, "page_size": 1},
            )
            first = (arch.get("archives") or [])[:1]
            if first:
                cover = normalize_cover_url(str(first[0].get("pic") or ""))
        except BiliError:
            pass
        return {
            "title": str(meta.get("name") or ""),
            "total": int(meta.get("total") or 0),
            "cover": cover,
        }

    def fetch_series(self, mid: int, series_id: int, max_items: int = 5000) -> dict[str, Any]:
        """取视频系列（series）的全部视频，按系列顺序返回。"""
        url = "https://api.bilibili.com/x/series/archives"
        archives: list[dict[str, Any]] = []
        page = 1
        while len(archives) < max_items:
            data = self._get(
                url,
                {"mid": mid, "series_id": series_id, "pn": page, "ps": 100},
            )
            if not isinstance(data, dict):
                break
            batch = data.get("archives") or []
            page_info = data.get("page") or {}
            for archive in batch:
                if len(archives) >= max_items:
                    break
                archives.append(archive)
            total = int(page_info.get("total") or 0)
            if not batch or (total and len(archives) >= total):
                break
            page += 1

        meta: dict[str, Any] = {}
        try:
            meta = (self._get("https://api.bilibili.com/x/series/series", {"series_id": series_id}) or {}).get("meta") or {}
        except BiliError:
            pass

        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for archive in archives:
            bvid = str(archive.get("bvid") or "")
            if not bvid or bvid in seen:
                continue
            seen.add(bvid)
            items.append(
                {
                    "bvid": bvid,
                    "aid": int(archive.get("aid") or 0) or None,
                    "title": str(archive.get("title") or ""),
                    "cover": normalize_cover_url(str(archive.get("pic") or "")),
                    "durationSeconds": int(archive.get("duration") or 0),
                    "publishedAt": _iso_from_timestamp(archive.get("pubdate")),
                    "upName": None,
                    "upMid": int(archive.get("upMid") or 0) or mid,
                }
            )
        title = str(meta.get("name") or f"系列 {series_id}")
        cover = items[0]["cover"] if items else None
        return {
            "kind": "series",
            "title": title,
            "description": str(meta.get("description") or "") or None,
            "cover": cover,
            "mid": mid,
            "seriesId": series_id,
            "total": int(meta.get("total") or len(items)),
            "items": items,
            "truncated": len(archives) >= max_items,
        }

    # ------------------------------------------------------------------ 用户视频
    def _combined_cookies(self) -> dict[str, str]:
        combined = dict(self._finger_cookies())
        combined.update(self.cookies)
        return combined

    def _finger_cookies(self) -> dict[str, str]:
        """获取 buvid3/b_nut/b_lsid/_uuid 风控 Cookie（缓存一次）。"""
        if self._finger is not None:
            return self._finger
        b3, b4 = "", ""
        try:
            response = self._client.get(
                "https://api.bilibili.com/x/frontend/finger/spi"
            )
            data = response.json().get("data") or {}
            b3 = str(data.get("b_3") or "")
            b4 = str(data.get("b_4") or "")
        except Exception:  # noqa: BLE001 - 风控 Cookie 失败不致命
            pass
        now = str(int(time.time()))
        self._finger = {
            "buvid3": b3,
            "buvid4": b4,
            "b_nut": now,
            "b_lsid": str(uuid.uuid4()).upper() + now,
            "_uuid": str(uuid.uuid4()).upper(),
        }
        return self._finger

    def fetch_user_videos(
        self,
        mid: int,
        page: int = 1,
        page_size: int = 40,
    ) -> dict[str, Any]:
        """取某 UP 主的投稿视频列表（分页）。"""
        combined = self._combined_cookies()
        img_key, sub_key = self.wbi_keys()
        params: dict[str, Any] = {
            "mid": mid,
            "ps": page_size,
            "pn": page,
            "order": "pubdate",
        }
        signed = sign(params, img_key=img_key, sub_key=sub_key)
        url = f"https://api.bilibili.com/x/space/wbi/arc/search?{signed.full_query}"
        headers = dict(BROWSER_HEADERS)
        headers["Referer"] = "https://space.bilibili.com/"
        if combined:
            headers["Cookie"] = cookie_header(combined)
        try:
            response = self._client.get(url, headers=headers)
        except httpx.HTTPError as exc:
            raise BiliError(f"网络错误：{exc}") from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise BiliError(f"响应不是 JSON（HTTP {response.status_code}）") from exc
        code = payload.get("code", -1)
        if code != 0:
            raise BiliError(payload.get("message") or "请求失败", code=code)
        data = payload.get("data") or {}
        vlist = (data.get("list") or {}).get("vlist") or []
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for video in vlist:
            bvid = str(video.get("bvid") or "")
            if not bvid or bvid in seen:
                continue
            seen.add(bvid)
            items.append(
                {
                    "bvid": bvid,
                    "aid": int(video.get("aid") or 0) or None,
                    "title": str(video.get("title") or ""),
                    "cover": normalize_cover_url(str(video.get("pic") or "")),
                    "durationSeconds": _duration_seconds(video.get("length")),
                    "publishedAt": _iso_from_timestamp(video.get("created")),
                    "upName": str(video.get("author") or "") or None,
                }
            )
        total = int((data.get("page") or {}).get("count") or 0)
        return {
            "items": items,
            "total": total,
            "page": page,
            "pageSize": page_size,
        }

    def user_video_info(self, mid: int) -> dict[str, Any]:
        """用户视频列表元数据（用户名 + 视频总数）。"""
        result = self.fetch_user_videos(mid, page=1, page_size=1)
        items = result.get("items") or []
        name = (items[0].get("upName") if items else None) or f"用户 {mid}"
        return {"title": name, "total": int(result.get("total") or 0)}

    def fetch_user_videos_all(self, mid: int, page_size: int = 40) -> dict[str, Any]:
        """取用户全部投稿视频（自动翻页，无上限）。"""
        items: list[dict[str, Any]] = []
        total = 0
        page = 1
        while True:
            result = self.fetch_user_videos(mid, page=page, page_size=page_size)
            batch = result.get("items") or []
            total = int(result.get("total") or 0)
            items.extend(batch)
            if not batch or (total and len(items) >= total):
                break
            page += 1
        return {"kind": "user", "mid": mid, "total": total, "items": items}

    # ------------------------------------------------------------------ 稿件
    def search_suggest(self, keyword: str) -> list[str]:
        """B 站搜索框联想词，用于扩充搜索词。"""
        try:
            response = self._client.get(
                "https://s.search.bilibili.com/main/suggest",
                params={"term": keyword, "main_ver": "v1"},
                headers=BROWSER_HEADERS,
            )
            payload = response.json()
        except Exception:  # noqa: BLE001 - 联想词失败不致命
            return []
        result = payload.get("result") or {}
        tags = result.get("tag") or []
        return [
            str(tag.get("value") or "")
            for tag in tags
            if isinstance(tag, dict) and tag.get("value")
        ]

    def search_videos(
        self,
        keyword: str,
        page: int = 1,
        page_size: int = 20,
        order: str = "totalrank",
    ) -> dict[str, Any]:
        """B 站分类搜索（视频），WBI 签名；用于按主题搜 UP 主 / 合集候选。"""
        combined = self._combined_cookies()
        img_key, sub_key = self.wbi_keys()
        params: dict[str, Any] = {
            "search_type": "video",
            "keyword": keyword,
            "page": page,
            "page_size": page_size,
            "order": order,
        }
        signed = sign(params, img_key=img_key, sub_key=sub_key)
        url = f"https://api.bilibili.com/x/web-interface/wbi/search/type?{signed.full_query}"
        headers = dict(BROWSER_HEADERS)
        headers["Referer"] = "https://www.bilibili.com/"
        if combined:
            headers["Cookie"] = cookie_header(combined)
        try:
            response = self._client.get(url, headers=headers)
        except httpx.HTTPError as exc:
            raise BiliError(f"网络错误：{exc}") from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise BiliError(f"响应不是 JSON（HTTP {response.status_code}）") from exc
        code = payload.get("code", -1)
        if code != 0:
            raise BiliError(payload.get("message") or "请求失败", code=code)
        data = payload.get("data") or {}
        result = data.get("result") or []
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for video in result:
            bvid = str(video.get("bvid") or "")
            if not bvid or bvid in seen:
                continue
            seen.add(bvid)
            items.append(
                {
                    "bvid": bvid,
                    "aid": int(video.get("aid") or 0) or None,
                    "title": re.sub(r"<[^>]+>", "", str(video.get("title") or "")),
                    "cover": normalize_cover_url(str(video.get("pic") or "")),
                    "durationSeconds": _duration_seconds(video.get("duration")),
                    "publishedAt": _iso_from_timestamp(video.get("pubdate")),
                    "upName": str(video.get("author") or "") or None,
                    "upMid": int(video.get("mid") or 0) or None,
                }
            )
        total = int((data.get("numResults") or 0) if isinstance(data.get("numResults"), int) else 0) or len(items)
        return {"items": items, "total": total, "page": page, "pageSize": page_size}

    def fetch_user_collections(self, mid: int) -> dict[str, Any]:
        """取某 UP 主的合集 / 系列列表（seasons_series_list）。"""
        combined = self._combined_cookies()
        headers = dict(BROWSER_HEADERS)
        headers["Referer"] = "https://space.bilibili.com/"
        if combined:
            headers["Cookie"] = cookie_header(combined)
        try:
            response = self._client.get(
                "https://api.bilibili.com/x/polymer/web-space/seasons_series_list",
                params={"mid": mid, "page_num": 1, "page_size": 20},
                headers=headers,
            )
        except httpx.HTTPError as exc:
            raise BiliError(f"网络错误：{exc}") from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise BiliError(f"响应不是 JSON（HTTP {response.status_code}）") from exc
        code = payload.get("code", -1)
        if code != 0:
            raise BiliError(payload.get("message") or "请求失败", code=code)
        data = payload.get("data") or {}
        items_lists = data.get("items_lists") or {}
        seasons: list[dict[str, Any]] = []
        for season in items_lists.get("seasons_list") or []:
            meta = season.get("meta") or {}
            seasons.append(
                {
                    "seasonId": int(meta.get("season_id") or 0) or None,
                    "title": str(meta.get("name") or meta.get("title") or ""),
                    "total": int(meta.get("total") or 0),
                    "cover": normalize_cover_url(str(meta.get("cover") or "")),
                }
            )
        series: list[dict[str, Any]] = []
        for s in items_lists.get("series_list") or []:
            meta = s.get("meta") or {}
            series.append(
                {
                    "seriesId": int(meta.get("series_id") or 0) or None,
                    "title": str(meta.get("name") or meta.get("title") or ""),
                    "total": int(meta.get("total") or 0),
                    "cover": normalize_cover_url(str(meta.get("cover") or "")),
                }
            )
        return {"seasons": seasons, "series": series}

    def fetch_related(self, bvid: str) -> list[dict[str, Any]]:
        """取一个视频的相关推荐（含 UP 主 mid/name），用于递归发现 UP 主。"""
        data = self._get(
            "https://api.bilibili.com/x/web-interface/archive/related",
            {"bvid": bvid},
        )
        if not isinstance(data, list):
            return []
        result: list[dict[str, Any]] = []
        for video in data:
            owner = video.get("owner") or {}
            result.append(
                {
                    "bvid": str(video.get("bvid") or ""),
                    "title": str(video.get("title") or ""),
                    "cover": normalize_cover_url(str(video.get("pic") or "")),
                    "upMid": int(owner.get("mid") or 0) or None,
                    "upName": str(owner.get("name") or "") or None,
                }
            )
        return result

    def video_info(self, ident: str, page: int | None = None) -> dict[str, Any]:
        params = normalize_video_id(ident)
        data = self._get("https://api.bilibili.com/x/web-interface/view", params)
        if not isinstance(data, dict):
            raise BiliError("稿件信息响应异常")
        pages = data.get("pages") or []
        selected_index = 1
        if page is not None and 1 <= page <= len(pages):
            selected_index = page
        selected = pages[selected_index - 1] if pages else {}
        owner = data.get("owner") or {}
        base_title = str(data.get("title", ""))
        page_list = []
        for index, entry in enumerate(pages, start=1):
            part = str(entry.get("part") or "").strip()
            page_list.append(
                {
                    "page": index,
                    "cid": int(entry.get("cid") or 0),
                    "part": part,
                    "durationSeconds": int(entry.get("duration") or 0),
                    "title": part if part else f"P{index}",
                }
            )
        title = base_title
        if len(page_list) > 1 and selected_index <= len(page_list):
            title = str(page_list[selected_index - 1]["title"])
        return {
            "bvid": str(data.get("bvid", "")),
            "aid": int(data.get("aid", 0)),
            "cid": int(selected.get("cid") or data.get("cid") or 0),
            "title": title,
            "baseTitle": base_title,
            "page": selected_index,
            "pages": page_list,
            "cover": normalize_cover_url(str(data.get("pic", ""))),
            "durationSeconds": int(selected.get("duration") or data.get("duration", 0)),
            "upName": str(owner.get("name", "")) or None,
            "upMid": int(owner.get("mid", 0)) or None,
            "publishedAt": _iso_from_timestamp(data.get("pubdate")),
        }
