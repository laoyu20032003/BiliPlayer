# -*- coding: utf-8 -*-
"""检索 23 个缺失剧目的 B 站视频，权威元数据来自 view 接口，增量写入缓存。"""
import json
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.bili.api import BiliClient, BiliError  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE_PATH = TOOLS / "missing_fetch_cache.json"

MISSING = [
    "后娘打孩子", "审青杨", "三打四劝", "王天保下苏州", "空棺记",
    "光棍哭妻", "小寡妇上坟", "借亲", "蓝桥会", "闹房", "丁奎杀楼",
    "秦雪梅观画", "打金枝", "拾玉镯", "玩会跳船", "三看御妹",
    "温凉盏", "五女兴唐", "金鞭记", "孟丽君", "珍珠塔", "包公案", "金镯玉环记",
]

ALIASES = {
    "秦雪梅观画": ["秦雪梅吊孝"],
}

PER_PLAY_CAP = 8

# 收集 config 中已存在的 bvid，避免重复
config = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if False else json.loads(
    CONFIG_PATH.read_text(encoding="utf-8"))
existing_bvids = set()


def collect_bvids(node):
    for it in node.get("items", []):
        existing_bvids.add(it.get("bvid"))
    for a in node.get("albums", []):
        collect_bvids(a)


collect_bvids(config["library"]["root"])

# 断点续跑
if CACHE_PATH.exists():
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
else:
    cache = {"生成日期": "2026-11-26", "结果": {}, "零结果": []}


def clean_title(t):
    return str(t or "").strip()


def candidate_bvids(client, play):
    queries = [f"吕剧 {play}"] + ALIASES.get(play, [])
    found = []
    for q in queries:
        try:
            res = client.search_videos(q, page_size=20)
        except BiliError as e:
            print(f"  搜索失败 {q}: {e}")
            continue
        for it in res["items"]:
            title = clean_title(it["title"])
            if "吕" not in title:
                continue
            bvid = it["bvid"]
            if bvid in existing_bvids or bvid in found:
                continue
            found.append(bvid)
        time.sleep(0.3)
    if not found:
        # 兜底：放宽关键词，仅靠标题中的“吕”过滤
        try:
            res = client.search_videos(play, page_size=20)
            for it in res["items"]:
                title = clean_title(it["title"])
                if "吕" in title and it["bvid"] not in existing_bvids and it["bvid"] not in found:
                    found.append(it["bvid"])
        except BiliError as e:
            print(f"  兜底搜索失败 {play}: {e}")
    return found[:PER_PLAY_CAP]


client = BiliClient(cookies=SessionStore().load())
try:
    for play in MISSING:
        if play in cache["结果"] or play in cache["零结果"]:
            print(f"[跳过已完成] {play}")
            continue
        print(f"== {play} ==")
        bvids = candidate_bvids(client, play)
        if not bvids:
            cache["零结果"].append(play)
            print("  零结果")
        items = []
        for bvid in bvids:
            for attempt in range(2):
                try:
                    info = client.video_info(bvid)
                    break
                except BiliError as e:
                    print(f"  view失败 {bvid} 第{attempt+1}次: {e}")
                    time.sleep(1.5)
            else:
                continue
            item = {
                "bvid": info["bvid"],
                "aid": info["aid"],
                "cid": info["cid"],
                "title": (info.get("baseTitle") or info["title"])[:120],
                "cover": info["cover"],
                "durationSeconds": info["durationSeconds"],
                "upName": info["upName"],
                "upMid": info["upMid"],
                "publishedAt": info["publishedAt"],
                "kind": "video",
            }
            if len(info.get("pages") or []) > 1:
                item["x-page"] = len(info["pages"])
            items.append(item)
            print(f"  {bvid} {item['title'][:40]} {item['durationSeconds']}s")
            time.sleep(0.4)
        if items:
            cache["结果"][play] = items
        else:
            cache["零结果"].append(play)
        CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
finally:
    client.close()

total = sum(len(v) for v in cache["结果"].values())
print(f"完成：有视频剧目{len(cache['结果'])} 零结果{len(cache['零结果'])} 新条目合计{total}")
