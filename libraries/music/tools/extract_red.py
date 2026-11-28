# -*- coding: utf-8 -*-
"""提取红色字体（FFFF0000）标记的行，落盘并打印。"""
import json
from pathlib import Path
import openpyxl

p = Path(r"D:\GitHub\BiliPlayer\libraries\music\data\consensus_annotated.xlsx")
wb = openpyxl.load_workbook(p)
ws = wb.active
headers = [c.value for c in ws[1]]

def is_red(cell):
    col = cell.font.color if cell.font else None
    return col is not None and col.type == "rgb" and col.rgb == "FFFF0000"

rows = []
for r in ws.iter_rows(min_row=2):
    if any(is_red(c) for c in r):
        rec = {headers[i]: r[i].value for i in range(len(headers))}
        rec["_excel_row"] = r[0].row
        rows.append(rec)

out = Path(r"D:\GitHub\BiliPlayer\libraries\music\data\red_marked.json")
out.write_text(json.dumps({"count": len(rows), "artists": rows}, ensure_ascii=False, indent=1),
               encoding="utf-8")
print("count:", len(rows))
for rec in rows:
    print(f"{rec['_excel_row']:>4} | {rec['region']}-{rec['group']} | {rec['name']} | "
          f"hot={rec['hotness']} | in_cfg={rec['in_config']} | top={rec['config_top']}")
