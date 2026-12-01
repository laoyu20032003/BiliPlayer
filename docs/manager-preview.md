# BiliManager 三列预览与播放

## 1. 布局

```text
┌────────────────────────────────────────────────────────────────────┐
│ 工具栏：新建 打开 保存 | 撤销 重做 | 上移 下移 | 校验 导出           │
├──────────────────┬──────────────────────────────┬──────────────────┤
│ 播放库结构        │ 预览（手机/平板/电视）        │ 属性（固定 400px）│
│  QTree           │  目录 / 合集分集 / 视频播放    │  ID/标题/名称…    │
│                  │                              │  合集内容列表     │
├──────────────────┴──────────────────────────────┴──────────────────┤
│ 日志                                                                │
└────────────────────────────────────────────────────────────────────┘
```

- 左树与中列预览在同一个 `QSplitter` 里，可拖拽调整宽度。
- 右列属性区 `setFixedWidth(400)`，不参与 splitter。
- 属性区只保留表单与合集内容列表；封面预览图已移除。

### 1.1 设备模式

预览顶部有设备下拉框（手机 / 平板 / 电视），切换预览框尺寸与布局（按原比例缩小）：

| 模式 | 比例 | 预览尺寸 | 布局 |
| --- | --- | --- | --- |
| 手机 | 竖屏 | 380px | 单列行（封面左 + 文字右） |
| 平板 | 2200:1440（55:36） | 825×540 | 每行 3 个横向卡 |
| 电视 | 16:9 | 832×468 | 每行 3 个横向卡 |

- 横向卡 = 左封面 + 右文字（与手机行式布局一致，全端统一）。
- 平板/电视已横屏，无全屏按钮；只有手机竖屏有全屏（切横屏）。

## 2. 选中联动

| 树上选中 | 预览模式 | 内容 |
| --- | --- | --- |
| 普通目录 | `directory` | 单列行 / 横向卡片网格（手机单列，平板/电视每行 3 个横向卡） |
| 合集目录 | `collection` | 单列分集行 / 横向卡片网格（同上） |
| 单个视频 | `player` | 加载播放器并开始播放 |
| 空/未选 | `empty` | 未选择 |

### 2.1 单列行（手机）与横向卡片（平板/电视）

- 手机：每行左侧 96×54 封面，右侧三行：标题、简介/UP、时长/数量。
- 平板/电视：每行 3 个**横向卡片**（左封面 72×50 + 右标题/元信息），沿用「封面左 + 文字右」布局。
- 目录行带“N 个视频”角标；视频行带时长角标。
- 行内控件对鼠标透明，点击仍交给 `QListWidget`，保持选择态与点击行为。
- 所有 QLabel 先设父再加布局/`setVisible`：无父 QLabel 先显示会短暂成为顶层窗口，造成闪窗。

### 2.1.1 闪窗陷阱（务必遵守）

Qt 里“无父窗口 + 先显示”的控件会被当成**顶层窗口**，即使下一行马上 `setParent()`，也已经创建并闪过一个原生窗口。

错误示例：

```python
badge = QLabel(text)          # 无父
badge.setVisible(True)        # 成为顶层窗口 → 闪窗
badge.setParent(self.cover)   # 已经晚了
```

正确写法：

```python
badge = QLabel(text, self.cover)   # 先设父
badge.setVisible(True)             # 父窗口隐藏时不会显示
```

规则：

1. 构造控件时优先传 `parent`：`QLabel(text, parent)`、`QTextEdit(parent)`。
2. 需要 `setVisible(True)`/`show()` 的控件，调用前必须有父，或先 `addWidget` 进布局。
3. `QListWidget.setItemWidget` 的行控件本身可以暂时无父，但其内部子控件必须有父，且行控件不要在 `setItemWidget` 前 `show()`。
4. 新增列表行、卡片、属性块时，检查所有 label/text 子控件。

回归测试：`tests/test_ui_smoke.py::test_preview_rows_do_not_flash_top_level_windows`（构造 20 行，断言没有新增可见顶层窗口）。
- 列表与 APK 的竖屏单列布局一一对应。

### 2.2 播放器控制条

- 进度条：`QMediaPlayer.positionChanged/durationChanged` 驱动；拖动 `sliderMoved` 调 `setPosition`。
- 控制：播放/暂停、全屏、重载、浏览器打开。
- 全屏：预览外框从 380px 竖屏切到 520×340 横屏，隐藏标题/简介，保留视频与控制条；再次点击恢复。
- APK 端对应真横屏：`SystemChrome` 沉浸式；**竖屏视频切竖屏、横屏视频切横屏**，退出恢复竖屏。
- **本地视频**：条目带 `localVideo` 时直接播放 `libraries/<flavor>/assets/<文件>`（`QUrl.fromLocalFile`），不走 B 站代理。

- 预览中点击子目录：发出 `albumActivated`，主窗口选中对应树节点，预览随之切换。
- 预览中点击视频/分集：直接播放，并发出 `itemActivated`（当前仅用于日志/扩展）。
- 切换节点会停止上一段播放并释放本地代理。

## 3. 播放链路

```mermaid
flowchart LR
  A[选中视频] --> B[MainWindow]
  B -->|worker| C[BiliClient.fetch_mp4]
  C -->|WBI 签名 playurl fnval=1| D[B 站 API]
  D -->|durl MP4 360P| C
  C --> B
  B --> E[PreviewPane.start_playback]
  E --> F[StreamProxy 127.0.0.1]
  F -->|补 Referer/UA, 转发 Range| G[bilivideo CDN]
  E --> H[QMediaPlayer + QVideoWidget]
  H --> G
```

### 3.1 取流

- 使用 `player/wbi/playurl`，参数 `fnval=1&qn=32&fourk=0`，拿 `durl[0].url`。
- 返回 MP4（H.264 + AAC 同文件），实测 360P；登录 Cookie 会参与请求，但预览固定低清晰度以控制流量。
- 先取 `nav` 的 `wbi_img` 生成 WBI key；`nav` 未登录时 `code=-101`，但 `data.wbi_img` 仍可用。

### 3.2 本地代理

- B 站 CDN 对 MP4 请求校验 `Referer`；`QMediaPlayer` 不能自定义 Header。
- 播放时在 `127.0.0.1` 随机端口启动只读 `StreamProxy`，转发 `Range`、`Referer`、`User-Agent`。
- 播放结束/切换节点/关闭窗口时 `shutdown()`，释放线程与端口。

### 3.3 为什么不用 QtWebEngine

实测 QtWebEngine 能加载 `player.bilibili.com` iframe，但当前 Qt 构建不含 H.264 解码，页面提示“不支持 HTML5 播放器”。因此改为 QtMultimedia + 代理。

QtMultimedia 使用 FFmpeg 7.1.3 后端，实测：

```text
state: PlayingState
mediaStatus: BufferedMedia
position: 14.6s / 374s
codec: H.264 640x360 + AAC 48kHz
```

## 4. 限制

| 项 | 现状 |
| --- | --- |
| 清晰度 | 固定 360P（`qn=32`） |
| DASH-only 稿件 | 无 `durl` 时报“没有 MP4 直链”，可改用浏览器打开 |
| 番剧 / 直播 | 预览不解码；按钮可跳浏览器 |
| 弹幕 | 不渲染（iframe 方案已放弃） |
| 无界面/测试模式 | `QT_QPA_PLATFORM=offscreen` 时禁用播放，显示占位 |

## 5. 线程与生命周期

- 取流在 `QThreadPool` worker 中执行，结果通过 Qt 信号回到主线程；不会为每个视频创建 Python 进程。
- 如引入外部下载/转码，统一走 `bilimgr/proc.py`，避免弹控制台。
- `QMediaPlayer`/`QVideoWidget`/`StreamProxy` 都在主线程创建与销毁。
- 每次播放先 `stop` 旧 source 并 `proxy.stop()`，避免端口泄漏。
- 切换节点/目录时停止播放；关闭窗口时 `shutdown()`。
- `MainWindow.closeEvent` 与 `PreviewPane.closeEvent` 都会调用 `shutdown()`。

## 6. 测试

- offscreen 测试下 `player_enabled=False`/`images_enabled=False`，断言 `preview.mode`、单列行、控制条存在性，不创建多媒体对象、不发网络请求。
- `tests/test_proxy.py` 用本地 upstream 验证代理会转发 `Referer` 与 `Range`，并返回 206。
- 手动验证脚本可输出 `PlayingState / position / codec`；`QVideoWidget` 在部分截图工具里抓不到画面属正常（硬件叠层）。

## 7. 后续

1. 预览清晰度选择（480P/720P，需登录 Cookie）。
2. DASH-only 稿件：下载分段后本地拼接，或引入支持 DASH 的播放内核。
3. 番剧/直播预览。
4. 播放控制条：播放/暂停、进度、音量、倍速。
