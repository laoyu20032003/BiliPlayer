@echo off
setlocal
cd /d "%~dp0"

rem 诊断模式：不隐藏窗口，记录每一个新进程与控制台窗口。
rem 复现闪窗后关闭 BiliManager，把日志发回即可定位。
set BILIMGR_PROCESS_AUDIT=1
set BILIMGR_CONSOLE_AUDIT=1
set BILIMGR_HIDE_CHILD_CONSOLE=0
set BILIMGR_HIDE_TERMINAL_WINDOW=0

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python launcher "py" was not found.
    pause
    exit /b 1
)

py -3.12 -c "import PyQt6, httpx, jsonschema, segno, psutil" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Missing Python packages.
    echo Run: py -3.12 -m pip install PyQt6 httpx jsonschema segno psutil
    pause
    exit /b 1
)

where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw -3.12 -m bilimgr
    goto :started
)
where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw -m bilimgr
    goto :started
)
start "" py -3.12 -m bilimgr

:started
echo.
echo Trace mode is ON. Reproduce the flashing window, then close BiliManager.
echo Log file: %LOCALAPPDATA%\BiliManager\manager.log
echo.
timeout /t 8 >nul
endlocal
