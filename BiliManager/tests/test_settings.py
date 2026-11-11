from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PyQt6.QtCore import QSettings

from bilimgr.settings import clear_last_file, last_file, remember_last_file

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path):
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings")
    )
    clear_last_file()
    yield
    clear_last_file()


def test_remember_and_clear_last_file(tmp_path) -> None:
    target = tmp_path / "library.json"
    target.write_text("{}\n", encoding="utf-8")
    remember_last_file(target)
    assert last_file() == target.resolve()

    clear_last_file()
    assert last_file() is None


def test_missing_last_file_is_cleared(tmp_path) -> None:
    missing = tmp_path / "gone.json"
    remember_last_file(missing)
    assert last_file() is None


def test_startup_restores_last_file(qapp, tmp_path, monkeypatch) -> None:
    from bilimgr.ui.main_window import MainWindow

    sample = tmp_path / "library.json"
    shutil.copyfile(PROJECT_ROOT / "tests" / "fixtures" / "demo.json", sample)
    remember_last_file(sample)
    monkeypatch.delenv("BILIMGR_DISABLE_LAST_FILE", raising=False)

    window = MainWindow(load_sample=True, restore_session=False)
    try:
        assert window.doc is not None
        assert window.doc.path == sample.resolve()
        assert "library.json" in window.windowTitle()
    finally:
        window.undo_stack.setClean()
        window.close()
