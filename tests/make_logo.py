"""Erzeugt das Logo: technischer Ring (Aufteilung PV / Akku / Netz) mit Ladeblitz.

Schreibt brand/icon.png (256), brand/icon@2x.png (512) und docs/logo.png (512).
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

S = 2048
root = Path(__file__).resolve().parents[1]
brand = root / "custom_components" / "ev_home_charging" / "brand"

BG = (17, 24, 39, 255)          # Schiefer
RING_BG = (38, 50, 72, 255)
PV, BAT, GRID = (245, 176, 40, 255), (46, 196, 140, 255), (86, 148, 236, 255)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.20), fill=BG)

cx = cy = S / 2
R_OUT, R_IN = S * 0.37, S * 0.27            # Ringstärke
box = [cx - R_OUT, cy - R_OUT, cx + R_OUT, cy + R_OUT]

# Hintergrundring + feine Skala außen
d.ellipse(box, fill=RING_BG)
d.ellipse([cx - R_IN, cy - R_IN, cx + R_IN, cy + R_IN], fill=BG)
for k in range(60):
    a = math.radians(k * 6 - 90)
    r0, r1 = S * 0.405, S * (0.43 if k % 5 == 0 else 0.417)
    d.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a)],
           fill=(70, 86, 112, 255), width=int(S * (0.008 if k % 5 == 0 else 0.005)))

# Segmente: PV 55 %, Akku 25 %, Netz 20 % ab 12 Uhr im Uhrzeigersinn, kleine Lücken
gap = 5.0   # Grad
start = -90.0
for col, share in ((PV, 0.55), (BAT, 0.25), (GRID, 0.20)):
    sweep = 360 * share
    d.pieslice(box, start + gap / 2, start + sweep - gap / 2, fill=col)
    start += sweep
d.ellipse([cx - R_IN, cy - R_IN, cx + R_IN, cy + R_IN], fill=BG)

# Schematische Wallbox in der Mitte: Gehäuse, Statusleiste, Blitz, Steckdose, Kabel mit Stecker
LIGHT, MID, INK = (240, 244, 250, 255), (150, 166, 190, 255), (17, 24, 39, 255)
K = 1.0
SHX = -0.085   # Wallbox nach links, rechts Platz für Sonne und PV-Panel
def Q(x, y):
    return ((0.5 + (x - 0.5) * K + SHX) * S, (0.47 + (y - 0.47) * K) * S)
def box_(x0, y0, x1, y1, r, fill):
    (a, b), (c, e) = Q(x0, y0), Q(x1, y1)
    d.rounded_rectangle([a, b, c, e], radius=int(S * r * K), fill=fill)

box_(0.405, 0.335, 0.595, 0.585, 0.025, LIGHT)                 # Gehäuse
box_(0.43, 0.358, 0.57, 0.378, 0.010, BAT)                      # Statusleiste (grün = lädt)
bolt = [(0.505, 0.405), (0.465, 0.462), (0.495, 0.462), (0.480, 0.510), (0.525, 0.448), (0.497, 0.448), (0.515, 0.405)]
d.polygon([Q(x, y) for x, y in bolt], fill=INK)                 # Blitz

# AC-Stecker (Typ 2) direkt unter dem Gehäuse: Kontur mit abgeflachter Oberseite, Kontakte
pcx, pcy, pr = 0.50, 0.640, 0.058
def type2(scale):
    pts = []
    for i in range(0, 360, 3):
        a_ = math.radians(i)
        x, y = pcx + pr * scale * math.cos(a_), pcy + pr * scale * math.sin(a_)
        pts.append(Q(x, max(y, pcy - 0.62 * pr * scale)))     # Oberseite flach (Typ 2)
    return pts
box_(0.478, 0.575, 0.522, 0.606, 0.006, MID)                    # Hals zum Gehäuse
d.polygon(type2(1.0), fill=LIGHT)
d.polygon(type2(0.80), fill=INK)
dots = [(-0.5, -0.30), (0.0, -0.30), (0.5, -0.30), (-0.27, 0.12), (0.27, 0.12), (-0.38, 0.52), (0.38, 0.52)]
for k, (dx, dy) in enumerate(dots):
    x, y = Q(pcx + dx * pr * 0.80, pcy + dy * pr * 0.80)
    rr = S * (0.0075 if k < 5 else 0.0052) * K
    d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=LIGHT)

# Sonne und PV-Panel rechts neben der Wallbox
SUNC = (245, 176, 40, 255)
sx, sy, sr = 0.655, 0.375, 0.034
for k in range(8):
    a_ = math.radians(k * 45)
    d.line([sx * S + sr * 1.45 * S * math.cos(a_), sy * S + sr * 1.45 * S * math.sin(a_),
            sx * S + sr * 2.0 * S * math.cos(a_), sy * S + sr * 2.0 * S * math.sin(a_)], fill=SUNC, width=int(S * 0.0085))
d.ellipse([(sx - sr) * S, (sy - sr) * S, (sx + sr) * S, (sy + sr) * S], fill=SUNC)

BL, BR, TR, TL = (0.565, 0.665), (0.695, 0.665), (0.722, 0.565), (0.592, 0.565)
lerp = lambda a, b, t: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
d.polygon([(x * S, y * S) for x, y in (BL, BR, TR, TL)], fill=(30, 64, 120, 255), outline=LIGHT, width=int(S * 0.0065))
for i in range(1, 3):                                            # Zellen 3 x 3
    t = i / 3
    d.line([lerp(BL, BR, t)[0] * S, lerp(BL, BR, t)[1] * S, lerp(TL, TR, t)[0] * S, lerp(TL, TR, t)[1] * S], fill=GRID, width=int(S * 0.0035))
    d.line([lerp(BL, TL, t)[0] * S, lerp(BL, TL, t)[1] * S, lerp(BR, TR, t)[0] * S, lerp(BR, TR, t)[1] * S], fill=GRID, width=int(S * 0.0035))

for size, path in ((256, brand / "icon.png"), (512, brand / "icon@2x.png"), (512, root / "docs" / "logo.png")):
    img.resize((size, size), Image.LANCZOS).save(path)
print("ok")
