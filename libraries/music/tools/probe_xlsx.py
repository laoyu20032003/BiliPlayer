# -*- coding: utf-8 -*-
"""读取 consensus_annotated.xlsx，识别红色标记行，输出结构与颜色分布。"""
import json
from collections import Counter
from pathlib import Path

import openpyxl

p = Path(r"D:\GitHub\BiliPlayer\libraries\music\data\consensus_annotated.xlsx")
wb = openpyxl.load_workbook(p, data_only=True)
print("sheets:", wb.sheetnames)
for ws in wb.worksheets:
    print(f"\n== sheet {ws.title} dims={ws.dimensions} max_row={ws.max_row} max_col={ws.max_column}")
    headers = [c.value for c in ws[1]]
    print("headers:", headers)
    # 统计每个单元格填充色（按行，取首个数据列的颜色）
    fills = Counter()
    for row in ws.iter_rows(min_row=2):
        for c in row:
            fg = c.fill.fgColor.rgb if c.fill and c.fill.patternType else None
            if fg:
                fills[(c.fill.patternType, fg)] += 1
    print("fill colors (pattern,rgb)->count:", dict(fills))
