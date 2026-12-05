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
cx, cy, r = int(S * 0.70), int(S * 0.28), int(S * 0.11)
for k in range(12):
    a = math.radians(k * 30)
    r0, r1 = r * 1.35, r * (1.95 if k % 2 == 0 else 1.7)
    d.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a)],
           fill=(255, 196, 40, 255), width=int(S * 0.024))
d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 205, 50, 255))

# Blitz (gelb-weiß) oben links
bolt = [(0.36, 0.14), (0.22, 0.38), (0.31, 0.38), (0.26, 0.56), (0.45, 0.30), (0.36, 0.30), (0.42, 0.14)]
pts = [(x * S, y * S) for x, y in bolt]
# (großer Blitz entfällt: der Ladeblitz sitzt auf dem Auto)

# Auto (Seitenansicht, weiß) unten, mit Ladekabel-Anschluss
def P(x, y):
    return (x * S, y * S)

W = (255, 255, 255, 255)
BG = (16, 92, 128, 255)   # Fensterfarbe ~ Kachel
body = [P(.08, .84), P(.08, .70), P(.14, .64), P(.28, .60), P(.36, .48), P(.50, .44), P(.66, .44),
        P(.76, .54), P(.86, .60), P(.92, .68), P(.92, .84)]
d.polygon(body, fill=W)
d.rounded_rectangle([0.08 * S, 0.70 * S, 0.92 * S, 0.86 * S], radius=int(S * 0.04), fill=W)
# Fenster
d.polygon([P(.39, .55), P(.45, .48), P(.52, .48), P(.52, .59), P(.39, .59)], fill=BG)
d.polygon([P(.56, .48), P(.65, .48), P(.72, .56), P(.72, .59), P(.56, .59)], fill=BG)
# Räder
for wx in (0.27, 0.74):
    rr = S * 0.075
    d.ellipse([wx * S - rr * 1.25, 0.86 * S - rr * 1.25, wx * S + rr * 1.25, 0.86 * S + rr * 1.25], fill=BG)
    d.ellipse([wx * S - rr, 0.86 * S - rr, wx * S + rr, 0.86 * S + rr], fill=(40, 48, 64, 255))
    d.ellipse([wx * S - rr * 0.45, 0.86 * S - rr * 0.45, wx * S + rr * 0.45, 0.86 * S + rr * 0.45], fill=W)
# Ladeblitz auf der Tür
bolt2 = [(0.60, 0.64), (0.55, 0.74), (0.585, 0.74), (0.57, 0.82), (0.63, 0.71), (0.60, 0.71), (0.62, 0.64)]
d.polygon([P(x, y) for x, y in bolt2], fill=(255, 190, 30, 255))

for size, name in ((256, "icon.png"), (512, "icon@2x.png")):
    img.resize((size, size), Image.LANCZOS).save(out / name)
img.resize((512, 512), Image.LANCZOS).save(Path(__file__).resolve().parents[1] / "docs" / "logo.png")
print("ok")
