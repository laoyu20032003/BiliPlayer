# 观看历史（Watch History）方案

> 状态：已定稿（2026-11-13，按评书场景重设计）。

适用端：BiliPlayer（Android / Flutter）。目标：记住**长内容**（评书 / 戏曲等「多次听不完」的）看到第几集、几分几秒，下次点开自动续播。

**仅本地、不登录可用**，与 B 站官方观看历史无关。音乐 / 舞蹈这类单条短的默认不开启。

---

## 一、核心模型：按「一部评书（系列）」记，不按「每一集」记

历史是**每部评书（合集 / 视频组）一条记录**，记录「当前看到第几集 + 该集几分几秒」：

```json
{
  "version": 1,
  "entries": [
    {
      "id": "alb_col_xxx",
      "title": "白眉大侠合集",
      "cover": "https://…",
      "currentBvid": "BV…",
      "currentCid": 123,
      "episodeIndex": 30,
      "positionMs": 20800,
      "context": { "path": ["评书", "白眉大侠合集"] },
      "updatedAt": "2026-11-13T20:00:00Z"
    }
  ]
}
```

- **主键 = `albumId`**（合集 / 视频组节点）。同一部评书不管播到第几集，都更新**同一条**记录。
- `episodeIndex` 只用于展示（「第 30 集」），定位靠 `currentBvid` + `currentCid`。
- 于是「白眉大侠合集 / 30 集 / 20.8 秒」= 一条记录，而不是 200 条。

---

## 二、适用与存储

- **适用**：评书、戏曲等长系列；音乐 / 舞蹈默认关。
- **开关**：`features.history`（config 级，已在 schema 与两端模型里，默认 `true`；编辑器在**根目录**属性面板可切换「支持播放历史」）。
- **落盘**：App 私有目录 `watch_history.json`（与 `collection_overrides_v3.json` 同风格）。
- **写盘**：位置更新只改内存，每 ~5 秒落盘；暂停 / 切集 / 退出 / 进后台立即落盘。
- **容量**：500 部（一部一条，很省）。
- **隔离**：各 flavor 的 applicationId 不同 → 各自私有目录。

---

## 三、采集时机（自动连播只改「同一条」）

在 `PlayerPage` 挂 `WatchHistoryRecorder`：

1. **开始播放** → 若当前 album 是合集 / 视频组，`upsert(albumId, currentBvid/cid, episodeIndex, position=0)`；从历史进入则先 seek 到 `positionMs` 再自动播。
2. **播放中** → 节流更新 `positionMs`（~5 秒）。
3. **自动连播到下一集** → 按 `albumId` 找到同一条记录，更新 `currentBvid/cid/episodeIndex`，`positionMs=0`。
4. **暂停 / 切集 / 退出 / 后台** → 立即落盘。

关键：**连播不新增记录，只改同一条的「当前集」字段**。

---

## 四、定位播放（历史 → 自动续播）

点历史条目（一部评书）→ 进入该合集 / 视频组 → 定位到 `currentBvid/cid` 那一集 → seek 到 `positionMs` → **自动播放**（不弹「继续/重播」）。

| 形态 | 定位 |
| --- | --- |
| 合集（可刷新 / 扁平） | 按 `albumId` 进合集 → 加载内容 → 按 `currentBvid` 找那一集 → 播放并 seek |
| 视频组（`source.videoGroup`） | 按 `albumId` 进视频组 → `view.pages` 拉分 P → 按 `currentCid` 找该分 P → 播放并 seek |

需要给 `PlayerPage` 加 `initialPositionMs`：`_startPlayback` 完成 load 后 seek 并自动播放。

---

## 五、普通目录（方式 1）：已淘汰

普通目录里多个视频是否属于「同一部评书」，播放器无法自动判断。**当前已把所有传统目录都转成视频组（分 P）**，历史只按「合集 / 视频组」记录，不再处理普通目录。

若未来需要，可让编辑器给目录加「评书合集」属性（标记目录 = 一部系列），播放器据此把目录当合集记历史。

---

## 六、浏览与管理 UI

- 历史页：一条 = 一部评书，显示「标题 + 第 30 集 · 20:48 / 30:00」。
- 删除单条（长按 / 左滑）、清空全部（二次确认）。
- 失效（合集被删 / 那集下架）标灰，点击提示无法定位。

---

## 七、边界情况

| 场景 | 处理 |
| --- | --- |
| 合集刷新后内容变化 | `albumId` 稳定（source 不变），按 `currentBvid` 重新找那一集 |
| 自动连播 | 更新同一条记录（`albumId`），不新增 |
| 当前集被删 | 标灰，点击提示无法定位 |
| 历史超限 | LRU 按 `updatedAt` 淘汰 |

---

## 八、分阶段实现

- **P0**：`WatchHistoryState` + 采集/落盘（合集 / 视频组级别，连播更新同一条）。
- **P1**：历史列表页（浏览 + 删除 + 清空）。
- **P2**：定位播放（自动续播：`initialPositionMs` + 按 albumId/currentBvid/currentCid 定位）。
- **P3**：普通目录「评书合集」属性（编辑器协助，可选）。

---

## 待定项

- [x] 历史条目「一部一条」，**不按合集聚合**（纯按 `updatedAt` 倒序平铺）。
