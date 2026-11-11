from __future__ import annotations

import os
import sys

from bilimgr.proc import hidden_process_kwargs, popen_hidden


def test_hidden_kwargs_on_windows() -> None:
    kwargs = hidden_process_kwargs()
    if os.name != "nt":
        assert kwargs == {}
        return
    assert kwargs["creationflags"] & 0x08000000
    assert kwargs["startupinfo"].dwFlags & 0x00000001  # STARTF_USESHOWWINDOW
    assert kwargs["startupinfo"].wShowWindow == 0  # SW_HIDE


def test_popen_hidden_runs_without_console() -> None:
    process = popen_hidden(
        [sys.executable, "-c", "print('hidden-ok')"],
        stdout=-1,
        stderr=-1,
        text=True,
    )
    stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 0
    assert stdout.strip() == "hidden-ok"
    assert stderr == ""
