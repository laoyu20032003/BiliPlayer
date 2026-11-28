# -*- coding: utf-8 -*-
"""
为新挂的空歌手节点补 B站视频。
- BiliClient WBI 搜索（2 页综合排序）
- 标题正/负关键词过滤，剔除八卦/翻唱/采访
- 全局 bvid 去重（含 config 已有 + 本次新增）
- 按内容价值打分排序，每位歌手取前 N（默认10）
用法：py -3.12 tools/fill_singer_videos.py [--dry-run] [--top N]
"""
import argparse
import html
import json
import random
import re
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, r"D:\GitHub\BiliPlayer\BiliManager")
from bilimgr.bili.api import BiliClient  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

base = Path(r"D:\GitHub\BiliPlayer\libraries\music")
cfg_path = base / "config.json"
cache_path = base / "data" / "video_plan_cache.json"
red_names = {r["name"] for r in
             json.loads((base / "data" / "red_marked.json").read_text(encoding="utf-8"))["artists"]}

NEG = ["热搜", "妻子", "老婆", "前夫", "离婚", "结婚", "四婚", "再婚", "评论区", "八卦", "娱乐",
       "明星", "瓜", "综艺", "采访", "专访", "访谈", "纪录片", "致敬", "翻唱", "盘点", "爆料",
       "曝光", "曝出", "情史", "恋情", "绯闻", "女友", "男友", "家人", "儿子", "女儿", "父亲",
       "母亲", "现状", "为何", "为什么", "没想到", "震惊", "揭秘", "幕后", "reaction", "简介",
       "曝", "吐槽", "金鸡奖", "颁奖典礼", "抓包", "颜值", "身材", "变化", "止步"]
# 名字是通用词、直接搜会跑偏时，按页指定更精确的搜索词
SEARCH_OVERRIDES = {"格格": ["格格 火苗", "格格 万树繁花"]}
POS = ["合集", "大全", "精选", "歌曲", "mv", "演唱会", "现场", "专辑", "无损", "hires", "经典",
       "完整版", "修复", "演唱", "音质", "摇滚", "红磡", "单曲", "官方", "4k", "高清", "live",
       "纯享", "字幕", "音乐", "唱片", "演奏", "歌"]

def clean_title(t):
    return html.unescape(re.sub(r"<[^>]+>", "", t)).strip()

def relevant(t):
    low = t.lower()
    if any(n.lower() in low for n in NEG):
        return False
    return any(p.lower() in low for p in POS)

def score(t, dur):
    low = t.lower()
    s = 0
    for k, w in [("合集", 4), ("大全", 4), ("精选", 3), ("演唱会", 3), ("现场", 2), ("mv", 2),
                 ("无损", 3), ("hires", 3), ("专辑", 2), ("完整版", 2), ("修复", 1), ("4k", 1),
                 ("高清", 1), ("摇滚", 1), ("红磡", 2), ("纯享", 1)]:
        if k in low:
            s += w
    if dur and dur >= 1500:
        s += 1
    return s

def collect_existing_bvids(cfg):
    found = set()
    def walk(n):
        if n.get("bvid"):
            found.add(n["bvid"])
        for a in n.get("albums", []):
            walk(a)
        for it in n.get("items", []):
            if it.get("bvid"):
                found.add(it["bvid"])
    walk(cfg["library"]["root"])
    return found

def find_empty_singers(cfg):
    out = []
    def walk(n):
        if n["title"] in red_names and not n.get("items") and not n.get("albums"):
            out.append(n)
        for a in n.get("albums", []):
            walk(a)
    walk(cfg["library"]["root"])
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--pages", type=int, default=2)
    args = ap.parse_args()

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    singers = find_empty_singers(cfg)
    used = collect_existing_bvids(cfg)
    all_ids = set()
    def gather_ids(n):
        all_ids.add(n["id"])
        for a in n.get("albums", []):
            gather_ids(a)
        for it in n.get("items", []):
            all_ids.add(it["id"])
    gather_ids(cfg["library"]["root"])

    client = BiliClient(cookies=SessionStore().load())
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}

    def search_backoff(keyword, page, max_attempts=6):
        # 软空响应（code=0 但 result 为空）也视为限流，退避重试，空响应不等于零结果
        res = {"items": []}
        for attempt in range(max_attempts):
            try:
                res = client.search_videos(keyword, page=page, page_size=20)
                if res["items"]:
                    return res
                wait = 2.5 * (attempt + 1)
            except Exception:
                wait = 2.5 * (attempt + 1)
            time.sleep(wait + random.uniform(0, 0.8))
        return res

    plan = {}
    for node in singers:
        name = node["title"]
        if name in cache:
            ranked = cache[name]
        else:
            cands = {}
            override = SEARCH_OVERRIDES.get(name)
            for page in range(1, args.pages + 1):
                keyword = override[page - 1] if override and page - 1 < len(override) else name
                res = search_backoff(keyword, page)
                for v in res["items"]:
                    t = clean_title(v["title"])
                    bv = v["bvid"]
                    if bv in used or not relevant(t):
                        continue
                    v["title"] = t
                    cands[bv] = v
                time.sleep(1.4 + random.uniform(0, 0.6))
            ranked = sorted(cands.values(), key=lambda v: score(v["title"], v["durationSeconds"]),
                            reverse=True)[: args.top]
            cache[name] = ranked
            cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        plan[name] = ranked
        used.update(v["bvid"] for v in ranked)

    client.close()

    total = 0
    for name, vids in plan.items():
        total += len(vids)
        print(f"\n## {name}（{len(vids)}）")
        for v in vids:
            print(f"  {v['bvid']} | {v['durationSeconds']:>5}s | {v['title'][:46]}")
    print(f"\n合计将补 {total} 条，覆盖 {len(plan)} 位歌手")

    if args.dry_run or total == 0:
        return

    node_by_title = {n["title"]: n for n in singers}
    for name, vids in plan.items():
        node = node_by_title[name]
        for v in vids:
            while True:
                cid = "vid_" + secrets.token_hex(4)
                if cid not in all_ids:
                    break
            item = {"id": cid, "kind": "video", "title": v["title"], "bvid": v["bvid"],
                    "cover": v["cover"], "durationSeconds": v["durationSeconds"],
                    "upName": v["upName"], "publishedAt": v["publishedAt"]}
            if v.get("aid"):
                item["aid"] = v["aid"]
            if v.get("upMid"):
                item["upMid"] = v["upMid"]
            item = {k: x for k, x in item.items() if x is not None}
            node.setdefault("items", []).append(item)
            all_ids.add(cid)

    if not args.dry_run:
        backup = base / "config.backup-before-videos.json"
        if not backup.is_file():
            backup.write_text(cfg_path.read_text(encoding="utf-8"), encoding="utf-8")
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("\n已写回 config.json（备份 config.backup-before-videos.json）")

if __name__ == "__main__":
    main()
