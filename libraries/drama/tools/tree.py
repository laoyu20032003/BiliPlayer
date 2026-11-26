# -*- coding: utf-8 -*-
import json
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
CFG = DRAMA / "config.json"
d = json.loads(CFG.read_text(encoding="utf-8"))
root = d["library"]["root"]


def walk(node, depth=0):
    print("  " * depth + f"- {node['title']} (子专辑{len(node['albums'])} 条目{len(node['items'])})")
    for a in node["albums"]:
        walk(a, depth + 1)


walk(root)
