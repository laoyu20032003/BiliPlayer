#!/usr/bin/env python3
"""递归发现舞蹈 UP 主并累积：种子 UP 主 -> 拉合集 -> 相关推荐 -> 新 UP 主 -> 循环。

状态保存在 cache/dance_up_state.json，重复运行会继续累积、越滚越多。

用法（在 libraries/dance 目录下执行）：
  py -3.12 tools/crawl_dance_ups.py --max-ups 30 --delay 0.3
"""

from __future__ import annotations

import argparse
import json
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

JSON_PATH = FLAVOR_DIR / "config.json"
STATE_PATH = BILI_MGR / "cache" / "dance_up_state.json"

# 种子：已经验证过的舞蹈 UP 主
SEED_MIDS = [
    2098781026, 51559454, 352763195, 3546837665450704, 3496576, 1178303585,
    3546968974428815, 371534723, 211381797, 399344612, 39630382,
    3546601645672882, 413982987, 1374694835, 1278587935, 15403799,
    361075874, 3546868864780494, 6611582, 6972481, 320712669, 102668839,
    372053713, 99615666, 32386, 1732750, 1077798136, 479506876, 434283879,
]

# 全局舞蹈标记（判断 UP 主/合集是否舞蹈相关）
DANCE_MARK = [
    "舞", "dance", "拉丁", "伦巴", "恰恰", "桑巴", "牛仔", "华尔兹", "探戈",
    "狐步", "交谊", "慢三", "慢四", "吉特巴", "芭蕾", "爵士", "jazz",
    "街舞", "hiphop", "popping", "breaking", "locking", "霹雳舞",
    "韩舞", "kpop", "k-pop", "女团", "男团", "古典", "身韵", "汉唐",
    "民族", "蒙古", "蒙族", "藏族", "藏舞", "锅庄", "弦子", "新疆", "维吾尔",
    "现代舞", "当代舞", "鬼步", "曳步", "shuffle", "编舞", "手势舞", "燃脂",
]

# 分类映射：合集标题命中哪个分类的关键词，就挂到哪个目录
CATEGORY_MAP: dict[str, list[str]] = {
    "双人舞/国标·拉丁": ["拉丁", "伦巴", "恰恰", "桑巴", "牛仔", "斗牛"],
    "双人舞/国标·标准": ["标准", "华尔兹", "探戈", "狐步", "快步", "维也纳", "摩登"],
    "双人舞/交谊舞·社交舞": ["交谊", "慢三", "慢四", "吉特巴", "三步", "四步"],
    "民族舞/藏族": ["藏族", "藏舞", "锅庄", "弦子", "踢踏", "卓舞"],
    "民族舞/蒙古族": ["蒙古", "蒙族", "鸿雁", "安代", "筷子舞"],
    "民族舞/新疆舞": ["新疆舞", "维吾尔舞"],
    "民族舞/西藏舞": ["西藏"],
    "街舞": ["街舞", "hiphop", "popping", "breaking", "locking", "霹雳舞", "urban"],
    "K-pop·韩舞": ["韩舞", "kpop", "k-pop", "女团", "男团"],
    "中国舞·古典舞": ["古典", "身韵", "汉唐", "桃李杯", "中国舞", "民族民间"],
    "爵士舞": ["爵士", "jazz"],
    "芭蕾": ["芭蕾", "基训"],
    "现代舞·当代舞": ["现代舞", "当代舞"],
    "鬼步舞·曳步舞": ["鬼步", "曳步", "shuffle"],
    "网红舞蹈": ["手势舞", "编舞", "抖音", "抖舞", "网红", "热门"],
}


def _is_dance(text: str) -> bool:
    t = (text or "").lower()
    return any(k.lower() in t for k in DANCE_MARK)


def _classify(title: str) -> str | None:
    t = (title or "").lower()
    for leaf, words in CATEGORY_MAP.items():
        if any(w.lower() in t for w in words):
            return leaf
    return None


def _leaf_dirs(root: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}

    def walk(node: dict, path: str) -> None:
        for child in node.get("albums") or []:
            title = child.get("title") or ""
            p = f"{path}/{title}" if path else title
            if child.get("source"):
                out[p] = child
            walk(child, p)

    walk(root, "")
    return out


def find_leaf(root: dict, path: str) -> dict:
    node = root
    for part in path.split("/"):
        node = next(x for x in node["albums"] if x.get("title") == part)
    return node


# 定期补种子的关键词（每次运行先搜一轮，把新 UP 主加进队列）
SEED_KEYWORDS = [
    "街舞 教学", "拉丁舞 教学", "交谊舞 教学", "芭蕾 教学", "爵士舞 教学",
    "古典舞 教学", "韩舞 教学", "民族舞 教学", "锅庄 教学", "蒙古舞 教学",
    "新疆舞 教学", "现代舞 教学", "鬼步舞 教学", "网红舞蹈 教学",
]


def seed_from_search(
    client: BiliClient, queue: list[str], visited: set[str], *, per_keyword: int = 4
) -> int:
    """关键词搜一轮（含联想扩充），把新 UP 主补进队列。"""
    keywords = set(SEED_KEYWORDS)
    for kw in SEED_KEYWORDS:
        for suggestion in client.search_suggest(kw):
            if suggestion and len(suggestion) <= 30:
                keywords.add(suggestion)
        time.sleep(0.05)
    keywords = list(keywords)[:60]
    print(f"[关键词] 联想扩充：{len(SEED_KEYWORDS)} -> {len(keywords)} 个")

    new = 0
    for kw in keywords:
        try:
            r = client.search_videos(kw, page_size=per_keyword)
        except BiliError:
            continue
        for item in r.get("items") or []:
            mid = item.get("upMid")
            if mid and str(mid) not in visited and str(mid) not in queue:
                queue.append(str(mid))
                new += 1
        time.sleep(0.1)
    return new


def load_state() -> dict:
    if STATE_PATH.is_file():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass
    return {"visited": [], "queue": [str(m) for m in SEED_MIDS]}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="递归发现舞蹈 UP 主")
    parser.add_argument("--max-ups", type=int, default=30)
    parser.add_argument("--delay", type=float, default=0.3)
    args = parser.parse_args()

    state = load_state()
    visited: set[str] = set(state.get("visited") or [])
    queue: list[str] = [str(m) for m in (state.get("queue") or [])]

    doc = LibraryDocument.load(JSON_PATH)
    root = doc.root
    client = BiliClient(cookies=SessionStore().load())

    added = 0
    new_ups = 0
    processed = 0
    try:
        seeded = seed_from_search(client, queue, visited)
        print(f"[种子] 关键词搜出 {seeded} 个新 UP 主")
        while queue and processed < args.max_ups:
            mid = queue.pop(0)
            if mid in visited:
                continue
            visited.add(mid)
            processed += 1

            # 1) 合集
            try:
                cols = client.fetch_user_collections(int(mid))
            except BiliError as exc:
                print(f"[{processed}] mid={mid} 合集失败: {exc}")
                time.sleep(args.delay)
                continue
            for s in (cols.get("seasons") or []):
                title = str(s.get("title") or "")
                leaf_name = _classify(title)
                if leaf_name is None:
                    continue
                sid = s.get("seasonId")
                if not sid:
                    continue
                # 去重：整个树里是否已有该 seasonId
                existing = {str((c.get("source") or {}).get("seasonId")) for c in _all_source_albums(root)}
                if str(sid) in existing:
                    continue
                try:
                    leaf = find_leaf(root, leaf_name)
                except (StopIteration, KeyError):
                    continue
                album = doc.make_album(title[:40])
                album["source"] = {
                    "kind": "collection",
                    "mid": int(mid),
                    "seasonId": int(sid),
                    "title": title[:80],
                    "updatedAt": utc_now(),
                }
                if s.get("cover"):
                    album["cover"] = s["cover"]
                album["items"] = []
                if s.get("total"):
                    album["x-total"] = int(s["total"])
                leaf.setdefault("albums", []).append(album)
                added += 1
                print(f"[{processed}] +合集 {leaf_name} <- {title[:28]} ({s.get('total')}集)")
            time.sleep(args.delay)

            # 2) 相关推荐 -> 新 UP 主
            try:
                vids = client.fetch_user_videos(int(mid), page_size=3)
            except BiliError:
                vids = {"items": []}
            related_mids: set[str] = set()
            for item in (vids.get("items") or [])[:2]:
                bvid = item.get("bvid")
                if not bvid:
                    continue
                try:
                    rel = client.fetch_related(str(bvid))
                except BiliError:
                    continue
                for r in rel:
                    rmid = r.get("upMid")
                    rname = r.get("upName") or ""
                    if rmid and _is_dance(rname) or (rmid and _is_dance(r.get("title") or "")):
                        related_mids.add(str(rmid))
                time.sleep(args.delay)
            for rmid in related_mids:
                if rmid not in visited and rmid not in queue:
                    queue.append(rmid)
                    new_ups += 1
    finally:
        client.close()

    state["visited"] = sorted(visited)
    state["queue"] = queue
    save_state(state)

    issues = doc.validate()
    if issues:
        print("校验问题：")
        for issue in issues[:20]:
            print("  ", issue)
        return 1
    doc.save(JSON_PATH)
    print(
        f"\n本轮处理 {processed} 个 UP 主，新增 {new_ups} 个待查 UP 主，"
        f"添加 {added} 个合集。队列剩余 {len(queue)}。已保存。"
    )
    return 0


def _all_source_albums(node: dict) -> list[dict]:
    out = [node] if node.get("source") else []
    for child in node.get("albums") or []:
        out.extend(_all_source_albums(child))
    return out


if __name__ == "__main__":
    raise SystemExit(main())
