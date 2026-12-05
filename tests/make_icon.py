"""Erzeugt brand/icon.png (256) und icon@2x.png (512): Sonne + Blitz (Überschussladen)."""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 2048  # Zeichengröße, wird heruntergerechnet
out = Path(__file__).resolve().parents[1] / "custom_components" / "ev_home_charging" / "brand"

# Verlaufs-Kachel (Teal -> Dunkelblau)
tile = Image.new("RGBA", (S, S))
px = tile.load()
c1, c2 = (20, 184, 166), (14, 62, 110)
for y in range(S):
    for x in range(S):
        t = (x * 0.35 + y * 0.65) / S
        px[x, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)) + (255,)
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.22), fill=255)
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
img.paste(tile, (0, 0), mask)
d = ImageDraw.Draw(img)

# Sonne oben rechts mit Strahlen
cx, cy, r = int(S * 0.68), int(S * 0.32), int(S * 0.15)
for k in range(12):
    a = math.radians(k * 30)
    r0, r1 = r * 1.35, r * (1.95 if k % 2 == 0 else 1.7)
    d.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a)],
           fill=(255, 196, 40, 255), width=int(S * 0.028))
    for e in (r0, r1):
        pass
d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 205, 50, 255))

# Blitz (weiß) unten links in der Mitte, mit Schatten
bolt = [(0.50, 0.30), (0.27, 0.60), (0.43, 0.60), (0.36, 0.86), (0.64, 0.50), (0.48, 0.50), (0.56, 0.30)]
pts = [(x * S, y * S) for x, y in bolt]
shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(shadow).polygon([(x + S * 0.012, y + S * 0.018) for x, y in pts], fill=(0, 0, 0, 110))
img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(S * 0.012)))
ImageDraw.Draw(img).polygon(pts, fill=(255, 255, 255, 255))

for size, name in ((256, "icon.png"), (512, "icon@2x.png")):
    img.resize((size, size), Image.LANCZOS).save(out / name)
img.resize((512, 512), Image.LANCZOS).save(Path(__file__).resolve().parents[1] / "docs" / "logo.png")
print("ok")
