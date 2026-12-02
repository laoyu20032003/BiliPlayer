# 绳结知识库（knots）

> BiliPlayer × BiliManager 的 **绳结** 播放库（flavor：`knots`，applicationId 后缀 `.knots`）。

## 用途

一套**离线可用的 3D 绳结知识库**：每个绳结有演示视频（本地 mp4，不依赖 B 站），按「任务场景」「速查手册」「结型」三维度组织，适合户外、救援、手作等场景随时查阅。

## 数据

| 项 | 说明 |
| --- | --- |
| 配置 | [`config.json`](config.json)（BiliManager 编辑器生成/维护） |
| 封面 | `covers/`（图标 + 绳结图，内容寻址） |
| 本地视频 | `assets/`（246 个绳结演示 mp4，打包进 APK 离线播放） |
| 映射 | `cover-map.md`（图标）、`knots-cover-map.md`（绳结图）、`chinese-knots-cover-map.md`、`pankou-cover-map.md` |
| 工具 | `tools/`（封面转换 / 图标生成 / 本地视频导入等，见 [`tools`](tools/)） |
| 打包 | `build.ps1`（`cd libraries\knots` 后 `.\build.ps1`） |

### 目录结构（一级）

- **任务**：按应用场景（钓鱼、户外露营、攀岩登山、航海船艇、救援安全、日常生活、手作首饰、绳索护理、农牧、物流运输、医疗）
- **速查手册**：必备绳结、户外、水上、救援、职业·生活、中国用途
- **结型**：套结 / 环状结 / 连接结 / 绳尾结 / 绳端结 / 捆缚结 / 编结 / 垫结 / 多圈结 / 盘绳结 / 绞接 / 特殊绳结 / 中国结 / 盘扣

## 统计

- 目录 1141 个，条目 1544 个；本地演示视频 246 个

## 截图

![绳结知识库](images/knots.jpg)
