"""配置快照：保存到独立 cache 目录，永不覆盖已有文件。"""

from __future__ import annotations

import copy
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from ._paths import app_dir

PROJECT_ROOT = app_dir()
DEFAULT_CACHE_DIR = PROJECT_ROOT / "cache"


def cache_root() -> Path:
    override = os.environ.get("BILIMGR_CACHE_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return DEFAULT_CACHE_DIR


def _stamp(now: datetime) -> str:
    return now.strftime("%Y%m%d")


def _next_path(source_path: Path | str | None, cache: Path, now: datetime) -> Path:
    stem = Path(source_path).stem if source_path else "library"
    day = _stamp(now)
    index = 1
    while True:
        candidate = cache / f"{stem}-{day}-{index:03d}.json"
        if not candidate.exists():
            return candidate
        index += 1


def save_snapshot(
    config: dict[str, Any],
    source_path: Path | str | None = None,
    *,
    cache: Path | str | None = None,
    now: datetime | None = None,
) -> Path:
    """保存当前配置的副本；文件名递增，绝不覆盖已有快照。"""
    current = now or datetime.now()
    directory = Path(cache).expanduser().resolve() if cache else cache_root()
    directory.mkdir(parents=True, exist_ok=True)

    payload = copy.deepcopy(config)
    data = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"

    for _ in range(1000):
        target = _next_path(source_path, directory, current)
        try:
            with open(target, "x", encoding="utf-8", newline="\n") as handle:
                handle.write(data)
            return target
        except FileExistsError:
            continue
    raise OSError("无法生成唯一的快照文件名")
