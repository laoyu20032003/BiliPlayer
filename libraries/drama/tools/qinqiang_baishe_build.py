# -*- coding: utf-8 -*-
"""把白蛇传专辑插入 秦腔->剧目分类，位置在五典坡之后、窦娥冤之前。"""
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "qinqiang_cache.json").read_text(encoding="utf-8"))

doc = LibraryDocument.load(CONFIG_PATH)
qinqiang = next(a for a in doc.root["albums"] if a["title"] == "秦腔")
fenlei = next(a for a in qinqiang["albums"] if a["title"] == "剧目分类")

titles = [a["title"] for a in fenlei["albums"]]
assert "白蛇传" not in titles, "白蛇传专辑已存在，停止"
idx = titles.index("五典坡") + 1

album = doc.make_album("白蛇传")
for raw in CACHE["结果"]["白蛇传"]:
    album["items"].append(doc.make_item(dict(raw)))
fenlei["albums"].insert(idx, album)

issues = doc.validate()
if issues:
    print("校验问题:")
    for i in issues[:20]:
        print(" ", i)
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print(f"已插入白蛇传（位置{idx + 1}）条目{len(album['items'])}")
