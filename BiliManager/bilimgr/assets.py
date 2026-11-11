"""封面等资源的导入、路径解析与“未使用资源”统计。

约定：所有 `asset://assets/...` 资源都放在项目根的 `assets/` 下，
文件名按内容哈希生成，重复导入自动去重；导出时只打包被配置引用的文件。
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .bundle import collect_asset_refs

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAX_EDGE = 2560
JPEG_QUALITY = 86


class AssetError(Exception):
    pass


def assets_root(root: Path | None = None) -> Path:
    return (root or PROJECT_ROOT).resolve()


def ensure_assets_dir(root: Path | None = None) -> Path:
    directory = assets_root(root) / "assets"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def import_image(
    source: Path | str,
    *,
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
    target_dir = ensure_assets_dir(root)
    target = target_dir / filename
    if not target.is_file():
        target.write_bytes(data)
    return f"asset://assets/{filename}", target


def asset_path(ref: str, *, root: Path | None = None) -> Path | None:
    """把 asset:// 引用解析为本地路径；越界或非 asset 引用返回 None。"""
    if not ref.startswith("asset://"):
        return None
    relative = ref[len("asset://") :]
    base = assets_root(root)
    target = (base / relative).resolve()
    if base != target and base not in target.parents:
        return None
    return target


def unused_assets(config: dict, *, root: Path | None = None) -> list[Path]:
    """assets/ 下存在、但当前配置没有引用的文件。"""
    used = {ref[len("asset://") :] for ref in collect_asset_refs(config)}
    directory = assets_root(root) / "assets"
    if not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.iterdir()
        if path.is_file() and f"assets/{path.name}" not in used
    )
