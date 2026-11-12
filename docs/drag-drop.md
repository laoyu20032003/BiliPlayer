# 拖放操作

## 支持的范围

- 把 B 站网页里的**单个视频**（卡片/链接）拖到左侧树的**普通目录**或 `root`。
- 拖入**合集页面链接**时，在目标目录下创建一个可刷新的合集节点（相当于「增加单个合集」）。
- 拖放后按视频 URL 取 `view`，作为一个 playItem 追加到目标目录末尾。
- 合集节点本身不作为投放目标；视频行会映射到它的父目录。
- 除外部拖入外，也支持树内节点拖到其它目录（见下文）。

## 支持的 MIME

`bilimgr/ui/drop_urls.py` 会依次尝试：

| MIME | 典型来源 |
| --- | --- |
| `text/uri-list` | 浏览器拖链接 |
| `text/plain` | 浏览器拖卡片，常带标题+URL |
| `text/x-moz-url` | Firefox 等 |
| `text/html` | 拖 HTML 片段 |
| `application/x-qt-windows-mime;value="UniformResourceLocatorW"` | Windows 原生 URL 拖放 |

也支持直接拖包含 `BV…` 的文本，以及 `bilibili://video/BV…` 形式的 App 链接。
部分浏览器在 `dragEnter` 阶段还没写入 URL，因此进入时先按“有拖放数据”接受，
真正 `drop` 时再解析；解析失败会写日志 `拖放未识别：formats=…`。
只接受 `parse_bilibili_url()` 能识别的 B 站链接。

## 流程

```text
dragEnter/dragMove
  → 目标行必须是 album（普通目录/root）
  → extract_drop_url() 能解析出 B 站链接
drop
  → MainWindow._on_tree_url_dropped(url, target_id)
  → BiliClient.video_info()
  → AddItemsCommand（撤销一步）
```

- 目标行是合集节点时提示“不能放入合集节点”。
- 拖入合集链接：创建一个合集节点（仅 `source` 元信息，内容运行时拉取）。
- 拖入番剧/直播等暂不支持的类型时提示。
- 成功后日志显示 `拖入视频到目录：BV… → alb_…`。

## 已知限制

- 浏览器必须提供上述任一文本格式；只给文件/图片的拖放不支持。
- 进入拖放时会记录 `拖放检测：pos=… item=… kind=… target=… formats=…` 和 `收到拖放数据`；若 target 为空说明没落在目录行，若从未出现日志说明 Windows 没有把拖放交给应用（常见于管理员/普通权限的 UIPI 阻断）。
- 落在目录行 → 该目录；落在视频行 → 其父目录；空白区域忽略。
- 外部拖入一次只取第一个可解析链接；树内多选移动见下文。
- 不支持从 B 站 App 拖入。


## 树内移动

左侧树支持把节点拖到另一个目录：

- 可拖 **单个/多个视频**（Ctrl/Shift 多选）；
- 可拖 **目录**（连同其子树）；
- 目标必须是普通目录；合集节点只显示一行，不接受拖入；
- 根目录不能拖动；
- 不能把目录拖到自身或自己的子孙目录；
- 多选时如果同时选中父目录和子节点，只移动父目录；
- 放到目标目录末尾，保持所选的相对顺序；
- 一次移动是一个撤销步骤；
- 移动后保留所有目录原展开/收起状态，只展开目标节点的祖先；
- 增删改节点同样按 ID 复用树项，不重建整棵树。

实现位置：

- `LibraryTree.startDrag()` 写入 `application/x-bilimgr-nodes`；
- `MainWindow._on_tree_nodes_dropped()` 过滤非法节点并生成移动后的树快照；
- `MoveNodesCommand` 保存移动前后快照，撤销/重做整体恢复。
