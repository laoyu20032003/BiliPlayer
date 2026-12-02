# 小破站书架 · 音乐（music）

> BiliPlayer × BiliManager 的 **音乐** 播放库（flavor：`music`，applicationId 后缀 `.music`）。

## 用途

按**歌手**和**歌曲**组织 B 站音乐内容：传奇 / 内地 / 港台 / 古风 / 华裔 / 外国歌手，以及华语歌曲、外国歌曲、纯音乐等分类。

## 数据

| 项 | 说明 |
| --- | --- |
| 配置 | [`config.json`](config.json)（BiliManager 编辑器生成/维护） |
| 封面 | `covers/`（内容寻址 `cover-<hash>.jpg`） |
| 映射 | `cover-map.md`（目录 → 封面文件） |
| 打包 | `build.ps1`（`cd libraries\music` 后 `.\build.ps1`） |

### 目录结构（一级）

- 传奇歌手、内地歌手、港台歌手、古风歌手、华裔歌手、外国歌手
- 华语歌曲、外国歌曲、纯音乐

## 统计

- 目录 1774 个，条目 2648 个

## 抓取歌手封面

补封面用 [`fetch_cover.py`](../../BiliManager/tools/fetch_cover.py)（在 `BiliManager` 目录下执行）：

```powershell
# 单个歌手（默认网易云来源）
py -3.12 tools/fetch_cover.py --flavor music --name 蔡琴

# 指定来源 + 先预览
py -3.12 tools/fetch_cover.py --flavor music --name "Alicia Keys 艾丽西亚·凯斯" --source netease --dry-run
```

脚本会：搜 → 下载 → 导入 `covers/` → 把「歌手 → 封面文件」追加到 `cover-map.md`。它**不自动挂到目录**（歌手可能嵌套在任意层级），导入后在编辑器里手动设封面即可。

## 截图

| 主页 | 歌手 | 专辑 |
| --- | --- | --- |
| ![主页](images/music-main.jpg) | ![歌手](images/music-artists.jpg) | ![专辑](images/music-albums.jpg) |

![播放器](images/music-player.jpg)
