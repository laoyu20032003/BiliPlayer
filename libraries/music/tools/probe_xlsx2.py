# -*- coding: utf-8 -*-
"""详细枚举 xlsx 的填充/字体颜色类型（rgb/theme/indexed），定位用户标记。"""
from collections import Counter
from pathlib import Path
import openpyxl

p = Path(r"D:\GitHub\BiliPlayer\libraries\music\data\consensus_annotated.xlsx")
wb = openpyxl.load_workbook(p)
ws = wb.active

def sig_color(col):
    if col is None:
        return None
    return (col.type, getattr(col, "rgb", None), getattr(col, "theme", None),
            getattr(col, "indexed", None))

fill_sigs, font_sigs = Counter(), Counter()
for row in ws.iter_rows(min_row=2):
    c0 = row[0]
    if c0.fill and c0.fill.patternType:
        fill_sigs[(c0.fill.patternType, sig_color(c0.fill.fgColor))] += 1
    if c0.font and c0.font.color:
        font_sigs[sig_color(c0.font.color)] += 1

print("== 首列填充签名 ==")
for k, n in fill_sigs.most_common():
    print(n, k)
print("\n== 首列字体颜色签名 ==")
for k, n in font_sigs.most_common():
    print(n, k)

# 检查整行是否任一带颜色（不只首列），统计每行的颜色签名
row_fill = Counter()
for row in ws.iter_rows(min_row=2):
    sigs = set()
    for c in row:
        if c.fill and c.fill.patternType:
            sigs.add(("fill", c.fill.patternType, sig_color(c.fill.fgColor)))
        if c.font and c.font.color:
            fc = sig_color(c.font.color)
            if fc and fc[0] is not None:
                sigs.add(("font", fc))
    if sigs:
        row_fill[tuple(sigs)] += 1
print("\n== 整行颜色签名（含所有列）==")
for k, n in row_fill.most_common(20):
    print(n, k)
