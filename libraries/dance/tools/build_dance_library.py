#!/usr/bin/env python3
"""构建 DanceLibrary.json（合集优先，防爆 JSON）。

流程：
  1. 建分类目录树；
  2. 对每个 UP 主拉合集列表，按关键词相关性过滤；
  3. 合集作为可刷新目录（source.kind=collection）挂到对应分类下，内容不展开。

用法（在 libraries/dance 目录下执行）：
  py -3.12 tools/build_dance_library.py --build
  py -3.12 tools/build_dance_library.py --dry-run
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

FLAVOR_DIR = Path(__file__).resolve().parents[1]  # libraries/dance
REPO_ROOT = FLAVOR_DIR.parents[1]  # 仓库根
BILI_MGR = REPO_ROOT / "BiliManager"

import sys  # noqa: E402

sys.path.insert(0, str(BILI_MGR))

from bilimgr.bili.api import BiliClient, BiliError  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402
from bilimgr.document import LibraryDocument, utc_now  # noqa: E402

# leaf 目录路径（"/" 表示嵌套）
LEAF_DIRS = [
    "双人舞/国标·拉丁",
    "双人舞/国标·标准",
    "双人舞/交谊舞·社交舞",
    "民族舞/藏族",
    "民族舞/蒙古族",
    "民族舞/新疆舞",
    "民族舞/西藏舞",
    "街舞",
    "K-pop·韩舞",
    "中国舞·古典舞",
    "爵士舞",
    "芭蕾",
    "现代舞·当代舞",
    "网红舞蹈",
]

# (leaf 路径, up_mid, up_name)
UPS = [
    ("双人舞/国标·拉丁", 2098781026, "欧阳诺一"),
    ("双人舞/国标·标准", 51559454, "小木可可可可"),
    ("双人舞/交谊舞·社交舞", 352763195, "will00"),
    ("双人舞/交谊舞·社交舞", 3546837665450704, "银河-穿越时空"),
    ("民族舞/新疆舞", 3496576, "听风鸽鸽"),
    ("民族舞/藏族", 487524791, "与时俱进的pr"),
    ("民族舞/蒙古族", 487524791, "与时俱进的pr"),
    ("民族舞/藏族", 1178303585, "慢病高血压"),
    ("民族舞/蒙古族", 27616741, "不腐T皿T"),
    ("民族舞/蒙古族", 25079941, "祁小蝉"),
    ("民族舞/西藏舞", 1960032367, "全景运动链"),
    ("街舞", 3546968974428815, "Zingogogo"),
    ("街舞", 371534723, "RedRicer红米"),
    ("K-pop·韩舞", 211381797, "苏司喵"),
    ("K-pop·韩舞", 399344612, "Yoozi佑子"),
    ("K-pop·韩舞", 39630382, "大白鲸鲸"),
    ("中国舞·古典舞", 3546601645672882, "月隐之"),
    ("中国舞·古典舞", 413982987, "夜半未眠"),
    ("中国舞·古典舞", 1374694835, "北京舞蹈学院"),
    ("中国舞·古典舞", 1278587935, "北舞-舞蹈剧场"),
    ("中国舞·古典舞", 15403799, "NATALIE_XXX"),
    ("爵士舞", 361075874, "KittyTT-"),
    ("芭蕾", 3546868864780494, "万事如番茄"),
    ("芭蕾", 6611582, "本Mew"),
    ("芭蕾", 6972481, "thisislongenough"),
    ("现代舞·当代舞", 320712669, "Emma-iric"),
    ("现代舞·当代舞", 102668839, "跳舞的端端"),
    ("现代舞·当代舞", 1374694835, "北京舞蹈学院"),
    ("网红舞蹈", 208121733, "学习坊"),
    ("网红舞蹈", 372053713, "璇子舞蹈"),
    ("网红舞蹈", 3634099214113696, "Outlier奥迪"),
]

# 相关性过滤：标题里命中任一词才保留
KEYWORDS = {
    "双人舞/国标·拉丁": ["拉丁", "伦巴", "恰恰", "桑巴", "牛仔", "斗牛", "国标"],
    "双人舞/国标·标准": ["标准", "华尔兹", "探戈", "狐步", "快步", "维也纳", "摩登"],
    "双人舞/交谊舞·社交舞": ["交谊", "社交", "慢三", "慢四", "吉特巴", "三步", "四步"],
    "民族舞/藏族": ["藏族", "藏舞", "锅庄", "弦子"],
    "民族舞/蒙古族": ["蒙古", "蒙族"],
    "民族舞/新疆舞": ["新疆", "维吾", "维吾尔"],
    "民族舞/西藏舞": ["西藏", "藏舞", "锅庄"],
    "街舞": ["街舞", "breaking", "popping", "hiphop", "locking", "霹雳舞", "urban"],
    "K-pop·韩舞": ["韩舞", "kpop", "k-pop", "女团", "男团", "燃脂"],
    "中国舞·古典舞": ["古典", "身韵", "汉唐", "桃李杯", "中国舞", "民族民间"],
    "爵士舞": ["爵士", "jazz"],
    "芭蕾": ["芭蕾", "基训"],
    "现代舞·当代舞": ["现代舞", "当代舞", "现代"],
    "网红舞蹈": ["热门", "手势舞", "编舞", "抖音", "抖舞", "网红"],
}


def _relevant(leaf: str, title: str) -> bool:
    text = (title or "").lower()
    return any(k.lower() in text for k in KEYWORDS.get(leaf, []))


def build_tree(doc: LibraryDocument) -> dict[str, dict]:
    root = doc.root
    dirs: dict[str, dict] = {}
    for path in LEAF_DIRS:
        parts = path.split("/")
        parent = root
        for i, part in enumerate(parts):
            key = "/".join(parts[: i + 1])
            if key in dirs:
                parent = dirs[key]
            else:
                album = doc.make_album(part)
                parent.setdefault("albums", []).append(album)
                dirs[key] = album
                parent = album
    return dirs


def main() -> int:
    parser = argparse.ArgumentParser(description="构建舞蹈库")
    parser.add_argument("--build", action="store_true", help="生成 DanceLibrary.json")
    parser.add_argument("--json", default=str(FLAVOR_DIR / "config.json"))
    parser.add_argument("--max-collections", type=int, default=8, help="每个 UP 主最多收 N 个合集")
    parser.add_argument("--delay", type=float, default=0.3)
    args = parser.parse_args()

    doc = LibraryDocument.new("舞蹈")
    dirs = build_tree(doc)

    client = BiliClient(cookies=SessionStore().load())
    added = 0
    errors: list[str] = []
    seen_season: set[int] = set()
    try:
        for leaf, mid, name in UPS:
            try:
                cols = client.fetch_user_collections(mid)
            except BiliError as exc:
                errors.append(f"{name}: {exc}")
                continue
            leaf_album = dirs[leaf]
            for s in (cols.get("seasons") or [])[: args.max_collections]:
                sid = s.get("seasonId")
                if not sid or sid in seen_season:
                    continue
                if not _relevant(leaf, s.get("title") or ""):
                    continue
                seen_season.add(int(sid))
                title = str(s.get("title") or f"合集 {sid}")
                album = doc.make_album(title[:40])
                source = {
                    "kind": "collection",
                    "mid": mid,
                    "seasonId": int(sid),
                    "title": title[:80],
                    "updatedAt": utc_now(),
                }
                album["source"] = source
                if s.get("cover"):
                    album["cover"] = s["cover"]
                album["items"] = []
                if s.get("total"):
                    album["x-total"] = int(s["total"])
                leaf_album.setdefault("albums", []).append(album)
                added += 1
                print(f"[OK] {leaf}  <- {title[:30]} ({s.get('total')} 集)")
            time.sleep(args.delay)
    finally:
        client.close()

    print(f"\n共添加 {added} 个合集。")
    if errors:
        print("失败：")
        for e in errors:
            print("  -", e)

    if args.build:
        issues = doc.validate()
        if issues:
            print("校验问题：")
            for issue in issues[:20]:
                print("  ", issue)
            return 1
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(out)
        print(f"\n已生成 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
