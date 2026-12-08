# 小破站书架 · 字源（chineseetymology）

> BiliPlayer × BiliManager 的 **字源** 播放库（flavor：`chineseetymology`，applicationId 后缀 `.chineseetymology`，App 显示名「汉字字源」，主色 `#FB7299`）。

## 用途

围绕**汉字是怎么来的**组织 B 站内容：纪录片、大学公开课、汉字发展史、说文解字、字表长课、识字动画与查字工具。

## 数据

| 项 | 说明 |
| --- | --- |
| 配置 | [`config.json`](config.json)（BiliManager 编辑器生成/维护） |
| 封面 | `covers/`（内容寻址 `cover-<hash>.jpg`） |
| 工具 | `tools/`（`gen_launcher_icon.py`） |
| 打包 | `build.ps1`（`cd libraries\chineseetymology` 后 `.\build.ps1`） |

### 目录结构（一级）

- **纪录片** — 央视与机构拍的汉字通史纪录片
- **大学公开课** — 万献初、王宁、武汉大学 77 讲等《说文解字》系统课
- **汉字发展史** — 从甲骨文到楷书：文字学、中国文字发展史、甲骨文破译
- **说文解字** — 《说文解字》原典与解读：540 部首、十卷逐卷讲解、全集
- **汉字研究** — 逐字精讲：3000 字表长课、汉字叔叔的部首 / 简化字 / 形近字专题
- **轻松学习** — 识字动画、短片、故事，以及查字工具与字源网站

## 统计

- 目录 55 个，条目 112 个

## 截图

| 主页 | 公开课 |
| --- | --- |
| ![主页](images/etymology-main.jpg) | ![公开课](images/etymology-opencourse.jpg) |
