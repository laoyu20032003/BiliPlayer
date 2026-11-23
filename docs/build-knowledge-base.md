# 主题播放库搭建方法（可复用）

把「搭一个 B 站主题库」抽象成固定流程。适用于**舞蹈 / 评书 / 相声 / 钓鱼 / 音乐** 等任何主题：搭好分类架构 → 运行爬虫滚雪球 → 人工筛选，产出 `Library.json`（合集优先，JSON 很小）。

> 本文以已完成的「舞蹈库」为实例，但方法本身与主题无关。

---

## 一、核心流程（五步）

```
① 定分类架构  →  ② 定内容模型  →  ③ 定关键词  →  ④ 爬虫滚雪球  →  ⑤ 人工筛选
```

---

## 二、① 分类架构

两层即可：**顶层分类 → 叶子分类**。内容直接挂在叶子目录下，不再细分「教学/演示/比赛」（用合集标题本身区分）。

例子：

| 主题 | 顶层 | 叶子 |
| --- | --- | --- |
| 舞蹈 | 双人舞、民族舞、街舞… | 国标·拉丁、藏族、锅庄… |
| 评书 | 单田芳、袁阔成、刘兰芳…（或按题材） | 历史、武侠、传奇… |
| 钓鱼 | 台钓、路亚、海钓、淡水… | 鲤鱼、翘嘴、黑坑… |

---

## 三、② 内容模型与收集优先级（防爆 JSON）

| 内容 | 模型 | 说明 |
| --- | --- | --- |
| 可刷新合集 | `album.source.kind=collection`（`mid`+`seasonId`） | 会持续更新；JSON 只存 source |
| 合集子项平铺 | 「从合集中添加多个子项」 | 第一层子项 → 视频组（不探测分P） |
| 多 P 视频 | `album.source.kind=videoGroup`（`bvid`+`pages`） | 1 条记录，点开懒加载分 P |
| 单视频 | `playItem`（`bvid`+`cid`） | 兜底 |

**优先级：合集 > 视频组 > 单视频** —— 尽量用前两者，JSON 才不爆。

---

## 四、③ 关键词 + 联想扩充

- 每类给 **3~4 个种子关键词**。
- 用 `search_suggest()` 拉 B 站搜索框**联想词**，把种子词扩到 60+ 个更精准的搜索词。

例如「锅庄舞」→「锅庄舞零基础教学 / 藏族锅庄舞 / 锅庄舞教学完整版…」。

---

## 五、④ 爬虫滚雪球（核心）

```
关键词(种子 + 联想)
   └─ search_videos ──> 发现 UP主
                          ├─ fetch_user_collections ──> 合集按标题关键词归类入库
                          └─ archive/related ──> 相关推荐带出「新 UP主」──> 回队列
```

- **两个扩张维度**：关键词扩张（联想词）+ UP主 扩张（相关推荐）。
- **状态持久化**：`visited` + `queue` 存到 state 文件，重复运行继续累积、越滚越多。
- **归类**：用「合集标题关键词 → 分类」的映射表（`CATEGORY_MAP`）自动挂目录。
- **去重**：按 `seasonId` / `bvid` 去重，不重复收。

---

## 六、⑤ 人工筛选

- 不确定的先放「待筛选」目录，之后人工定去留。
- 编辑器里「刷新合集」预览内容，删噪声（会员/搬运/不相关）、移动归类。
- 爬虫会误收（关键词太宽，如「新疆」误收「新疆手鼓」乐器教学），靠筛选兜底。

---

## 七、可复用组件

### BiliClient 方法（已实现，`bilimgr/bili/api.py`）

| 方法 | 用途 |
| --- | --- |
| `search_videos(keyword)` | 关键词搜索（WBI 签名） |
| `search_suggest(keyword)` | 搜索框联想词（扩充关键词） |
| `fetch_user_collections(mid)` | 拉某 UP主 的合集/系列列表 |
| `fetch_collection(mid, seasonId)` | 拉合集内容（平铺） |
| `fetch_collection_sections(mid, seasonId)` | 拉合集 tab 分组 |
| `fetch_related(bvid)` | 相关推荐（发现新 UP主） |
| `fetch_user_videos(mid)` | 拉某 UP主 的投稿（分页） |
| `video_info(bvid)` | 稿件信息（分 P / owner / cover） |

### 脚本

通用脚本（`BiliManager/tools/`）：

| 脚本 | 用途 |
| --- | --- |
| `fetch_covers.py` | 统一封面抓取：按 flavor 自动选来源（music→网易云，story/其它→百度百科+B站兜底） |
| `fetch_cover.py` | 抓取**单个**歌手封面（`--name`），只导入不设目录，并追加「歌手名→封面文件」映射到 cover-map.md |
| `match_covers.py` | 把本地图片按「目录标题」匹配设为封面（支持 `--manifest` 批量清单） |
| `copy_covers.py` | 只复制 JSON 引用的封面到打包目录（避免每个 APK 带全部封面） |
| `gen_dir_covers.py` | 生成统一风格的目录封面 |

舞蹈库专属脚本（`libraries/dance/tools/`）：

| 脚本 | 用途 |
| --- | --- |
| `build_dance_library.py` | 关键词 → UP主 → 合集 → 建库（初版） |
| `crawl_dance_ups.py` | 雪球爬虫（种子+联想+相关推荐+累积） |
| `fill_from_links.py` | 给链接「上溯」（视频 → UP主 合集） |
| `fill_dance_singles.py` | 补单视频 / 视频组（填空分类） |

### 如何适配新主题（改 4 处）

把 `libraries/dance/tools/crawl_dance_ups.py` 复制一份，只改这几个常量：

1. `LEAF_DIRS` —— 分类树（叶子路径，`/` 表示嵌套）；
2. `SEED_KEYWORDS` —— 每类的种子搜索词；
3. `CATEGORY_MAP` —— 「合集标题关键词 → 叶子目录」映射；
4. `DANCE_MARK` —— 主题标记词（判断 UP主/合集是否相关）。

其余（爬虫、去重、状态持久化、入库）都不用动。

---

## 八、新库落地清单

1. 定分类树（顶层 + 叶子）；
2. 每类 3~4 个种子关键词；
3. 跑 `build_*.py` 得初版；
4. 跑 `crawl_*.py` 若干轮累积；
5. 人工筛选去噪、移动归类；
6. 用 `fill_from_links.py` / `fill_*_singles.py` 补薄弱分类；
7. 编辑器打开 `config.json` 微调 → 导出/打包。

---

## 九、已落地实例（舞蹈库）

- 配置文件：`libraries/dance/config.json`（封面在 `libraries/dance/covers/`）
- 当前规模：合集 150+，单视频/视频组 20+，待查 UP主 队列 2000+。
- 分类：双人舞（国标拉丁/国标标准/交谊舞）、民族舞（藏族/蒙古/新疆/西藏）、街舞、K-pop、古典舞、爵士、芭蕾、现代舞、鬼步舞、网红舞蹈。
