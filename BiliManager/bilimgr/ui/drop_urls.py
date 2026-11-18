"""从浏览器拖拽的 MIME 数据中提取 B 站链接。"""

from __future__ import annotations

import html
import re
from typing import Iterable

from PyQt6.QtCore import QMimeData

from ..bili.urls import BiliUrlError, parse_bilibili_url

_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_BVID_RE = re.compile(r"\bBV[0-9A-Za-z]{10}\b")
_BILI_SCHEME_RE = re.compile(r"bilibili://(?:video/)?(BV[0-9A-Za-z]{10})", re.IGNORECASE)
_FORMATS = ("text/uri-list", "text/plain", "text/x-moz-url", "text/html")
_WINDOWS_URL_FORMAT = 'application/x-qt-windows-mime;value="UniformResourceLocatorW"'
_DROP_FORMATS = (*_FORMATS, _WINDOWS_URL_FORMAT)


def _decode(mime: QMimeData, fmt: str) -> str:
    if not mime.hasFormat(fmt):
        return ""
    try:
        raw = bytes(mime.data(fmt))
    except Exception:  # noqa: BLE001
        return ""
    encodings = ("utf-16-le", "utf-16", "utf-8-sig", "utf-8", "gb18030")
    if b"\x00" not in raw:
        encodings = ("utf-8-sig", "utf-8", "gb18030", "utf-16-le", "utf-16")
    for encoding in encodings:
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("latin-1", errors="ignore")


def has_drop_payload(mime: QMimeData) -> bool:
    # 浏览器拖放常是延迟渲染：进入阶段 hasFormat() 可能拿不到数据，
    # 但 formats() 已列出格式；这里只判断“有拖放数据”，真正解析放在 drop。
    return mime.hasUrls() or bool(mime.formats())


def _candidates(mime: QMimeData) -> Iterable[str]:
    if mime.hasUrls():
        for url in mime.urls():
            text = url.toString()
            if text:
                yield text
    formats = list(dict.fromkeys((*_FORMATS, *mime.formats())))
    for fmt in formats:
        text = _decode(mime, fmt)
        if not text:
            continue
        text = html.unescape(text)
        for match in _URL_RE.findall(text):
            yield match
        for bvid in _BVID_RE.findall(text):
            yield bvid
        for bvid in _BILI_SCHEME_RE.findall(text):
            yield f"https://www.bilibili.com/video/{bvid}"


def extract_drop_url(mime: QMimeData) -> str | None:
    """返回第一个可解析的 B 站视频/合集链接（或 BV 号）。"""
    for raw in _candidates(mime):
        candidate = raw.strip().rstrip(").,;]")
        if not candidate:
            continue
        if candidate.startswith("//"):
            candidate = "https:" + candidate
        try:
            parse_bilibili_url(candidate)
        except BiliUrlError:
            continue
        return candidate
    return None


def debug_drop_mime(mime: QMimeData) -> str:
    """诊断拖放数据：只列出文本格式的解码内容与候选解析结果（单行，避免日志截断）。"""
    text_formats = (
        "text/plain",
        "text/uri-list",
        "text/html",
        "text/x-moz-url",
        _WINDOWS_URL_FORMAT,
    )
    parts: list[str] = []
    for fmt in mime.formats():
        if fmt not in text_formats:
            continue  # 跳过 DragContext / DragImageBits / FileContents 等二进制格式
        text = _decode(mime, fmt)
        clean = "".join(ch for ch in text if ch.isprintable() or ch in "\t")
        preview = clean[:160].replace("\n", "\\n").replace("\t", "\\t") if clean else "(空)"
        parts.append(f"[{fmt.split(';')[0] if ';' in fmt else fmt}] {preview}")
    for raw in list(_candidates(mime))[:8]:
        cand = raw.strip().rstrip(").,;]")
        try:
            parse_bilibili_url(cand)
            parts.append(f"可解析:{cand}")
        except BiliUrlError as exc:
            parts.append(f"被拒:{cand}|{exc}")
    return " | ".join(parts) if parts else "(无文本格式)"
