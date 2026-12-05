# -*- coding: utf-8 -*-
"""把「书法家」整棵树复制成「书法家2」，再按 B 站搜索填充视频。

规则（按用户要求）：
- 不改动「书法家」；新树节点全部换新 id，保留标题/简介/封面/子目录结构，items 清空后重填。
- 每位书法家：先搜 B 站（多个关键词变体），命中标题含其名（或字号）的结果；
- 优先合集：视频属于 UP 主「合集」(ugc_season) 的，建成 collection 节点；多 P 视频建成 videoGroup 节点；其余为单视频。
- 每人 10–20 个条目；凑不够 10 个的跳过并记录。

用法：
  py -3.12 tools/fill_shufajia2.py --clone
  py -3.12 tools/fill_shufajia2.py --fill [--limit 3] [--only 王羲之] [--force]
"""
from __future__ import annotations

import argparse
import copy
import json
import pathlib
import random
import re
import secrets
import shutil
import sys
import time
from datetime import datetime, timezone
from typing import Any

REPO = pathlib.Path(r"D:\GitHub\BiliPlayer")
BASE = REPO / "libraries" / "chinesecalligraphy"
CFG = BASE / "config.json"
REPORT = BASE / "tools" / "shufajia2_report.md"

sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.bili.api import BiliClient, BiliError, normalize_cover_url  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

TARGET_MIN, TARGET_MAX = 10, 18
INSPECT_MAX = 14          # 每人最多为检测合集而调 view 的次数
SLEEP_SEARCH = 1.2
SLEEP_VIEW = 0.35
EXTRA_ALIASES = {"毛泽东": ["毛体"]}

GOOD_WORDS = ("书法", "书法家", "临摹", "临写", "字帖", "碑", "墨迹", "手札", "尺牍",
              "行书", "草书", "楷书", "隶书", "篆书", "小楷", "作品", "欣赏", "讲解",
              "教程", "全集", "合集", "艺术")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load() -> dict[str, Any]:
    return json.loads(CFG.read_text(encoding="utf-8"))


def save(d: dict[str, Any]) -> None:
    CFG.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find(node: dict[str, Any], title: str) -> dict[str, Any] | None:
    if node.get("title") == title:
        return node
    for c in node.get("albums") or []:
        hit = find(c, title)
        if hit:
            return hit
    return None


def all_ids(root: dict[str, Any]) -> set[str]:
    out: set[str] = set()

    def walk(n: dict[str, Any]) -> None:
        if n.get("id"):
            out.add(str(n["id"]))
        for c in n.get("albums") or []:
            walk(c)
        for it in n.get("items") or []:
            if it.get("id"):
                out.add(str(it["id"]))

    walk(root)
    return out


def gen_id(prefix: str, used: set[str]) -> str:
    while True:
        cand = f"{prefix}_{secrets.token_hex(4)}"
        if cand not in used:
            used.add(cand)
            return cand


def reid(node: dict[str, Any], used: set[str]) -> dict[str, Any]:
    """深拷贝一棵子树并全部换新 id。"""
    clone = copy.deepcopy(node)
    clone["id"] = gen_id("alb", used)
    if "albums" in clone:
        clone["albums"] = [reid(a, used) for a in clone.get("albums") or []]
    if clone.get("items"):
        clone["items"] = []
    return clone


def aliases_of(title: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"[（）()]", title) if p.strip()]
    out = []
    for p in parts:
        if re.fullmatch(r"[约前?\d\-—至]+", p) or re.fullmatch(r"生卒不详", p):
            continue
        out.append(p)
    if out and out[0] in EXTRA_ALIASES:
        out += EXTRA_ALIASES[out[0]]
    return out or [title]


def clone(d: dict[str, Any]) -> None:
    root = d["library"]["root"]
    sf = find(root, "书法家")
    used = all_ids(root)
    target = find(root, "书法家2")
    kids = [reid(a, used) for a in sf.get("albums") or []]
    if target is not None:
        if target.get("albums"):
            print("「书法家2」已有子树，跳过复制")
            return
        target["albums"] = kids
        target.setdefault("items", [])
        new = target
    else:
        new = {
            "id": gen_id("alb", used),
            "title": "书法家2",
            "albums": kids,
            "items": [],
        }
        idx = next(i for i, a in enumerate(root["albums"]) if a.get("title") == "书法家")
        root["albums"].insert(idx + 1, new)
    bak = CFG.with_name(CFG.name + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(CFG, bak)
    save(d)
    print(f"已复制 {len(new['albums'])} 位书法家 → 书法家2（id={new['id']}），备份 {bak.name}")


# ------------------------------------------------------------------ 搜索与建节点

def make_client() -> BiliClient:
    client = BiliClient(cookies=dict(SessionStore().load()))
    client._client.get("https://www.bilibili.com/")  # 预热，取风控 cookie
    try:
        nav = client.nav()
        print("登录态:", nav.get("isLogin"), "| 用户名:", nav.get("uname"))
    except Exception as exc:  # noqa: BLE001
        print("nav 失败（继续）:", exc)
    return client


def search(client: BiliClient, kw: str, page: int = 1) -> list[dict[str, Any]]:
    last = None
    for wait in (0, 8, 20):
        if wait:
            time.sleep(wait)
        try:
            res = client.search_videos(kw, page=page, page_size=20)
            return res.get("items") or []
        except BiliError as exc:
            last = exc
            print(f"    搜索失败「{kw}」p{page}: {exc}")
        except Exception as exc:  # noqa: BLE001
            last = exc
            print(f"    搜索异常「{kw}」p{page}: {exc}")
    return []


def view(client: BiliClient, bvid: str) -> dict[str, Any] | None:
    for wait in (0, 10, 25):
        if wait:
            time.sleep(wait)
        try:
            data = client._get("https://api.bilibili.com/x/web-interface/view", {"bvid": bvid})
            return data if isinstance(data, dict) else None
        except Exception as exc:  # noqa: BLE001
            print(f"    view 失败 {bvid}: {exc}")
    return None


def video_item(client: BiliClient, vid: dict[str, Any], used: set[str]) -> dict[str, Any]:
    item: dict[str, Any] = {
        "bvid": vid["bvid"],
        "title": str(vid.get("title") or "")[:120],
        "kind": "video",
        "id": gen_id("vid", used),
    }
    for key in ("aid", "cid", "cover", "durationSeconds", "upName", "upMid", "publishedAt"):
        val = vid.get(key)
        if val not in (None, "", 0):
            item[key] = str(val)[:40] if key == "upName" else val
    if vid.get("page") and int(vid["page"]) > 1:
        item["x-page"] = int(vid["page"])
    return item


def season_of(data: dict[str, Any]) -> dict[str, Any] | None:
    season = data.get("ugc_season") or {}
    sid = int(season.get("id") or 0)
    if not sid:
        return None
    total = 0
    for sec in season.get("sections") or []:
        total += len(sec.get("episodes") or [])
    return {
        "seasonId": sid,
        "mid": int(season.get("mid") or 0),
        "title": str(season.get("title") or ""),
        "total": total,
    }


def collection_node(season: dict[str, Any], cover: str | None, used: set[str]) -> dict[str, Any]:
    title = (season["title"] or "合集")[:40]
    node: dict[str, Any] = {
        "id": gen_id("alb", used),
        "title": title,
        "albums": [],
        "items": [],
    }
    if cover:
        node["cover"] = cover
    source: dict[str, Any] = {
        "kind": "collection",
        "mid": season["mid"],
        "title": (season["title"] or title)[:80],
        "seasonId": season["seasonId"],
        "updatedAt": now_iso(),
    }
    node["source"] = {k: v for k, v in source.items() if v not in (None, 0, "")}
    if season["total"]:
        node["x-total"] = season["total"]
    return node


def group_node(data: dict[str, Any], used: set[str]) -> dict[str, Any]:
    pages = data.get("pages") or []
    node: dict[str, Any] = {
        "id": gen_id("alb", used),
        "title": str(data.get("title") or "视频组")[:40],
        "albums": [],
        "items": [],
        "source": {
            "kind": "videoGroup",
            "bvid": str(data.get("bvid") or ""),
            "title": str(data.get("title") or "")[:80],
            "pages": len(pages),
            "updatedAt": now_iso(),
        },
    }
    if data.get("pic"):
        node["cover"] = normalize_cover_url(str(data["pic"]))
    return node


def fill_person(client: BiliClient, album: dict[str, Any], d: dict[str, Any]) -> tuple[int, str]:
    root = d["library"]["root"]
    used = all_ids(root)
    title = album["title"]
    names = aliases_of(title)

    cands: dict[str, dict[str, Any]] = {}
    for name in names[:2]:
        for kw in (name, f"{name} 书法", f"{name} 临摹"):
            for vid in search(client, kw, 1):
                t = str(vid.get("title") or "")
                if not any(n in t for n in names):
                    continue
                cands.setdefault(vid["bvid"], vid)
            time.sleep(SLEEP_SEARCH)
    if not cands:
        return 0, "搜索零结果"

    def score(v: dict[str, Any]) -> int:
        t = str(v.get("title") or "")
        s = sum(3 for w in GOOD_WORDS if w in t)
        s += 2 if re.search(r"合集|全集|系列|讲座|公开课", t) else 0
        return s

    ranked = sorted(cands.values(), key=score, reverse=True)
    album["items"] = []
    new_albums: list[dict[str, Any]] = []
    new_items: list[dict[str, Any]] = []
    # 复制过来的子目录里已有的视频组/合集，先占位，避免重复挂
    seen_bvids: set[str] = set()
    seen_seasons: set[int] = set()
    for al in album.get("albums") or []:
        src = al.get("source") or {}
        if src.get("bvid"):
            seen_bvids.add(str(src["bvid"]))
        if src.get("seasonId"):
            seen_seasons.add(int(src["seasonId"]))
    inspected = 0
    cache: dict[str, dict[str, Any]] = {}
    season_ok = lambda t: any(k in t for k in (*names, "书法", "书家", "碑", "帖", "临"))

    for vid in ranked:
        if len(new_items) + len(new_albums) >= TARGET_MAX:
            break
        if vid["bvid"] in seen_bvids:
            continue
        need = len(new_items) + len(new_albums) < TARGET_MIN
        if inspected < INSPECT_MAX and (need or score(vid) >= 6):
            data = view(client, vid["bvid"])
            inspected += 1
            time.sleep(SLEEP_VIEW)
            if data:
                cache[vid["bvid"]] = data
                season = season_of(data)
                if season and season["total"] >= 3 and season["seasonId"] not in seen_seasons \
                        and season_ok(season["title"]):
                    seen_seasons.add(season["seasonId"])
                    new_albums.append(collection_node(season, vid.get("cover"), used))
                    continue
                if len(data.get("pages") or []) >= 3:
                    seen_bvids.add(vid["bvid"])
                    new_albums.append(group_node(data, used))
                    continue
        new_items.append(video_item(client, {**vid, **(cache.get(vid["bvid"]) or {})}, used))

    total = len(new_items) + len(new_albums)
    if total < TARGET_MIN:
        return total, f"不足 {TARGET_MIN}（{total}），跳过"

    # 合集/视频组排前，单视频排后；本人专属合集优先于泛书法合集
    def prio(al: dict[str, Any]) -> tuple[int, int]:
        t = str(al.get("title") or "")
        dedicated = 0 if any(n in t for n in names) else (1 if "书法" in t or "碑" in t or "帖" in t else 2)
        return (dedicated, 0 if (al.get("source") or {}).get("kind") == "collection" else 1)

    new_albums.sort(key=prio)
    album["albums"] = new_albums + [a for a in album.get("albums") or []]
    album["items"] = new_items
    return total, f"{len(new_albums)} 合集/视频组 + {len(new_items)} 单视频"


def fill(d: dict[str, Any], limit: int | None, only: str | None, force: bool) -> None:
    root = d["library"]["root"]
    sf2 = find(root, "书法家2")
    if not sf2:
        raise SystemExit("请先 --clone")
    client = make_client()
    rows: list[tuple[str, int, str]] = []
    sf = find(root, "书法家")
    orig = {a["title"]: a for a in (sf.get("albums") or [])}
    try:
        for i, album in enumerate(sf2.get("albums") or [], 1):
            title = album["title"]
            if only and only not in title:
                continue
            if album.get("items") and not force:
                rows.append((title, len(album["items"]), "已有内容，跳过"))
                continue
            if force and title in orig:
                # 重填前把子树恢复成「刚从书法家复制过来」的干净状态
                used = all_ids(root)
                album["albums"] = [reid(a, used) for a in orig[title].get("albums") or []]
                album["items"] = []
            print(f"[{i}/{len(sf2['albums'])}] {title} ...", flush=True)
            n, note = fill_person(client, album, d)
            print(f"    -> {n}  {note}", flush=True)
            rows.append((title, n, note))
            save(d)  # 每人落盘，可中断续跑
            if limit and len(rows) >= limit:
                break
    finally:
        client.close()
        save(d)
        lines = ["# 书法家2 填充记录", "", "| 书法家 | 条目 | 说明 |", "|---|---|---|"]
        lines += [f"| {t} | {n} | {s} |" for t, n, s in rows]
        ok = sum(1 for _, n, _ in rows if n >= TARGET_MIN)
        lines += ["", f"合计 {len(rows)} 人，达标 {ok} 人。", ""]
        REPORT.write_text("\n".join(lines), encoding="utf-8")
        print("报告:", REPORT)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clone", action="store_true")
    ap.add_argument("--fill", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    d = load()
    if args.clone:
        clone(d)
        d = load()
    if args.fill:
        fill(d, args.limit, args.only, args.force)


if __name__ == "__main__":
    main()
