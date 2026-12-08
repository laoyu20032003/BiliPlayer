# BiliPlayer × BiliManager

一套以**多级目录树**组织播放内容的哔哩哔哩双端方案：

- **BiliPlayer**（Android / Flutter，手机优先）：扫码登录 B 站 → 加载播放库配置 → 浏览目录树 → 遍历播放。
- **BiliManager**（Windows / PyQt6）：扫码登录 B 站 → 编辑目录树 → 三列工作区（树 / 手机竖屏预览 / 固定宽度属性）→ 导出 `.bilicfg`。

编辑器只产出配置，播放器只消费配置；两端通过共享 Schema、契约用例与接口文档保持行为一致。

![BiliManager 编辑器主界面](images/editor-main.jpg)

---

## 当前状态

**M0 完成，M1 主链路可用，M2–M4 进行中。**

| 能力 | BiliPlayer | BiliManager |
| --- | --- | --- |
| 目录树解析与语义校验 | ✅ | ✅ 复用共享校验器 |
| 目录浏览 / 搜索 / 面包屑 | ✅ | ✅ 树 + 三列预览 |
| 播放队列遍历 | ✅ depth / breadth | ✅ 预览区可直接播放 |
| 扫码登录 | ✅ 单手机确认 / 相册扫码 | ✅ 扫码 + 启动自动恢复 |
| 凭据存储 | ✅ Keystore | ✅ DPAPI |
| 配置编辑 | — | ✅ 增删改、移动、撤销/重做、右键菜单 |
| 可用性检查 | — | ✅ 视频/合集节点，树内状态列 |
| 外置配置 | ✅ 外置 JSON 优先 | — |
| 拖放导入 | — | ✅ 浏览器单视频 → 普通目录 |
| 内容导入 | — | ✅ 单视频 / 分 P / 可刷新合集 / 扁平合集 / 选择用户视频 / tab 分组 |
| 封面 | 自动取 B 站封面 | ✅ 目录封面导入、去重、导出过滤 |
| 本地改名 | ✅ `displayName` 优先显示 | ✅ 视频/合集只改名称 |
| 读取 `.bilicfg` | ✅ 内置包 ZIP + sha256 | ✅ 导出 |
| 真实播放 | ✅ ExoPlayer DASH（游客 480P / 登录 1080P）+ 本地 mp4（asset） | ✅ 预览 360P MP4（QtMultimedia）+ 本地视频直播 |

已落地细节：

- **树模型**：album 可多层嵌套；playItem 支持 `video`（bvid/aid + cid，或本地 `localVideo`）、`bangumi`（epId）、`live`（roomId）。
- **增加入口**：「增加单个视频…」只加一条；「增加单个合集…」加一个可刷新合集节点；「从合集中添加多个子项…」把合集第一层平铺为「视频组」（不探测分P）；「选择用户视频…」分页勾选导入。
- **合集单行**：合集目录在树中只占一行，选中后属性栏/预览显示分集。
- **遍历**：`depthFirst` / `breadthFirst`，节点 ID 全局唯一，作为进度与缓存键。
- **登录**：二维码 + 单手机「在 B 站中确认」+ ticket 换 Cookie + `nav` 校验；不保存账号密码。
- **WBI**：Dart 与 Python 共用测试向量，逐字节一致。
- **配置包**：manifest + 逐文件 sha256；播放器失败回退内置 JSON；导出只打包被引用的封面。
- **撤销/重做**：目录/视频增删、移动、属性、封面、合集导入与刷新，100 步上限。
- **预览播放**：QtMultimedia（FFmpeg 后端）+ 本地流代理补 Referer，播放 360P MP4；进度条、播放/暂停、全屏（横屏模拟）。
- **无控制台**：默认 `pythonw` 启动；视频加载用 QThreadPool，外部命令统一 `CREATE_NO_WINDOW` + `SW_HIDE`。
- **竖屏布局**：目录/视频单列展示，每行封面 + 标题/简介/时长；播放器控制条与 APK 一致。
- **播放交互**：合集内单 P 视频点开直接播放、多 P 进分 P 列表；播放器自动播放。
- **卡片显示**：合集内视频卡封面显示时长（1P 自身 / 多P 总时长）、标题 3 行；`>` 仅列表（目录 / 多 P 视频组）显示。
- **播放页**：视频画面固定顶部，队列与控制条在下方滚动（避免滚动导致原生 surface 回收、播放中断）。
- **视频组（多 P）**：`source.kind=videoGroup`（bvid + pages），一条目录代表整个多 P 视频，打开时按 `view.pages` 懒加载展开；「增加单个视频」多 P 三选（全部分P / 作为视频组 / 仅当前P）；分 P 无封面时继承视频组封面。

---

## 仓库结构

```text
BiliPlayer/
├─ README.md
├─ docs/
│  ├─ architecture.md                 # 总体架构
│  ├─ manager-preview.md              # 管理器三列预览与播放
│  ├─ undo-redo.md                    # 撤销/重做设计
│  ├─ content-urls.md                 # 支持的 B 站链接
│  ├─ adding-videos.md                # 增加视频/合集/多P 操作
│  ├─ external-config.md              # 手机外置 JSON
│  ├─ collection-refresh.md           # 播放器内刷新合集
│  ├─ publishing.md                   # 发布配置与快照
│  ├─ availability.md                 # 可用性检查
│  └─ drag-drop.md                    # 拖放导入与树内移动
├─ shared/                            # 两端共享契约
│  ├─ schema/bilicfg-1.0.schema.json
│  ├─ fixtures/                       # 8 条契约用例
│  ├─ contract/wbi-vectors.json
│  ├─ contract/api-smoke.json
│  ├─ docs/config-protocol.md
│  ├─ docs/bilibili-api.md
│  └─ tools/validate_config.py
├─ libraries/                         # ★ 各 flavor 播放库（配置 + 封面 + 打包脚本，自包含）
│  ├─ story/config.json + covers/ + build.ps1
│  ├─ music/config.json + covers/ + build.ps1
│  ├─ drama/config.json + covers/ + build.ps1
│  ├─ dance/config.json + covers/ + build.ps1 + tools/   # 舞蹈库专属工具
│  ├─ knots/config.json + covers/ + build.ps1 + tools/   # 绳结库专属工具
│  ├─ chinesecalligraphy/config.json + covers/ + tools/  # 书法库
│  └─ chineseetymology/config.json + covers/ + tools/    # 字源库
├─ BiliPlayer/                        # Flutter 工程
│  ├─ lib/models/config.dart          # 树模型 + 严格解析 + 语义校验
│  ├─ lib/bili/                       # 登录、WBI、内容接口
│  ├─ lib/state/app_state.dart        # 配置/登录 provider
│  ├─ lib/ui/                         # 目录、播放、登录、搜索
│  ├─ assets/config.json              # 内置示例
│  ├─ assets/default.bilicfg           # 内置配置包
│  └─ test/                           # 契约 / WBI / 遍历 / Widget
└─ BiliManager/                       # Python 工程
   ├─ StartBiliManager.bat
   ├─ bilimgr/document.py             # 树文档、原子保存、校验
   ├─ bilimgr/commands.py             # 撤销命令
   ├─ bilimgr/assets.py               # 封面导入/去重/清理（按 flavor 写入 libraries/<flavor>/covers/）
   ├─ bilimgr/bundle.py               # .bilicfg 导出
   ├─ bilimgr/bili/                   # 登录、WBI、URL 解析、取数
   ├─ bilimgr/playback/proxy.py       # 本地流代理
   ├─ bilimgr/proc.py                 # 隐藏子进程控制台
   ├─ bilimgr/settings.py             # 上次文件等持久状态
   ├─ bilimgr/snapshot.py             # 配置快照
   ├─ bilimgr/ui/                     # 主窗口、预览、对话框
   ├─ published/                      # .bilicfg 导出输出
   ├─ cache/                          # 快照（本地，不提交）
   ├─ samples/demo.json
   └─ tests/                          # 106 个测试
```

---

## 主题播放库（flavors）

`libraries/` 下每个目录是一个独立的播放库（flavor），自带配置、封面、打包脚本和说明，共 7 个：

<table>
  <tr>
    <td align="center" width="33%">
      <a href="libraries/story/README.md"><img src="libraries/story/images/story.jpg" width="240" alt="评书"></a><br>
      <b>评书 · <code>story</code></b><br>
      <sub>单田芳、刘兰芳、田连元等传统评书艺人</sub>
    </td>
    <td align="center" width="33%">
      <a href="libraries/music/README.md"><img src="libraries/music/images/music-main.jpg" width="240" alt="音乐"></a><br>
      <b>音乐 · <code>music</code></b><br>
      <sub>传奇 / 内地 / 港台 / 古风等歌手与歌曲</sub>
    </td>
    <td align="center" width="33%">
      <a href="libraries/drama/README.md"><img src="libraries/drama/images/drama.jpg" width="240" alt="戏曲"></a><br>
      <b>戏曲 · <code>drama</code></b><br>
      <sub>京剧、豫剧、吕剧等 8 个剧种</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="libraries/dance/README.md"><img src="libraries/dance/images/dance.jpg" width="240" alt="舞蹈"></a><br>
      <b>舞蹈 · <code>dance</code></b><br>
      <sub>街舞、民族舞、K-pop 等 10 个舞种</sub>
    </td>
    <td align="center" width="33%">
      <a href="libraries/knots/README.md"><img src="libraries/knots/images/knots.jpg" width="240" alt="绳结"></a><br>
      <b>绳结 · <code>knots</code></b><br>
      <sub>3D 绳结演示，按任务场景 / 速查手册 / 结型组织</sub>
    </td>
    <td align="center" width="33%">
      <a href="libraries/chinesecalligraphy/README.md"><img src="libraries/chinesecalligraphy/images/calligraphy-1.jpg" width="240" alt="书法"></a><br>
      <b>书法 · <code>chinesecalligraphy</code></b><br>
      <sub>教程 / 历史 / 书体 / 硬笔 / 70 位书法家 / 法帖</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="libraries/chineseetymology/README.md"><img src="libraries/chineseetymology/images/etymology-main.jpg" width="240" alt="字源"></a><br>
      <b>字源 · <code>chineseetymology</code></b><br>
      <sub>汉字通史纪录片、说文解字、字表长课、识字动画</sub>
    </td>
    <td align="center" width="33%"></td>
    <td align="center" width="33%"></td>
  </tr>
</table>

> 上图为各 flavor 的 App 主界面截图（存放在各 `libraries/<flavor>/images/` 下）。

每个 flavor 目录自带 `build.ps1`：`cd libraries\<flavor>` 后 `.\build.ps1` 打包 + 安装（`BiliPlayer/build_apks.ps1` 可一次打部分老 flavor）。

---

## 快速开始

### 1. 校验共享契约

```powershell
py -3.12 -m pip install "jsonschema>=4.20"
py -3.12 shared/tools/validate_config.py --cases
```

预期：`契约用例全部通过（8/8）`。

### 2. BiliPlayer（Flutter 3.24）

```powershell
cd BiliPlayer
flutter pub get
flutter analyze
flutter test          # 28 个测试
flutter run -d <device>
```

- 首次运行 Android 真机需接受 SDK licenses：`flutter doctor --android-licenses`。
- 也可 `flutter run -d windows` 在桌面验证 UI。

登录：首页右上角头像 → 二维码；同一台手机可点「在哔哩哔哩中确认」，或保存二维码到相册后扫描。

### 3. BiliManager（Python 3.12）

```powershell
py -3.12 -m pip install PyQt6 httpx jsonschema segno
cd BiliManager

# 方式一：双击（pythonw 启动，无控制台窗口）
.\StartBiliManager.bat

# 方式二：需要控制台日志时
py -3.12 -m bilimgr

py -3.12 -m pytest -q   # 106 个测试

# 运行日志（pythonw 模式）
%LOCALAPPDATA%\BiliManager\manager.log
```

启动后自动打开 `samples/demo.json`。编辑树 → 中列预览 → 导出 `.bilicfg`。

---

## 测试与环境基线

| 项 | 当前值 |
| --- | --- |
| Flutter | 3.24.0 / Dart 3.5.0（依赖已锁定） |
| Python | 3.12.10（不要用默认的 3.14） |
| PyQt6 | 6.11.0（QtWidgets / QtMultimedia / QtWebEngine 均可用） |
| 媒体后端 | QtMultimedia FFmpeg 7.1.3 |
| jsonschema | 4.26.0 |
| Android SDK | 36.0.0，debug APK 构建通过 |
| 契约用例 | 8/8 |
| Flutter 测试 | 28 |
| Python 测试 | 106 |

---

## 阅读顺序

**普通用户**：先看 [`docs/editor-guide.md`](docs/editor-guide.md)（编辑器使用说明），其余是给开发者看的。

1. [`docs/editor-guide.md`](docs/editor-guide.md)：编辑器使用说明（面向普通用户）。
2. [`docs/architecture.md`](docs/architecture.md)：目标、选型、两端模块、里程碑。
3. [`shared/docs/config-protocol.md`](shared/docs/config-protocol.md)：树模型、包格式、字段语义、错误码、版本兼容。
4. [`shared/docs/bilibili-api.md`](shared/docs/bilibili-api.md)：扫码登录、WBI、取流、弹幕、错误码。
5. [`docs/adding-videos.md`](docs/adding-videos.md)：增加视频/合集/多P 的操作说明。
6. [`docs/content-urls.md`](docs/content-urls.md)：支持的链接形式。
7. [`docs/external-config.md`](docs/external-config.md)：手机外置 JSON、覆盖与重新加载。
8. [`docs/collection-refresh.md`](docs/collection-refresh.md)：播放器内刷新单个合集。
9. [`docs/manager-preview.md`](docs/manager-preview.md)：三列布局、预览模式、播放链路与限制。
10. [`docs/undo-redo.md`](docs/undo-redo.md)：撤销/重做范围与设计。
11. [`docs/publishing.md`](docs/publishing.md)：正式 JSON、导出与快照。
12. [`docs/availability.md`](docs/availability.md)：可用性扫描范围、状态与限制。
13. [`docs/drag-drop.md`](docs/drag-drop.md)：从浏览器拖入视频。
14. [`docs/build-knowledge-base.md`](docs/build-knowledge-base.md)：主题播放库搭建方法（搭架构 + 爬虫滚雪球，通用）。
15. [`docs/tools.md`](docs/tools.md)：工具脚本用法（封面抓取/匹配/打包/本地视频/舞蹈与绳结库工具）。
16. 动手前先跑 `validate_config.py --cases`。

---

## 里程碑

| 阶段 | 状态 | 内容 |
| --- | --- | --- |
| M0 设计与契约 | ✅ | 文档、Schema、fixtures、校验器、WBI 向量 |
| M1 骨架 | 🟡 | 树编辑/三列预览/导出、登录、配置包、播放链路、撤销重做、flavor 维护 |
| M2 真实数据 | 🟡 | 视频/合集/分P/用户视频/本地视频导入已通；7 个主题库（评书/音乐/戏曲/舞蹈/绳结/书法/字源）已建；搜索、收藏夹、番剧、直播选材待补 |
| M3 播放 | 🟡 | 播放器 DASH + 登录 1080P；管理器预览 360P MP4；清晰度切换、弹幕待补 |
| M4 分发与适配 | 🟡 | 多 flavor 打包、外置 config.json、.bilicfg 导入已通；远端更新、pad/TV、release 签名待补 |

剩余：管理器校验面板、批量属性修改（M1）；清晰度切换、弹幕（M3）。

---

## 约定

- **先契约后实现**：改字段/错误码先改 schema 与 fixtures，再改两端。
- **配置不可执行**：只有数据，没有脚本。
- **只读 B 站**：不实现投稿、点赞、发弹幕、下载、付费绕过。
- **凭据不出设备**：Keystore / DPAPI；不进配置包、不进日志。
- **Qt 控件先设父再显示**：无父 `QLabel/QTextEdit` 先 `setVisible` 会闪顶层窗口；见 [manager-preview.md](docs/manager-preview.md#211-闪窗陷阱务必遵守)。
## License

[MIT](LICENSE)
