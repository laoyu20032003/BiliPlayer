"""WBI 签名：与 Flutter 端逐字节一致，测试向量见 shared/contract/wbi-vectors.json。"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from urllib.parse import urlencode

MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
    33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
    61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
    36, 20, 34, 44, 52,
]

FILTERED_CHARS = "!'()*"


@dataclass(frozen=True)
class SignedQuery:
    query: str
    w_rid: str
    mixin_key: str

    @property
    def full_query(self) -> str:
        return f"{self.query}&w_rid={self.w_rid}"


def mixin_key(img_key: str, sub_key: str) -> str:
    origin = img_key + sub_key
    return "".join(origin[index] for index in MIXIN_KEY_ENC_TAB)[:32]


def sign(
    params: dict[str, object],
    *,
    img_key: str,
    sub_key: str,
    wts: int | None = None,
) -> SignedQuery:
    """params 不含 wts；wts 仅测试时固定，运行时传 None 使用当前秒。"""
    mixed = mixin_key(img_key, sub_key)
    values: dict[str, str] = {}
    for key, value in params.items():
        if value is not None:
            values[key] = str(value)
    values["wts"] = str(wts if wts is not None else int(time.time()))
    filtered = {
        key: "".join(ch for ch in value if ch not in FILTERED_CHARS)
        for key, value in values.items()
    }
    query = urlencode(sorted(filtered.items()))
    digest = hashlib.md5((query + mixed).encode("utf-8")).hexdigest()
    return SignedQuery(query=query, w_rid=digest, mixin_key=mixed)
