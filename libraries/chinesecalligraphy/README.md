# 小破站书架 · 书法（chinesecalligraphy）

> BiliPlayer × BiliManager 的 **书法** 播放库（flavor：`chinesecalligraphy`，applicationId 后缀 `.chinesecalligraphy`，App 显示名「中国书法」，主色 `#FB7299`）。

## 用途

按 **教程 / 历史 / 书体 / 硬笔 / 书法家 / 法帖** 组织 B 站书法内容：从零基础入门到历代名碑名帖，从秦代李斯到近现代书法家。

## 数据

| 项 | 说明 |
| --- | --- |
| 配置 | [`config.json`](config.json)（BiliManager 编辑器生成/维护） |
| 封面 | `covers/`（内容寻址 `cover-<hash>.jpg`，书法家封面来自百度百科肖像） |
| 工具 | `tools/`（`fetch_calligrapher_covers.py`、`gen_launcher_icon.py`） |
| 打包 | `build.ps1`（`cd libraries\chinesecalligraphy` 后 `.\build.ps1`） |

### 目录结构（一级）

- **书法教程** — 北大 / 黄简等系统课，以及隶书、楷书、行书、草书等入门教程
- **书法历史** — 纪录片、书法史、中国书法大会
- **书体练习** — 按甲骨文、金文、篆书、隶书、草书、楷书、行书、宋体等分体练习
- **硬笔书法** — 田英章、荆霄鹏等硬笔楷书 / 行书教程
- **书法家** — 从李斯到田英章的 70 位历代书法家（含生平简介 + 代表作）
- **法帖** — 名碑（先秦 / 汉 / 魏晋 / 隋唐）+ 名帖（魏晋 / 隋唐 / 五代宋 / 元明清 / 丛帖）

## 统计

- 目录 761 个，条目 1724 个

## 抓取书法家封面

补书法家封面用 [`tools/fetch_calligrapher_covers.py`](tools/fetch_calligrapher_covers.py)（在 `BiliManager` 目录下执行）：

```powershell
# 先预览（不下载）
py -3.12 ..\libraries\chinesecalligraphy\tools\fetch_calligrapher_covers.py --dry-run

# 正式抓取（跳过已有封面的）
py -3.12 ..\libraries\chinesecalligraphy\tools\fetch_calligrapher_covers.py
```

脚本从百度百科抓历代书法家肖像：**古人用历代肖像画 / 插图（不用影视剧照），近现代用真实照片**，下载 → 导入 `covers/` → 写回 `config.json` 的封面引用。

## 截图

| 主页 | 书法家 | 法帖 |
| --- | --- | --- |
| ![主页](images/calligraphy-1.jpg) | ![书法家](images/calligraphy-2.jpg) | ![法帖](images/calligraphy-3.jpg) |
