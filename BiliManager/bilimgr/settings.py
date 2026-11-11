"""应用级持久状态：上次打开/保存的文件。"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSettings

ORG = "BiliPlayer"
APP = "BiliManager"
LAST_FILE_KEY = "lastFile"


def _store() -> QSettings:
    return QSettings(ORG, APP)


def last_file() -> Path | None:
    value = _store().value(LAST_FILE_KEY, "")
    if not value:
        return None
    path = Path(str(value)).expanduser()
    if path.is_file():
        return path
    clear_last_file()
    return None


def remember_last_file(path: Path | str) -> None:
    target = Path(path)
    try:
        target = target.resolve()
    except OSError:
        target = target.absolute()
    store = _store()
    store.setValue(LAST_FILE_KEY, str(target))
    store.sync()


def clear_last_file() -> None:
    store = _store()
    store.remove(LAST_FILE_KEY)
    store.sync()
