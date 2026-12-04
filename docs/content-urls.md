# 支持的内容链接

操作步骤见 [adding-videos.md](adding-videos.md)。

三个菜单入口共用一个解析器：`bilimgr/bili/urls.py`。

## 已支持

| 类型 | 示例 | 处理 |
| --- | --- | --- |
| 单个视频（完整链接） | `https://www.bilibili.com/video/BV1HtJe6DEyF?t=7.1` | 取 `view`，添加一个条目 |
| 单个视频（BV/AV/纯数字） | `BV1HtJe6DEyF`、`av170001`、`170001` | 同上 |
| 视频分 P | `https://www.bilibili.com/video/BV…?p=2` | 取第 2 P 的 `cid/时长`，标题追加分 P 名 |
| 多 P 视频（无独立列表链接） | 上面的 `BV1ZY4y1L7Qy?p=2` | 读 `view.pages`；可只加当前 P，或一次加入全部 P |
| 频道合集（collection） | `https://space.bilibili.com/385339128/channel/collectiondetail?sid=1315379` | 取合集全部视频，按顺序追加 |
| 合集（list 形式） | `https://www.bilibili.com/list/385339128?sid=1315379` | 同上 |
| 合集（lists 形式） | `https://space.bilibili.com/385339128/lists/1315379?type=season` | 同上 |
| 视频列表/系列（series） | `https://space.bilibili.com/385339128/lists/1315379?type=series` | 取系列全部视频，按顺序追加（接口与合集不同） |

合集的取数接口（`seasonId`）：

```text
GET https://api.bilibili.com/x/polymer/web-space/seasons_archives_list
    ?mid=<up_mid>&season_id=<sid>&sort_reverse=false&page_num=<n>&page_size=100
```

视频列表/系列的取数接口（`seriesId`）：

```text
GET https://api.bilibili.com/x/series/archives
    ?mid=<up_mid>&series_id=<sid>&page_num=<n>&page_size=100
```

未登录可用；合集返回 `meta.total`、`meta.name/title` 与 `archives[]`，系列返回 `page.total` 与 `archives[]`。客户端按 100 条分页，最多 500 条，按 `bvid` 去重。

## 多 P 视频

这类页面的“列表”不是合集，而是**同一个 BV 下的多个分 P**，没有单独的列表 URL：

```text
https://www.bilibili.com/video/BV1ZY4y1L7Qy/?p=2
```

- 列表来自 `GET /x/web-interface/view` 的 `data.pages`；
- 每个分 P 的 `cid` 不同，`bvid` 相同；
- 「增加单个视频…」检测到多 P 后会弹窗：
  - **添加全部分P**：全部作为独立视频条目加入；
  - **仅添加 P{n}**：只加当前分 P；
- 加入后每条都有自己的 `cid/时长/标题`，播放时按各自 `cid` 取流；
- 这不是合集，不需要 `source`，也不会出现在「刷新合集」逻辑里。

## 三种添加方式

| 菜单 | 输入 | 语义 | 结果 | 后续更新 |
| --- | --- | --- | --- | --- |
| **增加单个视频…** | 单个视频 URL / BV / av / 分 P | 普通视频加 1 条；多 P 可选全部 P | 1 条或 N 条 | — |
| **增加单个合集…** | 频道合集 URL | 只加 1 个合集 | 一个合集节点，记录 `source`（不存内容快照） | ✅ 右键「刷新合集」 |
| **从合集中添加多个子项…** | 频道合集 URL | 第一层子项平铺 | N 个视频组节点 | ❌ 快照，不跟随 |

- 「增加单个视频」只接受视频链接；粘贴合集链接会提示改用后两个入口。
- 「增加单个合集」必须是合集链接；同一父目录重复添加同一合集会刷新已有节点，不建重复目录。
- 「从合集中添加多个子项」必须是合集链接；适合“现在就要这批视频，之后不关心更新”。

### 增加单个合集…（可跟随的合集节点）

- 节点的 `source` 保存 `mid / seasonId / url / updatedAt`；`items` 保持为空（不展开快照）。
- 树中只显示一行（合集图标），不展开子视频；选中后属性栏/预览显示“内容运行时动态加载”。
- 打开编辑器后可右键该节点 →「刷新合集」：更新 `title / cover / updatedAt` 等元信息（内容由播放器运行时拉取）。
- 同一父目录下再次「增加单个合集…」同一个合集时，不会建重复目录，而是直接刷新已有节点。

### 从合集中添加多个子项…（平铺为视频组）

- 适合“我现在就要这批视频，之后不再关心合集更新”。
- 合集第一层的每个子项直接成为当前目录下的一个「视频组」节点（`source.kind=videoGroup` + `bvid`），按合集顺序追加到末尾。
- 不探测子项是单 P 还是多 P（`pages` 省略），播放时再懒加载真实分 P。
- 不会记录来源，因此以后合集新增视频不会自动出现。

### 共同规则

- 三种方式都把新内容追加到已有内容之后，不改变已有顺序。
- 单次添加（包含整个合集）是一个撤销步骤。
- 合集最多 500 条，超出会提示。
- 按 `bvid` 去重，保持合集原顺序。

## 暂不支持（待后续）

| 形式 | 现状 |
| --- | --- |
| `b23.tv` 短链 | 明确提示“请粘贴跳转后的完整链接” |
| 系列（`/channel/seriesdetail`） | `seriesdetail` 旧链接仍不支持；`lists/<id>?type=series` 已支持 |
| 收藏夹、番剧、直播 | 未接入；对话框提示“后续扩展” |
| 多 P 整体导入 | 已支持：检测到多 P 后可选全部或当前 P |

## 扩展点

1. `urls.py`：新增 `ParsedTarget.kind` 与解析分支；
2. `BiliClient`：新增对应的取数方法（返回统一的条目 dict）；
3. `MainWindow._prompt_add_single_video` 与 `_prompt_add_collection`：按入口分派；
4. 单元测试：`tests/test_urls.py`、`tests/test_collection.py`。
