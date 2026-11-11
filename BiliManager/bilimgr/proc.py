"""启动外部命令时避免弹出 Windows 控制台窗口。

管理器本身用 QThreadPool 加载视频，不会为每个视频起 Python 进程；
但下载/转码等辅助程序未来可能通过 subprocess 启动，统一走这里。
"""

from __future__ import annotations

import os
import subprocess
from typing import Any, Sequence


def hidden_startupinfo() -> Any:
    if os.name != "nt":
        return None
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return startupinfo


def hidden_process_kwargs() -> dict[str, Any]:
    """返回 Windows 下隐藏控制台的 Popen 参数；其他平台为空。"""
    if os.name != "nt":
        return {}
    kwargs: dict[str, Any] = {"startupinfo": hidden_startupinfo()}
    create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if create_no_window:
        kwargs["creationflags"] = create_no_window
    return kwargs


def popen_hidden(
    args: Sequence[str] | str,
    **kwargs: Any,
) -> subprocess.Popen:
    merged = hidden_process_kwargs()
    merged.update(kwargs)
    return subprocess.Popen(args, **merged)


def run_hidden(
    args: Sequence[str] | str,
    **kwargs: Any,
) -> subprocess.CompletedProcess:
    merged = hidden_process_kwargs()
    merged.update(kwargs)
    return subprocess.run(args, **merged)


def install_hidden_subprocess_defaults() -> None:
    """让第三方库直接调用 subprocess 时也不会弹控制台（仅 Windows）。"""
    if os.name != "nt" or getattr(subprocess.Popen, "_bilimgr_hidden", False):
        return
    original_init = subprocess.Popen.__init__

    def init(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        if "startupinfo" not in kwargs:
            kwargs["startupinfo"] = hidden_startupinfo()
        if "creationflags" not in kwargs:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if flags:
                kwargs["creationflags"] = flags
        original_init(self, *args, **kwargs)

    subprocess.Popen.__init__ = init  # type: ignore[method-assign]
    subprocess.Popen._bilimgr_hidden = True  # type: ignore[attr-defined]
