# 外置配置（免重装更新 JSON）

播放器启动时优先读取手机上的外置 JSON；没有或无效时才用 APK 内置配置。

## 路径与文件名

```text
/storage/emulated/0/Android/data/com.biliplayer.biliplayer/files/MusicLibrary.json
```

- 目录由 App 首次启动时创建（`path_provider` 的 app-specific external files）。
- 文件名固定：`MusicLibrary.json`。
- 覆盖文件后，在首页右上角 `⋮` →「重新加载配置」即可，无需重装 APK。

## 更新命令

```powershell
adb push MusicLibrary.json /sdcard/Android/data/com.biliplayer.biliplayer/files/MusicLibrary.json
adb shell am force-stop com.biliplayer.biliplayer
adb shell am start -n com.biliplayer.biliplayer/.MainActivity
```

只覆盖文件、不重启也可以：`⋮` →「重新加载配置」。

## 加载优先级

1. 外置 `MusicLibrary.json`（存在且 schema/语义校验通过）；
2. APK 内置 `assets/default.bilicfg`；
3. `assets/config.json`（最后回退）。

外置文件存在但解析失败：回退内置配置，并在「配置信息」里显示警告。

## 查看当前来源

首页右上角 `⋮` →「配置信息」：

```text
来源：外置配置
当前文件：/storage/emulated/0/Android/data/.../files/MusicLibrary.json
外置文件：同上
```

内置时显示「内置配置包 v…」，当前文件为 `APK assets/default.bilicfg`。

## 限制

- 只支持 JSON，不支持外置 `.bilicfg`（后续可加）。
- 外置 JSON 里的 `asset://` 本地封面无法解析（管理器资源不在手机上）；请使用 https 封面。
- Android 11+ 的文件管理器可能看不到 `Android/data`，用 `adb push` 最稳。
- 卸载 App 会清除该目录；升级/覆盖安装保留。
- 远程 URL 自动更新尚未实现；目前是手动覆盖 + 重新加载。
