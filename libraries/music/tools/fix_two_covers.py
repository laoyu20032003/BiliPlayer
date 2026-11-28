# -*- coding: utf-8 -*-
"""为 付笛声 / 飞儿乐团 补设网易云封面（沿用 import_image 管线）。"""
import sys
import tempfile
from pathlib import Path

import httpx

BM = Path(r"D:\GitHub\BiliPlayer\BiliManager")
sys.path.insert(0, str(BM))
from bilimgr.assets import import_image  # noqa: E402

base = Path(r"D:\GitHub\BiliPlayer\libraries\music")
cfg_path = base / "config.json"
import json
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

FIX = {
    "付笛声": "https://p2.music.126.net/yXuzbU5HYDwYuOMi6fyJrA==/109951170662436596.jpg",
    "飞儿乐团": "https://p1.music.126.net/EQm24J89EE3fmo7J8ROIGg==/109951168502769577.jpg",
}
H = {"User-Agent": "Mozilla/5.0 Chrome/124.0 Safari/537.36"}

def find(node, title):
    if node["title"] == title:
        return node
    for a in node.get("albums", []):
        hit = find(a, title)
        if hit:
            return hit
    return None

for title, url in FIX.items():
    node = find(cfg["library"]["root"], title)
    data = httpx.get(url, headers=H, timeout=30, follow_redirects=True).content
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
        tmp.write(data)
        tp = Path(tmp.name)
    ref, _ = import_image(tp, flavor="music")
    tp.unlink(missing_ok=True)
    node["cover"] = ref
    print(f"[OK] {title} -> {ref}")

cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("写回完成")
