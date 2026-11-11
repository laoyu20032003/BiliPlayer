"""Windows 控制台闪窗诊断与抑制。

- install_console_suppressor()：监听新显示的控制台窗口，若其进程是本应用的
  子进程（或孙进程），直接隐藏。
- BILIMGR_PROCESS_AUDIT=1：后台记录新出现的进程（名称/父进程/命令行）。
- BILIMGR_CONSOLE_AUDIT=1：记录检测到的控制台窗口（类名/标题/PID/进程名）。
"""

from __future__ import annotations

import ctypes
import logging
import os
import threading
from ctypes import wintypes
from typing import Any

_LOGGER = logging.getLogger("bilimgr.diagnostics")
_HOOK: Any = None
_CALLBACK: Any = None
_AUDIT_STARTED = False
_INITIAL_WINDOWS: set[int] = set()

EVENT_OBJECT_SHOW = 0x8002
WINEVENT_OUTOFCONTEXT = 0x0000
OBJID_WINDOW = 0
SW_HIDE = 0

CONSOLE_CLASSES = {
    "ConsoleWindowClass",
    "CASCADIA_HOSTING_WINDOW_CLASS",
    "PseudoConsoleWindow",
}

_user32 = ctypes.windll.user32 if os.name == "nt" else None
_kernel32 = ctypes.windll.kernel32 if os.name == "nt" else None

if os.name == "nt":
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetClassNameW.restype = ctypes.c_int
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextLengthW.restype = ctypes.c_int
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowTextW.restype = ctypes.c_int
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL

_WinEventProc = (
    ctypes.WINFUNCTYPE(
        None,
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.HWND,
        wintypes.LONG,
        wintypes.LONG,
        wintypes.DWORD,
        wintypes.DWORD,
    )
    if os.name == "nt"
    else None
)


def _process_name(pid: int) -> str:
    try:
        import psutil

        return psutil.Process(pid).name()
    except Exception:  # noqa: BLE001
        return "?"


def _is_descendant(pid: int) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        import psutil

        me = os.getpid()
        for parent in psutil.Process(pid).parents():
            if parent.pid == me:
                return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _title_matches_child(title: str) -> bool:
    """Windows Terminal 新窗口标题通常是被启动子进程的 exe 路径。"""
    if not title:
        return False
    try:
        import psutil

        normalized = os.path.normcase(os.path.normpath(title))
        for child in psutil.Process(os.getpid()).children(recursive=True):
            if child.pid == os.getpid():
                continue
            try:
                exe = child.exe()
            except Exception:  # noqa: BLE001
                continue
            if exe and os.path.normcase(os.path.normpath(exe)) == normalized:
                return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _hosts_descendant(host_pid: int) -> bool:
    """Windows Terminal 的进程不是应用子进程，但它托管了应用的子进程。"""
    if host_pid <= 0:
        return False
    try:
        import psutil

        host = psutil.Process(host_pid)
        for child in host.children(recursive=True):
            if child.pid != os.getpid() and _is_descendant(child.pid):
                return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _class_name(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value


def _window_title(hwnd: int) -> str:
    length = _user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def _window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _should_hide() -> bool:
    return os.environ.get("BILIMGR_HIDE_CHILD_CONSOLE", "1") != "0"


def _should_hide_terminal() -> bool:
    # 默认只记录不隐藏：Windows Terminal 可能复用用户现有窗口。
    # 需要强制隐藏时设 BILIMGR_HIDE_TERMINAL_WINDOW=1。
    return os.environ.get("BILIMGR_HIDE_TERMINAL_WINDOW", "0") == "1"


def _snapshot_windows() -> set[int]:
    handles: set[int] = set()
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    callback = callback_type(lambda hwnd, _lparam: handles.add(int(hwnd)) or True)
    _user32.EnumWindows(callback, 0)
    return handles


def _on_show(hook, event, hwnd, id_object, id_child, thread, timestamp) -> None:  # noqa: ANN001
    try:
        if id_object != OBJID_WINDOW or id_child != 0 or not hwnd:
            return
        cls = _class_name(hwnd)
        if cls not in CONSOLE_CLASSES:
            return
        pid = _window_pid(hwnd)
        name = _process_name(pid)
        descendant = _is_descendant(pid)
        title = _window_title(hwnd)
        new_window = int(hwnd) not in _INITIAL_WINDOWS
        hosting = cls == "CASCADIA_HOSTING_WINDOW_CLASS" and new_window and (
            _hosts_descendant(pid) or _title_matches_child(title)
        )
        _LOGGER.info(
            "console window shown: class=%s pid=%s name=%s title=%r "
            "descendant=%s new=%s hosting_child=%s",
            cls,
            pid,
            name,
            title,
            descendant,
            new_window,
            hosting,
        )
        if (descendant or (hosting and _should_hide_terminal())) and _should_hide():
            _user32.ShowWindow(hwnd, SW_HIDE)
            _LOGGER.info("console window hidden: pid=%s name=%s", pid, name)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("console suppressor callback failed")


def install_console_suppressor() -> bool:
    """开始监听并隐藏本应用子进程的控制台窗口。"""
    global _HOOK, _CALLBACK
    if os.name != "nt" or _HOOK is not None:
        return _HOOK is not None
    try:
        _INITIAL_WINDOWS.update(_snapshot_windows())
        _CALLBACK = _WinEventProc(_on_show)
        _HOOK = _user32.SetWinEventHook(
            EVENT_OBJECT_SHOW,
            EVENT_OBJECT_SHOW,
            0,
            _CALLBACK,
            0,
            0,
            WINEVENT_OUTOFCONTEXT,
        )
        if not _HOOK:
            _LOGGER.warning("SetWinEventHook failed; console suppression disabled")
            return False
        _LOGGER.info("console suppressor installed")
        return True
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("console suppressor failed: %s", exc)
        return False


def start_process_audit() -> None:
    if os.environ.get("BILIMGR_PROCESS_AUDIT", "0") != "1":
        return

    def run() -> None:
        try:
            import psutil
        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("process audit needs psutil: %s", exc)
            return
        seen = {p.pid for p in psutil.process_iter()}
        _LOGGER.info("process audit started")
        while True:
            try:
                for proc in psutil.process_iter(["pid", "ppid", "name", "cmdline"]):
                    if proc.pid in seen:
                        continue
                    seen.add(proc.pid)
                    try:
                        cmd = " ".join(proc.info["cmdline"] or [])
                    except Exception:  # noqa: BLE001
                        cmd = ""
                    _LOGGER.info(
                        "new process: pid=%s ppid=%s name=%s cmd=%s",
                        proc.pid,
                        proc.info["ppid"],
                        proc.info["name"],
                        cmd[:300],
                    )
            except Exception:  # noqa: BLE001
                pass
            threading.Event().wait(0.03)

    threading.Thread(target=run, name="bili-process-audit", daemon=True).start()


def start_console_audit() -> None:
    if os.environ.get("BILIMGR_CONSOLE_AUDIT", "0") != "1":
        return
    _LOGGER.info("console audit requested (hook already logs every console show)")
