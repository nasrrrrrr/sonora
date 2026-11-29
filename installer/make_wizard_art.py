"""Generate the wizard artwork for the Windows installer."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BG = (11, 11, 11)
INK = (242, 242, 242)
DIM = (122, 122, 122)
HAIR = (35, 35, 35)


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for name in ("segoeuib.ttf" if bold else "segoeui.ttf", "arialbd.ttf" if bold else "arial.ttf"):
        path = Path("C:/Windows/Fonts") / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def text_width(draw: ImageDraw.ImageDraw, text: str, font, tracking: int) -> int:
    return sum(draw.textlength(ch, font=font) for ch in text) + tracking * (len(text) - 1)


def draw_tracked(
    draw: ImageDraw.ImageDraw,
    text: str,
    font,
    tracking: int,
    center_x: int,
    top: int,
    fill: tuple[int, int, int],
) -> None:
    x = center_x - text_width(draw, text, font, tracking) / 2
    for ch in text:
        draw.text((round(x), top), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + tracking


def build_large() -> Image.Image:
    width, height = 164, 314
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)

    bars = (34, 52, 76, 46, 28)
    bar_w, gap = 11, 7
    total = len(bars) * bar_w + (len(bars) - 1) * gap
    x = (width - total) / 2
    center_y = 148
    for bar_h in bars:
        draw.rounded_rectangle(
            [x, center_y - bar_h / 2, x + bar_w, center_y + bar_h / 2],
            radius=bar_w / 2,
            fill=INK,
        )
        x += bar_w + gap

    draw.rectangle([52, 199, 112, 200], fill=HAIR)

    title_font = load_font(17, bold=True)
    draw_tracked(draw, "SONORA", title_font, 4, width // 2, 214, INK)

    tag_font = load_font(7)
    draw_tracked(draw, "AUDIO CONVERTER", tag_font, 2, width // 2, 241, DIM)

    return image


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    assets = root / "installer" / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    build_large().save(assets / "wizard.bmp")
    print(f"wrote {assets / 'wizard.bmp'}")


if __name__ == "__main__":
    main()
