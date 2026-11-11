from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent

for entry in (str(REPO_ROOT / "shared" / "tools"), str(PROJECT_ROOT)):
    if entry not in sys.path:
        sys.path.insert(0, entry)


# Qt 测试共用一个 QApplication：不能在建过窗口后再销毁/重建，否则会 abort。
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

_QT_APP = None


@pytest.fixture(autouse=True)
def _isolated_sample(tmp_path, monkeypatch):
    """每个测试用 demo 的临时副本，避免测试覆盖仓库里的 samples/demo.json。"""
    target = tmp_path / "demo.json"
    shutil.copyfile(PROJECT_ROOT / "tests" / "fixtures" / "demo.json", target)
    monkeypatch.setenv("BILIMGR_SAMPLE_PATH", str(target))
    monkeypatch.setenv("BILIMGR_DISABLE_LAST_FILE", "1")


@pytest.fixture(scope="session")
def qapp():
    global _QT_APP
    _QT_APP = QApplication.instance() or QApplication([])
    yield _QT_APP
