"""路径解析：区分源码运行与 PyInstaller 冻结运行。

源码运行时，仓库根通过 `__file__` 推导；冻结打包后，`__file__` 指向打包
目录，改用环境变量 `BILIMGR_HOME` 或 exe 所在目录作为用户数据根。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _frozen_home() -> Path:
    override = os.environ.get("BILIMGR_HOME")
    if override:
        return Path(override).expanduser().resolve()
    return Path(sys.executable).resolve().parent


def home() -> Path:
    """仓库根（libraries/、shared/、BiliPlayer/ 所在）。

    源码：`BiliManager` 的上一级；冻结：`BILIMGR_HOME` 或 exe 所在目录。
    """
    if frozen():
        return _frozen_home()
    return Path(__file__).resolve().parents[2]


def app_dir() -> Path:
    """BiliManager 目录（published/、cache/、samples/ 所在）。

    源码：`BiliManager`；冻结：与 home() 相同。
    """
    if frozen():
        return _frozen_home()
    return Path(__file__).resolve().parents[1]


def bundle_dir() -> Path:
    """打包进 exe 的资源目录（shared/schema、shared/tools）。"""
    if frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return _frozen_home()
    return home()
