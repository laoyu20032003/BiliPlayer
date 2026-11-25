"""应用级持久状态：最近打开的文件列表（最新在前，最多 10 个）。"""

from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtCore import QSettings

ORG = "BiliPlayer"
APP = "BiliManager"
RECENT_FILES_KEY = "recentFiles"
TREE_EXPANDED_KEY = "treeExpanded"
MAX_RECENT_FILES = 10


def _store() -> QSettings:
    # 显式使用 IniFormat + UserScope，这样测试里可用 setPath() 重定向到临时目录，
    # 避免测试的 clear 操作误删真实用户数据（旧实现用默认 NativeFormat 写注册表，会被测试清空）。
    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, ORG, APP)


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


# --------------------------------------------------------------------------
# 目录树展开状态（按文档路径保存，重启后恢复）
# --------------------------------------------------------------------------


def _tree_expanded_map() -> dict[str, list[str]]:
    raw = _store().value(TREE_EXPANDED_KEY, "")
    if not raw:
        return {}
    try:
        data = json.loads(str(raw))
    except (ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_tree_expanded(path: Path | str, expanded_ids: list[str]) -> None:
    key = str(_resolve(path))
    data = _tree_expanded_map()
    if expanded_ids:
        data[key] = [str(v) for v in expanded_ids]
    else:
        data.pop(key, None)
    _store().setValue(TREE_EXPANDED_KEY, json.dumps(data, ensure_ascii=False))
    _store().sync()


def tree_expanded(path: Path | str) -> list[str]:
    key = str(_resolve(path))
    return [str(v) for v in _tree_expanded_map().get(key, [])]


# --------------------------------------------------------------------------
# 应用设置（可扩展的键值配置，编辑器「设置…」对话框里编辑）
# --------------------------------------------------------------------------

SETTINGS_KEY = "appSettings"
DEFAULT_SETTINGS: dict[str, object] = {
    "availabilityDelay": 0.3,          # 可用性检查每个请求的基线间隔（秒）
    "availabilityBatchSize": 150,      # 每批请求数量，批间主动冷却
    "availabilityBatchCooldown": 90,   # 批间冷却时长（秒），用于排空风控窗口
    "availabilityLongPause": 600,      # 撞到风控（-352/-412/-799）后的长停时长（秒）
}


def app_settings() -> dict[str, object]:
    """返回合并了默认值的应用设置（未持久化的键用默认值）。"""
    data: dict[str, object] = dict(DEFAULT_SETTINGS)
    raw = _store().value(SETTINGS_KEY, "")
    if raw:
        try:
            loaded = json.loads(str(raw))
            if isinstance(loaded, dict):
                data.update(loaded)
        except (ValueError, TypeError):
            pass
    return data


def set_app_setting(key: str, value: object) -> None:
    """写一个应用设置项并持久化。"""
    data = app_settings()
    data[key] = value
    _store().setValue(SETTINGS_KEY, json.dumps(data, ensure_ascii=False))
    _store().sync()
