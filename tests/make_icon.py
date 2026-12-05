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

# Auto: moderne Fließheck-Silhouette (E-SUV-Coupé), Front rechts
def P(x, y):
    return (x * S, y * S)


def bez(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


W = (255, 255, 255, 255)
GLASS = (12, 70, 104, 255)
TYRE = (20, 28, 44, 255)
body = [(.07, .79)]
body += bez((.07, .79), (.05, .70), (.06, .64), (.12, .62))        # Heck
body += bez((.12, .62), (.24, .59), (.31, .45), (.45, .43))         # flaches Dach / Fließheck
body += bez((.45, .43), (.58, .42), (.66, .43), (.74, .50))         # Dach -> Windschutzscheibe
body += bez((.74, .50), (.80, .56), (.88, .57), (.93, .64))         # Motorhaube
body += bez((.93, .64), (.96, .69), (.95, .75), (.94, .79))         # Front
body += [(.94, .79), (.07, .79)]
d.polygon([P(*q) for q in body], fill=W)

# Seitenfenster: ein durchgehendes Glasband
glass = [(.27, .585)]
glass += bez((.27, .585), (.33, .52), (.38, .465), (.47, .455))
glass += bez((.47, .455), (.58, .45), (.64, .455), (.70, .51))
glass += [(.70, .585), (.27, .585)]
d.polygon([P(*q) for q in glass], fill=GLASS)
d.line([P(.49, .46), P(.49, .585)], fill=W, width=int(S * 0.012))      # B-Säule

# Lichtband vorn und hinten, Türlinie
d.line([P(.925, .655), P(.945, .70)], fill=(120, 235, 255, 255), width=int(S * 0.016))
d.line([P(.075, .66), P(.07, .70)], fill=(255, 90, 90, 255), width=int(S * 0.016))
d.line([P(.20, .70), P(.82, .70)], fill=(190, 205, 215, 255), width=int(S * 0.006))

# Räder mit Radkästen
for wx in (0.26, 0.76):
    cyw, rw = 0.79, 0.095
    d.ellipse([P(wx - rw * 1.18, cyw - rw * 1.18 * 1.0)[0], (cyw - rw * 1.18) * S,
               (wx + rw * 1.18) * S, (cyw + rw * 1.18) * S], fill=(14, 52, 86, 255))
    d.ellipse([(wx - rw) * S, (cyw - rw) * S, (wx + rw) * S, (cyw + rw) * S], fill=TYRE)
    d.ellipse([(wx - rw * 0.62) * S, (cyw - rw * 0.62) * S, (wx + rw * 0.62) * S, (cyw + rw * 0.62) * S],
              fill=(215, 225, 235, 255))
    for k in range(5):  # Aero-Speichen
        a = math.radians(k * 72 + 90)
        d.line([wx * S, cyw * S, (wx + rw * 0.62 * math.cos(a)) * S, (cyw + rw * 0.62 * math.sin(a)) * S],
               fill=TYRE, width=int(S * 0.008))
    d.ellipse([(wx - rw * 0.14) * S, (cyw - rw * 0.14) * S, (wx + rw * 0.14) * S, (cyw + rw * 0.14) * S],
              fill=TYRE)

# Ladeblitz auf der Flanke
bolt2 = [(0.50, 0.615), (0.465, 0.675), (0.49, 0.675), (0.475, 0.74), (0.535, 0.655), (0.508, 0.655), (0.525, 0.615)]
d.polygon([P(x, y) for x, y in bolt2], fill=(255, 190, 30, 255))

for size, name in ((256, "icon.png"), (512, "icon@2x.png")):
    img.resize((size, size), Image.LANCZOS).save(out / name)
img.resize((512, 512), Image.LANCZOS).save(Path(__file__).resolve().parents[1] / "docs" / "logo.png")
print("ok")
