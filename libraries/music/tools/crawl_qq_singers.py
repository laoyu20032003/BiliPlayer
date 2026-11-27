# -*- coding: utf-8 -*-
"""
QQ音乐歌手索引穷举器（慢跑，可断点续跑，无签名）
端点: GET https://c.y.qq.com/v8/fcg-bin/v8.fcg
参数: channel=singer&page=list&key=<area>_<gender>_all&pagesize=100&pagenum=N&format=json
该遗留 key 仅支持地区 cn(华语)/eu(欧美)，性别 man/woman/team。
默认只跑华语三类（约 4.3 万，无字母上限、可完整翻页）。
输出: data/qq_singer_catalog.json（按 Fsinger_id 去重）。不修改 config.json。
"""
import argparse
import json
import math
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

MUSIC_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = MUSIC_DIR / "data"
OUT_PATH = DATA_DIR / "qq_singer_catalog.json"

# 华语三类（默认）；欧美可选但量极大（40万+）
CN_KEYS = {"cn_man_all": "华语男", "cn_woman_all": "华语女", "cn_team_all": "华语组合"}
EU_KEYS = {"eu_man_all": "欧美男", "eu_woman_all": "欧美女", "eu_team_all": "欧美组合"}
PAGE = 100

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
           "Referer": "https://y.qq.com/"}


def load_state():
    if OUT_PATH.exists():
        return json.loads(OUT_PATH.read_text(encoding="utf-8"))
    return {"meta": {"generated_at": None, "pages": 0, "done_keys": []},
            "artists": {}}


def save(state):
    state["meta"]["unique_artists"] = len(state["artists"])
    tmp = OUT_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT_PATH)


def fetch_page(client, key, pagenum, max_retry=5):
    params = {"channel": "singer", "page": "list", "key": key,
              "pagesize": PAGE, "pagenum": pagenum,
              "format": "json", "needNewCode": 0}
    for attempt in range(max_retry):
        try:
            r = client.get("https://c.y.qq.com/v8/fcg-bin/v8.fcg", params=params)
            d = r.json()
            data = d.get("data") or {}
            return data.get("list") or [], data.get("total")
        except Exception as e:
            wait = min(2 ** attempt, 60) + random.uniform(0, 2)
            print(f"    异常 {e} 退避{wait:.0f}s")
            time.sleep(wait)
    return None, None


def crawl(delay, include_eu, eu_page_cap, max_consecutive_fail=6):
    state = load_state()
    done = set(state["meta"]["done_keys"])
    keys = dict(CN_KEYS)
    if include_eu:
        keys.update(EU_KEYS)
    client = httpx.Client(headers=HEADERS, timeout=25, follow_redirects=True)
    consecutive_fail = 0
    try:
        for key, label in keys.items():
            # 首页拿 total
            first, total = fetch_page(client, key, 1)
            if first is None:
                consecutive_fail += 1
                if consecutive_fail >= max_consecutive_fail:
                    print("连续失败，熔断保存")
                    save(state)
                    return
                continue
            consecutive_fail = 0
            max_page = math.ceil(total / PAGE) if total else 1
            if include_eu and key in EU_KEYS and eu_page_cap:
                max_page = min(max_page, eu_page_cap)

            def ingest(lst):
                for a in lst:
                    sid = str(a.get("Fsinger_id"))
                    try:
                        fsort = int(a.get("Fsort"))
                    except (TypeError, ValueError):
                        fsort = None
                    state["artists"].setdefault(sid, {
                        "singer_id": a.get("Fsinger_id"),
                        "singer_mid": a.get("Fsinger_mid"),
                        "name": a.get("Fsinger_name"),
                        "other_name": a.get("Fother_name"),
                        "index": a.get("Findex"),
                        "area": a.get("Farea"),
                        "type": a.get("Ftype"),
                        "genre": a.get("Fgenre"),
                        "sort": fsort,
                        "trend": a.get("Ftrend"),
                        "source_key": key})
            ingest(first)
            state["meta"]["pages"] += 1
            for pn in range(2, max_page + 1):
                lst, _ = fetch_page(client, key, pn)
                state["meta"]["pages"] += 1
                if lst is None:
                    consecutive_fail += 1
                    if consecutive_fail >= max_consecutive_fail:
                        print("连续失败，熔断保存，可重跑续接")
                        save(state)
                        return
                    break
                consecutive_fail = 0
                if not lst:
                    break
                ingest(lst)
                if pn % 10 == 0:
                    save(state)
                time.sleep(delay + random.uniform(0, 1.0))
            done.add(key)
            state["meta"]["done_keys"] = sorted(done)
            state["meta"]["generated_at"] = datetime.now(timezone.utc).isoformat()
            save(state)
            print(f"[{label}] key={key} total={total} 累计去重={len(state['artists'])}")
    finally:
        client.close()
        save(state)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=1.2)
    ap.add_argument("--include-eu", action="store_true", help="同时跑欧美（量极大）")
    ap.add_argument("--eu-page-cap", type=int, default=0, help="欧美每类最多翻页数（0=不限）")
    args = ap.parse_args()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    crawl(args.delay, args.include_eu, args.eu_page_cap)
    state = load_state()
    print(f"完成：去重歌手 {len(state['artists'])}，翻页 {state['meta']['pages']}，"
          f"用时 {(time.time()-t0)/60:.1f} 分钟")


if __name__ == "__main__":
    main()
