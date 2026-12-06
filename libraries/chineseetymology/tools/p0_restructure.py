# -*- coding: utf-8 -*-
"""字源库 P0：按 design.md v2 重排为 4 个顶层，并新建「汉字叔叔」系列专辑。

用法：py -3.12 tools/p0_restructure.py
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(r"D:\GitHub\BiliPlayer")
BASE = REPO / "libraries" / "chineseetymology"
CFG = BASE / "config.json"
WS = Path(r"C:\Users\ASUS\AppData\Local\Doubao\User Data\Default\.doubao\agent_mode\workspace"
          r"\.sessions\38457151829736962\agents\m_0cwGv6lgiKK")
CACHE = WS / "hzy_views.json"

sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.bili.api import BiliClient, normalize_cover_url  # noqa: E402
from bilimgr.bili.session import SessionStore  # noqa: E402

# ------------------------------------------------------------------ 素材清单
MINUTE_A = """BV1z6n2zPEAP BV1U24FzNEfE BV1QpWqzvEA4 BV17PqhBrE74 BV1t5vvBYEVK
BV1t7iCB4EvS BV1s7rKB8ERX BV1YGzFBQEJH BV1bS6uBGEui BV1vK6BBPECN BV1k5wXz6EK7
BV1B3AnzjEv5 BV1n2DkBUECh BV17zdYBcEWR BV15H9kB2EQN BV1BKRgBhEzV BV1zWdPBUENh
BV1UGVK6vEBj BV1YCVB6eEGz BV1ohj36BEq8 BV15XjJ64EJ4 BV1F97a6MENF""".split()

MINUTE_B = """BV1pr421s7Hn BV1EW421w7Uy BV1yK421s7bh BV1YZ421h7Us BV1XJ4m177LB
BV1Zx4y187Bu BV1Uw4m1m77t BV1ow4m1y7TZ BV1kZ421E7sb BV1HT421e7Ft BV1ds421T77M
BV1c4421f7ND BV1J5oXYYE7v BV1DXZ2YKEcK BV1JpLjziEny BV1nAG9zPEjK BV1RH5LzWE6a
BV1DNEtztEDS BV1Qdjyz6EXL BV1oX7nzEEyi BV1zyKAzrEjp BV1Fa8ozXEMS BV153tUz7E7S
BV1FjbkzCEqL BV1LhhmzxErF BV1Nonbz8Etb BV1K4mbBLEDb BV1BNBtBTEAG BV1SQqPB9EfT
BV1TcrpBjE9z BV1GkrSBAE4F BV1KNk7BwEKF BV1XRFDzmEge BV1LfftBXE77 BV1X5Pez1Ezu
BV1uiwtzJEb2 BV1pAQzBLEf1 BV1yyXVB5EGJ BV1G99FBREjc BV1EiDeBWEa2 BV12woQBwEKz
BV1xUNx6PEeu BV1hCNt6LEWk BV1dmKh6AEHm BV1DCby6XEyb BV1LsY96aEsj""".split()

ROUTE = """BV1jU4y1V7Rd BV1Mo4y1M7j8 BV16X4y1Q78r BV1yBsE6xEWb BV1Zx4y187Bu
BV12woQBwEKz BV1X5Pez1Ezu BV1Zs9mYzEe7 BV1KNk7BwEKF BV1GkrSBAE4F BV1dmKh6AEHm
BV1bS6uBGEui""".split()

BUSHOU = "BV1J5oXYYE7v BV1Kp1LYVEeZ BV1LaiBYAEmu BV17zdYBcEWR".split()
YICUO = "BV1jjp3e3EPD BV1pSUWYqE93 BV1t1x4e7Edb BV1zWdPBUENh BV1FjbkzCEqL".split()
JIANHUA = "BV16X4y1Q78r BV1hL4y1A7ha BV1G99FBREjc BV11U4y1x7cs".split()
LIUSHU = "BV12woQBwEKz BV1X5Pez1Ezu BV1Zx4y187Bu BV1bS6uBGEui".split()
PERSON = """BV1n44y1z7bz BV1hU4y1t7JU BV1Yv41157jG BV1Zx411P7Xb BV1UP4y1S7xh
BV1XY4y177Ev BV12m421j7DB BV1Z5411A7gj BV1eh411p71A BV1MpcszBEnv BV17s411W72r
BV18x411J7pc""".split()
TOOLS = "BV18D9EBzEBk BV1zq421c7LA BV1sK421C7Wd BV1Ti4y187mo BV1xxrgB6EJc".split()

ALL = sorted({*MINUTE_A, *MINUTE_B, *ROUTE, *BUSHOU, *YICUO, *JIANHUA, *LIUSHU, *PERSON, *TOOLS})

# ------------------------------------------------------------------ 工具
def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ts_iso(ts: int) -> str:
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def gen_id(used: set[str]) -> str:
    import secrets
    while True:
        cand = f"alb_{secrets.token_hex(4)}"
        if cand not in used:
            used.add(cand)
            return cand


def gen_vid(used: set[str]) -> str:
    import secrets
    while True:
        cand = f"vid_{secrets.token_hex(4)}"
        if cand not in used:
            used.add(cand)
            return cand


def collect(node: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}

    def walk(n: dict[str, Any]) -> None:
        out[n["id"]] = n
        for c in n.get("albums") or []:
            walk(c)

    walk(node)
    return out


def all_ids(root: dict[str, Any]) -> set[str]:
    ids: set[str] = set()

    def walk(n: dict[str, Any]) -> None:
        ids.add(n["id"])
        for c in n.get("albums") or []:
            walk(c)
        for it in n.get("items") or []:
            ids.add(it["id"])

    walk(root)
    return ids


def album(title: str, used: set[str], *, desc: str = "", children: list | None = None,
          items: list | None = None, **extra: Any) -> dict[str, Any]:
    node: dict[str, Any] = {"id": gen_id(used), "title": title[:40]}
    if desc:
        node["description"] = desc[:300]
    node["albums"] = children or []
    node["items"] = items or []
    node.update(extra)
    return node


# ------------------------------------------------------------------ 取数
def load_cache() -> dict[str, Any]:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def fetch_views(bvids: list[str]) -> dict[str, Any]:
    cache = load_cache()
    todo = [b for b in bvids if b not in cache or not cache[b]]
    if not todo:
        print(f"全部命中缓存（{len(cache)} 条）")
        return cache
    print(f"需要请求 {len(todo)} 条")
    client = BiliClient(cookies=dict(SessionStore().load()))
    client._client.get("https://www.bilibili.com/")
    for i, bv in enumerate(todo, 1):
        for wait in (0, 8, 20):
            if wait:
                time.sleep(wait)
            try:
                data = client._get("https://api.bilibili.com/x/web-interface/view", {"bvid": bv})
                if isinstance(data, dict) and data.get("bvid"):
                    cache[bv] = data
                    break
            except Exception as exc:  # noqa: BLE001
                print(f"    {bv} 失败: {exc}")
        if i % 10 == 0:
            CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            print(f"  {i}/{len(todo)}")
        time.sleep(0.32)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return cache


def make_item(bv: str, cache: dict[str, Any], used: set[str]) -> dict[str, Any] | None:
    d = cache.get(bv)
    if not d:
        print(f"  !! 缺数据，跳过 {bv}")
        return None
    dur = int(d.get("duration") or 0)
    if dur > 86400:
        print(f"  !! 时长超限 {bv} {dur}s，跳过")
        return None
    item: dict[str, Any] = {
        "id": gen_vid(used),
        "kind": "video",
        "title": str(d.get("title") or "")[:120],
        "bvid": bv,
    }
    if d.get("pic"):
        item["cover"] = normalize_cover_url(str(d["pic"]))
    if d.get("aid"):
        item["aid"] = int(d["aid"])
    if dur:
        item["durationSeconds"] = dur
    owner = d.get("owner") or {}
    if owner.get("name"):
        item["upName"] = str(owner["name"])[:40]
    if owner.get("mid"):
        item["upMid"] = int(owner["mid"])
    if d.get("pubdate"):
        item["publishedAt"] = ts_iso(d["pubdate"])
    return item


def make_items(bvids: list[str], cache: dict[str, Any], used: set[str]) -> list[dict[str, Any]]:
    out, seen = [], set()
    for bv in bvids:
        if bv in seen:
            continue
        seen.add(bv)
        it = make_item(bv, cache, used)
        if it:
            out.append(it)
    return out


# ------------------------------------------------------------------ 主流程
def main() -> None:
    d = json.loads(CFG.read_text(encoding="utf-8"))
    root = d["library"]["root"]

    if any(a.get("title") == "随手看看" for a in root.get("albums") or []):
        print("检测到已重构（存在「随手看看」），退出以免重复执行。")
        return

    bak = CFG.with_name(CFG.name + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(CFG, bak)
    print("备份:", bak.name)

    old = collect(root)
    used = all_ids(root)

    def take(node_id: str, title: str | None = None) -> dict[str, Any]:
        node = old[node_id]
        if title:
            node["title"] = title[:40]
        return node

    # ---------------- 随手看看
    hanzi_gong = take("alb_d667000a", "汉字宫")
    for kid, name in (("alb_7d58044a", "第一部（1–142 集）"),
                      ("alb_a615219d", "第二部（143–289 集）"),
                      ("alb_75d220f0", "第三部（290–430 集）"),
                      ("alb_436a8f28", "全套合订（430 集）")):
        if kid in {c["id"] for c in hanzi_gong.get("albums") or []}:
            for c in hanzi_gong["albums"]:
                if c["id"] == kid:
                    c["title"] = name[:40]

    donghua = album(
        "动画系列", used,
        desc="识字动画的四个大类，从水墨艺术到 200 集故事，随便挑一套看。",
        children=[
            hanzi_gong,
            take("alb_b72eedcc", "汉字说故事（200 集）"),
            take("alb_33eed43d", "趣味说文解字（346 集）"),
            take("alb_cb43f01c", "汉字水墨动画（100 集）"),
            take("alb_09167abd", "文字起源（220 集）"),
        ])

    gushi = album("故事与绘本", used,
                  desc="讲故事的汉字动画，适合当睡前内容。",
                  children=[take("alb_d4893bf6", "我的汉字故事（6 集）")])

    minute = album("一分钟一个字", used,
                   desc="每集 1–3 分钟讲一两个字。想查某个字，按标题往下扫。",
                   items=make_items(MINUTE_A + MINUTE_B, cache, used))

    route = album("入门路线", used,
                  desc="12 集，约 1 小时 40 分。从“汉字怎么来的”到五体演变，一条线看完。",
                  items=make_items(ROUTE, cache, used))

    top1 = album("随手看看", used,
                 desc="动画、短片、故事。不用从头学，随便点一个看看。",
                 children=[donghua, gushi, minute, route])

    # ---------------- 系统学一遍
    jilu = album("纪录片", used,
                 desc="央视与机构拍的汉字通史纪录片。",
                 children=[take("alb_56e3dbd8", "史说汉字（7 集）"),
                           take("alb_8e6d2024", "汉字故事（4 集）")])

    beiyu = {
        "id": gen_id(used),
        "title": "汉字叔叔·汉字是什么（北语通识课）",
        "description": "北京语言大学海外学生通识课：1.1 繁体字与篆体字 → 1.5 简体字的推广，另附 57 分钟完整版。",
        "albums": [],
        "items": [],
        "source": {
            "kind": "collection",
            "mid": 32469741,
            "seasonId": 297048,
            "title": "北京语言大学海外学生通识课",
            "url": "https://space.bilibili.com/32469741/channel/collectiondetail?sid=297048",
            "updatedAt": now_iso(),
        },
        "x-total": 6,
    }

    kaifang = album("大学公开课", used,
                    desc="学院派系统课：万献初、王宁、武大 77 讲、北语通识课。",
                    children=[take("alb_3b6c8c8f", "万献初·说文解字（96 讲）"),
                              take("alb_3acf1148", "武汉大学·说文解字（77 讲）"),
                              take("alb_5a715ced", "王宁·说文解字（12 集）"),
                              take("alb_86dc1e06", "万献初·汉字解密（108 集）"),
                              beiyu])

    wenzi = album("文字学与六书", used,
                  desc="讲汉字构造原理的课，以及六书辨析的短片。",
                  children=[take("alb_1b6e1ed3", "2026 文字学讲解（3 讲）"),
                            take("alb_eae88339", "中华文字课（20 讲）"),
                            take("alb_89f0ffb1", "来龙去脉究汉字（200 节）")],
                  items=make_items(LIUSHU, cache, used))

    zibiao = album("常用字表", used,
                   desc="按字表逐字讲的系列长课，适合当工具书翻。",
                   children=[take("alb_fbef5d50", "3000 汉字 700 讲")])

    top2 = album("系统学一遍", used,
                 desc="纪录片、大学公开课、文字学导论。想弄明白汉字是怎么来的，从这里按顺序看。",
                 children=[jilu, kaifang, wenzi, zibiao])

    # ---------------- 钻一个专题
    bushou = album("部首的本义", used,
                   desc="偏旁不是装饰，每个部首都有自己的来历。",
                   items=make_items(BUSHOU, cache, used))
    yicuo = album("形近字与易错字", used,
                  desc="长得像、写错率最高的那批字。",
                  items=make_items(YICUO, cache, used))
    jianhua = album("简化字的来历", used,
                    desc="简体不是拍脑袋定的：草书楷化、俗字、1956 年方案。",
                    items=make_items(JIANHUA, cache, used))
    liushu = album("六书辨析", used,
                   desc="象形、指事、会意、形声到底怎么分。",
                   items=make_items(LIUSHU, cache, used))

    top3 = album("钻一个专题", used,
                 desc="部首、易错字、简化字、六书。对某个点好奇时来。",
                 children=[bushou, yicuo, jianhua, liushu])

    # ---------------- 说文与工具
    shuowen = album("说文解字", used,
                    desc="原典与注本：540 部体系、段注、十卷解读。",
                    children=[take("alb_01ce599d", "汪中文·540 部首（48 讲）"),
                              take("alb_57ee27cf", "解读《说文解字》（十卷）"),
                              take("alb_e2b447ef", "说文解字（合集 19 集）")])

    person = album("关于汉字叔叔", used,
                   desc="理查德·西尔斯，一个人做了 25 年的汉字字源数据库。",
                   items=make_items(PERSON, cache, used))

    tools = album("工具与著录", used,
                  desc="查字网站与工具书。汉字字源网 hanziyuan.net：15,000+ 字源、31,000+ 甲骨、"
                       "24,000+ 金文、49,000+ 篆字；作者声明开放、商用免费，请勿镜像。",
                  items=make_items(TOOLS, cache, used),
                  **{"x-url": "https://hanziyuan.net/"})

    top4 = album("说文与工具", used,
                 desc="《说文解字》原典、段本、540 部，以及查字工具与字源网站。",
                 children=[shuowen, person, tools])

    root["albums"] = [top1, top2, top3, top4]
    d["meta"]["updatedAt"] = now_iso()

    CFG.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("已写入", CFG)
    for t in root["albums"]:
        print(f"  {t['title']}: {len(t.get('albums') or [])} 子目录 / {len(t.get('items') or [])} 条目")


if __name__ == "__main__":
    cache = fetch_views(ALL)
    main()
