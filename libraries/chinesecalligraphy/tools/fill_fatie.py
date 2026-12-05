# -*- coding: utf-8 -*-
"""给「法帖/名碑」「法帖/名帖」下的作品专辑补内容（B 站搜索：讲解/临摹/讲座）。

- 保留已有内容，只在不足时追加（已有 ≥10 个条目默认跳过，--force 才继续补到 15）
- 标题须命中碑帖名（或简称）；允许追加关联书家的视频（每人最多 3 条）
- 合集(ugc_season)/多 P 视频建成 collection / videoGroup 目录，其余为单视频
- 目标 10–15 个条目；少于 5 个的记为「内容不足」

用法：
  py -3.12 tools/fill_fatie.py --dry-run
  py -3.12 tools/fill_fatie.py --only 曹全碑
  py -3.12 tools/fill_fatie.py            # 全部
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
import time
from typing import Any

TOOLS = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from fill_shufajia2 import (  # noqa: E402
    BiliClient, SessionStore, all_ids, collection_node, find, group_node,
    load, save, search, season_of, video_item, view,
)

TARGET_MIN, TARGET_MAX, MIN_ACCEPT = 10, 15, 5
PERSON_CAP = 3
INSPECT_MAX = 12
SLEEP_SEARCH = 1.0
SLEEP_VIEW = 0.3
GOOD = ("临摹", "临写", "讲解", "讲座", "教程", "技法", "欣赏", "解析", "释文",
        "碑", "帖", "字帖", "书法", "结构", "笔法", "全集", "合集", "公开课")

# 作品 → (关联书家, 常用简称)
WORKS: dict[str, tuple[str | None, str | None]] = {
    "散氏盘": (None, "散氏盘铭文"),
    "石鼓文": (None, None),
    "峄山刻石": ("李斯", "峄山碑"),
    "泰山刻石": ("李斯", None),
    "毛公鼎": (None, "毛公鼎铭文"),
    "石门颂": (None, None),
    "礼器碑": (None, None),
    "乙瑛碑": (None, None),
    "史晨碑": (None, None),
    "曹全碑": (None, None),
    "张迁碑": (None, None),
    "袁安碑": (None, None),
    "西狭颂": (None, None),
    "鲜于璜碑": (None, None),
    "华山碑": (None, None),
    "张猛龙碑": (None, None),
    "张黑女墓志": (None, "张黑女"),
    "石门铭": (None, None),
    "李璧墓志": (None, None),
    "始平公造像记": (None, "始平公"),
    "郑文公碑": ("郑道昭", None),
    "元倪墓志": (None, None),
    "关中本智永真草千字文": ("智永", "智永千字文"),
    "九成宫醴泉铭": ("欧阳询", "九成宫"),
    "勤礼碑": ("颜真卿", "颜勤礼碑"),
    "玄秘塔碑": ("柳公权", None),
    "集王羲之圣教序": ("王羲之", "圣教序"),
    "虞恭公碑": ("欧阳询", "虞恭公"),
    "雁塔圣教序": ("褚遂良", None),
    "孔子庙堂碑": ("虞世南", "庙堂碑"),
    "多宝塔碑": ("颜真卿", "多宝塔"),
    "麻姑仙坛记": ("颜真卿", "麻姑仙坛"),
    "神策军碑": ("柳公权", "神策军"),
    "麓山寺碑": ("李邕", "麓山寺"),
    "兰亭序": ("王羲之", None),
    "黄州寒食诗帖": ("苏轼", "寒食帖"),
    "苕溪诗卷": ("米芾", "苕溪诗"),
    "智永真草千字文册": ("智永", "智永千字文"),
    "淳化阁帖": (None, None),
    "平复帖": ("陆机", None),
    "伯远帖": ("王珣", None),
    "十七帖": ("王羲之", None),
    "洛神赋十三行": ("王献之", "十三行"),
    "灵飞经": (None, None),
    "书谱": ("孙过庭", None),
    "祭侄文稿": ("颜真卿", "祭侄稿"),
    "自叙帖": ("怀素", None),
    "小草千字文": ("怀素", "小草千字文"),
    "古诗四帖": ("张旭", None),
    "蜀素帖": ("米芾", None),
    "松风阁诗帖": ("黄庭坚", "松风阁"),
    "韭花帖": ("杨凝式", None),
    "洛神赋（赵孟頫）": ("赵孟頫", "赵孟頫洛神赋"),
    "前后赤壁赋": ("赵孟頫", "赤壁赋"),
    "离骚经": ("米芾", None),
}


def core_name(title: str) -> str:
    return re.split(r"[（(]", title)[0].strip()


def work_terms(title: str) -> tuple[list[str], str | None]:
    person, short = WORKS.get(title, (None, None))
    core = core_name(title)
    terms = {core}
    if short:
        terms.add(short)
    if core.startswith("关中本"):
        terms.add(core.replace("关中本", ""))
    return sorted(terms, key=len, reverse=True), person


def group_albums(root: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    ft = find(root, "法帖")
    out: list[tuple[str, dict[str, Any]]] = []
    for kind in ("名碑", "名帖"):
        node = find(ft, kind)
        for grp in node.get("albums") or []:
            for w in grp.get("albums") or []:
                out.append((kind, w))
    return out


def score(title: str) -> int:
    return sum(2 for w in GOOD if w in title)


def fill_work(client: BiliClient, album: dict[str, Any], d: dict[str, Any], dry: bool) -> tuple[int, str]:
    used = all_ids(d["library"]["root"])
    title = album["title"]
    terms, person = work_terms(title)
    have = len(album.get("items") or []) + len(album.get("albums") or [])
    seen_b: set[str] = {str(it.get("bvid")) for it in album.get("items") or [] if it.get("bvid")}
    seen_s: set[int] = set()
    for al in album.get("albums") or []:
        src = al.get("source") or {}
        if src.get("bvid"):
            seen_b.add(str(src["bvid"]))
        if src.get("seasonId"):
            seen_s.add(int(src["seasonId"]))

    queries = [terms[0], f"{terms[0]} 临摹", f"{terms[0]} 讲解"]
    if person:
        queries.append(f"{person} {terms[0]}")
    cands: dict[str, dict[str, Any]] = {}
    for kw in queries:
        for vid in search(client, kw, 1):
            t = re.sub(r"<[^>]+>", "", str(vid.get("title") or ""))
            vid["title"] = t
            name_hit = any(n in t for n in terms)
            person_hit = bool(person) and person in t and any(w in t for w in ("书法", "书", "临", "帖", "碑"))
            if not (name_hit or person_hit):
                continue
            vid["_name"] = name_hit
            cands.setdefault(vid["bvid"], vid)
        time.sleep(SLEEP_SEARCH)
    if not cands:
        return 0, "零结果"

    ranked = sorted(cands.values(), key=lambda v: (v["_name"], score(v["title"])), reverse=True)
    add_items, add_albums = [], []
    person_added = inspected = 0
    for vid in ranked:
        if have + len(add_items) + len(add_albums) >= TARGET_MAX:
            break
        if vid["bvid"] in seen_b:
            continue
        if not vid["_name"]:
            if person_added >= PERSON_CAP:
                continue
            person_added += 1
        if inspected < INSPECT_MAX:
            data = view(client, vid["bvid"])
            inspected += 1
            time.sleep(SLEEP_VIEW)
            if data:
                season = season_of(data)
                if season and season["total"] >= 3 and season["seasonId"] not in seen_s:
                    st = season["title"]
                    dedicated = any(n in st for n in terms) or bool(person and person in st)
                    broad = "书法" in st or "碑" in st or "帖" in st
                    need = have + len(add_items) + len(add_albums) < TARGET_MIN
                    if dedicated or (broad and need):
                        seen_s.add(season["seasonId"])
                        add_albums.append(collection_node(season, vid.get("cover"), used))
                        continue
                if len(data.get("pages") or []) >= 3:
                    seen_b.add(vid["bvid"])
                    add_albums.append(group_node(data, used))
                    continue
                vid = {**vid, **data, "title": vid["title"]}
        add_items.append(video_item(client, vid, used))

    total = have + len(add_items) + len(add_albums)
    if dry:
        return total, f"[dry] +{len(add_albums)} 合集 +{len(add_items)} 视频"
    if total < MIN_ACCEPT:
        return total, f"内容不足（{total}）"

    album["albums"] = add_albums + [a for a in album.get("albums") or []]
    album["items"] = [i for i in album.get("items") or []] + add_items
    return total, f"+{len(add_albums)} 合集 +{len(add_items)} 视频"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    d = load()
    root = d["library"]["root"]
    works = group_albums(root)
    if args.only:
        works = [(k, w) for k, w in works if args.only in w["title"]]
    print("待处理", len(works), "个作品")

    client = BiliClient(cookies=dict(SessionStore().load()))
    client._client.get("https://www.bilibili.com/")
    rows: list[tuple[str, str, int, str]] = []
    try:
        for i, (kind, w) in enumerate(works, 1):
            title = w["title"]
            have = len(w.get("items") or []) + len(w.get("albums") or [])
            if have >= TARGET_MIN and not args.force:
                rows.append((kind, title, have, "已达标，跳过"))
                print(f"[{i}/{len(works)}] {title}: 已有 {have}，跳过")
                continue
            print(f"[{i}/{len(works)}] {kind}/{title} (现 {have}) ...", flush=True)
            n, note = fill_work(client, w, d, args.dry_run)
            print(f"    -> {n}  {note}", flush=True)
            rows.append((kind, title, n, note))
            if not args.dry_run:
                save(d)
    finally:
        client.close()
        if not args.dry_run:
            save(d)
            lines = ["# 法帖内容补充记录", "", "| 名碑/名帖 | 作品 | 条目 | 说明 |", "|---|---|---|---|"]
            lines += [f"| {k} | {t} | {n} | {s} |" for k, t, n, s in rows]
            REPORT = TOOLS / "fatie_fill_report.md"
            REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print("报告:", REPORT)


if __name__ == "__main__":
    main()



