# 播放器内合集动态加载与刷新

合集在配置里**只保存 `source`（mid / seasonId / url / updatedAt）**，不再把分集快照展开进 JSON。播放器打开合集时按 `source` 从 B 站动态拉取内容并本地缓存；「刷新」按钮强制重新拉取。

## 入口

进入合集目录（树里显示为一行、带 `source` 的专辑）后，AppBar 右上角有：

```text
刷新图标
```

只在这个合集页显示；普通目录没有。

## 打开合集时做什么

1. 先读本地缓存 `collection_overrides.json`，命中则直接显示（离线/秒开）；
2. 缓存缺失时，用 `source.mid + source.seasonId` 请求：

```text
GET /x/polymer/web-space/seasons_archives_list
    ?mid=…&season_id=…&sort_reverse=false&page_num=…&page_size=100
```

3. 按合集顺序得到视频列表；同一 `bvid` 复用缓存的节点 `id`、`cid`、`displayName`；
4. 结果写入 App 私有目录：

```text
<app support>/collection_overrides.json
```

5. 加载失败时显示错误与「重试」，不阻塞其它页面。

## 与配置的关系

- 只更新播放器本地缓存，不改 `MusicLibrary.json`，也不改内置包；
- 下次启动仍会使用缓存；点「刷新」重新拉取；
- 想强制清空缓存，清除 App 数据或删除 `collection_overrides.json`。

## 限制

- 只拉取合集列表，不更新合集标题/封面（标题/封面来自配置 `source`）；
- 最多取 500 条；
- 合集内的多 P 视频组当前按单条处理（分 P 展开后续再议）。
