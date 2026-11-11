from __future__ import annotations

from pathlib import Path

from PIL import Image

from bilimgr.assets import AssetError, asset_path, import_image, unused_assets


def _config_with_no_assets() -> dict:
    return {
        "schemaVersion": "1.0",
        "meta": {"id": "t", "name": "t", "version": "0.1.0", "updatedAt": "2026-11-11T00:00:00Z"},
        "library": {"root": {"id": "root", "title": "库"}},
    }


def test_import_resizes_and_dedupes(tmp_path: Path) -> None:
    source = tmp_path / "big.png"
    Image.new("RGB", (3000, 1000), (220, 40, 90)).save(source)

    ref, path = import_image(source, root=tmp_path, max_edge=2560)
    assert ref.startswith("asset://assets/cover-")
    assert path.is_file()
    with Image.open(path) as image:
        assert max(image.size) == 2560

    ref_again, path_again = import_image(source, root=tmp_path, max_edge=2560)
    assert ref_again == ref
    assert path_again == path
    assert len(list((tmp_path / "assets").iterdir())) == 1


def test_asset_path_and_unused(tmp_path: Path) -> None:
    source = tmp_path / "cover.png"
    Image.new("RGBA", (200, 120), (0, 0, 0, 0)).save(source)
    ref, path = import_image(source, root=tmp_path)

    assert asset_path(ref, root=tmp_path) == path
    assert asset_path("asset://../secret.png", root=tmp_path) is None
    assert asset_path("https://example.com/a.jpg", root=tmp_path) is None

    assert unused_assets(_config_with_no_assets(), root=tmp_path) == [path]


def test_invalid_image_reports_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.png"
    bad.write_text("not an image", encoding="utf-8")
    try:
        import_image(bad, root=tmp_path)
    except AssetError:
        pass
    else:
        raise AssertionError("应当抛出 AssetError")
