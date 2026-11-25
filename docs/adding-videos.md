# 增加视频的操作说明

## 1. 从管理器添加

右键目标目录（或 `root`）→ 选择：

```text
增加单个视频…
添加本地视频…
增加单个合集…
从合集中添加多个子项…
选择用户视频…
```

- **增加单个视频…**：视频链接 / BV / av / 分 P；
- **添加本地视频…**：选一个本地 mp4，复制进 `libraries/<flavor>/assets/` 并建 `localVideo` 条目（见 §1.3）；
- **增加单个合集…**：合集链接，创建可刷新合集节点；
- **从合集中添加多个子项…**：合集链接，把第一层子项平铺为「视频组」（见 §1.2）；
- **选择用户视频…**：输入 UP 主空间链接，分页勾选视频导入（见 §1.1）。

添加内容一律追加到目标目录末尾，单次操作是一个撤销步骤。

### 1.1 选择用户视频

- 输入 `https://space.bilibili.com/<mid>`（或纯数字 mid），每页加载 40 个视频；
- 视频以卡片展示（封面 + 标题 + 发布日期），支持翻页、全选/取消选择、点击卡片任意位置勾选；
- 点「导入选中」追加到目录，窗口不关闭，可继续翻页多次导入；
- 已存在的视频（按 bvid 去重）灰显 `[已存在]`。

### 1.2 从合集中添加多个子项（平铺为视频组）

把合集**第一层**的每个子项直接做成一个「视频组」目录（`source.kind=videoGroup` + `bvid`），追加到当前目录：

- **不再向下探测**每个子项是单 P 还是多 P（不做 `view` 逐条探测），`pages` 字段省略，播放时再懒加载真实分 P；
- 子项即视频组：点开按 `view.pages` 展开分 P；
- 整次导入是**一个撤销步骤**（批量命令，只刷新一次，避免大合集逐个刷新卡顿）。

### 1.3 添加本地视频（离线嵌入）

把本地 mp4 打进 APK，播放时**不请求 B 站**（离线可用）：

1. 右键目录 →「添加本地视频…」，选一个 `.mp4` 文件；
2. 编辑器把它复制到 `libraries/<flavor>/assets/<文件名>.mp4`；
3. 生成条目：`kind=video` + `localVideo=<文件名>`（标题=文件名去扩展名），**不要求 bvid/aid**；
4. 树里本地视频带 **`[本地]` 前缀 + 绿色**，摘要显示 `本地 · xxx.mp4`；选中后点预览即可在编辑器里直接播放。

规则：

- 同名文件重复导入是**幂等**的（目标已存在且大小一致则跳过复制，不会报「文件被占用」）；
- 打包时只把 config **引用到**的 `localVideo` mp4 复制进 APK（`copy_local_videos.py`），未引用的不打；
- 播放器把 `localVideo` 映射为 `asset:///videos/<文件名>`，走 `DefaultDataSource`（支持 asset/file）。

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
3. 如果检测到多个分 P，弹窗三选：

```text
[添加全部分P]  [作为视频组添加（1 条）]  [仅添加 P2]  [取消]
```

4. 选择「添加全部分P」后：
   - 61 条视频加入当前目录；
   - 每条有相同 `bvid`、不同的 `cid`；
   - 标题为 `主标题 - 分P标题`；
   - 播放时按各自 `cid` 取流；
   - 整个 61 条是一个撤销步骤。

5. 选择「作为视频组添加」后：
   - 只加 1 条「视频组」目录：`source.kind=videoGroup`，`source.bvid` + `source.pages=61`；
   - 内容**不展开进配置**；双击（编辑器）/ 打开（播放器）时按 `view.pages` 懒加载展开 61 个分 P；
   - 标题用主标题（不带 `- 分P标题`）。

选择「仅添加 P2」则只加当前页。

## 3. 批量与拖放

- 「批量添加视频…」每行一个视频，仍然每条只取当前 P；
- 从浏览器拖入多 P 视频 URL，也会走同样的「全部/视频组/当前」选择；
- 「视频组」（`source.kind=videoGroup`）有 source，会出现在「刷新视频组」逻辑里；「添加全部分P」产生的普通条目没有 source。

## 4. 个人文件位置

正式配置、素材链接、带个人库的 bundle 等放在仓库内的本地目录，通过 `.gitignore` 排除、不提交 Git：

```text
libraries/                            # 绝对路径：D:\GitHub\BiliPlayer\libraries
├─ music/config.json                  # 正式播放库配置（+ covers/ 封面）
├─ story/config.json
├─ drama/config.json
├─ dance/config.json
└─ knots/config.json + assets/*.mp4   # 绳结库（+ 本地视频 assets/）
```

管理器打开 `libraries/<flavor>/config.json` 即可；个人库内容可按需提交（旧目录 `BiliManager/BiliPlayerData/` 与 `BiliManager/assets/` 已删除，封面统一放 `libraries/<flavor>/covers/`，本地视频放 `libraries/<flavor>/assets/`）。

## 5. 相关代码

- 链接解析：`BiliManager/bilimgr/bili/urls.py`
- 稿件与分 P：`BiliManager/bilimgr/bili/api.py` 的 `video_info()`
- 合集平铺：`BiliManager/bilimgr/bili/api.py` 的 `fetch_collection()`
- 用户视频选择：`BiliManager/bilimgr/ui/user_videos_dialog.py`
- 添加弹窗：`BiliManager/bilimgr/ui/main_window.py` 的 `_on_video_info()` / `_video_group_album()` / `_episode_video_group_album()`
- 批量目录命令：`BiliManager/bilimgr/commands.py` 的 `AddAlbumsCommand`（只刷新一次）
- 播放器按 `cid` 取流：`BiliPlayer/lib/ui/player_page.dart`
