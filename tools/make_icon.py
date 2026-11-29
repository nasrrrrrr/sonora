"""Draw the Sonora icon: a black tile with a white audio waveform."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 1024
TILE = (17, 17, 17, 255)
INK = (242, 242, 242, 255)


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def build() -> Image.Image:
    mask = rounded_mask(SIZE, round(SIZE * 0.238))
    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    icon.paste(TILE, (0, 0), mask)

    # Inner border keeps the tile readable on dark taskbars.
    ring = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(ring).rounded_rectangle(
        [SIZE * 0.028, SIZE * 0.028, SIZE * 0.972, SIZE * 0.972],
        radius=round(SIZE * 0.214),
        outline=(255, 255, 255, 40),
        width=max(2, round(SIZE * 0.006)),
    )
    icon = Image.alpha_composite(icon, ring)

    draw = ImageDraw.Draw(icon)
    heights = (0.32, 0.56, 0.88, 0.5, 0.28)
    bar_w = SIZE * 0.086
    gap = SIZE * 0.048
    total = len(heights) * bar_w + (len(heights) - 1) * gap
    x = (SIZE - total) / 2
    center_y = SIZE / 2
    for factor in heights:
        bar_h = SIZE * 0.5 * factor
        draw.rounded_rectangle(
            [x, center_y - bar_h / 2, x + bar_w, center_y + bar_h / 2],
            radius=bar_w / 2,
            fill=INK,
        )
        x += bar_w + gap

    final = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    final.paste(icon, (0, 0), mask)
    return final


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    icon = build()
    icon.save(assets / "logo.png")
    icon.save(
        assets / "sonora.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"wrote {assets / 'sonora.ico'}")


if __name__ == "__main__":
    main()
