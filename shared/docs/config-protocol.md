# BiliPlayer 配置协议 v1.0（目录树模型）

| 项目 | 内容 |
| --- | --- |
| 状态 | 已冻结，M1 按此实现 |
| 适用端 | BiliPlayer（Android / Flutter）、BiliManager（Windows / PyQt6） |
| 机器可读规范 | [`shared/schema/bilicfg-1.0.schema.json`](../schema/bilicfg-1.0.schema.json) |
| 契约用例 | [`shared/fixtures/cases.json`](../fixtures/cases.json) |
| 参考实现 | [`shared/tools/validate_config.py`](../tools/validate_config.py) |
| 基础规范 | JSON Schema 2020-12、RFC 3339、UTF-8 |

本文是**规范性文档**。两端实现冲突时，以「契约用例 > JSON Schema > 本文」为优先级裁决。

---

## 1. 模型

播放内容是一棵**多级目录树**：

```text
播放库（root album）
├── 科技（album）
│   ├── 编程（album）
│   │   ├── 视频 A（playItem，叶子）
│   │   └── 视频 B
│   └── 硬件（album）
│       └── 视频 C
├── 音乐现场（album）
│   └── 视频 D
└── 置顶：使用说明（playItem，直接挂在根）
```

- **树枝** = `album`：目录名、封面、简介，可嵌套。
- **树叶** = `playItem`：可播放条目，目前支持 `video`（BV/av 或本地 `localVideo`）、`bangumi`（epId）、`live`（roomId）。
- 编辑器只编辑这棵树；播放器只做两件事：**浏览树**、**按顺序遍历叶子播放**。

设计原则：

1. **声明式**：只有数据，没有脚本、表达式或条件逻辑。
2. **全局稳定 ID**：album 与 item 共用一个 ID 命名空间，进度、收藏、深链都靠它。
3. **可离线**：封面可打包进配置包；断网时目录结构仍完整可浏览。
4. **宽容读取、严格写入**：编辑器保存/导出前严格校验；播放器跳过未知字段，不崩溃。
5. **两端同构**：同一份 schema、同一批 fixtures、同一组错误码。

---

## 2. 配置包（`.bilicfg`）

```text
my-library.bilicfg
├── manifest.json
├── config.json
└── assets/
    ├── cover-0a1b2c3d.jpg
    └── logo-7f3a1c02.png
```

### 2.1 manifest.json

```json
{
  "format": "bilicfg",
  "formatVersion": 1,
  "schemaVersion": "1.0",
  "configFile": "config.json",
  "bundleVersion": "0.1.0",
  "createdAt": "2026-11-11T07:30:00Z",
  "createdBy": "BiliManager 0.1.0",
  "files": [
    { "path": "config.json", "bytes": 1834, "sha256": "9f2c…" },
    { "path": "assets/cover-0a1b2c3d.jpg", "bytes": 51200, "sha256": "1ab3…" }
  ]
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `format` | 是 | 固定 `"bilicfg"` |
| `formatVersion` | 是 | 包格式版本，当前 `1` |
| `schemaVersion` | 是 | 与 `config.json` 一致 |
| `configFile` | 是 | 主配置路径，必须在包根 |
| `bundleVersion` | 是 | 内容版本（semver），更新比较用 |
| `createdAt` | 是 | RFC 3339，UTC |
| `createdBy` | 否 | 生成器与版本 |
| `files` | 是 | 包内全部文件（不含 manifest）的路径、字节数、sha256 |

约束：文件数 ≤ 500；解压后 ≤ 50 MB；单资源 ≤ 8 MB；路径禁止 `..`、绝对路径、反斜杠；不允许可执行文件。播放器必须逐文件校验 `sha256` 与 `bytes`。

编辑器只打包被配置引用的 `asset://` 文件；`libraries/<flavor>/covers/` 下的冗余图片不会进入配置包，可在编辑器里用「清理未使用封面」删除。

### 2.2 资源引用

```json
{ "cover": "asset://assets/music/cover-0a1b2c3d.jpg" }
```

- 仅允许 `https://` 或 `asset://assets/<flavor>/…`；禁止 `http://`、`file://`、`data:`。
- `asset://` 路径形如 `asset://assets/<flavor>/<kind>-<hash>.<ext>`：`<flavor>` 是 flavor 名（源码对应 `libraries/<flavor>/covers/`），不含 `..`，且文件真实存在于包内。
- 编辑器导入图片时按内容寻址命名 `<kind>-<sha1[0:8]>.<ext>`，同哈希去重，长边压到 ≤ 2560px。

---

## 3. 顶层结构

```json
{
  "schemaVersion": "1.0",
  "meta": {},
  "branding": {},
  "library": { "root": {} },
  "playback": {},
  "player": {},
  "features": {}
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `schemaVersion` | 是 | `1.x`，见 §8 |
| `meta` | 是 | 标识、名称、版本、时间戳 |
| `branding` | 否 | App 名、主题色、圆角、字号缩放 |
| `library` | 是 | 播放库，`root` 为根专辑 |
| `playback` | 否 | 播放顺序与循环策略 |
| `player` | 否 | 清晰度、弹幕、手势默认值 |
| `features` | 否 | 功能开关 |

对象允许 `x-` 前缀扩展字段（`^x-[A-Za-z0-9_-]+$`），播放器忽略、编辑器原样保留。

### 3.1 meta

| 字段 | 必填 | 约束 |
| --- | --- | --- |
| `id` | 是 | ID 格式 |
| `name` | 是 | 1–64 字 |
| `version` | 是 | semver |
| `updatedAt` | 是 | RFC 3339 |
| `createdAt` | 否 | RFC 3339 |
| `description` | 否 | ≤ 500 字 |
| `author` | 否 | ≤ 64 字 |
| `minPlayerVersion` | 否 | semver |
| `locale` | 否 | 默认 `zh-CN` |
| `homepage` | 否 | https |

### 3.2 branding

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `appName` | `BiliPlayer` | 首页标题，≤ 20 字 |
| `logo` / `splashImage` | — | 资源引用 |
| `splashDurationMs` | 800 | 0–5000 |
| `accentColor` | `#FB7299` | `#RRGGBB` / `#AARRGGBB` |
| `backgroundColor` | `#121212` | 主题底色 |
| `themeMode` | `dark` | `dark` / `light` / `system` |
| `cornerRadius` | 12 | 0–28 |
| `fontScale` | 1.0 | 0.85–1.3 |
| `showBilibiliBranding` | true | 展示内容来源声明 |

---

## 4. library：树

### 4.1 album

```json
{
  "id": "alb_tech",
  "title": "科技",
  "displayName": "我的科技目录",
  "description": "编程、硬件与数码",
  "cover": "asset://assets/music/cover-0a1b2c3d.jpg",
  "albums": [],
  "items": []
}
```

| 字段 | 必填 | 约束 |
| --- | --- | --- |
| `id` | 是 | ID 格式，全局唯一 |
| `title` | 是 | 1–40 字；来源标题（远程/本地） |
| `displayName` | 否 | 1–60 字；本地显示名，非空时覆盖 `title` |
| `description` | 否 | ≤ 300 字 |
| `cover` | 否 | 资源引用；建议 16:9。目录封面由编辑器设置，root 不使用 |
| `source` | 否 | 合集来源；`kind=collection` 时可刷新，见 §4.2 |
| `link` | 否 | 连接（快捷方式）：`{"target": "<节点 id>"}`；带 link 的目录点击后跳转到目标节点（单层，不递归），不再展示自身内容 |
| `albums` | 否 | 子专辑，≤ 500 个 |
| `items` | 否 | 视频条目，≤ 500 个 |

`albums` 与 `items` 可以同时存在、也可以为空。空目录合法，编辑器以 `W_EMPTY_ALBUM` 提醒。

连接（`link`）语义：

- `link.target` 指向任意目录节点（普通目录 / 合集 / 视频组）的 `id`；
- 连接目录自身 `albums`/`items` 为空（它就是纯跳转）；
- 客户端**只跳一层**：若 target 也是连接，不再继续跳；target 不存在时提示「目标不存在」（校验报 `E_BAD_LINK`）。

### 4.2 来源（source）

带 `source` 的目录表示「内容懒加载」的节点，`kind` 有两种：`collection`（频道合集 / 视频列表）与 `videoGroup`（多 P 视频组）。

#### collection（频道合集 / 视频列表）

```json
{
  "id": "alb_col_1315379",
  "title": "童丽歌曲合集",
  "source": {
    "kind": "collection",
    "mid": 385339128,
    "seasonId": 1315379,
    "title": "童丽歌曲合集",
    "url": "https://space.bilibili.com/385339128/channel/collectiondetail?sid=1315379",
    "updatedAt": "2026-11-11T08:00:00Z"
  },
  "items": []
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `kind` | 是 | `collection` |
| `mid` | 是 | UP 主 ID |
| `seasonId` | 二选一 | 合集 ID（频道合集，`type=season`） |
| `seriesId` | 二选一 | 系列 ID（视频列表，`type=series`） |
| `title` | 否 | 合集标题快照 |
| `url` | 否 | 来源链接（https） |
| `updatedAt` | 否 | 最近一次刷新时间 |

#### videoGroup（多 P 视频组）

```json
{
  "id": "alb_grp_xxx",
  "title": "主标题",
  "source": {
    "kind": "videoGroup",
    "bvid": "BV1xx411c7mD",
    "title": "主标题",
    "pages": 45,
    "updatedAt": "2026-11-13T08:00:00Z"
  },
  "items": []
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `kind` | 是 | `videoGroup` |
| `bvid` | 是 | 视频 bvid |
| `pages` | 否 | 分 P 总数（用于显示「N 分P」） |
| `title` | 否 | 主标题快照 |
| `updatedAt` | 否 | 最近一次刷新时间 |

- `items` 保持为空（内容**不展开进配置**）；打开时按 `source` 从 B 站动态拉取：`collection` 用 `seasons_archives_list`，`videoGroup` 用 `view.pages`。
- 编辑器「刷新合集 / 刷新视频组」只更新 `source.title/cover/updatedAt/pages` 等元信息，不写回内容。
- 合集/视频组内容不落盘到配置，因此也不存在“手工添加条目被刷新覆盖”的问题。

### 4.3 playItem

```json
{
  "id": "vid_flutter_01",
  "kind": "video",
  "title": "Flutter 布局从入门到精通",
  "displayName": "布局教程",
  "cover": "https://i0.hdslb.com/bfs/archive/xxx.jpg",
  "localVideo": "layout.mp4",
  "durationSeconds": 1832,
  "bvid": "BV1xx411c7mD",
  "cid": 123456789,
  "upName": "示例 UP",
  "upMid": 946974,
  "publishedAt": "2026-10-01T12:00:00Z",
  "addedAt": "2026-11-02T08:00:00Z"
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `id` | 是 | 全局唯一 |
| `kind` | 是 | `video` / `bangumi` / `live` |
| `title` | 是 | 1–120 字；B 站标题 |
| `displayName` | 否 | 1–60 字；本地显示名，非空时覆盖 `title` |
| `target` | 是 | `video` 需 `bvid` / `aid` / `localVideo` 之一；`bangumi` 需 `epId`；`live` 需 `roomId` |
| `cover` | 否 | 资源引用；视频封面由 B 站接口自动写入，不要求手工提供 |
| `localVideo` | 否 | 本地视频文件名（`.mp4`），打进 APK 后离线播放；存在时优先播放本地、不再请求 B 站 |
| `durationSeconds` | 否 | 0–86400 |
| `cid` | 否 | 分 P 的 cid；缺省取第一 P |
| `seasonId` | 否 | 番剧季 ID |
| `upName` / `upMid` | 否 | UP 主信息 |
| `publishedAt` / `addedAt` | 否 | RFC 3339 |

播放器取流时：`video` 用 `bvid/aid + cid`（或直接播 `localVideo` 的本地文件），`bangumi` 用 `epId`，`live` 用 `roomId`。

### 多 P 视频的三种表示

| 表示 | 节点 | 字段 | 含义 |
| --- | --- | --- | --- |
| 单 P 视频 | playItem | `bvid + cid` | 绑定到具体某一 P，直接播放 |
| 展开的某个分 P | playItem | `bvid + cid + x-page` | 「添加全部分 P」产生的 N 条之一，`x-page` 为该 P 序号 |
| 视频组 | album | `source.kind=videoGroup`（`bvid + pages`） | 一条目录代表整个多 P 视频，`pages` 为分 P 数；打开后按 `view.pages` 懒加载展开 |

- `x-page`：playItem 的扩展字段，整数，分 P 序号（>1 时写入）。
- 视频组是**目录节点**（album），不是条目；见 §4.2 的 `videoGroup`。

`displayName` 用于本地改名：非空时播放器、编辑器树、预览都优先显示它，原始 `title` 保留不丢。
视频与合集目录的 `title/description/cover` 属于 B 站远程属性，编辑器只读；普通目录仍可编辑。

### 4.4 ID 规则

- 格式：`^[a-z][a-z0-9_-]{0,63}$`。
- album 与 item 共用命名空间，**整棵树内唯一**。
- 编辑器生成：`alb_<6 hex>`、`vid_<8 hex>`；创建后不再改变，删除后不复用。
- 根专辑 ID 固定为 `root`，不可删除。

### 4.5 结构上限

| 限制 | 值 | 错误码 |
| --- | --- | --- |
| 最大深度（根 = 1） | 6 | `E_TOO_DEEP` |
| 节点总数（album + item） | 6000 | `E_TOO_MANY_NODES` |
| 单专辑子目录 | 500 | Schema |
| 单专辑条目 | 500 | Schema |

---

## 5. playback：遍历顺序

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `order` | `depthFirst` | `depthFirst` / `breadthFirst` |
| `repeat` | `off` | `off` / `all` / `one` |
| `shuffle` | false | 是否打乱队列 |
| `autoPlayNext` | true | 播完自动下一个 |
| `resume` | true | 记住并恢复进度 |
| `backgroundAudio` | false | 允许熄屏/切后台继续播放音频；默认 false，播放时保持屏幕常亮 |

**depthFirst**（默认）：先播当前专辑的 `items`，再按 `albums` 数组顺序递归进入每个子专辑。

**breadthFirst**：先播当前专辑的 `items`，再按层遍历：所有子专辑的 `items` → 所有孙专辑的 `items` → …

示例（对应 `full-tree.json`）：

```text
root.items              → 置顶：使用说明
alb_tech → alb_programming → alb_flutter.items → Flutter 01, Flutter 02
         → alb_programming → alb_algorithm.items → 算法 01
         → alb_hardware.items → 硬件 01
alb_music.items         → 音乐 01
```

`shuffle=true` 时先按上述顺序展开，再以固定种子洗牌（同一次会话内可复现）。

---

## 6. player / features

### 6.1 player

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `qualityPreference` | `highest` | `highest` 自动取最高可用；`fixed` 用 `defaultQuality` |
| `defaultQuality` | 80 | qn：16=360P、32=480P、64=720P、74=720P60、80=1080P、112=1080P+、116=1080P60、120=4K、125=HDR、126=杜比、127=8K |
| `autoplay` | true | 进入播放页自动播放 |
| `seekStepSeconds` | 10 | 5–30 |
| `longPressSpeed` | 2.0 | 1.5–3.0 |
| `screenOrientation` | `auto` | `auto` / `portrait` / `landscape` |
| `gestures.*` | true | 亮度 / 音量 / 双击快进 |
| `danmaku.enabled` | true | 弹幕总开关 |
| `danmaku.opacity` | 0.85 | 0.1–1.0 |
| `danmaku.fontScale` | 1.0 | 0.5–2.0 |
| `danmaku.speed` | 1.0 | 0.5–2.0 |
| `danmaku.displayArea` | 0.5 | 0.25–1.0 |
| `danmaku.types` | 全部 | `scroll` / `top` / `bottom` |
| `danmaku.blockKeywords` | [] | ≤ 200 条，每条 ≤ 20 字 |

清晰度不可用时按"就低不就高"回退，并告知用户实际清晰度。

### 6.2 features

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `librarySearch` | true | 目录内搜索 |
| `history` | true | 播放历史 |
| `breadcrumb` | true | 显示路径 |
| `showUpName` | true | 条目显示 UP 主 |
| `showDuration` | true | 条目显示时长 |

---

## 7. 语义规则与错误码

结构错误由 JSON Schema 给出（`E_SCHEMA`）；通过后执行语义校验：

| 错误码 | 检查 | 处理 |
| --- | --- | --- |
| `E_SCHEMA` | Schema 校验失败 | 编辑器定位字段；播放器拒绝加载 |
| `E_DUP_NODE_ID` | album/item 的 `id` 全树唯一 | 阻止导出 |
| `E_TOO_DEEP` | 深度 ≤ 6 | 阻止导出 |
| `E_TOO_MANY_NODES` | 节点总数 ≤ 6000 | 阻止导出 |
| `E_MISSING_ASSET` | `asset://` 文件存在且不越界 | 阻止导出 |

编辑器警告（不阻断保存）：

| 代码 | 说明 |
| --- | --- |
| `W_EMPTY_ALBUM` | 目录既无子目录也无条目 |
| `W_LARGE_ASSET` | 单图 > 2 MB 或长边 > 2560px |
| `W_LONG_TITLE` | 标题接近长度上限，建议缩短 |

---

## 8. 版本与兼容

`schemaVersion = MAJOR.MINOR`。

| 变更 | 版本位 | 兼容策略 |
| --- | --- | --- |
| 新增可选字段 / 新 kind / 新枚举值 | MINOR+1 | 旧播放器忽略未知字段，跳过未知 kind |
| 删除/重命名字段、改变语义 | MAJOR+1 | 旧播放器拒绝加载，提示升级 |
| 文案、示例 | 不变 | — |

播放器：

1. MAJOR 不匹配 → 拒绝加载，回退上一可用配置或内置配置。
2. MINOR 更高 → 宽容解析：忽略未知字段，未知 `kind` 跳过并在诊断中记录。
3. MINOR 更低 → 按默认值补齐。

编辑器：只保存当前 `1.x`；导入更高 MAJOR 时只读，提示升级 BiliManager。

---

## 9. 校验与契约测试

```powershell
py -3.12 shared/tools/validate_config.py shared/fixtures/valid/full-tree.json
py -3.12 shared/tools/validate_config.py --cases
py -3.12 shared/tools/validate_config.py config.json --bundle-root path/to/bundle
```

- 契约用例：[`shared/fixtures/cases.json`](../fixtures/cases.json)，当前 8 条（2 有效 + 6 无效）。
- Flutter：`BiliPlayer/test/contract_test.dart` 用同一批 fixtures 驱动 Dart 解析器与语义校验。
- Python：`BiliManager/tests/test_contract.py` 直接复用 `validate_config.py`。
- 新增规则时**先加 fixture 与 case，再改两端代码**。

---

## 10. 编辑器写入规范（BiliManager）

1. UTF-8 无 BOM、LF、末尾一个换行；2 空格缩进。
2. 顶层键顺序：`schemaVersion, meta, branding, library, playback, player, features`，`x-` 最后。
3. 数组保持用户顺序，不排序。
4. 空数组写 `[]`，空对象写 `{}`，不写 `null`。
5. 时间统一 UTC、`Z`、秒级。
6. 颜色统一大写十六进制。
7. 原子保存：`config.json.tmp` → rename；保存时刷新 `meta.updatedAt`。
8. 保存前校验结构；导出前校验结构 + 语义 + 资源存在性（有 error 则阻断）。
9. 删除节点前确认；根目录不可删除。

---

## 11. 播放器解析规范（BiliPlayer）

1. 启动加载内置 `assets/default.bilicfg`（校验 manifest 与 sha256）；失败回退 `assets/config.json`；远端更新在 M4。
2. 解析失败不白屏：回退内置配置，并展示可诊断的错误。
3. 先渲染目录骨架，封面按需加载；离线时展示本地封面或占位。
4. 遍历顺序严格按 `playback.order`；播放队列在进入目录时一次性展开。
5. 面包屑来自根到当前专辑的路径；根目录不显示。
6. 深链规划：`biliplayer://album/<id>`、`biliplayer://video/<bvid>`（M4）。
7. 未知 `kind` 的条目：显示为"不支持的条目"，不参与播放队列。
8. 数据缓存与播放进度用节点 `id` 作键，保证重命名目录不影响进度。

---

## 12. 分发与更新（M4）

| 来源 | 说明 |
| --- | --- |
| 内置 | APK 内 `assets/config.json`，永远可用 |
| 远端 | `latest.json`（版本、sha256、size）+ `latest.bilicfg`，ETag 协商 |

流程：`GET latest.json` → 304 结束 / 200 校验 sha256 → 下载临时文件 → 校验 manifest → 解压到 `configs/<version>-<hash8>/` → 解析校验 → 原子切换 `current` → 保留最近 2 个版本。任一步失败保留当前版本。

---

## 13. 安全边界

- 配置不可执行：无脚本、表达式、条件逻辑。
- 仅 https；`asset://` 只读包内路径并做穿越检查。
- 包内文件类型白名单：`json/jpg/jpeg/png/webp/gif`。
- 凭据不进配置包：登录 Cookie 只存 Android Keystore / Windows DPAPI。
- 播放器只读 B 站接口，不实现下载、投稿、付费绕过。

---

## 14. 示例

- 最小配置：[`shared/fixtures/valid/minimal.json`](../fixtures/valid/minimal.json)
- 全量树（三级目录 + 根级视频）：[`shared/fixtures/valid/full-tree.json`](../fixtures/valid/full-tree.json)
- 内置示例：[`BiliPlayer/assets/config.json`](../../BiliPlayer/assets/config.json)
- 编辑器示例：[`BiliManager/samples/demo.json`](../../BiliManager/samples/demo.json)

### 14.1 最小可用配置

```json
{
  "schemaVersion": "1.0",
  "meta": { "id": "demo", "name": "演示", "version": "0.1.0", "updatedAt": "2026-11-11T07:30:00Z" },
  "library": {
    "root": {
      "id": "root",
      "title": "播放库",
      "albums": [
        {
          "id": "alb_demo",
          "title": "示例目录",
          "items": [
            { "id": "vid_demo", "kind": "video", "title": "示例视频", "bvid": "BV1xx411c7mD" }
          ]
        }
      ]
    }
  }
}
```

---

## 15. 待办（M2 前）

- [ ] `manifest.json` 的 JSON Schema（当前为规范性文字描述）
- [ ] `bangumi` / `live` 的编辑器录入与真实取流验证
- [ ] 封面下载并入包的流程与去重策略
- [ ] 播放进度键（`id` vs `bvid+cid`）最终确认
- [ ] 远端包签名（可选，防篡改）
