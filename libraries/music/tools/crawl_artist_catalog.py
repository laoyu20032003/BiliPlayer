# -*- coding: utf-8 -*-
"""
网易云歌手分类穷举器（慢跑，可断点续跑）
端点: POST /weapi/artist/list
正确 payload: {categoryCode, initial, limit, offset}
  - categoryCode: 地区x类型 15 个
  - initial: 0=其他/非字母, 65..90=A..Z
  - 每字母硬上限 100 条（limit=50, offset 0/50）
输出: data/netease_artist_catalog.json（按 id 去重，记录所有命中分类来源）
不修改 config.json。
"""
import argparse
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from netease_weapi import weapi_params  # noqa: E402

MUSIC_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = MUSIC_DIR / "data"
OUT_PATH = DATA_DIR / "netease_artist_catalog.json"

CATEGORIES = {
    1001: "华语男歌手", 1002: "华语女歌手", 1003: "华语组合",
    2001: "欧美男歌手", 2002: "欧美女歌手", 2003: "欧美组合",
    6001: "日本男歌手", 6002: "日本女歌手", 6003: "日本组合",
    7001: "韩国男歌手", 7002: "韩国女歌手", 7003: "韩国组合",
    4001: "其他男歌手", 4002: "其他女歌手", 4003: "其他组合",
}
INITIALS = [0] + list(range(65, 91))  # 其他 + A..Z
PAGE = 50
HARD_CAP = 100

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Referer": "https://music.163.com/",
}


def load_state():
    if OUT_PATH.exists():
        return json.loads(OUT_PATH.read_text(encoding="utf-8"))
    return {"meta": {"generated_at": None, "categories": CATEGORIES,
                     "requests": 0, "done_buckets": []},
            "artists": {}}


def save(state):
    state["meta"]["unique_artists"] = len(state["artists"])
    tmp = OUT_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT_PATH)


def request_with_retry(client, payload, max_retry=5):
    """返回 (artists, code)。405/400/网络错误按指数退避重试。"""
    for attempt in range(max_retry):
        try:
            r = client.post("https://music.163.com/weapi/artist/list",
                            data=weapi_params(payload))
            d = r.json()
            code = d.get("code")
            if code == 200:
                return d.get("artists") or [], 200
            # 405=限流, 其他非200也退避
            wait = min(2 ** attempt, 60) + random.uniform(0, 2)
            print(f"    code={code} 第{attempt+1}次退避{wait:.0f}s")
            time.sleep(wait)
        except Exception as e:  # 网络层
            wait = min(2 ** attempt, 60) + random.uniform(0, 2)
            print(f"    网络异常 {e} 退避{wait:.0f}s")
            time.sleep(wait)
    return None, -1


def crawl(delay, only_categories=None, max_consecutive_fail=8):
    state = load_state()
    done = set(tuple(b) for b in state["meta"]["done_buckets"])
    cats = [c for c in CATEGORIES if (not only_categories or c in only_categories)]
    client = httpx.Client(headers=HEADERS, timeout=25, follow_redirects=True)
    consecutive_fail = 0
    try:
        for code in cats:
            for init in INITIALS:
                if (code, init) in done:
                    continue
                offset = 0
                got = 0
                while offset < HARD_CAP:
                    payload = {"categoryCode": code, "initial": init,
                               "limit": PAGE, "offset": offset}
                    arts, rc = request_with_retry(client, payload)
                    state["meta"]["requests"] += 1
                    if rc != 200:
                        consecutive_fail += 1
                        if consecutive_fail >= max_consecutive_fail:
                            print("连续失败过多，熔断保存，稍后可 --resume 续跑")
                            save(state)
                            return
                        break  # 本桶放弃，标记未完成，下次重试
                    consecutive_fail = 0
                    if not arts:
                        break
                    for a in arts:
                        aid = str(a["id"])
                        rec = state["artists"].setdefault(aid, {
                            "id": a["id"], "name": a.get("name"),
                            "alias": a.get("alias") or [],
                            "trans": a.get("trans") or "",
                            "transNames": a.get("transNames") or [],
                            "picUrl": a.get("picUrl"),
                            "briefDesc": a.get("briefDesc") or "",
                            "musicSize": a.get("musicSize"),
                            "albumSize": a.get("albumSize"),
                            "mvSize": a.get("mvSize"),
                            "fansCount": a.get("fansCount"),
                            "sources": []})
                        if not any(s["categoryCode"] == code and s["initial"] == init
                                   for s in rec["sources"]):
                            rec["sources"].append({"categoryCode": code,
                                                   "initial": init})
                    got += len(arts)
                    offset += PAGE
                    time.sleep(delay + random.uniform(0, 1.2))
                done.add((code, init))
                state["meta"]["done_buckets"] = [list(b) for b in sorted(done)]
                state["meta"]["generated_at"] = datetime.now(timezone.utc).isoformat()
                save(state)
                tag = chr(init) if init >= 65 else "#"
                print(f"[{CATEGORIES[code]}] {tag} 桶 +{got} 累计去重={len(state['artists'])}")
    finally:
        client.close()
        save(state)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=2.0, help="每次请求基础间隔秒数")
    ap.add_argument("--resume", action="store_true", help="从断点续跑（默认即续跑）")
    ap.add_argument("--categories", type=int, nargs="*", help="仅跑指定分类码（测试）")
    args = ap.parse_args()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    crawl(args.delay, only_categories=set(args.categories) if args.categories else None)
    state = load_state()
    print(f"完成：去重歌手 {len(state['artists'])}，请求 {state['meta']['requests']}，"
          f"用时 {(time.time()-t0)/60:.1f} 分钟")


if __name__ == "__main__":
    main()
