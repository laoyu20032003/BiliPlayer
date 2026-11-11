# 播放器内刷新单个合集

合集在配置里是快照。播放器新增了**只刷新当前合集**的能力，不必重新导出整个 JSON。

## 入口

进入合集目录（树里显示为一行、带 `source` 的专辑）后，AppBar 右上角有：

```text
刷新图标
```

只在这个合集页显示；普通目录没有。

## 刷新时做什么

1. 用合集 `source.mid + source.seasonId` 请求：

```text
GET /x/polymer/web-space/seasons_archives_list
    ?mid=…&season_id=…&sort_reverse=false&page_num=…&page_size=100
```

2. 按合集顺序替换当前分集；
3. 同一 `bvid` 保留原节点 `id`、`cid`、`displayName`；
4. 新视频生成 `vid_<sha1[0:8]>`；
5. 刷新后的列表写入 App 私有目录：

```text
<app support>/collection_overrides.json
```

6. 显示 `合集已更新：N 个视频`。

## 与配置的关系

- 只更新播放器本地覆盖，不改 `MusicLibrary.json`，也不改内置包；
- 下次启动仍会使用覆盖（按合集缓存）；
- 覆盖 key 包含：

```text
album.id + seasonId + source.updatedAt
```

- 所以管理器里刷新合集并更新 `updatedAt` 后，旧的播放器覆盖会自动失效，改用新配置快照；
- 想强制回到配置快照，清除 App 数据或删除 `collection_overrides.json`。

## 限制

- 只刷新合集列表，不更新合集标题/封面；
- 最多取 500 条；
- 网络失败时保留旧列表并提示；
- 只影响当前 App，不影响管理器里的正式 JSON。
