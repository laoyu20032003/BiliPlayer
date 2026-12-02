# 小破站书架 · 评书（story）

> BiliPlayer × BiliManager 的 **评书** 播放库（flavor：`story`，applicationId 后缀 `.story`）。

## 用途

集中整理 B 站上的**评书**内容，按艺人分门别类，打包进手机 App 离线浏览、顺序播放。

- 单田芳、刘兰芳、田连元、连丽茹、袁阔成、郭德纲、王玥波等传统评书艺人；
- 评书多为长篇多集，库里用「视频组」表示一部书（一个目录 = 一部书，点开再展开各集），所以**目录多、条目少**是正常现象。

## 数据

| 项 | 说明 |
| --- | --- |
| 配置 | [`config.json`](config.json)（BiliManager 编辑器生成/维护） |
| 封面 | `covers/`（内容寻址 `cover-<hash>.jpg`） |
| 映射 | `cover-map.md`（目录 → 封面文件） |
| 打包 | `build.ps1`（`cd libraries\story` 后 `.\build.ps1`） |

### 目录结构（一级）

- 单田芳、刘兰芳、田连元、连丽茹、袁阔成、郭德纲、王玥波
- 综合评书

## 统计

- 目录 383 个，条目 16 个（评书以「视频组」为主，故条目数少）

## 截图

![评书库](images/story.jpg)
