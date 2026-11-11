# 支持的内容链接

三个菜单入口共用一个解析器：`bilimgr/bili/urls.py`。

## 已支持

| 类型 | 示例 | 处理 |
| --- | --- | --- |
| 单个视频（完整链接） | `https://www.bilibili.com/video/BV1HtJe6DEyF?t=7.1` | 取 `view`，添加一个条目 |
| 单个视频（BV/AV/纯数字） | `BV1HtJe6DEyF`、`av170001`、`170001` | 同上 |
| 视频分 P | `https://www.bilibili.com/video/BV…?p=2` | 取第 2 P 的 `cid/时长`，标题追加分 P 名 |
| 频道合集（collection） | `https://space.bilibili.com/385339128/channel/collectiondetail?sid=1315379` | 取合集全部视频，按顺序追加 |
| 合集（list 形式） | `https://www.bilibili.com/list/385339128?sid=1315379` | 同上 |
| 合集（lists 形式） | `https://space.bilibili.com/385339128/lists/1315379?type=season` | 同上 |

合集的取数接口：

```text
GET https://api.bilibili.com/x/polymer/web-space/seasons_archives_list
    ?mid=<up_mid>&season_id=<sid>&sort_reverse=false&page_num=<n>&page_size=100
```

未登录可用；返回 `meta.total`、`meta.name/title` 与 `archives[]`。客户端按 100 条分页，最多 500 条，按 `bvid` 去重。

## 三种添加方式

| 菜单 | 输入 | 语义 | 结果 | 后续更新 |
| --- | --- | --- | --- | --- |
| **增加单个视频…** | 单个视频 URL / BV / av / 分 P | 只加 1 个视频 | 一个普通视频条目 | — |
| **增加单个合集…** | 频道合集 URL | 只加 1 个合集 | 一个合集节点，记录 `source` 和当前快照 | ✅ 右键「刷新合集」 |
| **从合集中添加多个视频…** | 频道合集 URL | 把合集平铺 | N 个视频条目 | ❌ 快照，不跟随 |

- 「增加单个视频」只接受视频链接；粘贴合集链接会提示改用后两个入口。
- 「增加单个合集」必须是合集链接；同一父目录重复添加同一合集会刷新已有节点，不建重复目录。
- 「从合集中添加多个视频」必须是合集链接；适合“现在就要这批视频，之后不关心更新”。

### 增加单个合集…（可跟随的合集节点）

- 节点的 `source` 保存 `mid / seasonId / url / updatedAt`。
- 树中只显示一行（合集图标），不展开子视频；选中后在属性栏查看合集内容，预览也会列出。
- 打开编辑器后可右键该节点 →「刷新合集」：重新拉取，按合集顺序替换 `items`，更新 `updatedAt`。
- 同一父目录下再次「增加单个合集…」同一个合集时，不会建重复目录，而是直接刷新已有节点。
- 刷新会覆盖该目录下手动添加的条目（会二次确认）。

### 从合集中添加多个视频…（扁平快照）

- 适合“我现在就要这批视频，之后不再关心合集更新”。
- 所有视频直接成为当前目录的 `items`，按合集顺序追加到末尾。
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
| 系列（`/channel/seriesdetail`） | 明确提示暂不支持；接口与合集不同 |
| 收藏夹、番剧、直播 | 未接入；对话框提示“后续扩展” |
| 多 P 整体导入 | 当前按 `?p=` 只取指定 P；整稿导入可后续加 |

## 扩展点

1. `urls.py`：新增 `ParsedTarget.kind` 与解析分支；
2. `BiliClient`：新增对应的取数方法（返回统一的条目 dict）；
3. `MainWindow._prompt_add_single_video` 与 `_prompt_add_collection`：按入口分派；
4. 单元测试：`tests/test_urls.py`、`tests/test_collection.py`。
