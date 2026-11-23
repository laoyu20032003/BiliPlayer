"""导出 .bilicfg 配置包：ZIP + manifest + 逐文件 sha256。"""

from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .assets import collect_asset_refs, covers_dir, split_asset_ref


class BundleError(Exception):
    pass


@dataclass
class ExportResult:
    path: Path
    size: int
    files: list[str] = field(default_factory=list)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def export_bundle(
    config: dict[str, Any],
    out_path: Path | str,
    *,
    root: Path | str | None = None,
) -> ExportResult:
    """把 config 与引用到的本地资源打成一个 .bilicfg。

    root 为仓库根（其下应有 libraries/<flavor>/covers/）。引用了 asset:// 但
    找不到文件时抛出 BundleError，避免导出坏包。
    """
    out = Path(out_path)
    config_bytes = (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    asset_files: dict[str, bytes] = {}
    missing: list[str] = []
    for ref in collect_asset_refs(config):
        parsed = split_asset_ref(ref)
        if parsed is None:
            missing.append(ref)
            continue
        flavor, filename = parsed
        relative = ref[len("asset://") :]
        source = covers_dir(flavor, root=Path(root) if root else None) / filename
        if not source.is_file():
            missing.append(ref)
            continue
        asset_files[relative] = source.read_bytes()
    if missing:
        raise BundleError("以下资源缺失，无法导出：\n" + "\n".join(missing[:10]))

    files = [
        {
            "path": "config.json",
            "bytes": len(config_bytes),
            "sha256": _sha256(config_bytes),
        }
    ]
    for relative, data in sorted(asset_files.items()):
        files.append({"path": relative, "bytes": len(data), "sha256": _sha256(data)})

    manifest = {
        "format": "bilicfg",
        "formatVersion": 1,
        "schemaVersion": config.get("schemaVersion", "1.0"),
        "configFile": "config.json",
        "bundleVersion": (config.get("meta") or {}).get("version", "0.0.0"),
        "createdAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "createdBy": "BiliManager 0.1.0",
        "files": files,
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    tmp = out.with_name(out.name + ".tmp")
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", manifest_bytes)
            archive.writestr("config.json", config_bytes)
            for relative, data in sorted(asset_files.items()):
                archive.writestr(relative, data)
        tmp.replace(out)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise BundleError(f"写入配置包失败：{exc}") from exc

    return ExportResult(path=out, size=out.stat().st_size, files=[entry["path"] for entry in files])
