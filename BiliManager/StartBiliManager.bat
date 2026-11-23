@echo off
setlocal
title BiliManager
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python launcher "py" was not found.
    echo Install Python 3.12 and enable the "py" launcher, then retry.
    pause
    exit /b 1
)

py -3.12 -c "import PyQt6, httpx, jsonschema, segno" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Missing Python packages for BiliManager.
    echo Run this first:
    echo     py -3.12 -m pip install PyQt6 httpx jsonschema segno
    pause
    exit /b 1
)

rem GUI mode: pythonw runs without a console window.
rem Log: %LOCALAPPDATA%\BiliManager\manager.log
where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw -3.12 -m bilimgr
    exit /b 0
)

where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw -m bilimgr
    exit /b 0
)

echo [WARN] pyw/pythonw not found; falling back to a console window.
py -3.12 -m bilimgr
if errorlevel 1 (
    echo.
    echo [ERROR] BiliManager exited with an error. See the message above.
    pause
)

endlocal
