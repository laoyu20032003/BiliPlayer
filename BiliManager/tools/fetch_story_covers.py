#!/usr/bin/env python3
"""为评书库根目录下的艺人批量获取封面。

流程：
  1. 读 BiliPlayerData/StoryLibrary.json，取根目录下无 cover 的子目录。
  2. 每个名字：先查百度百科肖像（BaikeLemmaCardApi）；查不到再兜底用 B 站搜索封面。
  3. 下载到临时文件，用 import_image 导入到 BiliManager/assets/。
  4. 把目录 cover 写成 asset://assets/xxx.jpg，写回 JSON。
  5. 非人名目录（综合评书）跳过；拿不到的最后打印待人工核对。

用法（在 BiliManager 目录下执行）：
  py -3.12 tools/fetch_story_covers.py --dry-run
  py -3.12 tools/fetch_story_covers.py
  py -3.12 tools/fetch_story_covers.py --only 单田芳
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSON = PROJECT_ROOT / "BiliPlayerData" / "StoryLibrary.json"
SKIP_DIRS = {"综合评书"}

sys.path.insert(0, str(PROJECT_ROOT))

from bilimgr.assets import AssetError, import_image  # noqa: E402
from bilimgr.bili.api import BiliClient  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
BAIKE_HEADERS = {"User-Agent": USER_AGENT, "Referer": "https://baike.baidu.com/"}

# 目录名与百科标准名不一致时，这里指定百科搜索词。
OVERRIDES = {
    "连丽茹": "连丽如",
}


def _editor_running() -> bool:
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq pythonw.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.lower()
    except Exception:
        return False
    return "pythonw.exe" in out


def find_album(node: dict, title: str) -> dict | None:
    for child in node.get("albums") or []:
        if (child.get("title") or "") == title:
            return child
        found = find_album(child, title)
        if found is not None:
            return found
    return None


def search_baike_portrait(name: str) -> str | None:
    """查百度百科肖像；拿不到返回 None。"""
    try:
        resp = httpx.get(
            "https://baike.baidu.com/api/openapi/BaikeLemmaCardApi",
            params={
                "scope": "103",
                "format": "json",
                "appid": "379020",
                "bk_key": name,
                "bk_length": "600",
            },
            headers=BAIKE_HEADERS,
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return None
    url = data.get("image_url") or data.get("image") or None
    return url or None


def search_bili_cover(name: str) -> str | None:
    """兜底：B 站搜索第一条视频封面。"""
    client = BiliClient(cookies=SessionStore().load())
    try:
        result = client.search_videos(name, page_size=1)
    except Exception:
        return None
    finally:
        client.close()
    items = result.get("items") or []
    if not items:
        return None
    cover = items[0].get("cover") or ""
    if not cover:
        return None
    return "https:" + cover if cover.startswith("//") else cover


def _prepare_image(data: bytes, max_edge: int = 512) -> bytes:
    """缩放 + 去透明底，转 RGB JPEG，避免存成巨大的 PNG。"""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception:
        return data
    if max(image.width, image.height) > max_edge:
        image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    if image.mode in ("RGBA", "LA", "P"):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
    elif image.mode != "RGB":
        image = image.convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=86)
    return buffer.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description="为评书艺人批量获取封面")
    parser.add_argument("--json", default=str(DEFAULT_JSON))
    parser.add_argument("--only", help="只处理某个目录名")
    parser.add_argument("--force", action="store_true", help="重新处理已有封面的目录")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不下载不写文件")
    parser.add_argument("--delay", type=float, default=0.4)
    args = parser.parse_args()

    if _editor_running():
        print("⚠ 检测到 BiliManager 编辑器（pythonw）正在运行。")
        print("  编辑器保存时会覆盖本脚本的修改，建议先关闭编辑器再运行。\n")

    json_path = Path(args.json)
    if not json_path.is_file():
        print(f"找不到配置文件：{json_path}")
        return 1

    data = json.loads(json_path.read_text(encoding="utf-8"))
    root = data["library"]["root"]

    dirs = [
        a
        for a in (root.get("albums") or [])
        if (a.get("title") or "") not in SKIP_DIRS
    ]
    if not args.force:
        dirs = [a for a in dirs if not (a.get("cover") or "").strip()]
    if args.only:
        dirs = [a for a in dirs if (a.get("title") or "") == args.only]

    print(f"待处理：{len(dirs)} 个目录\n")

    updated = 0
    skipped: list[tuple[str, str]] = []
    for album in dirs:
        name = str(album.get("title") or "")
        search_key = OVERRIDES.get(name, name)
        url = search_baike_portrait(search_key)
        source = "百科"
        if not url:
            url = search_bili_cover(search_key)
            source = "B站"
        if not url:
            skipped.append((name, "百科/B站都搜不到"))
            print(f"[跳过] {name}")
            time.sleep(args.delay)
            continue
        if args.dry_run:
            print(f"[dry-run] {name} ({source}) -> {url}")
            updated += 1
            time.sleep(args.delay)
            continue
        try:
            resp = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)
            resp.raise_for_status()
        except Exception as exc:
            skipped.append((name, f"下载失败：{exc}"))
            print(f"[下载失败] {name}: {exc}")
            time.sleep(args.delay)
            continue
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(_prepare_image(resp.content))
            tmp_path = Path(tmp.name)
        try:
            ref, _path = import_image(tmp_path)
        except AssetError as exc:
            skipped.append((name, f"导入失败：{exc}"))
            print(f"[导入失败] {name}: {exc}")
            tmp_path.unlink(missing_ok=True)
            time.sleep(args.delay)
            continue
        tmp_path.unlink(missing_ok=True)
        album["cover"] = ref
        updated += 1
        print(f"[OK] {name} ({source}) -> {ref}")
        time.sleep(args.delay)

    if not args.dry_run and updated:
        json_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\n已更新 {updated} 个封面，写回 {json_path}")

    if skipped:
        print(f"\n待人工核对 {len(skipped)} 个：")
        for name, reason in skipped:
            print(f"  - {name}: {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
