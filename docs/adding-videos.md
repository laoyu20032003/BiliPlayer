# 增加视频的操作说明

## 1. 从管理器添加

右键目标目录（或 `root`）→ 选择：

```text
增加单个视频…
增加单个合集…
从合集中添加多个视频…
```

- **增加单个视频…**：视频链接 / BV / av / 分 P；
- **增加单个合集…**：合集链接，创建可刷新合集节点；
- **从合集中添加多个视频…**：合集链接，平铺为独立视频条目。

添加内容一律追加到目标目录末尾，单次操作是一个撤销步骤。

## 2. 多 P 视频（没有独立列表链接）

典型页面：

```text
https://www.bilibili.com/video/BV1ZY4y1L7Qy/?p=2
```

它不是合集，而是同一个 BV 下的多个分 P：

- 列表来自 `view` 接口的 `data.pages`；
- `p=2` 只表示当前选中第 2 P；
- 例如该视频 `videos=61`、`pages=61`、`ugc_season=false`。

### 操作

1. 右键目录 →「增加单个视频…」；
2. 粘贴上面的 URL；
3. 如果检测到多个分 P，弹窗选择：

```text
[添加全部分P]  [仅添加 P2]  [取消]
```

4. 选择「添加全部分P」后：
   - 61 条视频加入当前目录；
   - 每条有相同 `bvid`、不同的 `cid`；
   - 标题为 `主标题 - 分P标题`；
   - 播放时按各自 `cid` 取流；
   - 整个 61 条是一个撤销步骤。

选择「仅添加 P2」则只加当前页。

## 3. 批量与拖放

- 「批量添加视频…」每行一个视频，仍然每条只取当前 P；
- 从浏览器拖入多 P 视频 URL，也会走同样的“全部/当前”选择；
- 多 P 视频没有 `source`，不会出现在「刷新合集」逻辑里；
- 若想把 61 P 作为一个目录整体管理，可在后续增加“创建选集子目录”。

## 4. 个人文件位置

正式配置、素材链接、带个人库的 bundle 等放在仓库内的本地目录，通过 `.gitignore` 排除、不提交 Git：

```text
BiliManager/BiliPlayerData/          # 绝对路径：D:\GitHub\BiliPlayer\BiliManager\BiliPlayerData
├─ MusicLibrary.json                 # 正式播放库配置
├─ BilibiliUrl.txt                   # 素材链接草稿
├─ default.bilicfg                   # 带个人库的播放器内置包（本地构建时临时用）
├─ cache/                            # 管理器快照
└─ README.md                         # 目录说明（可提交）
```

管理器打开 `BiliManager/BiliPlayerData/MusicLibrary.json` 即可；目录内个人文件由 `.gitignore` 忽略，仓库只提交代码、demo 与文档。

## 5. 相关代码

- 链接解析：`BiliManager/bilimgr/bili/urls.py`
- 稿件与分 P：`BiliManager/bilimgr/bili/api.py` 的 `video_info()`
- 添加弹窗：`BiliManager/bilimgr/ui/main_window.py` 的 `_on_video_info()`
- 播放器按 `cid` 取流：`BiliPlayer/lib/ui/player_page.dart`
