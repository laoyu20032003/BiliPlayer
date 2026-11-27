#!/usr/bin/env python3
"""统一封面抓取工具：按 flavor 自动选择封面来源。

- music  → 网易云歌手头像（歌手子目录）
- story  → 百度百科肖像（B 站封面兜底，第一级目录）
- 其它   → 百度百科（同 story）

用法（在 BiliManager 目录下执行）：
  py -3.12 tools/fetch_covers.py --flavor music
  py -3.12 tools/fetch_covers.py --json libraries/story/config.json --only 单田芳
  py -3.12 tools/fetch_covers.py --flavor music --dry-run --limit 5
  py -3.12 tools/fetch_covers.py --source baike --json libraries/drama/config.json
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
sys.path.insert(0, str(PROJECT_ROOT))

from bilimgr.assets import AssetError, import_image  # noqa: E402
from bilimgr.bili.api import BiliClient  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
NETEASE_HEADERS = {"User-Agent": USER_AGENT, "Referer": "https://music.163.com/"}
BAIKE_HEADERS = {"User-Agent": USER_AGENT, "Referer": "https://baike.baidu.com/"}

DEFAULT_SINGER_DIRS = ["传奇歌手", "内地歌手", "港台歌手", "古风歌手", "华裔歌手", "欧美歌手", "日韩歌手"]
SKIP_DIRS = {"综合评书"}
FLAVOR_SOURCE = {"music": "netease", "story": "baike"}

# 目录名与实际检索词不一致时，在这里指定。
SINGER_OVERRIDES = {
    "叶倩文": "叶蒨文",
    "滨崎步": "浜崎あゆみ",
    "美依礼芽": "MARiA",
    "山口百惠": "山口百恵",
    "宇多田光": "宇多田ヒカル",
    "中岛美雪": "中島みゆき",
    "松隆子": "松たか子",
}
STORY_OVERRIDES = {
    "连丽茹": "连丽如",
}


# ------------------------------------------------------------------ 通用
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


def _prepare_image(data: bytes, max_edge: int = 512) -> bytes:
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


# ------------------------------------------------------------------ 网易云（music）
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
    for term in _search_terms(name):
        try:
            resp = httpx.get(
                "https://music.163.com/api/search/get",
                params={"s": term, "type": 100, "limit": 1},
                headers=NETEASE_HEADERS,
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


# ------------------------------------------------------------------ 百度百科（story / 其它）
def search_baike_portrait(name: str) -> str | None:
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
    return data.get("image_url") or data.get("image") or None


def search_bili_cover(name: str) -> str | None:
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


# ------------------------------------------------------------------ 目标收集
def _collect_targets(source: str, root: dict, args) -> list[tuple[str | None, dict]]:
    if source == "netease":
        dirs = [d.strip() for d in args.singer_dirs.split(",") if d.strip()]
        targets: list[tuple[str | None, dict]] = []
        for dir_name in dirs:
            singer_dir = find_album(root, dir_name)
            if singer_dir is None:
                print(f"找不到目录：{dir_name}")
                continue
            subs = list(singer_dir.get("albums") or [])
            if not args.force:
                subs = [a for a in subs if not (a.get("cover") or "").strip()]
            targets.extend((dir_name, a) for a in subs)
        return targets
    dirs = [a for a in (root.get("albums") or []) if (a.get("title") or "") not in SKIP_DIRS]
    if not args.force:
        dirs = [a for a in dirs if not (a.get("cover") or "").strip()]
    return [(None, a) for a in dirs]


def _search_url(source: str, name: str) -> tuple[str | None, str]:
    if source == "netease":
        return search_artist_portrait(SINGER_OVERRIDES.get(name, name)), "网易云"
    key = STORY_OVERRIDES.get(name, name)
    url = search_baike_portrait(key)
    if url:
        return url, "百科"
    return search_bili_cover(key), "B站"


# ------------------------------------------------------------------ 主流程
def main() -> int:
    parser = argparse.ArgumentParser(description="统一封面抓取：按 flavor 自动选来源")
    parser.add_argument("--json", help="配置文件路径（libraries/<flavor>/config.json）")
    parser.add_argument("--flavor", help="flavor 名（story/music/drama/dance）")
    parser.add_argument("--source", choices=["netease", "baike"], help="覆盖默认来源")
    parser.add_argument("--singer-dirs", default=",".join(DEFAULT_SINGER_DIRS),
                        help="歌手目录名（逗号分隔，仅 netease）")
    parser.add_argument("--only", help="只处理某个目录名")
    parser.add_argument("--force", action="store_true", help="重新处理已有封面的目录")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不下载不写文件")
    parser.add_argument("--limit", type=int, default=0, help="最多处理 N 个")
    parser.add_argument("--delay", type=float, default=0.4, help="每个请求间隔秒数")
    args = parser.parse_args()

    if args.json:
        json_path = Path(args.json)
    elif args.flavor:
        json_path = PROJECT_ROOT.parent / "libraries" / args.flavor / "config.json"
    else:
        print("需要 --json 或 --flavor")
        return 1

    flavor = args.flavor or json_path.parent.name
    source = args.source or FLAVOR_SOURCE.get(flavor, "baike")

    if _editor_running():
        print("⚠ 检测到 BiliManager 编辑器（pythonw）正在运行。")
        print("  编辑器保存时会覆盖本脚本的修改，建议先关闭编辑器再运行。\n")

    if not json_path.is_file():
        print(f"找不到配置文件：{json_path}")
        return 1
    data = json.loads(json_path.read_text(encoding="utf-8"))
    root = data["library"]["root"]

    targets = _collect_targets(source, root, args)
    if args.only:
        targets = [t for t in targets if (t[1].get("title") or "") == args.only]
    if args.limit:
        targets = targets[: args.limit]

    print(f"flavor={flavor} 来源={source} 待处理：{len(targets)} 个\n")

    updated = 0
    skipped: list[tuple[str, str]] = []
    for _parent, album in targets:
        name = str(album.get("title") or album.get("displayName") or "")
        url, src_label = _search_url(source, name)
        if not url:
            skipped.append((name, "搜不到或名字对不上"))
            print(f"[跳过] {name}")
            time.sleep(args.delay)
            continue
        if args.dry_run:
            print(f"[dry-run] {name} ({src_label}) -> {url}")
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
            ref, _path = import_image(tmp_path, flavor=flavor)
        except AssetError as exc:
            skipped.append((name, f"导入失败：{exc}"))
            print(f"[导入失败] {name}: {exc}")
            tmp_path.unlink(missing_ok=True)
            time.sleep(args.delay)
            continue
        tmp_path.unlink(missing_ok=True)
        album["cover"] = ref
        updated += 1
        print(f"[OK] {name} ({src_label}) -> {ref}")
        time.sleep(args.delay)

    if not args.dry_run and updated:
        json_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"\n已更新 {updated} 个封面，写回 {json_path}")

    if skipped:
        print(f"\n待人工核对 {len(skipped)} 个：")
        for name, reason in skipped:
            print(f"  - {name}: {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
