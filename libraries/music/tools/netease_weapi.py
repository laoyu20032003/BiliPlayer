"""网易云 weapi 加密（最小实现，仅用于公开数据查询）。"""
from __future__ import annotations

import base64
import json
import random
import string

from Crypto.Cipher import AES

PRESET_KEY = b"0CoJUm6Qyw8W8jud"
IV = b"0102030405060708"
MODULUS = (
    "00e0b509f6259df8642dbc35662901477df22677ec152b5ff68ace615bb7b725152b3ab17a876"
    "aea8a5aa76d2e417629ec4ee341f56135fccf695280104e0312ecbda92557c93870114af6c9d05"
    "c4f7f0c3685b7a46bee255932575cce10b424d813cfe4875d3e82047b97ddef52741d546b8e289"
    "dc6935b3ece0462db0a22b8e7"
)
PUB_EXP = 0x10001


def _aes_cbc(text: str, key: bytes) -> str:
    raw = text.encode("utf-8")
    pad = 16 - len(raw) % 16
    raw = raw + bytes([pad]) * pad
    return base64.b64encode(AES.new(key, AES.MODE_CBC, IV).encrypt(raw)).decode("utf-8")


def _rsa_encrypt(secret: str) -> str:
    data = int(secret[::-1].encode("utf-8").hex(), 16)
    return format(pow(data, PUB_EXP, int(MODULUS, 16)), "0256x")


def weapi_params(params: dict) -> dict:
    secret = "".join(random.choice(string.ascii_letters + string.digits) for _ in range(16))
    once = _aes_cbc(json.dumps(params, separators=(",", ":")), PRESET_KEY)
    return {"params": _aes_cbc(once, secret.encode("utf-8")),
            "encSecKey": _rsa_encrypt(secret)}
