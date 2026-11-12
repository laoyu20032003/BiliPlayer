"""应用级持久状态：最近打开的文件列表（最新在前，最多 10 个）。"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSettings

ORG = "BiliPlayer"
APP = "BiliManager"
RECENT_FILES_KEY = "recentFiles"
MAX_RECENT_FILES = 10


def _store() -> QSettings:
    return QSettings(ORG, APP)


def _resolve(path: Path | str) -> Path:
    target = Path(path)
    try:
        return target.resolve()
    except OSError:
        return target.absolute()


def recent_files() -> list[Path]:
    """返回仍存在的最近文件（最新在前，最多 10 个）。"""
    raw = _store().value(RECENT_FILES_KEY, [])
    values = [raw] if isinstance(raw, str) else list(raw or [])
    result: list[Path] = []
    for value in values:
        path = _resolve(Path(str(value)).expanduser())
        if path.is_file() and path not in result:
            result.append(path)
    return result[:MAX_RECENT_FILES]


def remember_recent_file(path: Path | str) -> None:
    """把文件移到最近列表最前（去重、上限 10）。"""
    target = _resolve(path)
    files = [p for p in recent_files() if p != target]
    files.insert(0, target)
    _store().setValue(RECENT_FILES_KEY, [str(p) for p in files[:MAX_RECENT_FILES]])
    _store().sync()


def forget_recent_file(path: Path | str) -> None:
    """从最近列表移除一项（文件不存在或打不开时）。"""
    target = _resolve(path)
    files = [p for p in recent_files() if p != target]
    _store().setValue(RECENT_FILES_KEY, [str(p) for p in files])
    _store().sync()


def clear_recent_files() -> None:
    _store().remove(RECENT_FILES_KEY)
    _store().sync()


def most_recent_file() -> Path | None:
    files = recent_files()
    return files[0] if files else None


# --------------------------------------------------------------------------
# 兼容旧接口（single last file）
# --------------------------------------------------------------------------


def last_file() -> Path | None:
    return most_recent_file()


def remember_last_file(path: Path | str) -> None:
    remember_recent_file(path)


def clear_last_file() -> None:
    clear_recent_files()
