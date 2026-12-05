#!/usr/bin/env python3
"""扩充「法帖」下的「名碑」「名帖」：补挂可临摹的碑帖名目（只挂名，不收视频）。

同时处理智永《真草千字文》「墨迹册 / 关中本」被 link 合并成一个入口的问题：
  - 名帖/智永真草千字文册：去掉 link，独立成专辑（墨迹本）
  - 名碑/隋唐/关中本智永真草千字文：保留原视频，写清是刻本

- 幂等：已存在的标题不会重复创建；description 只在为空时写入。
- 新挂专辑只含 id / title / albums / items。
- id 由标题 md5 前 8 位生成，与 alb_xxxxxxxx 风格一致。
- 写盘前自动备份。

用法：
  py -3.12 tools/add_fatie.py --dry-run
  py -3.12 tools/add_fatie.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

FLAVOR = Path(__file__).resolve().parents[1]
CFG = FLAVOR / "config.json"

# 名碑：按现有朝代分组追加（顺序即同组内追加顺序）
BEI_NEW = {
    "先秦": ["泰山刻石", "毛公鼎"],
    "汉": ["袁安碑", "西狭颂", "鲜于璜碑", "华山碑"],
    "魏晋": ["始平公造像记", "郑文公碑", "元倪墓志"],
    "隋唐": [
        "雁塔圣教序",
        "孔子庙堂碑",
        "多宝塔碑",
        "麻姑仙坛记",
        "神策军碑",
        "麓山寺碑",
    ],
}

# 名帖：平铺追加（按年代先后）
TIE_NEW = [
    "平复帖",
    "伯远帖",
    "十七帖",
    "洛神赋十三行",
    "灵飞经",
    "书谱",
    "祭侄文稿",
    "自叙帖",
    "小草千字文",
    "古诗四帖",
    "蜀素帖",
    "松风阁诗帖",
    "韭花帖",
    "洛神赋（赵孟頫）",
    "前后赤壁赋",
    "离骚经",
]

ZHIYONG_MOJI = "智永真草千字文册"
ZHIYONG_GUANZHONG = "关中本智永真草千字文"
DESC_MOJI = (
    "智永《真草千字文》墨迹本｜唐代已传入日本，原谷铁臣、小川为次郎旧藏，存正文 200 行｜"
    "真草对照，能见锋芒与使转，临摹首选"
)
DESC_GUANZHONG = (
    "智永《真草千字文》关中本｜北宋大观三年（1109）薛嗣昌据长安崔氏藏真迹摹刻上石，共八石，"
    "今在西安碑林，又称陕西本｜墨迹本的刻本，字口有刻工加工，宜作校字与看章法之用"
)


def new_id(title: str, used: set[str]) -> str:
    base = hashlib.md5(title.encode("utf-8")).hexdigest()
    for n in range(0, 32, 8):
        cand = f"alb_{base[n:n + 8]}"
        if cand not in used:
            return cand
    raise RuntimeError(f"无法生成唯一 id: {title}")


def collect_ids(node: dict, out: set[str]) -> None:
    if node.get("id"):
        out.add(node["id"])
    for c in node.get("albums") or []:
        collect_ids(c, out)


def find_album(node: dict, title: str):
    if node.get("title") == title:
        return node
    for c in node.get("albums") or []:
        hit = find_album(c, title)
        if hit:
            return hit
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="扩充名碑 / 名帖")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    data = json.loads(CFG.read_text(encoding="utf-8"))
    root = data["library"]["root"]
    used: set[str] = set()
    collect_ids(root, used)

    mingbei = find_album(root, "名碑")
    mingtie = find_album(root, "名帖")
    if mingbei is None or mingtie is None:
        print("找不到 名碑 / 名帖 目录")
        return 1

    added: list[str] = []

    # ---- 名碑：按朝代组追加 ----
    for grp_title, titles in BEI_NEW.items():
        grp = next((a for a in mingbei.get("albums", []) if a.get("title") == grp_title), None)
        if grp is None:
            print(f"[跳过] 名碑下无分组：{grp_title}")
            continue
        exist = {a.get("title") for a in grp.get("albums", [])}
        for t in titles:
            if t in exist:
                continue
            node = {"id": new_id(t, used), "title": t, "albums": [], "items": []}
            used.add(node["id"])
            grp.setdefault("albums", []).append(node)
            exist.add(t)
            added.append(f"名碑/{grp_title}/{t}")

    # ---- 名帖：平铺追加 ----
    exist = {a.get("title") for a in mingtie.get("albums", [])}
    for t in TIE_NEW:
        if t in exist:
            continue
        node = {"id": new_id(t, used), "title": t, "albums": [], "items": []}
        used.add(node["id"])
        mingtie.setdefault("albums", []).append(node)
        exist.add(t)
        added.append(f"名帖/{t}")

    # ---- 智永：拆开别名 ----
    moji = find_album(mingtie, ZHIYONG_MOJI)
    gz = find_album(mingbei, ZHIYONG_GUANZHONG)
    link_before = None
    if moji is not None:
        if moji.get("link"):
            link_before = moji["link"]
            moji.pop("link", None)
        if not moji.get("description"):
            moji["description"] = DESC_MOJI
    if gz is not None and not gz.get("description"):
        gz["description"] = DESC_GUANZHONG

    n_bei = sum(len(g.get("albums", [])) for g in mingbei.get("albums", []))
    n_tie = len(mingtie.get("albums", []))
    print(f"名碑 {n_bei} 种（新挂 {sum(len(v) for k, v in BEI_NEW.items() if str(k) in [g.get('title') for g in mingbei.get('albums', [])])} 种候选）")
    print(f"名帖 {n_tie} 种")
    for a in added:
        print(f"  + {a}")
    if link_before:
        print(f"  · 已移除 {ZHIYONG_MOJI} 的 link（原指向 {link_before}）")

    if args.dry_run:
        print("\n[dry-run] 未写盘")
        return 0

    if not added and not link_before:
        print("\n无变更")
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = CFG.with_name(f"config.json.bak-{stamp}")
    shutil.copy2(CFG, backup)
    CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n已写回 {CFG}\n备份：{backup.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
