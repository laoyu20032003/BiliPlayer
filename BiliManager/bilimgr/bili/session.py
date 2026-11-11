"""登录凭据存储：Windows DPAPI（当前用户）加密。"""

from __future__ import annotations

import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path

_LOCAL_APP_DATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))


class SessionError(Exception):
    pass


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


if os.name == "nt":
    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p


def _to_blob(data: bytes) -> tuple[DATA_BLOB, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _read_blob(blob: DATA_BLOB) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        if os.name == "nt":
            _kernel32.LocalFree(ctypes.cast(blob.pbData, ctypes.c_void_p))


def protect(data: bytes) -> bytes:
    if os.name != "nt":
        raise SessionError("凭据加密依赖 Windows DPAPI")
    in_blob, _buffer = _to_blob(data)
    out_blob = DATA_BLOB()
    if not _crypt32.CryptProtectData(
        ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
    ):
        raise SessionError(f"CryptProtectData 失败：{ctypes.get_last_error()}")
    return _read_blob(out_blob)


def unprotect(data: bytes) -> bytes:
    if os.name != "nt":
        raise SessionError("凭据解密依赖 Windows DPAPI")
    in_blob, _buffer = _to_blob(data)
    out_blob = DATA_BLOB()
    if not _crypt32.CryptUnprotectData(
        ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
    ):
        raise SessionError(f"CryptUnprotectData 失败：{ctypes.get_last_error()}")
    return _read_blob(out_blob)


class SessionStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (_LOCAL_APP_DATA / "BiliManager" / "session.bin")

    def load(self) -> dict[str, str]:
        if not self.path.is_file():
            return {}
        try:
            payload = json.loads(unprotect(self.path.read_bytes()).decode("utf-8"))
        except (OSError, ValueError, SessionError):
            return {}
        cookies = payload.get("cookies") if isinstance(payload, dict) else None
        if not isinstance(cookies, dict):
            return {}
        return {str(key): str(value) for key, value in cookies.items() if isinstance(key, str)}

    def save(self, cookies: dict[str, str]) -> None:
        if not cookies:
            raise SessionError("没有可保存的凭据")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"cookies": cookies}, ensure_ascii=False).encode("utf-8")
        self.path.write_bytes(protect(payload))
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
