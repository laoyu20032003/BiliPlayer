"""树编辑的撤销/重做命令。

所有命令只操作 `LibraryDocument.config` 里的 dict，并通过 window._after_command
统一刷新树与选中项；命令构造时生成稳定 ID，撤销后重做不会换 ID。
"""

from __future__ import annotations

import copy
from typing import Any

from PyQt6.QtGui import QUndoCommand


class EditorCommand(QUndoCommand):
    def __init__(self, window: Any, text: str) -> None:
        super().__init__(text)
        self.window = window

    @property
    def doc(self):
        return self.window.doc

    def refresh(self, select_id: str | None = None) -> None:
        if self.window is not None and self.doc is not None:
            self.window._after_command(select_id)

    def _parent(self, parent_id: str) -> dict[str, Any] | None:
        return self.doc.album_of(parent_id) if self.doc is not None else None


class AddAlbumCommand(EditorCommand):
    def __init__(self, window: Any, parent_id: str, title: str) -> None:
        super().__init__(window, f"添加目录「{title.strip() or '未命名目录'}」")
        self.parent_id = parent_id
        self.album = self.doc.make_album(title)
        self.index: int | None = None

    def redo(self) -> None:
        parent = self._parent(self.parent_id)
        if parent is None:
            return
        albums = parent.setdefault("albums", [])
        if self.index is None or self.index > len(albums):
            self.index = len(albums)
            albums.append(self.album)
        else:
            albums.insert(self.index, self.album)
        self.doc.touch()
        self.refresh(str(self.album["id"]))

    def undo(self) -> None:
        parent = self._parent(self.parent_id)
        if parent is not None:
            parent["albums"] = [
                child for child in parent.get("albums", [])
                if child.get("id") != self.album["id"]
            ]
            self.doc.touch()
        self.refresh(self.parent_id)


class AddAlbumWithContentCommand(EditorCommand):
    """插入一个自带内容的目录（例如可刷新的合集目录）。"""

    def __init__(self, window: Any, parent_id: str, album: dict[str, Any], text: str) -> None:
        super().__init__(window, text)
        self.parent_id = parent_id
        self.album = album
        self.index: int | None = None

    def redo(self) -> None:
        parent = self._parent(self.parent_id)
        if parent is None:
            return
        albums = parent.setdefault("albums", [])
        if self.index is None or self.index > len(albums):
            self.index = len(albums)
            albums.append(self.album)
        else:
            albums.insert(self.index, self.album)
        self.doc.touch()
        self.refresh(str(self.album["id"]))

    def undo(self) -> None:
        parent = self._parent(self.parent_id)
        if parent is not None:
            parent["albums"] = [
                child for child in parent.get("albums", [])
                if child.get("id") != self.album["id"]
            ]
            self.doc.touch()
        self.refresh(self.parent_id)


class AddAlbumsCommand(EditorCommand):
    """批量插入多个目录（如合集子项视频组），只刷新一次，避免逐个刷新卡顿。"""

    def __init__(
        self,
        window: Any,
        parent_id: str,
        albums: list[dict[str, Any]],
        text: str = "添加目录",
    ) -> None:
        super().__init__(window, text)
        self.parent_id = parent_id
        self.albums = albums
        self.index: int | None = None

    def redo(self) -> None:
        parent = self._parent(self.parent_id)
        if parent is None:
            return
        entries = parent.setdefault("albums", [])
        if self.index is None or self.index > len(entries):
            self.index = len(entries)
            entries.extend(self.albums)
        else:
            for offset, album in enumerate(self.albums):
                entries.insert(self.index + offset, album)
        self.doc.touch()
        self.refresh(self.parent_id)

    def undo(self) -> None:
        parent = self._parent(self.parent_id)
        if parent is not None:
            ids = {album["id"] for album in self.albums}
            parent["albums"] = [
                child for child in parent.get("albums", [])
                if child.get("id") not in ids
            ]
            self.doc.touch()
        self.refresh(self.parent_id)


class AddItemsCommand(EditorCommand):
    def __init__(
        self,
        window: Any,
        parent_id: str,
        items: list[dict[str, Any]],
        text: str = "添加视频",
    ) -> None:
        super().__init__(window, text)
        self.parent_id = parent_id
        self.items = [self.doc.make_item(item) for item in items]
        self.index: int | None = None

    def redo(self) -> None:
        parent = self._parent(self.parent_id)
        if parent is None:
            return
        entries = parent.setdefault("items", [])
        if self.index is None or self.index > len(entries):
            self.index = len(entries)
            entries.extend(self.items)
        else:
            for offset, item in enumerate(self.items):
                entries.insert(self.index + offset, item)
        self.doc.touch()
        self.refresh(str(self.items[0]["id"]) if self.items else self.parent_id)

    def undo(self) -> None:
        parent = self._parent(self.parent_id)
        if parent is not None:
            ids = {item["id"] for item in self.items}
            parent["items"] = [
                entry for entry in parent.get("items", [])
                if entry.get("id") not in ids
            ]
            self.doc.touch()
        self.refresh(self.parent_id)


class DeleteNodesCommand(EditorCommand):
    """删除一个或多个节点；选中祖先目录时自动跳过其子孙。"""

    def __init__(self, window: Any, node_ids: list[str]) -> None:
        super().__init__(window, "删除节点")
        self.entries: list[dict[str, Any]] = []
        selected = set(node_ids)
        seen: set[str] = set()

        for node_id in node_ids:
            if node_id in seen:
                continue
            found = self.doc.find(node_id)
            if found is None:
                continue
            node, parent, kind = found
            if parent is None:
                continue
            if self._has_selected_ancestor(node_id, selected):
                continue
            key = "albums" if kind == "album" else "items"
            siblings = parent.get(key, [])
            index = next(
                (i for i, child in enumerate(siblings) if child.get("id") == node_id),
                -1,
            )
            if index < 0:
                continue
            seen.add(node_id)
            self.entries.append(
                {
                    "node": copy.deepcopy(node),
                    "parent_id": str(parent.get("id")),
                    "kind": kind,
                    "index": index,
                }
            )

        count = len(self.entries)
        if count == 1:
            entry = self.entries[0]
            label = "目录" if entry["kind"] == "album" else "视频"
            self.setText(f"删除{label}「{entry['node'].get('title', '')}」")
        elif count > 1:
            self.setText(f"删除 {count} 个节点")

    def _has_selected_ancestor(self, node_id: str, selected: set[str]) -> bool:
        current = self.doc.find(node_id)
        while current is not None and current[1] is not None:
            parent_id = str(current[1].get("id"))
            if parent_id in selected:
                return True
            current = self.doc.find(parent_id)
        return False

    def redo(self) -> None:
        for entry in self.entries:
            parent = self._parent(entry["parent_id"])
            if parent is None:
                continue
            key = "albums" if entry["kind"] == "album" else "items"
            node_id = entry["node"]["id"]
            parent[key] = [
                child for child in parent.get(key, [])
                if child.get("id") != node_id
            ]
        if self.entries:
            self.doc.touch()
            self.refresh(self.entries[0]["parent_id"])

    def undo(self) -> None:
        for entry in sorted(self.entries, key=lambda item: item["index"]):
            parent = self._parent(entry["parent_id"])
            if parent is None:
                continue
            key = "albums" if entry["kind"] == "album" else "items"
            children = parent.setdefault(key, [])
            index = min(entry["index"], len(children))
            children.insert(index, entry["node"])
        if self.entries:
            self.doc.touch()
            self.refresh(self.entries[0]["parent_id"])


class MoveNodeCommand(EditorCommand):
    def __init__(self, window: Any, node_id: str, delta: int) -> None:
        super().__init__(window, "上移" if delta < 0 else "下移")
        self.node_id = node_id
        self.delta = delta
        found = window.doc.find(node_id)
        if found is None or found[1] is None:
            raise ValueError("节点不存在或为根目录")
        _node, parent, kind = found
        self.parent_id = str(parent["id"])
        self.kind = kind

    def _siblings(self) -> list[dict[str, Any]] | None:
        parent = self._parent(self.parent_id)
        if parent is None:
            return None
        return parent.get("albums" if self.kind == "album" else "items", [])

    def _move(self, delta: int) -> None:
        siblings = self._siblings()
        if siblings is None:
            return
        index = next(
            (i for i, child in enumerate(siblings) if child.get("id") == self.node_id),
            -1,
        )
        target = index + delta
        if index < 0 or target < 0 or target >= len(siblings):
            return
        siblings[index], siblings[target] = siblings[target], siblings[index]
        self.doc.touch()
        self.refresh(self.node_id)

    def redo(self) -> None:
        self._move(self.delta)

    def undo(self) -> None:
        self._move(-self.delta)


class MoveNodesCommand(EditorCommand):
    """跨父目录移动节点：用移动前后的树快照保证撤销可靠。"""

    def __init__(
        self,
        window: Any,
        before_root: dict[str, Any],
        after_root: dict[str, Any],
        select_id: str | None,
        text: str = "移动节点",
    ) -> None:
        super().__init__(window, text)
        self.before_root = copy.deepcopy(before_root)
        self.after_root = copy.deepcopy(after_root)
        self.select_id = select_id

    def _apply(self, root: dict[str, Any]) -> None:
        self.doc.config["library"]["root"] = copy.deepcopy(root)
        self.doc.touch()
        self.refresh(self.select_id or "root")

    def redo(self) -> None:
        self._apply(self.after_root)

    def undo(self) -> None:
        self._apply(self.before_root)


class PlaybackSettingsCommand(EditorCommand):
    """修改 config.playback 顶层设置（不写进 root 节点）。"""

    def __init__(
        self,
        window: Any,
        before: dict[str, Any],
        after: dict[str, Any],
        text: str = "修改播放设置",
    ) -> None:
        super().__init__(window, text)
        self.before = copy.deepcopy(before)
        self.after = copy.deepcopy(after)

    def _apply(self, snapshot: dict[str, Any]) -> None:
        if snapshot:
            self.doc.config["playback"] = copy.deepcopy(snapshot)
        else:
            self.doc.config.pop("playback", None)
        self.doc.touch()
        self.refresh("root")

    def redo(self) -> None:
        self._apply(self.after)

    def undo(self) -> None:
        self._apply(self.before)


class FeatureFlagsCommand(EditorCommand):
    """修改 config.features 顶层开关（不写进 root 节点）。"""

    def __init__(
        self,
        window: Any,
        before: dict[str, Any],
        after: dict[str, Any],
        text: str = "修改功能开关",
    ) -> None:
        super().__init__(window, text)
        self.before = copy.deepcopy(before)
        self.after = copy.deepcopy(after)

    def _apply(self, snapshot: dict[str, Any]) -> None:
        if snapshot:
            self.doc.config["features"] = copy.deepcopy(snapshot)
        else:
            self.doc.config.pop("features", None)
        self.doc.touch()
        self.refresh("root")

    def redo(self) -> None:
        self._apply(self.after)

    def undo(self) -> None:
        self._apply(self.before)


class EditNodeCommand(EditorCommand):
    def __init__(
        self,
        window: Any,
        node_id: str,
        before: dict[str, Any],
        after: dict[str, Any],
        text: str = "修改属性",
    ) -> None:
        super().__init__(window, text)
        self.node_id = node_id
        self.before = copy.deepcopy(before)
        self.after = copy.deepcopy(after)

    def _apply(self, snapshot: dict[str, Any]) -> None:
        found = self.doc.find(self.node_id)
        if found is None:
            return
        node = found[0]
        node.clear()
        node.update(copy.deepcopy(snapshot))
        self.doc.touch()
        self.refresh(self.node_id)

    def redo(self) -> None:
        self._apply(self.after)

    def undo(self) -> None:
        self._apply(self.before)


class BulkEditNodesCommand(EditorCommand):
    """批量修改多个节点，只刷新一次树（用于低速批量刷新等场景）。"""

    def __init__(
        self,
        window: Any,
        edits: list[tuple[str, dict[str, Any], dict[str, Any]]],
        text: str = "批量修改",
    ) -> None:
        super().__init__(window, text)
        self.order = [str(node_id) for node_id, _before, _after in edits]
        self.before_map = {str(n): copy.deepcopy(b) for n, b, _a in edits}
        self.after_map = {str(n): copy.deepcopy(a) for n, _b, a in edits}

    def _apply_all(self, snapshot_map: dict[str, dict[str, Any]]) -> None:
        for node_id in self.order:
            snapshot = snapshot_map.get(node_id)
            if snapshot is None:
                continue
            found = self.doc.find(node_id)
            if found is None:
                continue
            node = found[0]
            node.clear()
            node.update(copy.deepcopy(snapshot))
        self.doc.touch()
        self.refresh(None)

    def redo(self) -> None:
        self._apply_all(self.after_map)

    def undo(self) -> None:
        self._apply_all(self.before_map)


class SortChildrenCommand(EditorCommand):
    """排序某目录的直接子项：目录在上、文件在下，各按名称自然排序（不递归）。"""

    def __init__(
        self,
        window: Any,
        parent_id: str,
        before_albums: list[dict[str, Any]],
        before_items: list[dict[str, Any]],
        after_albums: list[dict[str, Any]],
        after_items: list[dict[str, Any]],
    ) -> None:
        super().__init__(window, "排序")
        self.parent_id = parent_id
        self.before = (
            copy.deepcopy(before_albums),
            copy.deepcopy(before_items),
        )
        self.after = (
            copy.deepcopy(after_albums),
            copy.deepcopy(after_items),
        )

    def _apply(
        self,
        albums: list[dict[str, Any]],
        items: list[dict[str, Any]],
    ) -> None:
        parent = self._parent(self.parent_id)
        if parent is None:
            return
        parent["albums"] = copy.deepcopy(albums)
        parent["items"] = copy.deepcopy(items)
        self.doc.touch()
        self.refresh(self.parent_id)

    def redo(self) -> None:
        self._apply(*self.after)

    def undo(self) -> None:
        self._apply(*self.before)
