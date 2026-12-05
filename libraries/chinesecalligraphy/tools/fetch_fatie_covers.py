#!/usr/bin/env python3
"""给 chinesecalligraphy 的「名碑」「名帖」批量抓百科书影封面（圆形）。

和书法家不同：碑帖的百科主图多半是整碑拓本或整卷墨迹，直接缩略后字迹糊成一片。
所以这里从原图里按「墨色密度」挑一块正方形局部（大约 4~8 个字），再缩到 640。
整石照片（非拓本）同样处理，挑到的多是碑面文字区。

用法：
  py -3.12 ../libraries/chinesecalligraphy/tools/fetch_fatie_covers.py --dry-run
  py -3.12 ../libraries/chinesecalligraphy/tools/fetch_fatie_covers.py
  py -3.12 ../libraries/chinesecalligraphy/tools/fetch_fatie_covers.py --only 九成宫醴泉铭 --force
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
import time
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[3]
BILI_MGR = REPO / "BiliManager"
sys.path.insert(0, str(BILI_MGR))
sys.path.insert(0, str(BILI_MGR / "tools"))

from bilimgr.assets import AssetError, import_image  # noqa: E402
from fetch_covers import USER_AGENT, search_baike_portrait  # noqa: E402

FLAVOR = "chinesecalligraphy"
CFG = REPO / "libraries" / FLAVOR / "config.json"

# 目录名 -> 百科检索词（不一致时在此指定；按顺序尝试）
OVERRIDES = {
    "峄山刻石": ["峄山碑", "峄山刻石"],
    "勤礼碑": ["颜勤礼碑"],
    "集王羲之圣教序": ["大唐三藏圣教序", "怀仁集王羲之圣教序"],
    "虞恭公碑": ["虞恭公碑", "虞恭公文彦博碑"],
    "关中本智永真草千字文": ["真草千字文", "智永真草千字文"],
    "智永真草千字文册": ["真草千字文", "智永真草千字文"],
    "兰亭序": ["兰亭集序", "兰亭序"],
    "黄州寒食诗帖": ["黄州寒食诗帖", "寒食帖"],
    "苕溪诗卷": ["苕溪诗帖", "苕溪诗卷"],
    "洛神赋（赵孟頫）": ["洛神赋", "赵孟頫洛神赋"],
    "离骚经": ["离骚经", "文徵明离骚"],
    "小草千字文": ["小草千字文", "怀素小草千字文"],
    "书谱": ["书谱", "孙过庭书谱"],
    "西狭颂": ["西狭颂", "西狭颂碑"],
    "石门颂": ["石门颂", "石门颂碑"],
    "礼器碑": ["礼器碑", "汉礼器碑"],
    "张迁碑": ["张迁碑", "汉张迁碑"],
    "曹全碑": ["曹全碑", "汉曹全碑"],
    "乙瑛碑": ["乙瑛碑"],
    "史晨碑": ["史晨碑"],
    "散氏盘": ["散氏盘"],
    "石鼓文": ["石鼓文"],
    "毛公鼎": ["毛公鼎"],
    "泰山刻石": ["泰山刻石"],
    "袁安碑": ["袁安碑"],
    "鲜于璜碑": ["鲜于璜碑"],
    "华山碑": ["华山碑", "西岳华山庙碑"],
    "始平公造像记": ["始平公造像记", "始平公造像"],
    "郑文公碑": ["郑文公碑"],
    "元倪墓志": ["元倪墓志"],
    "雁塔圣教序": ["雁塔圣教序"],
    "孔子庙堂碑": ["孔子庙堂碑"],
    "多宝塔碑": ["多宝塔碑", "多宝塔感应碑"],
    "麻姑仙坛记": ["麻姑仙坛记"],
    "神策军碑": ["神策军碑"],
    "麓山寺碑": ["麓山寺碑"],
    "九成宫醴泉铭": ["九成宫醴泉铭"],
    "玄秘塔碑": ["玄秘塔碑"],
    "张猛龙碑": ["张猛龙碑"],
    "张黑女墓志": ["张黑女墓志", "张玄墓志"],
    "石门铭": ["石门铭"],
    "李璧墓志": ["李璧墓志", "李壁墓志"],
    "平复帖": ["平复帖"],
    "伯远帖": ["伯远帖"],
    "十七帖": ["十七帖"],
    "洛神赋十三行": ["洛神赋十三行"],
    "灵飞经": ["灵飞经"],
    "祭侄文稿": ["祭侄文稿"],
    "自叙帖": ["自叙帖"],
    "古诗四帖": ["古诗四帖"],
    "蜀素帖": ["蜀素帖"],
    "松风阁诗帖": ["松风阁诗帖"],
    "韭花帖": ["韭花帖"],
    "前后赤壁赋": ["前后赤壁赋", "赤壁赋"],
    "淳化阁帖": ["淳化阁帖"],
}


def crop_ink_square(data: bytes, out_size: int = 640) -> bytes | None:
    """从书影里挑墨色最密的一块正方形局部。"""
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return None
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")

    w, h = im.size
    if w < 120 or h < 120:
        return None
    side = int(min(w, h) * 0.62)
    if side < 80:
        return None

    g = im.convert("L")
    arr = np.asarray(g, dtype=np.uint8)
    rgb = np.asarray(im, dtype=np.int16)
    chroma = rgb.max(axis=2) - rgb.min(axis=2)
    # 只认「黑墨」：够暗且不发红/发彩（排除朱印、黄绢底色）
    ink = ((arr < 150) & (chroma < 55)).astype(np.float32)
    # 积分图，快速求任意方块墨密度
    ii = ink.cumsum(0).cumsum(1)
    ii = np.pad(ii, ((1, 0), (1, 0)))

    def box_sum(y, x, s):
        return ii[y + s, x + s] - ii[y, x + s] - ii[y + s, x] + ii[y, x]

    step = max(24, side // 4)
    best, best_score = None, -1.0
    for y in range(0, h - side + 1, step):
        for x in range(0, w - side + 1, step):
            dens = box_sum(y, x, side) / (side * side)
            # 太密=糊、太疏=空白，都要罚
            score = dens - abs(dens - 0.28) * 0.8
            if score > best_score:
                best_score, best = score, (x, y)
    if best is None:
        return None
    x, y = best
    crop = im.crop((x, y, x + side, y + side)).resize((out_size, out_size), Image.LANCZOS)
    buf = io.BytesIO()
    crop.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def leaves(node: dict) -> list[dict]:
    """名碑/名帖 下真正对应一件作品的专辑（有子专辑也行，封面挂在作品层）。"""
    out = []
    for a in node.get("albums") or []:
        if a.get("title") in ("先秦", "汉", "魏晋", "隋唐", "五代宋", "元明清", "丛帖"):
            out.extend(a.get("albums") or [])
        else:
            out.append(a)
    return out


def terms_for(title: str) -> list[str]:
    if title in OVERRIDES:
        return OVERRIDES[title]
    return [title]


def main() -> int:
    ap = argparse.ArgumentParser(description="抓取名碑 / 名帖书影封面")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", help="只处理某个作品")
    ap.add_argument("--force", action="store_true", help="已有封面也重抓")
    ap.add_argument("--delay", type=float, default=0.5)
    args = ap.parse_args()

    data = json.loads(CFG.read_text(encoding="utf-8"))
    root = data["library"]["root"]

    def find(n, t):
        if n.get("title") == t:
            return n
        for c in n.get("albums") or []:
            hit = find(c, t)
            if hit:
                return hit
        return None

    targets = []
    for grp in ("名碑", "名帖"):
        g = find(root, grp)
        if g:
            targets.extend(leaves(g))
    if args.only:
        targets = [a for a in targets if a.get("title") == args.only]
    if not args.force:
        targets = [a for a in targets if not (a.get("cover") or "").strip()]

    print(f"待处理 {len(targets)} 个作品\n")
    ok, fail = 0, []
    for album in targets:
        title = album.get("title", "")
        url = None
        used_term = None
        for term in terms_for(title):
            url = search_baike_portrait(term)
            time.sleep(args.delay)
            if url:
                used_term = term
                break
        if not url:
            fail.append((title, "百科无主图"))
            print(f"[跳过] {title}")
            continue
        if args.dry_run:
            print(f"[dry-run] {title} <- {used_term}  {url[:90]}")
            ok += 1
            continue
        try:
            resp = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=40, follow_redirects=True)
            resp.raise_for_status()
            jpg = crop_ink_square(resp.content)
        except Exception as exc:
            fail.append((title, f"下载/裁切失败：{exc}"))
            print(f"[失败] {title}: {exc}")
            continue
        if jpg is None:
            fail.append((title, "图太小或裁切无效"))
            print(f"[失败] {title}: 图不可用")
            continue
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(jpg)
            tmp_path = Path(tmp.name)
        try:
            ref, _ = import_image(tmp_path, flavor=FLAVOR)
        except AssetError as exc:
            fail.append((title, f"导入失败：{exc}"))
            tmp_path.unlink(missing_ok=True)
            print(f"[导入失败] {title}: {exc}")
            continue
        tmp_path.unlink(missing_ok=True)
        album["cover"] = ref
        album["circularCover"] = True
        ok += 1
        print(f"[OK] {title} ({used_term}) -> {ref}")

    if not args.dry_run and ok:
        CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\n已更新 {ok} 个封面 -> {CFG}")
    if fail:
        print(f"\n需人工处理 {len(fail)} 个：")
        for t, r in fail:
            print(f"  - {t}: {r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
