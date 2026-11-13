# 播放器内合集 / 视频组动态加载与刷新

合集与视频组在配置里**只保存 `source`**，不把内容快照展开进 JSON。播放器打开时按 `source` 从 B 站动态拉取内容并本地缓存；「刷新」按钮强制重新拉取。

| 类型 | `source.kind` | 关键字段 | 拉取接口 |
| --- | --- | --- | --- |
| 频道合集 | `collection` | `mid` + `seasonId` | `seasons_archives_list` |
| 多 P 视频组 | `videoGroup` | `bvid` + `pages` | `view.pages` |

## 入口

进入合集/视频组目录（树里显示为一行、带 `source` 的专辑）后，AppBar 右上角有：

```text
刷新图标
```

只在这些目录页显示；普通目录没有。

## 打开时做什么

1. 先读本地缓存 `collection_overrides_v3.json`，命中则直接显示（离线/秒开）；
2. 缓存缺失时按类型请求：

```text
# 合集
GET /x/polymer/web-space/seasons_archives_list
    ?mid=…&season_id=…&sort_reverse=false&page_num=…&page_size=100

# 视频组
GET /x/web-interface/view?bvid=…
```

3. 合并到现有快照：
   - 合集按 `bvid` 去重；视频组按 `bvid:cid` 去重（所有分 P 共享同一 bvid，需用 cid 区分）；
   - 分 P 无封面时继承目录封面（`cover: item.cover ?? album.cover`）；
   - 合集额外用 `view` 接口的 `ugc_season.sections` 取每个视频的分 P 数量（`partCount`），区分单 P / 多 P。
4. 结果写入 App 私有目录：

```text
<app support>/collection_overrides_v3.json
```

5. 加载失败时显示错误与「重试」，不阻塞其它页面。

## 与配置的关系

- 只更新播放器本地缓存，不改 `MusicLibrary.json`，也不改内置包；
- 下次启动仍会使用缓存；点「刷新」重新拉取；
- 想强制清空缓存，清除 App 数据或删除 `collection_overrides_v3.json`。

## 限制

- 只拉取内容列表，不更新目录标题/封面（标题/封面来自配置 `source`）；
- 合集最多取 500 条；视频组按 `view.pages` 全量返回；
- 合集内的多 P 视频组用 `partCount` 区分：列表右侧显示 `>`，点开进分 P 列表；单 P 视频点开直接播放。
