# BiliPlayer 本地数据

代码仓库：`D:\GitHub\BiliPlayer`

这里的文件不提交到 Git：

- `MusicLibrary.json`：正式播放库配置
- `BilibiliUrl.txt`：素材链接草稿
- `default.bilicfg`：带个人库的播放器内置包（需要本地构建时临时使用）
- `cache/`：管理器快照

管理器打开配置时选这个 `MusicLibrary.json`。
播放器测试仍优先读手机上的外置 `MusicLibrary.json`。
