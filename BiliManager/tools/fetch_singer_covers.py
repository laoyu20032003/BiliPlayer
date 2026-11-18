#!/usr/bin/env python3
"""为「歌坛名人」「古风名人」等目录下的歌手批量获取网易云头像封面。

用法（在 BiliManager 目录下执行）：
  py -3.12 tools/fetch_singer_covers.py --dry-run
  py -3.12 tools/fetch_singer_covers.py
  py -3.12 tools/fetch_singer_covers.py --only 蔡琴
  py -3.12 tools/fetch_singer_covers.py --limit 10
  py -3.12 tools/fetch_singer_covers.py --singer-dirs 古风名人

流程：
  1. 读 BiliPlayerData/MusicLibrary.json，找到歌手目录（默认 歌坛名人 + 古风名人）。
  2. 对每个无 cover 的歌手子目录，搜网易云歌手(type=100)取头像 URL。
  3. 下载到临时文件，用 import_image 导入到 BiliManager/assets/（与编辑器封面选择一致）。
  4. 把目录 cover 写成 asset://assets/xxx.jpg，写回 JSON。
  5. 搜不到/名字对不上的跳过，最后打印待人工核对清单。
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
DEFAULT_JSON = PROJECT_ROOT / "BiliPlayerData" / "MusicLibrary.json"
DEFAULT_SINGER_DIRS = ["传奇歌手", "内地歌手", "港台歌手", "古风歌手", "华裔歌手", "欧美歌手", "日韩歌手"]

sys.path.insert(0, str(PROJECT_ROOT))

from bilimgr.assets import AssetError, import_image  # noqa: E402

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": USER_AGENT, "Referer": "https://music.163.com/"}

# 用户数据里的名字与网易云规范名不一致时，这里指定搜索词。
OVERRIDES = {
    "叶倩文": "叶蒨文",
    # 日韩歌手：网易云用日文名/英文名
    "滨崎步": "浜崎あゆみ",
    "美依礼芽": "MARiA",
    "山口百惠": "山口百恵",
    "宇多田光": "宇多田ヒカル",
    "中岛美雪": "中島みゆき",
}


def _normalize(name: str) -> str:
    text = name.strip().lower()
    for suffix in ("乐队", "组合", "乐团", "band", "group"):
        if text.endswith(suffix):
            text = text[: -len(suffix)]
            break
    return "".join(ch for ch in text if ch.isalnum())


def _name_matches(needle: str, artist: str) -> bool:
    a = _normalize(needle)
    b = _normalize(artist)
    if not a or not b:
        return False
    return a == b or a in b or b in a


def _search_terms(name: str) -> list[str]:
    """生成候选搜索词：原名 + 拆出的英文/中文部分（处理「Alicia Keys 艾丽西亚·凯斯」这类组合名）。"""
    terms = [name]
    parts = name.split()
    if len(parts) > 1:
        ascii_parts = [p for p in parts if p.isascii()]
        non_ascii_parts = [p for p in parts if not p.isascii()]
        for extra in (" ".join(ascii_parts), " ".join(non_ascii_parts)):
            if extra and extra not in terms:
                terms.append(extra)
    return terms


def search_artist_portrait(name: str) -> str | None:
    """搜网易云歌手，返回头像 URL；找不到或名字对不上返回 None。"""
    for term in _search_terms(name):
        try:
            resp = httpx.get(
                "https://music.163.com/api/search/get",
                params={"s": term, "type": 100, "limit": 1},
                headers=HEADERS,
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            continue
        artists = (data.get("result") or {}).get("artists") or []
        if not artists:
            continue
        artist = artists[0]
        if not _name_matches(term, artist.get("name")):
            continue
        return artist.get("picUrl") or artist.get("img1v1Url")
    return None


def _editor_running() -> bool:
    """检测是否有 BiliManager 编辑器（pythonw）在运行。"""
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


def _prepare_avatar(data: bytes, max_edge: int = 512) -> bytes:
    """缩放 + 去透明底，转成 RGB JPEG，避免头像存成巨大的 PNG。"""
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
    parser = argparse.ArgumentParser(description="为歌手批量获取网易云头像封面")
    parser.add_argument("--json", default=str(DEFAULT_JSON), help="配置文件路径")
    parser.add_argument(
        "--singer-dirs",
        default=",".join(DEFAULT_SINGER_DIRS),
        help="歌手所在目录名（逗号分隔）",
    )
    parser.add_argument("--only", help="只处理某个歌手名")
    parser.add_argument("--force", action="store_true", help="重新处理已有封面的歌手")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不下载不写文件")
    parser.add_argument("--limit", type=int, default=0, help="最多处理 N 个")
    parser.add_argument("--delay", type=float, default=0.3, help="每个请求间隔秒数")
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

    singer_dirs = [d.strip() for d in args.singer_dirs.split(",") if d.strip()]
    singers: list[tuple[str, dict]] = []
    for dir_name in singer_dirs:
        singer_dir = find_album(root, dir_name)
        if singer_dir is None:
            print(f"找不到目录：{dir_name}")
            continue
        if args.force:
            subs = list(singer_dir.get("albums") or [])
        else:
            subs = [
                a
                for a in (singer_dir.get("albums") or [])
                if not (a.get("cover") or "").strip()
            ]
        singers.extend((dir_name, a) for a in subs)

    if args.only:
        singers = [(d, a) for d, a in singers if (a.get("title") or "") == args.only]
    if args.limit:
        singers = singers[: args.limit]

    print(f"待处理：{len(singers)} 个歌手\n")

    updated = 0
    skipped: list[tuple[str, str]] = []
    for _dir_name, singer in singers:
        name = str(singer.get("title") or singer.get("displayName") or "")
        url = search_artist_portrait(OVERRIDES.get(name, name))
        if not url:
            skipped.append((name, "搜不到或名字对不上"))
            print(f"[跳过] {name}")
            time.sleep(args.delay)
            continue
        if args.dry_run:
            print(f"[dry-run] {name} -> {url}")
            updated += 1
            time.sleep(args.delay)
            continue
        try:
            resp = httpx.get(url, headers=HEADERS, timeout=30, follow_redirects=True)
            resp.raise_for_status()
        except Exception as exc:
            skipped.append((name, f"下载失败：{exc}"))
            print(f"[下载失败] {name}: {exc}")
            time.sleep(args.delay)
            continue
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(_prepare_avatar(resp.content))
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
        singer["cover"] = ref
        updated += 1
        print(f"[OK] {name} -> {ref}")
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
