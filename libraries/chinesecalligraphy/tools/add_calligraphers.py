#!/usr/bin/env python3
"""往「书法家」目录里补挂书家名称（只挂名，不写简介、不加封面）。

- 按 ORDER 的完整时间顺序重排该组（75 位）。
- 新建专辑只含 id / title / albums / items，description 与 cover 留给后续补。
- id 由标题 md5 前 8 位生成，与现有 alb_xxxxxxxx 风格一致，且不与全库冲突。
- 幂等：已存在的标题不会重复创建。
- 写盘前自动备份。

用法：
  py -3.12 tools/add_calligraphers.py --dry-run
  py -3.12 tools/add_calligraphers.py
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
GROUP = "书法家"

# 完整时间顺序（含已有 39 位 + 新挂 36 位）
ORDER = [
    "李斯（前284-前208）",
    "张芝（？-192）",
    "钟繇（151-230）",
    "索靖（239-303）",
    "陆机（261-303）",
    "卫夫人（272-349）",
    "王羲之（303-361）",
    "王献之（344-386）",
    "王珣（349-400）",
    "智永（生卒不详）",
    "欧阳询（557-641）",
    "虞世南（558-638）",
    "褚遂良（596-658）",
    "孙过庭（646-691）",
    "薛稷（649-713）",
    "李邕（678-747）",
    "张旭（约685-759）",
    "颜真卿（709-784）",
    "李阳冰（生卒不详）",
    "怀素（737-799）",
    "柳公权（778-865）",
    "杨凝式（873-954）",
    "李建中（945-1013）",
    "欧阳修（1007-1072）",
    "蔡襄（1012-1067）",
    "苏轼（1037-1101）",
    "黄庭坚（1045-1105）",
    "米芾（1051-1107）",
    "赵佶（宋徽宗）（1082-1135）",
    "鲜于枢（1246-1302）",
    "赵孟頫（1254-1322）",
    "祝允明（1460-1526）",
    "文徵明（1470-1559）",
    "唐寅（1470-1524）",
    "徐渭（1521-1593）",
    "董其昌（1555-1636）",
    "张瑞图（1570-1644）",
    "黄道周（1585-1646）",
    "王铎（1592-1652）",
    "倪元璐（1593-1644）",
    "傅山（1607-1684）",
    "朱耷（1626-1705）",
    "金农（1687-1763）",
    "郑燮（1693-1766）",
    "刘墉（1719-1804）",
    "邓石如（1743-1805）",
    "伊秉绶（1754-1815）",
    "包世臣（1775-1855）",
    "何绍基（1799-1873）",
    "赵之谦（1829-1884）",
    "吴昌硕（1844-1927）",
    "沈曾植（1850-1922）",
    "康有为（1858-1927）",
    "于右任（1879-1964）",
    "李叔同（弘一法师）（1880-1942）",
    "沈尹默（1883-1971）",
    "谢无量（1884-1964）",
    "毛泽东（1893-1976）",
    "吴玉如（1898-1982）",
    "林散之（1898-1989）",
    "沙孟海（1900-1992）",
    "舒同（1905-1998）",
    "赵朴初（1907-2000）",
    "白蕉（1907-1969）",
    "启功（1912-2005）",
    "欧阳中石（1928-2020）",
    "沈鹏（1931-2023）",
    "孙伯翔（1934-2024）",
    "周慧珺（1939-2021）",
    "张海（1941—）",
    "田蕴章（1944-2024）",
    "苏士澍（1949—）",
    "田英章（1950-2024）",
    "胡抗美（1952—）",
    "孙晓云（1955—）",
    "张旭光（1955—）",
]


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


def main() -> int:
    ap = argparse.ArgumentParser(description="补挂书法家名称")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    data = json.loads(CFG.read_text(encoding="utf-8"))
    root = data["library"]["root"]
    group = next((a for a in root["albums"] if a.get("title") == GROUP), None)
    if group is None:
        print(f"找不到目录：{GROUP}")
        return 1

    used: set[str] = set()
    collect_ids(root, used)

    by_title = {a.get("title"): a for a in group["albums"]}
    added = []
    for title in ORDER:
        if title in by_title:
            continue
        node = {"id": new_id(title, used), "title": title, "albums": [], "items": []}
        used.add(node["id"])
        by_title[title] = node
        added.append(title)

    ordered = [by_title[t] for t in ORDER]
    orphans = [a.get("title") for a in group["albums"] if a.get("title") not in ORDER]
    # 兜底：ORDER 未覆盖的既有专辑追加到末尾，绝不丢弃
    ordered += [by_title[t] for t in orphans]

    print(f"原 {len(group['albums'])} 位 → 新挂 {len(added)} 位 → 合计 {len(ordered)} 位")
    for t in added:
        print(f"  + {t}")
    if orphans:
        print(f"未在 ORDER 中（保留原位置）：{orphans}")

    if args.dry_run:
        print("\n[dry-run] 未写盘")
        return 0

    group["albums"] = ordered
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = CFG.with_name(f"config.json.bak-{stamp}")
    shutil.copy2(CFG, backup)
    CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n已写回 {CFG}\n备份：{backup.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
