# 打包三个 flavor 的 APK（评书 / 音乐 / 戏曲）。
# 每个 flavor 对应一个 JSON 配置文件，来源在 BiliManager/BiliPlayerData/。
#
# 用法：在 BiliPlayer 目录下执行  .\build_apks.ps1
# 产物：build/app/outputs/flutter-apk/app-<flavor>-release.apk
# 三个 APK 的 applicationId 不同，可同时安装在同一台设备上。

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path "$PSScriptRoot\..").Path
$configsDir = "$PSScriptRoot\assets\configs"

# flavor -> 配置文件（绝对路径）
$variants = @(
    @{ Flavor = "story"; Json = "$repoRoot\libraries\story\config.json" },
    @{ Flavor = "music"; Json = "$repoRoot\libraries\music\config.json" },
    @{ Flavor = "drama"; Json = "$repoRoot\libraries\drama\config.json" },
    @{ Flavor = "dance"; Json = "$repoRoot\libraries\dance\config.json" }
)

New-Item -ItemType Directory -Force $configsDir | Out-Null

Write-Host "==> flutter clean"
flutter clean
if ($LASTEXITCODE -ne 0) { Write-Error "flutter clean 失败"; exit 1 }

Write-Host "==> flutter pub get"
flutter pub get
if ($LASTEXITCODE -ne 0) { Write-Error "flutter pub get 失败"; exit 1 }

foreach ($v in $variants) {
    $flavor = $v.Flavor
    $json = $v.Json
    $dest = "$configsDir\$flavor.json"

    Write-Host "`n==> 打包 flavor [$flavor] <- $json"
    if (-not (Test-Path $json)) {
        Write-Error "找不到配置文件：$json"
        exit 1
    }
    Copy-Item $json $dest -Force
    # 只复制该 flavor 引用的封面
    py -3.12 "$repoRoot\BiliManager\tools\copy_covers.py" --config $json --dest "$PSScriptRoot\assets"
    if ($LASTEXITCODE -ne 0) { Write-Error "封面复制失败：$flavor"; exit 1 }
    # 只复制该 flavor 引用的本地视频
    py -3.12 "$repoRoot\BiliManager\tools\copy_local_videos.py" --config $json --dest "$PSScriptRoot\android\app\src\main\assets\videos"
    if ($LASTEXITCODE -ne 0) { Write-Error "视频复制失败：$flavor"; exit 1 }
    flutter build apk --release --flavor $flavor --dart-define="CONFIG_ASSET=assets/configs/$flavor.json"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "打包失败：$flavor"
        exit 1
    }
}

Write-Host "`n全部完成。APK 位置：build/app/outputs/flutter-apk/"
Write-Host "安装（可同时装三个，applicationId 不同）："
foreach ($v in $variants) {
    Write-Host "  adb install -r build\app\outputs\flutter-apk\app-$($v.Flavor)-release.apk"
}
