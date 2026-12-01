# 工具脚本说明

本文档说明 BiliManager 相关工具脚本的用法。所有脚本统一用 `py -3.12` 运行。

## 目录

| 位置 | 用途 |
| --- | --- |
| `BiliManager/tools/` | 通用工具（封面抓取/匹配/生成/打包），跨 flavor |
| `libraries/dance/tools/` | 舞蹈库专属的建库 / 爬取工具 |
| `libraries/knots/tools/` | 绳结库专属的封面转换 / 图标生成工具 |

> 通用脚本请在 `BiliManager/` 目录下执行；舞蹈库脚本请在 `libraries/dance/`、绳结库脚本请在 `libraries/knots/` 目录下执行（路径已在脚本内自动解析）。

---

## 一、通用工具（`BiliManager/tools/`）

### 1. `fetch_covers.py` — 批量抓取封面（按 flavor 自动选来源）

按 flavor 自动选择封面来源：

- `music` → 网易云歌手头像（歌手子目录）
- `story` 及其它 → 百度百科肖像（B 站封面兜底，第一级目录）

```powershell
cd BiliManager
# 抓 music 全部无封面歌手（网易云）
py -3.12 tools/fetch_covers.py --flavor music

# 只抓某个歌手
py -3.12 tools/fetch_covers.py --flavor story --only 单田芳

# 指定 json（flavor 从路径自动推断）+ 先预览
py -3.12 tools/fetch_covers.py --json libraries/story/config.json --dry-run --limit 5

# 强制覆盖来源（给 drama 用百科）
py -3.12 tools/fetch_covers.py --source baike --json libraries/drama/config.json
```

| 参数 | 说明 |
| --- | --- |
| `--flavor` / `--json` | 二选一；`--json` 时 flavor 从 `libraries/<flavor>/` 目录名推断 |
| `--source` | `netease` / `baike`，覆盖默认来源 |
| `--singer-dirs` | 网易云来源的歌手父目录（逗号分隔） |
| `--only` | 只处理某个目录名 |
| `--force` | 重新抓已有封面的目录 |
| `--dry-run` | 只打印 URL，不下载不写文件 |
| `--limit` | 最多处理 N 个 |
| `--delay` | 每个请求间隔秒数（默认 0.4） |

### 2. `fetch_cover.py` — 抓取单个歌手封面（不设目录）

给一个歌手名，搜 → 下载 → 导入到 `libraries/<flavor>/covers/`，并**追加**「歌手名 → 封面文件」到 `cover-map.md`。**不自动挂到目录**（歌手可能嵌套在任意层级，由你手动设封面）。

```powershell
py -3.12 tools/fetch_cover.py --flavor music --name 蔡琴
py -3.12 tools/fetch_cover.py --flavor music --name "Alicia Keys 艾丽西亚·凯斯" --source netease
py -3.12 tools/fetch_cover.py --flavor story --name 单田芳 --source baike --dry-run
```

| 参数 | 说明 |
| --- | --- |
| `--flavor` | flavor 名（music/story/drama/dance） |
| `--name` | 歌手名（原样字符串） |
| `--source` | `netease` / `baike`，覆盖默认来源 |
| `--dry-run` | 只搜不下载 |

输出示例：

```
蔡琴 -> cover-a6090caa.jpg（网易云）
引用：asset://assets/music/cover-a6090caa.jpg
已追加映射：libraries/music/cover-map.md
```

### 3. `match_covers.py` — 本地图片按「标题」匹配设为封面

给一堆本地图片，按「目录标题 = 图片路径」匹配到目录并设封面。

```powershell
# 单条：标题 + 图片路径
py -3.12 tools/match_covers.py --title 郭美美 --image "C:\...\郭美美.jpg"

# 批量：manifest 文件，每行「标题=图片路径」（# 开头为注释）
py -3.12 tools/match_covers.py --json libraries/drama/config.json --manifest covers.txt
```

`covers.txt` 示例：

```
京剧=C:\Users\ASUS\Downloads\京剧.png
越剧=C:\Users\ASUS\Downloads\越剧.png
```

| 参数 | 说明 |
| --- | --- |
| `--json` | 配置文件（默认 `libraries/music/config.json`） |
| `--title` + `--image` | 单条匹配 |
| `--manifest` | 批量清单文件 |

### 4. `gen_dir_covers.py` — 生成统一风格的目录封面

给第一级目录生成 16:9 渐变封面（无文字、色调统一），用于「还没有封面」时占位。

```powershell
py -3.12 tools/gen_dir_covers.py
py -3.12 tools/gen_dir_covers.py --json libraries/story/config.json
```

### 5. `copy_covers.py` — 打包时按需复制封面

只复制该 flavor 引用的封面到 Flutter 的 `assets/`，避免每个 APK 带全部封面。**通常由 `build.ps1` 自动调用**，一般不用手动跑。

```powershell
py -3.12 tools/copy_covers.py --config libraries/music/config.json --dest BiliPlayer/assets
```

### 6. `export_cover_map.py` — 重新生成封面映射表

从 config 全量扫描本地封面引用，重新生成 `libraries/<flavor>/cover-map.md`（目录路径 → 封面文件）。

```powershell
py -3.12 tools/export_cover_map.py                     # 默认 music,story
py -3.12 tools/export_cover_map.py --flavors music,story,drama
```

### 7. `copy_local_videos.py` — 打包时按需复制本地视频

只复制 config **引用到**的 `localVideo` mp4 到 Android `assets/videos/`（`asset:///videos/<文件>`），未引用的不打。**通常由 `build.ps1` 自动调用**。

```powershell
py -3.12 tools/copy_local_videos.py --config libraries/knots/config.json --dest BiliPlayer/android/app/src/main/assets/videos
```

| 参数 | 说明 |
| --- | --- |
| `--config` | `libraries/<flavor>/config.json` |
| `--dest` | Android assets 的 videos 目录 |

---

## 二、舞蹈库工具（`libraries/dance/tools/`）

以下脚本在 `libraries/dance/` 目录下执行。

### 8. `build_dance_library.py` — 建库（合集优先，初版）

按预设的分类树 + UP 主列表，拉合集并挂成可刷新目录。

```powershell
cd libraries\dance
py -3.12 tools/build_dance_library.py --dry-run   # 预览
py -3.12 tools/build_dance_library.py --build     # 生成 config.json
```

| 参数 | 说明 |
| --- | --- |
| `--build` | 写回 config.json（不加则只打印不写） |
| `--json` | 输出配置路径（默认 `libraries/dance/config.json`） |
| `--max-collections` | 每个 UP 主最多收 N 个合集（默认 8） |
| `--delay` | 请求间隔（默认 0.3） |

### 9. `crawl_dance_ups.py` — 雪球爬虫

种子 UP 主 → 合集 → 相关推荐 → 新 UP 主 → 循环累积。状态存在 `BiliManager/cache/dance_up_state.json`。

```powershell
cd libraries\dance
py -3.12 tools/crawl_dance_ups.py --max-ups 30 --delay 0.3
```

| 参数 | 说明 |
| --- | --- |
| `--max-ups` | 单次最多发现多少个 UP 主（默认 30） |
| `--delay` | 请求间隔（默认 0.3） |

### 10. `fill_from_links.py` — 链接「上溯」填充

给视频链接 / UP 主空间链接，上溯到对应合集并入库。**无命令行参数**：直接改脚本里的 `LINKS` 列表再运行。

```powershell
cd libraries\dance
# 先编辑 tools/fill_from_links.py 里的 LINKS 列表
py -3.12 tools/fill_from_links.py
```

### 11. `fill_dance_singles.py` — 补单视频 / 视频组

用 UP 主的单视频 / 多 P 视频组填充空分类。**无命令行参数**：直接改脚本里的 `FILL` 列表再运行。

```powershell
cd libraries\dance
# 先编辑 tools/fill_dance_singles.py 里的 FILL 列表
py -3.12 tools/fill_dance_singles.py
```

---

## 三、绳结库工具（`libraries/knots/tools/`）

以下脚本在 `libraries/knots/` 目录下执行。

### 12. `convert_knot_covers.py` — SVG 图标 → 两种色调封面

把 3D 绳结的 SVG 图标转成两种色调的封面（应用场景=浅蓝、结的类型=浅琥珀），导入 `covers/` 并映射到 config.json。SVG 里的白色会替换成深色 `ICON_COLOR` 保证对比度。

```powershell
cd libraries\knots
py -3.12 tools/convert_knot_covers.py
```

### 13. `import_knot_images.py` — 绳结 webp 图片 → covers

把单个绳结的 webp 图片导入 `covers/` 并生成 `knots-cover-map.md`（绳结名 → 封面文件）。

```powershell
cd libraries\knots
py -3.12 tools/import_knot_images.py
```

### 14. `gen_knots_launcher_icon.py` — 生成「结」启动图标

生成 Android 桌面启动图标（棕底白「结」字，各密度 mipmap）+ `app_name`。

```powershell
cd libraries\knots
py -3.12 tools/gen_knots_launcher_icon.py
```

### 15. `add_local_videos.py` — 给每个绳结目录挂一条「本地演示」

按 `knots_config.json` 的绳结英文 id，给每个匹配的绳结目录最前面插入一条 `localVideo` 条目（`本地演示`，指向 `assets/<id>.mp4`）。幂等：重复运行会跳过已有条目。

```powershell
cd libraries\knots
py -3.12 tools/add_local_videos.py
```

### 16. `expand_knot_covers.py` — 方形绳结图扩充成 16:9

把 `covers/` 里的方形图（1:1）左右用背景色填充成 16:9，替换原图并更新 `knots-cover-map.md`，避免圆角矩形显示时上下裁切。

```powershell
cd libraries\knots
py -3.12 tools/expand_knot_covers.py
```

### 17. `fix_knot_cover_refs.py` — 修复 config 里旧的绳结封面引用

封面扩充（16:9）后文件名变了，用它把 config.json 里绳结节点的旧 `cover` 引用更新成 `knots-cover-map.md` 里的新文件名。

```powershell
cd libraries\knots
py -3.12 tools/fix_knot_cover_refs.py
```

### 18. `normalize_knot_items.py` — 规范化播放条目字段

把程序生成的条目修正为 schema 合规：`kind: collection/videoGroup → video`、`id` 转小写、`cover: http:// → https://`、移除 `None` 字段。

```powershell
cd libraries\knots
py -3.12 tools/normalize_knot_items.py
```

### 19. `import_flat_covers.py` — 方形图 → 16:9 封面 + cover-map（通用）

把某素材目录里的方形图左右用背景色填充成 16:9，导入 `covers/` 并生成 `libraries/knots/<out>.md` 映射表。幂等。

```powershell
cd libraries\knots
py -3.12 tools/import_flat_covers.py --src "D:\Doubao\Knots\assets\pankou" --out pankou-cover-map.md
```

| 参数 | 说明 |
| --- | --- |
| `--src` | 素材目录（png/jpg/webp） |
| `--out` | cover-map 文件名，写到 `libraries/knots/` |

### 20. `import_chinese_knots.py` — 中国结方形图 → 16:9 封面

`import_flat_covers.py` 的中国结专用版（`--src chinese_knots` + `--out chinese-knots-cover-map.md`），等价于通用版，保留便于单独重跑。

```powershell
cd libraries\knots
py -3.12 tools/import_chinese_knots.py
```

---

## 通用注意事项

- 运行脚本前建议**先关编辑器**（pythonw）。`fetch_*` / `match_covers` / `gen_dir_covers` 会检测到 pythonw 运行并提示；否则编辑器后保存会覆盖脚本的修改。
- 封面导入统一走 `import_image`（内容寻址 `cover-<hash>.jpg` + 去重），导入到 `libraries/<flavor>/covers/`，引用形如 `asset://assets/<flavor>/cover-<hash>.jpg`。
- 各 flavor 目录里还有 `build.ps1`（`cd libraries\<flavor>` 后 `.\build.ps1` 打包 + 安装）和 `cover-map.md`（歌手 → 封面文件的映射）。
