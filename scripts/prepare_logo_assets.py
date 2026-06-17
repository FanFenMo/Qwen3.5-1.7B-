from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "black_flower_logo.png"
OUTPUT = ROOT / "assets" / "black_flower_logo_lit.png"
BACKGROUND = ROOT / "assets" / "blackshore_background.png"


def normalize_png_metadata(path: Path) -> None:
    if path.exists():
        image = Image.open(path).convert("RGBA")
        image.save(path, pnginfo=None)


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"missing source logo: {SOURCE}")

    image = Image.open(SOURCE).convert("RGBA")
    width, height = image.size
    result = Image.new("RGBA", image.size, (255, 255, 255, 0))
    source_pixels = image.load()
    result_pixels = result.load()

    for y in range(height):
        for x in range(width):
            r, g, b, a = source_pixels[x, y]
            if a == 0:
                continue
            brightness = (r + g + b) / 3
            if brightness < 115:
                result_pixels[x, y] = (218, 250, 255, a)
            elif brightness < 205:
                result_pixels[x, y] = (135, 218, 245, max(60, int(a * 0.65)))
            else:
                result_pixels[x, y] = (255, 255, 255, min(a, 235))

    alpha = result.getchannel("A")
    glow = Image.new("RGBA", image.size, (150, 230, 255, 0))
    glow.putalpha(alpha.filter(ImageFilter.GaussianBlur(12)).point(lambda value: int(value * 0.45)))
    halo = Image.alpha_composite(glow, result)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    halo.save(OUTPUT, pnginfo=None)
    normalize_png_metadata(SOURCE)
    normalize_png_metadata(BACKGROUND)
    print(OUTPUT)


if __name__ == "__main__":
    main()
