"""BiliManager 应用入口。"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtWidgets import QApplication, QMessageBox

from .diagnostics import install_console_suppressor, start_process_audit
from .proc import install_hidden_subprocess_defaults
from .ui.main_window import MainWindow

_LOGGER = logging.getLogger("bilimgr")


def _log_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "BiliManager"
    base.mkdir(parents=True, exist_ok=True)
    return base / "manager.log"


def _install_logging() -> Path:
    path = _log_path()
    logging.basicConfig(
        filename=str(path),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )

    def excepthook(exc_type, exc, tb) -> None:
        _LOGGER.critical("未捕获异常", exc_info=(exc_type, exc, tb))
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(
                None,
                "BiliManager 错误",
                f"{exc_type.__name__}: {exc}\n\n日志：{path}",
            )

    sys.excepthook = excepthook
    return path


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认 GBK，显式把 stdout/stderr 切到 UTF-8，避免中文乱码。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    _install_logging()
    install_hidden_subprocess_defaults()
    _LOGGER.info("BiliManager starting")
    QCoreApplication.setAttribute(
        Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True
    )
    app = QApplication(sys.argv if argv is None else argv)
    install_console_suppressor()
    start_process_audit()
    app.setApplicationName("BiliManager")
    app.setOrganizationName("BiliPlayer")
    app.setApplicationDisplayName("BiliManager")
    window = MainWindow()
    window.show()
    return app.exec()
