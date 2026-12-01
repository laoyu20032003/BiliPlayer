# Build BiliManager into a standalone exe (PyInstaller, windowed).
# Output: dist\BiliManager\BiliManager.exe (copy the whole folder, not just the exe).

$ErrorActionPreference = "Stop"

cd /d "%~dp0" 2>nul || Set-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)

py -3.12 -m PyInstaller --noconfirm --clean --windowed --name BiliManager `
  --add-data "..\shared\tools\validate_config.py;shared\tools" `
  --add-data "..\shared\schema;shared\schema" `
  --hidden-import jsonschema `
  --exclude-module numpy `
  --exclude-module pandas `
  --exclude-module PyQt6.QtWebEngineCore `
  --exclude-module PyQt6.QtWebEngineWidgets `
  --exclude-module PyQt6.QtWebChannel `
  --exclude-module PyQt6.QtQml `
  --exclude-module PyQt6.QtQuick `
  --exclude-module tkinter `
  launcher.py

if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller failed"
    exit 1
}

Write-Host "Done: dist\BiliManager\BiliManager.exe"
