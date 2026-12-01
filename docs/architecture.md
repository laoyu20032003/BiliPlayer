# BiliPlayer / BiliManager 架构设计

| 项目 | 内容 |
| --- | --- |
| 版本 | v0.3（目录树 + 三列预览 + 合集来源） |
| 日期 | 2026-11-11 |
| 状态 | M0 完成；M1 骨架可运行（余项见 §13） |
| 关联 | [配置协议](../shared/docs/config-protocol.md) · [B 站接口契约](../shared/docs/bilibili-api.md) |

---

## 1. 两个产品

| 产品 | 平台 | 角色 |
| --- | --- | --- |
| **BiliPlayer** | Android（phone 优先，后续 pad/TV） | 登录 B 站 → 加载播放库配置 → 浏览目录树 → 遍历叶子播放 |
| **BiliManager** | Windows | 登录 B 站取素材 → 编辑多级目录树 → 三列预览（手机竖屏）→ 导出 `.bilicfg` |

内容模型是**一棵树**：album 是树枝（可多层），playItem 是树叶（当前支持视频）。管理器编辑树，播放器遍历树。

---

## 2. 目标与非目标

### 目标

1. 手机端打通「扫码登录 → 浏览目录 → 点开视频 → 播放」闭环。
2. 管理器里改树 → 预览 → 导出 → 播放器加载后结构一致。
3. 两端对 B 站行为一致（Cookie、错误码、限流），避免"一端能取、另一端取不到"。
4. 配置可离线、可校验、可回滚，坏配置不白屏。
5. 数据模型从 M1 起就按 phone/pad/TV 三档设计，不因适配重写。

### 非目标（当前阶段）

- 不做下载、直播录制、发弹幕、评论、点赞投币。
- 不绕过大会员、付费番剧、地区限制。
- 不做多账号、云同步、社交。
- 不做像素级预览还原。
- 不做 iOS。

---

## 3. 系统总览

```mermaid
flowchart LR
  subgraph Editor["Windows · BiliManager"]
    E1[目录树编辑器]
    E2[手机预览]
    E3[扫码登录]
    E4[导出 .bilicfg]
  end

  subgraph Contracts["shared/"]
    C1[bilicfg schema 1.0]
    C2[fixtures + 校验器]
    C3[WBI 向量]
  end

  subgraph Player["Android · BiliPlayer"]
    P1[配置引擎]
    P2[目录浏览]
    P3[播放队列]
    P4[扫码登录]
    P5[ExoPlayer M3]
  end

  API[(Bilibili API)]
  FILE[(配置包 / 内置配置)]

  E1 --> E4 --> FILE --> P1
  E2 -. 同一份文档 .- E1
  E3 --> API
  P1 --> P2 --> P3 --> P5
  P4 --> API
  P2 --> API
  Contracts --- Editor
  Contracts --- Player
```

耦合面只有两个：**配置协议**与**B 站接口语义**。编辑器不驱动播放器；播放器不感知编辑器。

---

## 4. 技术选型

### 4.1 本机基线（2026-11-11 实测）

| 工具 | 版本 | 说明 |
| --- | --- | --- |
| Flutter | 3.24.0 / Dart 3.5.0 | 已锁依赖；升级 stable 前不引 Riverpod 3 |
| Python | 3.12.10 | 管理器运行基线（默认 3.14 不用） |
| PyQt6 | 6.11.0 | 主窗口 + 预览 |
| httpx | 0.28.1 | 扫码与取数 |
| jsonschema | 4.26.0 | 配置校验 |
| segno | 1.x | 二维码渲染 |

Flutter 依赖：`flutter_riverpod 2.6`、`dio 5.7`、`qr_flutter 4.1`、`flutter_secure_storage 9.2`、`crypto 3.0`、`archive 3.6`。Android 播放：`media3 1.4.1`（exoplayer / ui）。Python 依赖：`PyQt6`、`httpx`、`jsonschema`、`segno`。

### 4.2 决策

| ID | 决策 | 理由 |
| --- | --- | --- |
| D1 | Android 用 Flutter | 一套 UI 覆盖 phone/pad/TV |
| D2 | Windows 用 PyQt6；预览用 QWidget 手机竖屏 + QtMultimedia | 原生控件可测；播放走 MP4 + 本地代理，避免 WebEngine 缺 H.264 |
| D3 | 配置 JSON + JSON Schema | 两端原生解析、可执行校验 |
| D4 | `.bilicfg` = ZIP + manifest + sha256 | 资源随配置走，可离线、可校验 |
| D5 | 播放用 ExoPlayer + 自写 Kotlin 插件 | DASH 音视频分离需 `MergingMediaSource` |
| D6 | 只读 B 站 | 降低风控与合规风险 |
| D7 | 树遍历在 Dart 侧完成 | 队列逻辑纯函数，易测；播放器只接收扁平队列 |
| D8 | Riverpod + Navigator（go_router 后置到深链阶段） | 减少骨架期依赖 |

---

## 5. 仓库结构

```text
BiliPlayer/
├─ README.md
├─ docs/{architecture.md,manager-preview.md,undo-redo.md,content-urls.md,adding-videos.md,external-config.md,collection-refresh.md,publishing.md,availability.md,drag-drop.md}
├─ shared/
│  ├─ schema/bilicfg-1.0.schema.json
│  ├─ fixtures/{cases.json,valid/,invalid/}
│  ├─ contract/{wbi-vectors.json,api-smoke.json}
│  ├─ docs/{config-protocol.md,bilibili-api.md}
│  └─ tools/validate_config.py
├─ BiliPlayer/                 # Flutter
│  ├─ lib/
│  │  ├─ models/config.dart    # 树模型 + 严格解析 + 语义校验
│  │  ├─ bili/{bili_api,wbi,login_actions}.dart
│  │  ├─ config/{bundle,repository}.dart
│  │  ├─ play/{native_player,player_surface}.dart
│  │  ├─ state/app_state.dart  # 配置/登录 provider
│  │  ├─ ui/{library,player,login,search}_page.dart
│  │  └─ ui/{theme,widgets,navigation}.dart
│  ├─ assets/config.json
│  └─ test/                    # 契约 / WBI / 遍历 / Widget
└─ BiliManager/                # Python
   ├─ bilimgr/
   │  ├─ document.py           # 树文档：增删改、校验、原子保存
   │  ├─ proc.py               # 隐藏子进程控制台
   │  ├─ snapshot.py           # 配置快照（cache，永不覆盖）
   │  ├─ settings.py           # 上次文件路径（QSettings）
   │  ├─ commands.py           # 撤销/重做命令
   │  ├─ assets.py             # 封面导入/去重/未使用清理
   │  ├─ bundle.py             # .bilicfg 导出 + manifest
   │  ├─ bili/{api,wbi,session,urls}.py
   │  ├─ playback/proxy.py     # 本地流代理（补 Referer）
   │  └─ ui/{main_window,preview_pane,login_dialog,add_content_dialog}.py
   ├─ published/              # 正式配置
   ├─ cache/                  # 快照（gitignore）
   ├─ samples/demo.json
   └─ tests/                   # 97 个测试
```

---

## 6. 数据模型与遍历

配置结构详见 [config-protocol.md](../shared/docs/config-protocol.md)。

```text
LibraryConfig
├─ meta / branding / player / features
├─ library.root: Album
└─ playback: {order, repeat, shuffle, autoPlayNext, resume}

Album
├─ id, title, description?, cover?
├─ albums: Album[]
└─ items: PlayItem[]

PlayItem
├─ id, kind(video|bangumi|live), title, cover?, durationSeconds?
└─ bvid/aid, cid?, epId?, roomId?, upName?, upMid?
```

遍历规则（两端一致）：

- `depthFirst`：当前专辑 `items` → 按顺序递归每个子专辑。
- `breadthFirst`：当前专辑 `items` → 逐层展开子专辑的 `items`。
- 队列在进入目录时一次性展开；`shuffle` 用固定种子，会话内可复现。
- 节点 `id` 全局唯一，作为播放进度、缓存、深链的键。

Dart 侧 `Album.flatten()` 与编辑器预览使用同一规则；测试覆盖两种顺序与路径查找。

---

## 7. BiliPlayer 架构

### 7.1 分层

```text
Presentation  LibraryPage / AlbumPage / PlayerPage / LoginPage
Application   Riverpod providers: config / auth / queue
Domain        LibraryConfig, Album, PlayItem, ConfigValidator
Data          BiliApi(dio), SecureSessionStore, 后续 BundleRepository
Platform      Android Keystore, ExoPlayer
```

### 7.2 已实现

| 模块 | 说明 |
| --- | --- |
| `models/config.dart` | 严格解析（未知字段报错）、ID/资源引用校验、`flatten`/`pathTo`/`findAlbum` |
| `ConfigValidator` | 重复 ID、深度 ≤ 6、节点 ≤ 6000 |
| 配置加载 | `assets/config.json` → 解析 → 语义校验；失败显示诊断页，不白屏 |
| 浏览 | 根目录/子目录页；单列行；合集页打开时动态拉取（本地缓存） |
| 队列 | 「播放全部」按 `playback.order` 展开，播放页显示队列与上一个/下一个 |
| 登录 | 二维码申请 + 2s 轮询 + 单手机「在 B 站中确认」+ ticket 换 Cookie + `nav` 校验 + 安全存储 |
| 配置包 | 外置 `Android/data/…/files/config.json` 优先；否则 `assets/default.bilicfg`（manifest/sha256）；再回退 JSON |
| 播放 | media3 ExoPlayer + DASH 双轨合并；进度条/拖动、播放/暂停、上一个/下一个、全屏横竖屏切换、自动连播 |
| WBI | 与 Python 共用测试向量，4 组全部通过 |

### 7.3 页面

```text
LibraryPage（根）
├─ 单列内容行（目录 / 视频混合）
└─ FAB 播放全部

AlbumPage（递归）
├─ 面包屑
├─ 单列行：封面 + 标题/简介/时长
└─ 播放本目录

PlayerPage（竖屏）
├─ 16:9 播放区 + 进度条
├─ 上一个 / 播放暂停 / 下一个 / 全屏
├─ 标题 / UP / 时长
└─ 队列列表（高亮当前）

PlayerPage（全屏）
├─ 横屏视频铺满
└─ 顶部标题 + 底部进度/控制条；退出恢复竖屏

LoginPage
├─ QrImageView
├─ 状态：等待扫码 / 已扫码 / 失效 / 网络错误
└─ 已登录态资料 + 退出
```

### 7.4 登录流程

```text
generate → 本地渲染二维码 → 每 2s poll
  ├─ 86101 等待
  ├─ 86090 已扫码
  ├─ 86038 失效（停止轮询，可刷新）
  └─ 0     回调 URL（ticket）→ GET 并跟随跳转 → 收集 Set-Cookie
            → secure storage → nav → 用户信息
```

单手机场景：登录页「在哔哩哔哩中确认」用 `ACTION_VIEW + CATEGORY_BROWSABLE` 打开
`tv.danmaku.bili` 的确认页，用户点确认后返回；App 在 `resumed` 时补一次轮询并自动登录。
备选：二维码一键保存到相册，用另一台设备扫码。二维码有效期约 180 秒，页面显示倒计时。

Cookie 存 Android Keystore（`flutter_secure_storage`），键 `biliplayer.cookies.v1`。退出登录清 Cookie 与私有缓存；过期（`-101`）提示重扫，不清历史。

### 7.5 播放（M3）

- 已实现：Kotlin 插件（`BiliPlayerPlugin.kt`）内置 media3 ExoPlayer，`MergingMediaSource(video, audio)` 合并 DASH 双轨；进度条/seek、播放/暂停、上一个/下一个、自动连播。
- 全屏：`SystemChrome` 切到沉浸式；**竖屏视频按竖屏、横屏视频按横屏**（依据 ExoPlayer `onVideoSizeChanged` 判定），退出恢复竖屏；页面 dispose 也会恢复方向。
- 生命周期：默认 `WidgetsBindingObserver` 在 inactive/paused/hidden 时暂停，播放时 `keepScreenOn`；`playback.backgroundAudio=true` 时跳过暂停并关闭常亮，用 wake lock 支持熄屏音频。音频焦点/耳机拔出始终处理。
- 取流：`nav` 取 WBI key（未登录时 `code=-101` 但 `data.wbi_img` 仍可用）→ 签名 `player/wbi/playurl` → 选 AVC 轨与最高码率音轨。
- 游客最高约 480P；登录后实测 `quality=80`（1080P），选择 AVC 轨并合并最高码率音轨。
- 待补：清晰度切换、弹幕、进度持久化、手势、backupUrl 回退。

### 7.6 配置包

- 已实现：启动优先读取 `Android/data/<包名>/files/config.json`（外置 JSON）；缺失/无效时读内置 `assets/default.bilicfg`，失败再回退 `assets/config.json`。
- 合集页动态加载：打开合集时按 `source.mid/seasonId` 拉取，结果缓存到 App 私有 `collection_overrides.json`；「刷新」按钮强制重拉。
- 首页 `⋮` 可查看配置来源/路径并「重新加载配置」，覆盖外置 JSON 后无需重装 APK。
- 已实现：编辑器导出同名包，手机实测可正确显示包内标题、封面、时长。
- 待补：外置 `.bilicfg` 导入与远程 URL 自动更新。
- M4：远端 `latest.json`、原子切换、回滚。

### 7.7 自适应

- 内容区固定**单列**：每行封面 + 多行信息，手机竖屏为基准。
- pad/TV 先保持单列、加宽内容与封面；多列网格、rail 导航与遥控器焦点在 M4 评估。
- 播放页竖屏为 16:9 播放区 + 控制条；全屏时横屏视频切横屏、竖屏视频切竖屏，退出恢复竖屏。

---

## 8. BiliManager 架构

### 8.1 进程模型

```text
pythonw：GUI 进程，无控制台（StartBiliManager.bat）
Qt 主线程：窗口、树、属性、预览、QMediaPlayer
QThreadPool：网络（扫码、取 BV 信息、合集、预览取流）
Qt 信号：worker → 主线程
外部命令：proc.popen_hidden / run_hidden（可选）
```

- `_Task(QRunnable)` 统一封装「成功/失败」信号；`MainWindow._run_task` 管理生命周期。关闭窗口时 `waitForDone(2000)`。
- 视频加载**不为每个视频起进程**，而是线程池并发；因此不会出现“每个视频一个 Python 控制台”。
- 若后续引入下载/转码子进程：`bilimgr/proc.py` 提供 `popen_hidden/run_hidden`；
  `install_hidden_subprocess_defaults()` 会给所有 `subprocess` 调用补 `CREATE_NO_WINDOW` 与 `SW_HIDE`。
- 启动优先恢复 `QSettings.lastFile`；文件丢失/损坏时清空并回退 `samples/demo.json`。
- `pythonw` 无 stderr，未捕获异常写入 `%LOCALAPPDATA%\BiliManager\manager.log` 并弹错误框。

### 8.2 界面

```text
┌────────────────────────────────────────────────────────────────────┐
│ 工具栏：新建 打开 保存 | 撤销 重做 | 上移 下移 | 校验 导出           │
├──────────────────┬──────────────────────────────┬──────────────────┤
│ 播放库结构        │ 预览（手机竖屏）              │ 属性（固定 400px）│
│  QTree           │  目录 / 合集分集 / 视频播放    │  ID/标题/名称…    │
│  ▸ 我的播放库     │  ┌──────────────┐            │  合集内容列表     │
│    ▸ 科技         │  │  预览内容     │            │                  │
│      · 视频       │  └──────────────┘            │                  │
├──────────────────┴──────────────────────────────┴──────────────────┤
│ 日志                                                                │
└────────────────────────────────────────────────────────────────────┘
```

- 三列：左树、中预览、右属性；树与预览之间是可拖拽 `QSplitter`，属性区固定 400px 宽。
- 属性区不再包含封面预览图。

交互：

- 选中普通目录 → 预览显示该目录下的子目录/视频列表；点击子目录会联动选中左侧树。
- 选中合集目录 → 预览显示合集分集列表，点击分集直接播放。
- 选中视频 → 预览区加载播放器播放该视频。
- 预览播放：QtMultimedia（FFmpeg 后端）+ 本地流代理补 `Referer`，播放 360P MP4（`durl`）；DASH-only、番剧/直播暂不支持。
- 添加目录/内容 → 目录右键菜单；工具栏不放置高频编辑按钮。
- 上移/下移 → 同层交换，影响遍历顺序。
- 删除 → 二次确认；根目录不可删。
- 右键菜单：视频「删除」；目录「添加目录… / 增加单个视频… / 增加单个合集… / 从合集中添加多个子项… / 删除」，来源合集目录还有「刷新合集」。
- 「增加单个视频…」：只加一个视频条目，不展开合集。
- 「增加单个合集…」：只加一个可刷新合集节点（保留 mid/seasonId）。
- 合集目录在树中只显示一行（合集图标），不展开视频；选中后属性栏列出合集内容。
- 视频/合集的 title/description/cover 只读；用 `displayName` 做本地改名，播放器优先显示。
- 「从合集中添加多个子项…」把合集第一层平铺为视频组（不探测分P），并自动展开目标目录。

### 8.2.1 预览与播放

- 预览为 380px 手机竖屏外框，三种模式：`directory` / `collection` / `player`。
- 目录模式显示子目录与直属视频；合集模式显示分集；视频模式直接播放。
- 播放链路：`fetch_mp4`（`fnval=1&qn=32`，WBI 签名）→ 本地 `StreamProxy` 补 Referer → `QMediaPlayer + QVideoWidget`。
- QtWebEngine 因缺 H.264 解码不可用；QtMultimedia 使用 FFmpeg 后端，实测 360P H.264/AAC 可播。
- 限制：仅普通视频、固定 360P；DASH-only/番剧/直播不支持，提供「用浏览器打开」兜底。
- 详细设计见 [manager-preview.md](manager-preview.md)。

### 8.2.2 UI 生命周期约定

- **先设父，再显示**：`QLabel`/`QTextEdit`/`QWidget` 若在无父状态下 `setVisible(True)` 或 `show()`，Qt 会创建顶层原生窗口；随后 `setParent()` 也来不及，表现为一闪而过的窗口。
- 构造时直接传父：`QLabel(text, parent)`；或先 `layout.addWidget(widget)` 再加到界面。
- 列表行控件（`QListWidget.setItemWidget`）本身可暂不设父，但其内部控件必须有父；行控件在交给列表前不要 `show()`。
- 回归测试：`test_preview_rows_do_not_flash_top_level_windows` 构造 20 行并断言无新增可见顶层窗口。
- 该问题与 Python 子进程无关；排查闪窗时先检查无父控件，再查外部进程。

### 8.3 文档模型

`LibraryDocument` 包裹 dict：

| 能力 | 说明 |
| --- | --- |
| `new/load/save` | 原子写（tmp → replace）、刷新 `updatedAt` |
| `iter_albums` | 深度优先遍历 (album, parent) |
| `find/album_of` | 按 ID 定位节点、父专辑、类型 |
| `add_album/add_item` | 生成 `alb_*`/`vid_*`，ID 冲突拒绝 |
| `remove/rename/move` | 根保护、同层移动 |
| `validate` | 复用 `shared/tools/validate_config.py` |

保留未知 `x-` 字段（dict 原样），不以模型反序列化丢字段。

### 8.4 取素材

- 拖放：浏览器 URL 拖到普通目录/root（视频行映射父目录）；树内节点可多选拖到其它目录（含整棵子树），移动前后快照保证一次撤销。
- 可用性检查：`F5` 扫描所有视频与合集节点（目录忽略），树第 4 列显示
  `未检查 / 检查中 / 正常 / 失效 / 受限 / 错误`；结果只存内存。
- **增加单个视频…**：单个视频/分 P → 一个 playItem；多 P 视频弹窗选择全部 P 或当前 P。
- **增加单个合集…**：频道合集 → 可刷新合集节点（记录 `source`，保留 mid/seasonId）。
- **从合集中添加多个子项…**：频道合集 → 第一层子项平铺为视频组（`source.videoGroup`，不探测分P），追加到目录末尾。
- **刷新合集**：更新 `source` 元信息（title/cover/updatedAt）；内容由播放器运行时拉取。
- 合集目录在树中只占一行，选中后属性栏/预览显示分集。
- 视频的 title/cover/时长/UP/cid 由 `view` 自动写入；无需登录即可取公开稿件。
- 目录封面由编辑器本地导入（内容寻址、去重）；视频封面保持远程 URL。
- 暂未接入：搜索结果多选、收藏夹、番剧、直播选材。

### 8.5 登录

- `generate` → segno 整数倍渲染二维码 → 倒计时 → 轮询（等待 800ms / 已扫码 300ms）。
- 单手机：「在哔哩哔哩中确认」用 `ACTION_VIEW + CATEGORY_BROWSABLE` 打开 B 站确认页；也可保存二维码到相册。
- 成功后回调只带 ticket：访问回调 URL、跟随跳转、从每跳 `Set-Cookie` 收集凭据（遍历 jar，避免跨域同名 Cookie 冲突）。
- 凭据存 `%LOCALAPPDATA%\BiliManager\session.bin`（DPAPI）；启动自动 `nav` 校验，过期清空并提示重新登录。
- 退出登录删除本地凭据并清空客户端 Cookie。

### 8.6 导出

```text
校验（结构 + 语义）→ 收集 asset:// → 校验文件存在
→ config.json + assets + manifest（sha256/bytes）→ ZIP → 原子改名
```

正式配置位于 `published/library.json`；导出前有 error 即阻断；缺资源明确列出。只打包被配置引用的 `asset://` 文件，`assets/` 下冗余图片不进包，可用「清理未使用封面」删除。导出结果显示大小与文件数。

---

## 9. 预览一致性

目标：结构、层级、比例、信息密度一致，不追求像素一致。

| 维度 | 约定 |
| --- | --- |
| 画布 | 380px 手机竖屏，基准 393×852 |
| 字号 | 12/14/16/18，行高 1.4 |
| 间距 | 4 的倍数：块间 16、页面左右 16、网格 gap 12 |
| 封面 | 16:9；目录卡与视频行一致 |
| 颜色 | 取 `branding.accentColor` / `backgroundColor` + 中性色阶 |
| 空态 | 两端都显示「这个目录还没有内容」 |
| 路径 | 预览显示祖先路径，与播放器面包屑一致 |
| 可用性 | 树第 4 列；仅视频/合集有状态，目录为 `—` |

验收：同一份 `full-tree.json` 对照「顺序、列数、标题、条目数、路径」五项。

---

## 10. 端到端流程

```mermaid
sequenceDiagram
  participant U as 用户
  participant M as BiliManager
  participant API as Bilibili
  participant F as 文件
  participant P as BiliPlayer

  U->>M: 扫码登录
  M->>API: qrcode/generate + poll
  API-->>M: Cookie
  U->>M: 添加目录 / 输入 BV
  M->>API: view?bvid=
  API-->>M: 标题/封面/时长
  U->>M: 拖拽/移动/改标题，预览
  M->>M: 校验结构 + 语义
  U->>M: 导出 library.bilicfg
  M->>F: ZIP + manifest(sha256)
  P->>P: 外置 JSON → 内置包 → JSON 回退
  P->>API: 扫码登录（可选）
  U->>P: 浏览目录树
  P->>P: flatten(order) 生成队列
  U->>P: 播放
  P->>API: view + playurl（DASH）
```

---

## 11. 安全与合规

| 面 | 措施 |
| --- | --- |
| 凭据 | Keystore / DPAPI；不进配置包、不进日志 |
| 配置 | 声明式，无脚本；仅 https / `asset://assets/` |
| 资源 | 路径穿越检查、类型白名单、大小限制、sha256 |
| 网络 | 固定 UA/Referer，限流退避，不伪造指纹 |
| 内容 | 只读接口；不绕过付费/地区限制 |
| 隐私 | 进度与搜索历史仅本地；可一键清除 |

---

## 12. 测试

| 层 | Flutter | Python |
| --- | --- | --- |
| 契约 | `contract_test.dart`（8 条 cases） | `test_contract.py`（同一批） |
| 配置包 | `bundle_test.dart`（sha256/缺文件/语义错误） | `test_bundle.py` |
| 签名 | `wbi_test.dart`（4 组向量） | `test_wbi.py` |
| 领域 | `tree_test.dart`（遍历/路径/默认值） | `test_document.py` |
| 打包 | — | `test_bundle.py`（manifest/sha256/缺资源） |
| UI | `album_view_test.dart`（渲染与点击） | `test_ui_smoke.py`（offscreen 构造、选中联动） |
| 静态 | `flutter analyze` 0 issue | — |

当前结果：`flutter test` 25 通过；`pytest` 97 通过；契约用例 8/8。

```powershell
cd BiliPlayer; flutter analyze; flutter test
cd BiliManager; py -3.12 -m pytest -q
py -3.12 shared/tools/validate_config.py --cases
```

---

## 13. 里程碑

| 阶段 | 状态 | 内容 |
| --- | --- | --- |
| M0 设计 | ✅ | 架构、协议、schema、fixtures、校验器、WBI 向量 |
| M1 骨架 | 🟡 进行中 | 已：树编辑/三列预览/播放、撤销/重做、右键菜单、合集导入、封面、`displayName`、配置包、登录。余项见下 |
| M2 真实数据 | 🟡 | 视频/合集导入已通；搜索、收藏夹、番剧、直播选材待补 |
| M3 播放 | 🟡 | ExoPlayer + DASH 合并、登录 1080P 已接通（手机实测）；清晰度切换、弹幕、手势、进度待补 |
| M4 分发与适配 | 🟡 | 外置 JSON 已支持；外置 `.bilicfg`、远端更新与回滚、pad/TV、release 签名待补 |

M1 余项：

1. 管理器批量属性修改。
2. 编辑器校验面板（点击定位）与警告项。
3. 播放器外置 `.bilicfg` 导入与远程更新。
4. 预览播放：清晰度选择、DASH-only 稿件、番剧/直播。

M1 已完成（本轮之前属于余项）：目录封面导入/去重/清理、撤销/重做、右键菜单、合集导入与刷新、跨目录拖拽移动、`displayName`。

---

## 14. 风险

| 风险 | 影响 | 对策 |
| --- | --- | --- |
| B 站接口/WBI 变更 | 登录或取流失效 | 契约集中；`api-smoke.json` 定期跑；签名逻辑单点 |
| 风控（-352/-412） | 扫码后 nav 失败 | 退避；不伪造指纹；提示稍后再试 |
| Flutter 3.24 偏旧 | 依赖受限 | 锁版本；升级列入 M2 前置 |
| DASH 合并复杂 | 播放无声/无画 | 最小闭环已在真机跑通；多清晰度与 backupUrl 回退待验证 |
| Android 构建环境 | 无法出 APK | 已接受 licenses 并构建 debug APK；后续验证 release 签名 |
| 游客清晰度上限 | 只能看 480P | 明确提示「登录可提升清晰度」；不绕过 |
| TV 登录 | 无法扫码 | M4 评估手机扫码授权/设备码方案 |
| 二维码 180 秒过期 | 单手机流程易超时 | 已做倒计时、一键进 B 站确认、保存相册、回前台补轮询 |
| 预览偏差 | 编辑效果与实机不符 | 五项对照 + 设计令牌 |
| 预览播放限制 | 仅 360P、DASH-only/番剧/直播不可播 | 明确提示；提供浏览器打开；后续接 DASH/高清晰度 |

---

## 15. 下一步

1. **管理器完整性**：校验面板、批量属性。
2. **预览播放**：480P/720P、DASH-only 稿件、番剧/直播。
3. **播放器体验**：清晰度切换、进度记忆、弹幕、backupUrl 回退。
4. **外置配置**：外置 `.bilicfg`、远程 URL 更新与回滚。
5. **真机回归**：登录后高清晰度、连播、弱网。
