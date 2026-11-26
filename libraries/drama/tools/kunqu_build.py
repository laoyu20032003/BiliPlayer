# -*- coding: utf-8 -*-
"""把昆曲新剧目追加到 昆曲->剧目分类，保留用户已有牡丹亭；零结果剧目不建目录。"""
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
DRAMA = TOOLS.parent
REPO = DRAMA.parents[1]
sys.path.insert(0, str(REPO / "BiliManager"))

import json  # noqa: E402
from bilimgr.document import LibraryDocument  # noqa: E402

CONFIG_PATH = DRAMA / "config.json"
CACHE = json.loads((TOOLS / "kunqu_cache.json").read_text(encoding="utf-8"))
PLAYS = [
    "长生殿", "桃花扇", "西厢记", "十五贯", "浣纱记", "琵琶记",
    "玉簪记", "邯郸记", "南柯记", "紫钗记", "雷峰塔", "义侠记",
    "荆钗记", "白兔记", "拜月亭", "杀狗记", "绣襦记", "红梨记",
    "渔家乐", "风筝误", "一捧雪", "清忠谱", "占花魁", "天下乐",
    "虎囊弹", "宝剑记", "连环记", "千忠戮", "铁冠图", "焚香记",
    "彩楼记", "烂柯山", "孽海记", "牧羊记", "单刀会", "惊鸿记",
    "西楼记", "燕子笺",
]

doc = LibraryDocument.load(CONFIG_PATH)
kunqu = next(a for a in doc.root["albums"] if a["title"] == "昆曲")
fenlei = next(a for a in kunqu["albums"] if a["title"] == "剧目分类")

existing_titles = {a["title"] for a in fenlei["albums"]}
added_albums = added_items = 0
for play in PLAYS:
    if play in existing_titles:
        print(f"[跳过已存在] {play}")
        continue
    items = CACHE["结果"].get(play)
    if not items:
        print(f"[跳过零结果] {play}")
        continue
    album = doc.make_album(play)
    for raw in items:
        album["items"].append(doc.make_item(dict(raw)))
        added_items += 1
    fenlei["albums"].append(album)
    added_albums += 1

issues = doc.validate()
if issues:
    print("校验问题:")
    for i in issues[:20]:
        print(" ", i)
    raise SystemExit(1)

doc.save(CONFIG_PATH)
print(f"完成：新增专辑{added_albums} 新增条目{added_items}")
