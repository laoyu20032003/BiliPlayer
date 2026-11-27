#!/usr/bin/env python3
"""网易云歌手资料采集（暂存到 data/，不写 config.json）。

为 music 库中每个实体歌手（排除 link 快捷方式）采集：
  1. 搜索 -> 匹配网易云 id 与详情字段（头像/别名/译名/作品量）
  2. 抓取服务端渲染页 /artist/desc?id= 的 <meta name="description">，
     作为歌手简介主来源（编辑级、人人都有、通常 200 字、文档端点不被限流）
  3. 尽力取 /api/artist/introduction 完整分节（人物简介/早年经历/演艺经历…）；
     该 JSON 接口被限流时返回 code=405，仅标记 sectionsStatus，不影响主记录。

断点续跑：
  - 终态（默认跳过）：ok / no_match
  - --sections-only：只补缺失的完整分节，限流解除后用，不重做搜索/简介
  - --force：全部重采

输出（libraries/music/data/）：
  netease_singers.json   全量结构化记录（含完整分节，无信息损失）
  netease_singers.csv    扁平速览

用法（Python 3.14）：
  py -3.14 libraries/music/tools/fetch_netease_artists.py
  py -3.14 ... --sections-only
  py -3.14 ... --limit 20 --dry-run
"""
from __future__ import annotations

import argparse
import csv
import html as html_lib
import json
import random
import re
import sys
import time
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[3]          # D:\GitHub\BiliPlayer
BILIMGR_DIR = REPO_ROOT / "BiliManager"
sys.path.insert(0, str(BILIMGR_DIR))
from tools.fetch_covers import (  # noqa: E402
    NETEASE_HEADERS,
    SINGER_OVERRIDES,
    _name_matches,
    _search_terms,
)

FLAVOR_DIR = REPO_ROOT / "libraries" / "music"
DATA_DIR = FLAVOR_DIR / "data"
OUT_JSON = DATA_DIR / "netease_singers.json"
OUT_CSV = DATA_DIR / "netease_singers.csv"

SINGER_CATEGORIES = ["传奇歌手", "内地歌手", "港台歌手", "古风歌手", "华裔歌手"]
TERMINAL = {"ok", "no_match"}
META_RE = re.compile(r'<meta name="description" content="([^"]*)"')


# ----------------------------------------------------------------- 输入歌手
def load_singer_list() -> list[dict]:
    cfg = json.loads((FLAVOR_DIR / "config.json").read_text(encoding="utf-8"))
    tops = {a["title"]: a for a in cfg["library"]["root"].get("albums") or []}
    out: list[dict] = []
    for cat in SINGER_CATEGORIES:
        for s in tops[cat].get("albums") or []:
            out.append({"category": cat, "node": s})
    for region in tops["外国歌手"].get("albums") or []:
        for s in region.get("albums") or []:
            out.append({"category": f"外国歌手/{region['title']}", "node": s})
    return [x for x in out if not x["node"].get("link")]


# ----------------------------------------------------------------- 接口
def get_json(client: httpx.Client, url: str, params: dict, tries: int = 3):
    last = None
    for n in range(tries):
        try:
            r = client.get(url, params=params)
            r.raise_for_status()
            return r.json()
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (n + 1))
    raise last  # type: ignore[misc]


def search_artist(client: httpx.Client, name: str):
    for term in _search_terms(name):
        data = get_json(client, "https://music.163.com/api/search/get",
                        {"s": term, "type": 100, "limit": 5})
        for a in (data.get("result") or {}).get("artists") or []:
            if _name_matches(term, a.get("name", "")):
                return a
    return None


def fetch_meta(client: httpx.Client, aid: int) -> str:
    r = client.get("https://music.163.com/artist/desc", params={"id": aid})
    m = META_RE.search(r.text)
    if not m:
        return ""
    text = html_lib.unescape(m.group(1))
    return " ".join(text.split())[:300]


def fetch_sections(client: httpx.Client, aid: int, schedule=(2, 5)):
    """返回 (secs, status)。status: ok / empty / rate_limited。
    schedule 为每次 405/异常后的等待秒数；主运行传短表快速跳过，
    --sections-only 补全传长表 (5,15,30,60)。"""
    for wait in schedule:
        try:
            data = client.get(
                "https://music.163.com/api/artist/introduction",
                params={"id": aid}).json()
        except Exception:  # noqa: BLE001
            time.sleep(wait)
            continue
        code = data.get("code")
        if code == 405:
            time.sleep(wait)
            continue
        if code == 200:
            secs = data.get("introduction") or []
            return secs, ("ok" if secs else "empty")
        time.sleep(wait)
    return None, "rate_limited"


# ----------------------------------------------------------------- 记录
def build_full(client: httpx.Client, category: str, node: dict) -> dict:
    title = node["title"]
    artist = search_artist(client, SINGER_OVERRIDES.get(title, title))
    if not artist:
        return {"libraryTitle": title, "category": category, "status": "no_match",
                "netease": None, "description": "", "descriptionSource": None,
                "sections": None, "sectionsStatus": None}
    aid = artist["id"]
    netease = {k: artist.get(k) for k in
               ("id", "name", "picUrl", "alias", "alia", "transNames",
                "albumSize", "musicSize", "mvSize", "fansSize")}
    desc = fetch_meta(client, aid)
    # 主运行不取分节（JSON 接口易限流），留给 --sections-only 补全
    return {"libraryTitle": title, "category": category, "status": "ok",
            "netease": netease, "description": desc,
            "descriptionSource": "meta" if desc else None,
            "sections": None, "sectionsStatus": "pending"}


def build_sections_only(client: httpx.Client, prior: dict) -> dict:
    rec = dict(prior)
    aid = rec["netease"]["id"]
    sections, status = fetch_sections(client, aid, schedule=(5, 15, 30, 60))
    if status in ("ok", "empty"):
        rec["sections"] = sections
    rec["sectionsStatus"] = status
    return rec


# ----------------------------------------------------------------- 主流程
def main() -> int:
    ap = argparse.ArgumentParser(description="网易云歌手资料采集（暂存 data/）")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--delay", type=float, default=1.0,
                    help="基础间隔秒，实际叠加 0~0.7s 抖动")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--sections-only", action="store_true",
                    help="只补缺失完整分节")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prior: dict[str, dict] = {}
    if OUT_JSON.exists() and not args.force:
        for rec in json.loads(OUT_JSON.read_text(encoding="utf-8")):
            prior[rec["libraryTitle"]] = rec

    singers = load_singer_list()
    if args.limit:
        singers = singers[: args.limit]

    records: list[dict] = []
    counts: dict[str, int] = {}
    streak_limit = 0
    with httpx.Client(headers=NETEASE_HEADERS, timeout=25, follow_redirects=True) as client:
        for idx, item in enumerate(singers, 1):
            title = item["node"]["title"]
            old = prior.get(title)
            if args.sections_only:
                if old and old.get("sections") is not None:
                    rec = old                                   # 已有分节，跳过
                elif old and old.get("netease"):
                    rec = build_sections_only(client, old)
                    time.sleep(args.delay + random.uniform(0, 0.7))
                else:
                    rec = {"libraryTitle": title, "category": item["category"],
                           "status": "error", "error": "无基础记录，先全量跑"}
            else:
                if old and old.get("status") in TERMINAL and not args.force:
                    rec = old
                else:
                    try:
                        rec = build_full(client, item["category"], item["node"])
                    except Exception as exc:  # noqa: BLE001
                        rec = {"libraryTitle": title, "category": item["category"],
                               "status": "error", "error": str(exc)}
                    time.sleep(args.delay + random.uniform(0, 0.7))
            if rec.get("sectionsStatus") == "rate_limited":
                streak_limit += 1
            else:
                streak_limit = 0
            key = rec["status"] + ("/" + rec["sectionsStatus"]
                                   if rec.get("sectionsStatus") else "")
            counts[key] = counts.get(key, 0) + 1
            records.append(rec)
            if idx % 20 == 0 or rec["status"] != "ok":
                print(f"[{idx}/{len(singers)}] {title}: {key}")
            if streak_limit >= 3:
                print("连续限流，熔断冷却 60s …")
                time.sleep(60)
                streak_limit = 0
            if not args.dry_run:
                OUT_JSON.write_text(
                    json.dumps(records, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")

    if args.dry_run:
        print("dry-run 计数：", counts)
        return 0

    OUT_JSON.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["库内名", "分类", "状态", "分节", "网易名", "id", "简介字数", "简介"])
        for r in records:
            ne = r.get("netease")
            w.writerow([
                r["libraryTitle"], r["category"], r["status"],
                r.get("sectionsStatus"),
                ne.get("name") if ne else "", ne.get("id") if ne else "",
                len(r.get("description") or ""), r.get("description"),
            ])
    print("\n计数：", json.dumps(counts, ensure_ascii=False))
    print("写出：", OUT_JSON)
    print("写出：", OUT_CSV)
    for st in ("no_match", "error"):
        names = [r["libraryTitle"] for r in records if r["status"] == st]
        if names:
            print(f"{st} ({len(names)}): {'、'.join(names)}")
    miss_sec = [r["libraryTitle"] for r in records
                if r.get("sectionsStatus") == "rate_limited"]
    if miss_sec:
        print(f"分节待补 ({len(miss_sec)}): {'、'.join(miss_sec[:40])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
