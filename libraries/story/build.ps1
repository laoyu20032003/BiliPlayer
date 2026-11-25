# Build and install the current flavor's APK (build + install).
# The flavor is inferred from this script's directory name (libraries/<flavor>/build.ps1).
# Usage: run from the flavor directory:  .\build.ps1
# Output: BiliPlayer/build/app/outputs/flutter-apk/app-<flavor>-release.apk

$ErrorActionPreference = "Stop"

$flavorDir = $PSScriptRoot
$flavor = Split-Path $flavorDir -Leaf
$repoRoot = (Resolve-Path "$flavorDir\..\..").Path
$flutterDir = "$repoRoot\BiliPlayer"
$configsDir = "$flutterDir\assets\configs"
$json = "$flavorDir\config.json"
$dest = "$configsDir\$flavor.json"
$apk = "$flutterDir\build\app\outputs\flutter-apk\app-$flavor-release.apk"

Write-Host "==> build flavor [$flavor] <- $json"

# 1. Copy config
if (-not (Test-Path $json)) { Write-Error "config not found: $json"; exit 1 }
New-Item -ItemType Directory -Force $configsDir | Out-Null
Copy-Item $json $dest -Force
Write-Host "==> copied config: $json -> $dest"

# 2. Copy only the covers referenced by this flavor's JSON
py -3.12 "$repoRoot\BiliManager\tools\copy_covers.py" --config $json --dest "$flutterDir\assets"
if ($LASTEXITCODE -ne 0) { Write-Error "cover copy failed: $flavor"; exit 1 }

# 2b. Copy only the local videos referenced by this flavor's JSON
py -3.12 "$repoRoot\BiliManager\tools\copy_local_videos.py" --config $json --dest "$flutterDir\android\app\src\main\assets\videos"
if ($LASTEXITCODE -ne 0) { Write-Error "video copy failed: $flavor"; exit 1 }

# 3. Build (run from the Flutter project directory)
Write-Host "==> flutter build apk --release --flavor $flavor"
Push-Location $flutterDir
try {
    flutter build apk --release --flavor $flavor --dart-define="CONFIG_ASSET=assets/configs/$flavor.json"
    if ($LASTEXITCODE -ne 0) { Write-Error "build failed: $flavor"; exit 1 }
} finally {
    Pop-Location
}

# 4. Install (skip with a warning if adb is not found)
$adb = $null
$cmd = Get-Command adb -ErrorAction SilentlyContinue
if ($cmd) { $adb = $cmd.Source }
else {
    $candidates = @(
        "$env:LOCALAPPDATA\Android\my-android-sdk\platform-tools\adb.exe",
        "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
    )
    $adb = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $adb) {
    Write-Warning "adb not found, skip install. APK: $apk"
    exit 0
}
Write-Host "==> install: $adb install -r $apk"
& $adb install -r $apk

Write-Host "==> done. APK: $apk"
