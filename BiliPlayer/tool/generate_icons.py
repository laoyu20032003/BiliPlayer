"""生成三个 flavor 的 launcher 图标（书 / 音 / 戏）。

输出到 android/app/src/<flavor>/res/mipmap-<dpi>/ic_launcher.png。
用法：py -3.12 tool/generate_icons.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]  # BiliPlayer/
FONT = "C:/Windows/Fonts/simhei.ttf"

VARIANTS = {
    "story": ("#8D6E63", "书"),
    "music": ("#1565C0", "音"),
    "drama": ("#B71C1C", "戏"),
}
DENSITIES = {
    "mdpi": 48,
    "hdpi": 72,
    "xhdpi": 96,
    "xxhdpi": 144,
    "xxxhdpi": 192,
}


def _hex(color: str) -> tuple[int, int, int, int]:
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5)) + (255,)


def render(size: int, color: str, char: str) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    radius = int(size * 0.20)
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=_hex(color))
    font = ImageFont.truetype(FONT, int(size * 0.62))
    bbox = draw.textbbox((0, 0), char, font=font)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    x = (size - width) / 2 - bbox[0]
    y = (size - height) / 2 - bbox[1]
    draw.text((x, y), char, font=font, fill=(255, 255, 255, 255))
    return image


def main() -> None:
    for flavor, (color, char) in VARIANTS.items():
        for density, size in DENSITIES.items():
            out_dir = ROOT / "android" / "app" / "src" / flavor / "res" / f"mipmap-{density}"
            out_dir.mkdir(parents=True, exist_ok=True)
            out = out_dir / "ic_launcher.png"
            render(size, color, char).save(out)
            print(f"生成 {out.relative_to(ROOT)} ({size}x{size})")
    print("完成")


if __name__ == "__main__":
    main()
