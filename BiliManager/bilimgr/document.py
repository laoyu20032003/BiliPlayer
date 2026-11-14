"""播放库文档模型：加载、保存、节点增删改与校验。

内部直接使用 dict，保留编辑器不认识的 `x-` 扩展字段；结构合法性由
shared/schema 的 JSON Schema 与 shared 参考校验器判定。
"""

from __future__ import annotations

import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT = Path(__file__).resolve().parents[2]
_TOOLS = REPO_ROOT / "shared" / "tools"
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import validate_config as shared_validator  # noqa: E402


class DocumentError(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_config(name: str = "我的播放库") -> dict[str, Any]:
    now = utc_now()
    return {
        "schemaVersion": "1.0",
        "meta": {
            "id": "local-library",
            "name": name,
            "version": "0.1.0",
            "createdAt": now,
            "updatedAt": now,
            "locale": "zh-CN",
        },
        "branding": {
            "appName": "小破站书架",
            "accentColor": "#FB7299",
            "backgroundColor": "#121212",
            "themeMode": "dark",
            "cornerRadius": 12,
            "fontScale": 1.0,
            "showBilibiliBranding": True,
        },
        "library": {
            "root": {
                "id": "root",
                "title": name,
                "albums": [],
                "items": [],
            }
        },
        "playback": {
            "order": "depthFirst",
            "repeat": "off",
            "shuffle": False,
            "autoPlayNext": True,
            "resume": True,
        },
        "player": {
            "qualityPreference": "highest",
            "defaultQuality": 80,
            "autoplay": True,
            "seekStepSeconds": 10,
            "longPressSpeed": 2.0,
            "screenOrientation": "auto",
            "danmaku": {
                "enabled": True,
                "opacity": 0.85,
                "fontScale": 1.0,
                "speed": 1.0,
                "displayArea": 0.5,
                "types": ["scroll", "top", "bottom"],
                "blockKeywords": [],
            },
        },
        "features": {
            "librarySearch": True,
            "history": True,
            "breadcrumb": True,
            "showUpName": True,
            "showDuration": True,
        },
    }


class LibraryDocument:
    """一棵 album 树 + 文档状态（路径、脏标记）。"""

    def __init__(self, config: dict[str, Any], path: Path | None = None) -> None:
        if not isinstance(config, dict):
            raise DocumentError("配置根节点必须是对象")
        self.config = config
        self.path = path
        self.dirty = False
        self.truncated_titles = self._normalize_long_titles()

    def _normalize_long_titles(self) -> int:
        """截断超长标题（album.title ≤ 40 / source.title ≤ 80 / item.title ≤ 120），返回修改数。"""
        changed = 0

        def walk(album: dict[str, Any]) -> None:
            nonlocal changed
            title = album.get("title")
            if isinstance(title, str) and len(title) > 40:
                album["title"] = title[:40]
                changed += 1
            source = album.get("source")
            if isinstance(source, dict):
                source_title = source.get("title")
                if isinstance(source_title, str) and len(source_title) > 80:
                    source["title"] = source_title[:80]
                    changed += 1
            for child in album.get("albums") or []:
                if isinstance(child, dict):
                    walk(child)
            for item in album.get("items") or []:
                if isinstance(item, dict):
                    item_title = item.get("title")
                    if isinstance(item_title, str) and len(item_title) > 120:
                        item["title"] = item_title[:120]
                        changed += 1

        library = self.config.get("library")
        if isinstance(library, dict) and isinstance(library.get("root"), dict):
            walk(library["root"])
        if changed:
            self.dirty = True
        return changed

    # ------------------------------------------------------------------ 生命周期
    @classmethod
    def new(cls, name: str = "我的播放库") -> "LibraryDocument":
        return cls(new_config(name))

    @classmethod
    def load(cls, path: Path | str) -> "LibraryDocument":
        path = Path(path)
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise DocumentError(f"无法读取 {path}：{exc}") from exc
        try:
            config = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DocumentError(f"JSON 解析失败：{exc}") from exc
        return cls(config, path)

    def save(self, path: Path | str | None = None) -> Path:
        target = Path(path) if path is not None else self.path
        if target is None:
            raise DocumentError("未指定保存路径")
        self.config.setdefault("meta", {})["updatedAt"] = utc_now()
        text = json.dumps(self.config, ensure_ascii=False, indent=2) + "\n"
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        tmp.replace(target)
        self.path = target
        self.dirty = False
        return target

    # ------------------------------------------------------------------ 查询
    @property
    def root(self) -> dict[str, Any]:
        return self.config["library"]["root"]

    def iter_albums(self) -> Iterator[tuple[dict[str, Any], dict[str, Any] | None]]:
        def walk(album: dict[str, Any], parent: dict[str, Any] | None):
            yield album, parent
            for child in album.get("albums", []):
                yield from walk(child, album)

        yield from walk(self.root, None)

    def find(self, node_id: str) -> tuple[dict[str, Any], dict[str, Any] | None, str] | None:
        """返回 (节点, 父专辑, 类型)；根专辑的父为 None。"""

        def walk(
            album: dict[str, Any], parent: dict[str, Any] | None
        ) -> tuple[dict[str, Any], dict[str, Any] | None, str] | None:
            if album.get("id") == node_id:
                return album, parent, "album"
            for item in album.get("items", []):
                if item.get("id") == node_id:
                    return item, album, "item"
            for child in album.get("albums", []):
                found = walk(child, album)
                if found is not None:
                    return found
            return None

        return walk(self.root, None)

    def album_of(self, node_id: str) -> dict[str, Any] | None:
        found = self.find(node_id)
        if found is None:
            return None
        node, parent, kind = found
        return node if kind == "album" else parent

    def all_ids(self) -> set[str]:
        ids: set[str] = set()
        for album, _ in self.iter_albums():
            ids.add(str(album["id"]))
            for item in album.get("items", []):
                ids.add(str(item["id"]))
        return ids

    def count_items(self) -> int:
        return sum(len(album.get("items", [])) for album, _ in self.iter_albums())

    def count_albums(self) -> int:
        return sum(1 for _ in self.iter_albums())

    # ------------------------------------------------------------------ 修改
    def touch(self) -> None:
        self.dirty = True

    def _gen_id(self, prefix: str, length: int = 8) -> str:
        existing = self.all_ids()
        while True:
            candidate = f"{prefix}_{secrets.token_hex(length // 2)}"
            if candidate not in existing:
                return candidate

    def make_album(self, title: str) -> dict[str, Any]:
        """生成一个尚未插入的目录节点（命令对象用）。"""
        return {
            "id": self._gen_id("alb"),
            "title": title.strip() or "未命名目录",
            "albums": [],
            "items": [],
        }

    def make_item(self, item: dict[str, Any]) -> dict[str, Any]:
        """生成一个尚未插入的播放条目（命令对象用）。"""
        payload = dict(item)
        payload.setdefault("id", self._gen_id("vid"))
        payload.setdefault("kind", "video")
        if str(payload["id"]) in self.all_ids():
            raise DocumentError(f"节点 ID 已存在：{payload['id']}")
        return payload

    def add_album(self, parent_id: str, title: str) -> dict[str, Any]:
        parent = self.album_of(parent_id)
        if parent is None:
            raise DocumentError(f"找不到目录：{parent_id}")
        album = self.make_album(title)
        parent.setdefault("albums", []).append(album)
        self.touch()
        return album

    def add_item(self, parent_id: str, item: dict[str, Any]) -> dict[str, Any]:
        parent = self.album_of(parent_id)
        if parent is None:
            raise DocumentError(f"找不到目录：{parent_id}")
        payload = self.make_item(item)
        parent.setdefault("items", []).append(payload)
        self.touch()
        return payload

    def remove(self, node_id: str) -> bool:
        found = self.find(node_id)
        if found is None:
            return False
        node, parent, kind = found
        if kind == "album" and parent is None:
            raise DocumentError("不能删除根目录")
        assert parent is not None
        if kind == "album":
            parent["albums"] = [child for child in parent.get("albums", []) if child.get("id") != node_id]
        else:
            parent["items"] = [item for item in parent.get("items", []) if item.get("id") != node_id]
        self.touch()
        return True

    def rename(self, node_id: str, title: str) -> None:
        found = self.find(node_id)
        if found is None:
            raise DocumentError(f"找不到节点：{node_id}")
        found[0]["title"] = title.strip() or found[0].get("title", "未命名")
        self.touch()

    def move(self, node_id: str, delta: int) -> bool:
        found = self.find(node_id)
        if found is None:
            return False
        node, parent, kind = found
        if parent is None:
            return False
        key = "albums" if kind == "album" else "items"
        siblings = parent.get(key, [])
        index = next((i for i, child in enumerate(siblings) if child.get("id") == node_id), -1)
        target = index + delta
        if index < 0 or target < 0 or target >= len(siblings):
            return False
        siblings[index], siblings[target] = siblings[target], siblings[index]
        self.touch()
        return True

    # ------------------------------------------------------------------ 校验
    def validate(self) -> list[Any]:
        schema = shared_validator.load_schema()
        issues = shared_validator.schema_issues(self.config, schema)
        if not issues:
            issues = shared_validator.semantic_issues(self.config)
        return issues

    def stats(self) -> dict[str, int]:
        return {"albums": self.count_albums(), "items": self.count_items()}
