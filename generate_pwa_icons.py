"""One-shot: build the v3 PWA launcher icons from learning-lab-logo-square.png.

Composes the portrait lockup onto a square abyss canvas:
- Normal icons: ~10% padding (logo larger, fills more of the tile)
- Maskable: ~20% padding (logo inside 80% safe zone, survives OS mask crop)

Outputs:
  static/icon-v3-192.png         (normal launcher)
  static/icon-v3-512.png         (normal launcher, large)
  static/icon-maskable-v3-192.png (maskable, safe zone)
  static/icon-maskable-v3-512.png (maskable, safe zone, large)
"""
from pathlib import Path
from PIL import Image

STATIC = Path(__file__).parent / "app" / "static"
SOURCE = STATIC / "learning-lab-logo-square.png"  # full-bleed abyss, portrait lockup
ABYSS = (0, 16, 38, 255)  # #001026


def compose(size: int, safe_zone_pct: float) -> Image.Image:
    """Center the lockup on a square abyss canvas. safe_zone_pct = how much of the
    canvas the artwork uses (0.80 = 80% of width/height available for the lockup)."""
    canvas = Image.new("RGBA", (size, size), ABYSS)
    src = Image.open(SOURCE).convert("RGBA")
    src_w, src_h = src.size

    # Fit the lockup inside the safe zone (square box of size * safe_zone_pct)
    box = int(size * safe_zone_pct)
    scale = min(box / src_w, box / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    src_resized = src.resize((new_w, new_h), Image.LANCZOS)

    # Centre paste
    x = (size - new_w) // 2
    y = (size - new_h) // 2
    canvas.paste(src_resized, (x, y), src_resized)
    return canvas


# Normal launcher icons: ~10% margin (artwork uses 90% of canvas)
compose(192, 0.90).save(STATIC / "icon-v3-192.png")
compose(512, 0.90).save(STATIC / "icon-v3-512.png")
# Maskable: artwork inside the central 80% safe zone (20% total margin)
compose(192, 0.80).save(STATIC / "icon-maskable-v3-192.png")
compose(512, 0.80).save(STATIC / "icon-maskable-v3-512.png")

for f in ["icon-v3-192.png", "icon-v3-512.png", "icon-maskable-v3-192.png", "icon-maskable-v3-512.png"]:
    path = STATIC / f
    print(f"{f}: {path.stat().st_size} bytes")
