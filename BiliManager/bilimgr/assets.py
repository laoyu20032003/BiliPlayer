"""封面等资源的导入、路径解析与「未使用资源」统计。

约定：封面引用形如 `asset://assets/<flavor>/cover-<hash>.jpg`，
源码里每个 flavor 的资源放在 `libraries/<flavor>/covers/` 下；
打包时复制到 Flutter 的 `assets/<flavor>/`。文件名按内容哈希生成，
重复导入自动去重。
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

from PIL import Image, UnidentifiedImageError

REPO_ROOT = Path(__file__).resolve().parents[2]  # 仓库根（libraries/ 所在）
LIBRARIES_DIR = "libraries"
ASSET_PREFIX = "asset://assets/"

MAX_EDGE = 2560
JPEG_QUALITY = 86


class AssetError(Exception):
    pass


def collect_asset_refs(config: dict) -> list[str]:
    """递归收集配置里所有 asset:// 引用（去重、排序）。"""
    refs: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str) and node.startswith("asset://"):
            refs.append(node)

    walk(config)
    return sorted(set(refs))


def libraries_root(root: Path | None = None) -> Path:
    return (root or REPO_ROOT).resolve()


def covers_dir(flavor: str, *, root: Path | None = None) -> Path:
    return libraries_root(root) / LIBRARIES_DIR / flavor / "covers"


def split_asset_ref(ref: str) -> tuple[str, str] | None:
    """把 `asset://assets/<flavor>/<filename>` 拆成 (flavor, filename)；无法识别返回 None。"""
    if not isinstance(ref, str) or not ref.startswith(ASSET_PREFIX):
        return None
    rest = ref[len(ASSET_PREFIX):]
    parts = rest.split("/")
    if len(parts) < 2:
        return None
    flavor = parts[0]
    filename = parts[-1]
    if not flavor or not filename or filename in (".", ".."):
        return None
    return flavor, filename


def import_image(
    source: Path | str,
    *,
    flavor: str,
    root: Path | None = None,
    kind: str = "cover",
    max_edge: int = MAX_EDGE,
) -> tuple[str, Path]:
    """导入一张图片：等比缩放、压缩、按内容寻址命名，返回 (asset 引用, 文件路径)。"""
    source_path = Path(source)
    if not source_path.is_file():
        raise AssetError(f"文件不存在：{source_path}")

    try:
        with Image.open(source_path) as image:
            image.load()
            if min(image.width, image.height) <= 0:
                raise AssetError("图片尺寸无效")
            if max(image.width, image.height) > max_edge:
                image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            has_alpha = image.mode in ("RGBA", "LA") or (
                image.mode == "P" and "transparency" in image.info
            )
            buffer = io.BytesIO()
            if has_alpha:
                image.convert("RGBA").save(buffer, format="PNG", optimize=True)
                extension = "png"
            else:
                image.convert("RGB").save(
                    buffer,
                    format="JPEG",
                    quality=JPEG_QUALITY,
                    optimize=True,
                    progressive=True,
                )
                extension = "jpg"
    except UnidentifiedImageError as exc:
        raise AssetError(f"无法识别的图片格式：{source_path.name}") from exc
    except OSError as exc:
        raise AssetError(f"读取图片失败：{exc}") from exc

    data = buffer.getvalue()
    digest = hashlib.sha1(data).hexdigest()[:8]
    filename = f"{kind}-{digest}.{extension}"
    target_dir = covers_dir(flavor, root=root)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / filename
    if not target.is_file():
        target.write_bytes(data)
    return f"asset://assets/{flavor}/{filename}", target


def asset_path(ref: str, *, root: Path | None = None) -> Path | None:
    """把 `asset://assets/<flavor>/<filename>` 解析为本地路径；越界/无法识别返回 None。"""
    parsed = split_asset_ref(ref)
    if parsed is None:
        return None
    flavor, filename = parsed
    base = (libraries_root(root) / LIBRARIES_DIR / flavor).resolve()
    target = (covers_dir(flavor, root=root) / filename).resolve()
    if base != target and base not in target.parents:
        return None
    return target


def unused_assets(config: dict, *, flavor: str, root: Path | None = None) -> list[Path]:
    """libraries/<flavor>/covers/ 下存在、但当前配置没有引用的文件。"""
    used = {
        filename
        for ref in collect_asset_refs(config)
        if (parsed := split_asset_ref(ref)) is not None and parsed[0] == flavor
        for filename in (parsed[1],)
    }
    directory = covers_dir(flavor, root=root)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.iterdir() if path.is_file() and path.name not in used)
