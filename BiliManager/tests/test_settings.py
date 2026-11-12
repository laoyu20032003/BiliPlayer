from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PyQt6.QtCore import QSettings

from bilimgr.settings import (
    MAX_RECENT_FILES,
    clear_last_file,
    last_file,
    recent_files,
    remember_last_file,
    remember_recent_file,
    save_tree_expanded,
    tree_expanded,
)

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


def test_recent_files_orders_most_recent_first(tmp_path) -> None:
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    c = tmp_path / "c.json"
    for path in (a, b, c):
        path.write_text("{}\n", encoding="utf-8")

    remember_recent_file(a)
    remember_recent_file(b)
    remember_recent_file(c)
    assert recent_files() == [c.resolve(), b.resolve(), a.resolve()]

    # 再次打开 a，应移到最前
    remember_recent_file(a)
    assert recent_files() == [a.resolve(), c.resolve(), b.resolve()]


def test_recent_files_caps_at_ten(tmp_path) -> None:
    paths = []
    for i in range(12):
        path = tmp_path / f"f{i:02d}.json"
        path.write_text("{}\n", encoding="utf-8")
        remember_recent_file(path)
        paths.append(path)

    files = recent_files()
    assert len(files) == MAX_RECENT_FILES
    assert files[0] == paths[-1].resolve()
    assert files[-1] == paths[2].resolve()


def test_recent_files_skips_missing(tmp_path) -> None:
    ok = tmp_path / "ok.json"
    ok.write_text("{}\n", encoding="utf-8")
    missing = tmp_path / "gone.json"

    remember_recent_file(ok)
    remember_recent_file(missing)

    assert recent_files() == [ok.resolve()]
    assert last_file() == ok.resolve()


def test_tree_expanded_roundtrip(tmp_path) -> None:
    doc = tmp_path / "library.json"
    doc.write_text("{}\n", encoding="utf-8")

    assert tree_expanded(doc) == []
    save_tree_expanded(doc, ["root", "alb_1", "alb_2"])
    assert tree_expanded(doc) == ["root", "alb_1", "alb_2"]

    # 再次保存覆盖旧值
    save_tree_expanded(doc, ["root", "alb_3"])
    assert tree_expanded(doc) == ["root", "alb_3"]

    # 传空列表则清除该文档的展开记录
    save_tree_expanded(doc, [])
    assert tree_expanded(doc) == []
