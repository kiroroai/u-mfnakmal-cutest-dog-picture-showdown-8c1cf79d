#!/usr/bin/env python3
"""Milo v3 - Cutest Dog Picture Showdown (make.fun).

Re-authored from scratch for v3. One original portrait of Milo, a golden
puppy, mid head-tilt waving hello: big lifelike eyes, gentle smile with a
peeking tongue, floppy ears, a knitted red scarf, one front paw raised in
a wave, and his small red yarn ball resting low at his side, on a warm
cream background. The dog is the single clear subject, drawn entirely in
code. No external images, no text, no watermark.

v3 revision targets (vs v2, from the blind-duel judges):
  * richer fur texture across the whole face: shaded fur clumps plus thin
    strands in different directions on cheeks, forehead and ears
  * stronger warm directional key light from the upper right, with
    falloff, rim light on the right edge, and soft shadow under the chin
  * more lifelike eyes: iris radial shading, dark rim, layered catchlights
  * paw no longer reads like a glove: clearer toes plus fur on the paw
  * yarn ball smaller, dimmer and lower so it never competes with the face
  * shorter scarf tails and a calmer composition so the face stays the one
    focal point

Pure Python standard library only. Rasterizes at 2x supersampling,
downsamples to 1024x1024, writes a hand-rolled PNG to /output/entry.png.
Every random choice comes from a fixed seed, so two runs are
byte-identical.
"""

import math
import os
import random
import struct
import zlib

W = 1024
H = 1024
SS = 2  # supersampling factor
CW = W * SS
CH = H * SS

rng = random.Random(20261201)

# ---------------------------------------------------------------- canvas
canvas = bytearray(CW * CH * 3)


def _idx(x, y):
    return (y * CW + x) * 3


def set_px(x, y, r, g, b):
    if 0 <= x < CW and 0 <= y < CH:
        i = _idx(x, y)
        canvas[i] = r
        canvas[i + 1] = g
        canvas[i + 2] = b


def blend_px(x, y, r, g, b, a):
    """Blend colour (r,g,b) over the pixel at canvas coords with alpha a."""
    if 0 <= x < CW and 0 <= y < CH and a > 0.0:
        i = _idx(x, y)
        ia = 1.0 - a
        canvas[i] = int(canvas[i] * ia + r * a)
        canvas[i + 1] = int(canvas[i + 1] * ia + g * a)
        canvas[i + 2] = int(canvas[i + 2] * ia + b * a)


def _row_fill(y, x0, x1, r, g, b):
    """Fill one canvas row [x0, x1) with a solid colour (fast path)."""
    x0 = max(0, x0)
    x1 = min(CW, x1)
    if x1 <= x0 or not (0 <= y < CH):
        return
    i = _idx(x0, y)
    n = x1 - x0
    canvas[i:i + n * 3] = bytes((r, g, b)) * n


def disc(cx, cy, rad, col, alpha=1.0):
    """Filled circle, centre/radius in 1024-space."""
    cx, cy, rad = cx * SS, cy * SS, rad * SS
    r2 = rad * rad
    y0 = int(cy - rad)
    y1 = int(cy + rad) + 1
    for y in range(y0, y1):
        dy = y - cy
        dx = math.sqrt(max(0.0, r2 - dy * dy))
        x0 = int(cx - dx)
        x1 = int(cx + dx) + 1
        if alpha >= 1.0:
            _row_fill(y, x0, x1, *col)
        else:
            for x in range(max(0, x0), min(CW, x1)):
                blend_px(x, y, *col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=1.0):
    """Filled axis-aligned ellipse, sizes in 1024-space."""
    cx, cy = cx * SS, cy * SS
    rx, ry = rx * SS, ry * SS
    y0 = int(cy - ry)
    y1 = int(cy + ry) + 1
    for y in range(y0, y1):
        dy = (y - cy) / ry
        dx = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
        x0 = int(cx - dx)
        x1 = int(cx + dx) + 1
        if alpha >= 1.0:
            _row_fill(y, x0, x1, *col)
        else:
            for x in range(max(0, x0), min(CW, x1)):
                blend_px(x, y, *col, alpha)


def poly(points, col, alpha=1.0):
    """Filled polygon, points in 1024-space."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0 = int(min(ys))
    y1 = int(max(ys)) + 1
    n = len(pts)
    for y in range(y0, y1):
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                t = (y - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            x0 = int(xs[k])
            x1 = int(xs[k + 1]) + 1
            if alpha >= 1.0:
                _row_fill(y, x0, x1, *col)
            else:
                for x in range(max(0, x0), min(CW, x1)):
                    blend_px(x, y, *col, alpha)


def line(x1, y1, x2, y2, col, width=1.5, alpha=1.0):
    """Thick line segment, 1024-space, drawn as stepped discs."""
    x1, y1, x2, y2 = x1 * SS, y1 * SS, x2 * SS, y2 * SS
    length = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(length / max(1.0, width * SS * 0.6)))
    rad = width * SS / 2.0
    r2 = rad * rad
    for s in range(steps + 1):
        t = s / steps
        cx = x1 + (x2 - x1) * t
        cy = y1 + (y2 - y1) * t
        y0 = int(cy - rad)
        y1b = int(cy + rad) + 1
        for y in range(y0, y1b):
            dy = y - cy
            dx = math.sqrt(max(0.0, r2 - dy * dy))
            for x in range(int(cx - dx), int(cx + dx) + 1):
                if alpha >= 1.0:
                    set_px(x, y, *col)
                else:
                    blend_px(x, y, *col, alpha)


def arc(cx, cy, rad, a0, a1, col, width=2.0, alpha=1.0):
    """Arc stroke, angles in degrees, 1024-space. Always sweeps forward
    (a1 < a0 wraps past 360) so a short arc stays short."""
    if a1 < a0:
        a1 += 360.0
    steps = max(8, int(abs(a1 - a0) * rad / 14.0))
    prev = None
    for s in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * s / steps)
        p = (cx + rad * math.cos(a), cy + rad * math.sin(a))
        if prev is not None:
            line(prev[0], prev[1], p[0], p[1], col, width, alpha)
        prev = p


# ---------------------------------------------------------------- palette
# Golds are the identity (warm golden puppy); cream is the quiet ground;
# red is the single deliberate accent, used only on scarf + yarn ball.
CREAM_TOP = (251, 243, 226)
CREAM_BOT = (243, 227, 200)
GOLD = (232, 178, 92)        # main fur
GOLD_LIGHT = (247, 216, 154)  # sunlit fur
GOLD_MID = (217, 155, 69)     # shaded fur
GOLD_DARK = (185, 127, 46)    # deep fur shadow / ear underside
GOLD_DEEP = (158, 104, 36)    # darkest fur accents
CREAM_FUR = (247, 227, 184)   # muzzle / chest fur
RED = (192, 57, 43)           # scarf accent
RED_DARK = (150, 40, 30)      # scarf knit shadow
RED_SOFT = (176, 85, 72)      # dimmed yarn ball (deliberately muted)
PINK = (244, 178, 166)        # blush / tongue base
PINK_DEEP = (232, 130, 128)   # tongue
DARK = (58, 42, 32)           # nose / outlines
IRIS_OUT = (107, 63, 29)
IRIS_MID = (138, 90, 36)
IRIS_IN = (169, 116, 47)

# ---------------------------------------------------------------- background
# Warm cream vertical gradient (purpose: quiet ground so the gold dog is
# the one focal point; no pattern, no decoration).
for y in range(CH):
    t = y / (CH - 1)
    r = int(CREAM_TOP[0] + (CREAM_BOT[0] - CREAM_TOP[0]) * t)
    g = int(CREAM_TOP[1] + (CREAM_BOT[1] - CREAM_TOP[1]) * t)
    b = int(CREAM_TOP[2] + (CREAM_BOT[2] - CREAM_TOP[2]) * t)
    _row_fill(y, 0, CW, r, g, b)

# Warm glow from the upper right (purpose: the key-light source made
# visible on the background, so the light on the dog reads as one light).
disc(880, 110, 420, (252, 236, 196), alpha=0.16)
disc(880, 110, 260, (253, 242, 214), alpha=0.12)

# ---------------------------------------------------------------- ears (behind head)
# Left ear: long and floppy, built from soft overlapping ellipses so
# it reads round and furry, not a flat paper cut-out.
ellipse(238, 470, 62, 165, GOLD_DARK)
ellipse(240, 480, 46, 140, GOLD_MID)
ellipse(244, 500, 30, 110, GOLD)
disc(240, 620, 42, GOLD_MID)
# Right ear: shorter and perked, catching the key light, tucked
# closer to the head so it stays secondary to the face.
ellipse(792, 268, 58, 92, GOLD)
ellipse(796, 272, 42, 72, GOLD_LIGHT)
ellipse(800, 288, 26, 48, GOLD_LIGHT)

# ---------------------------------------------------------------- head
# Big tilted head: the tilt is carried by asymmetric ears, eyes at
# different heights and an offset muzzle, not by rotating the whole mass.
ellipse(512, 470, 295, 275, GOLD)
# Warm shade on the lower-left side (away from the key light).
ellipse(430, 540, 240, 210, GOLD_MID, alpha=0.25)
# Sunlit cap on the upper right (toward the key light).
ellipse(600, 360, 210, 150, GOLD_LIGHT, alpha=0.30)

# Fur clumps along the head edge (purpose: the silhouette itself reads
# furry, not a smooth cartoon blob). Short outward tufts, alternating
# light and mid gold; kept short so they read as fur, not spikes.
for i in range(26):
    ang = rng.uniform(0, 2 * math.pi)
    cx = 512 + 292 * math.cos(ang)
    cy = 470 + 272 * math.sin(ang)
    ln = rng.uniform(9, 18)
    out = (math.cos(ang), math.sin(ang))
    col = rng.choice([GOLD_LIGHT, GOLD_MID, GOLD, GOLD_DARK])
    line(cx, cy, cx + out[0] * ln, cy + out[1] * ln, col,
         width=rng.uniform(3.5, 5.0), alpha=0.9)


def fur_patch(cx, cy, rx, ry, n, base_ang, spread, length, cols, alpha=1.0):
    """Fur strands inside an ellipse, directions fanning around base_ang.
    Strands are deliberately coarse (thick, opaque, few close colours):
    fine 1px noise reads as scratches and explodes the PNG byte size,
    while long flowing strands in near-base colours read as fur and
    stay lean. Spread stays tight so strands flow, not scatter."""
    for _ in range(n):
        a = rng.uniform(0, 2 * math.pi)
        rr = math.sqrt(rng.random())
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        ang = base_ang + rng.uniform(-spread, spread)
        ln = rng.uniform(length * 0.6, length)
        col = rng.choice(cols)
        line(x, y, x + ln * math.cos(ang), y + ln * math.sin(ang),
             col, width=rng.uniform(2.6, 3.6), alpha=alpha)


# Forehead strands flow down and out from the centre parting.
fur_patch(512, 330, 190, 110, 120, math.pi / 2, 0.35, 26,
          [GOLD_LIGHT, GOLD])
# Left cheek strands flow down and out to the left.
fur_patch(360, 520, 130, 130, 110, math.pi * 0.75, 0.35, 26,
          [GOLD_MID, GOLD])
# Right cheek strands flow down and out to the right (sunlit side).
fur_patch(660, 510, 130, 130, 110, math.pi * 0.25, 0.35, 26,
          [GOLD_LIGHT, GOLD])
# Chin strands point down, short and dense.
fur_patch(512, 660, 150, 70, 60, math.pi / 2, 0.3, 20,
          [GOLD, CREAM_FUR])
# Ear strands follow each ear's fall.
fur_patch(238, 470, 55, 150, 70, math.pi / 2, 0.3, 24,
          [GOLD_MID, GOLD])
fur_patch(796, 270, 60, 80, 60, -math.pi / 2.4, 0.3, 22,
          [GOLD_LIGHT, GOLD])

# Forehead centre parting: a few longer strands meeting at the top.
for dx in (-26, -13, 0, 13, 26):
    line(512 + dx, 268, 512 + dx * 1.6, 300, GOLD_DARK,
         width=1.6, alpha=0.6)

# ---------------------------------------------------------------- face
# Muzzle: pale cream, the softest shape on the face.
ellipse(512, 600, 150, 95, CREAM_FUR)
ellipse(512, 615, 120, 70, (250, 236, 200), alpha=0.7)
# Muzzle fur: short pale strands around the muzzle edge.
fur_patch(512, 600, 150, 95, 40, math.pi / 2, 0.5, 14,
          [CREAM_FUR, GOLD_LIGHT], alpha=0.8)

# Nose: small, round, warm dark brown (not a black trapezoid).
disc(512, 550, 28, (70, 50, 38))
ellipse(512, 544, 32, 20, (70, 50, 38))
disc(512, 556, 22, (58, 42, 32))
disc(498, 540, 8, (255, 255, 255), alpha=0.85)
# Nose bridge line down to the mouth.
line(512, 578, 512, 606, DARK, width=3.0, alpha=0.8)
# Smile: two gentle arcs from the mouth centre.
arc(478, 606, 38, 15, 165, DARK, width=3.0, alpha=0.85)
arc(546, 606, 38, 15, 165, DARK, width=3.0, alpha=0.85)
# Tongue peeking: small, tucked under the smile's centre-right.
poly([(532, 638), (560, 638), (557, 662), (546, 670), (536, 662)],
     PINK_DEEP)
disc(546, 641, 11, PINK)
disc(546, 650, 9, PINK_DEEP, alpha=0.8)

# Blush: soft, low alpha, so it tints rather than stamps.
disc(338, 540, 42, PINK, alpha=0.22)
disc(688, 522, 42, PINK, alpha=0.22)

# Brows: soft darker arcs above the eyes, lowered and gentle.
arc(395, 348, 62, 195, 345, GOLD_DARK, width=5.0, alpha=0.55)
arc(628, 330, 62, 195, 345, GOLD_DARK, width=5.0, alpha=0.55)


def eye(cx, cy):
    """One lifelike eye: dark rim, radially shaded iris with spokes,
    black pupil, layered catchlights, upper lid line, lash hints."""
    # Eye white barely shows on a puppy: a sliver of warm white.
    ellipse(cx, cy, 54, 60, (250, 244, 230))
    # Dark rim ring.
    disc(cx, cy, 46, (46, 30, 18))
    # Iris: concentric browns, outer dark to inner warm.
    disc(cx, cy, 42, IRIS_OUT)
    disc(cx, cy, 34, IRIS_MID)
    disc(cx, cy, 26, IRIS_IN)
    # Radial iris spokes: thin lines from pupil edge outward, varying
    # browns, so the iris reads as fibres, not a flat disc.
    for i in range(28):
        a = rng.uniform(0, 2 * math.pi)
        r0 = 15
        r1 = rng.uniform(34, 42)
        col = rng.choice([IRIS_OUT, IRIS_MID, (94, 58, 24),
                          (184, 134, 62)])
        line(cx + r0 * math.cos(a), cy + r0 * math.sin(a),
             cx + r1 * math.cos(a), cy + r1 * math.sin(a),
             col, width=1.6, alpha=0.7)
    # Pupil with a soft edge ring.
    disc(cx, cy, 19, (16, 10, 8))
    disc(cx, cy, 15, (8, 5, 4))
    # Layered catchlights: one big soft light upper-left, one small
    # sharp dot lower-right, plus a faint shine arc along the iris.
    disc(cx - 16, cy - 18, 11, (255, 255, 255), alpha=0.95)
    disc(cx - 13, cy - 15, 5, (255, 255, 255), alpha=1.0)
    disc(cx + 14, cy + 14, 5, (255, 255, 255), alpha=0.75)
    arc(cx, cy, 30, 200, 290, (255, 244, 220), width=2.0, alpha=0.35)
    # Upper lid line and a few lash hints.
    arc(cx, cy - 6, 56, 195, 345, GOLD_DEEP, width=4.0, alpha=0.7)
    for dx in (-34, -12, 12, 34):
        line(cx + dx, cy - 56, cx + dx * 1.15, cy - 68, GOLD_DEEP,
             width=2.0, alpha=0.6)


eye(395, 415)
eye(628, 396)

# ---------------------------------------------------------------- scarf
# Knitted red scarf band across the neck, with knit ribs, a knot, and
# two SHORT tails (v3: shortened so nothing competes with the face).
poly([(306, 742), (718, 742), (726, 800), (300, 800)], RED)
poly([(306, 742), (718, 742), (720, 762), (304, 762)], (205, 72, 56))
# Knit ribs: vertical short strokes along the band, spaced wide
# enough to read as knit rather than a radiator grille.
for x in range(316, 716, 22):
    line(x, 748, x, 796, RED_DARK, width=2.5, alpha=0.45)
    line(x + 11, 748, x + 11, 796, (215, 82, 64), width=2.0, alpha=0.4)
# Knot at the right side.
disc(700, 772, 34, RED)
disc(700, 772, 26, (205, 72, 56))
for x in range(678, 724, 10):
    line(x, 748, x, 796, RED_DARK, width=2.0, alpha=0.5)
# Short tails hanging from the knot, with fringe.
poly([(672, 796), (728, 796), (722, 846), (680, 846)], RED)
poly([(676, 796), (724, 796), (720, 824), (682, 824)], (205, 72, 56))
for x in range(682, 722, 12):
    line(x, 800, x, 842, RED_DARK, width=2.0, alpha=0.5)
for x in range(680, 724, 9):
    line(x, 846, x + 2, 860, RED_DARK, width=2.5, alpha=0.8)

# ---------------------------------------------------------------- waving paw
# Raised front paw at the right, waving hello, tucked against the
# head and scarf so it belongs to the body instead of floating.
# Toes are explicit bumps merged into the main mass, with separation
# lines and fur, so it never reads like a glove.
PX, PY = 768, 698
# Motion arcs hugging the paw's outer side (purpose: the wave reads as
# motion, not as a floating shape; thin and soft so they stay secondary).
arc(PX, PY, 104, 250, 380, (190, 150, 100), width=3.0, alpha=0.45)
arc(PX, PY, 122, 250, 380, (190, 150, 100), width=2.5, alpha=0.30)
# Paw pad: main mass plus four toe bumps along the top edge.
disc(PX, PY + 18, 66, GOLD)
disc(PX, PY + 18, 58, GOLD_LIGHT, alpha=0.5)
for dx, dy in ((-46, -30), (-16, -40), (16, -40), (46, -30)):
    disc(PX + dx, PY + dy, 17, GOLD)
    disc(PX + dx, PY + dy, 12, GOLD_LIGHT, alpha=0.6)
# Toe separation lines between the bumps.
for dx in (-32, 0, 32):
    line(PX + dx, PY - 40, PX + dx, PY - 16, GOLD_DARK,
         width=2.5, alpha=0.7)
# Paw fur: short strands sweeping down the paw.
fur_patch(PX, PY + 20, 62, 58, 50, math.pi / 2, 0.35, 20,
          [GOLD, GOLD_MID], alpha=0.9)

# ---------------------------------------------------------------- yarn ball
# Small, dimmed, low at the lower left (v3: smaller and quieter than v2,
# so the face keeps the focus; it is a prop, not a second subject).
BX, BY, BR = 178, 878, 46
disc(BX, BY, BR, RED_SOFT)
disc(BX - 10, BY - 12, BR - 12, (198, 118, 102), alpha=0.5)
# Yarn curves wrapping the ball, kept faint so the ball stays quiet.
for a0 in (10, 70, 130, 190, 250, 310):
    arc(BX, BY, BR - 6, a0, a0 + 110, RED_DARK, width=2.5, alpha=0.4)
    arc(BX, BY, BR - 16, a0 + 40, a0 + 130, (150, 60, 50),
         width=2.0, alpha=0.35)
# One loose yarn tail curling away, thin and quiet.
arc(BX + 30, BY + 30, 34, 300, 120, RED_DARK, width=2.5, alpha=0.6)

# ---------------------------------------------------------------- light & shadow
# Rim light: warm bright strokes along the right edge of the head and
# the right ear (purpose: the key light has a visible edge, giving the
# head depth instead of a flat outline).
arc(512, 470, 292, 300, 60, (255, 226, 160), width=4.0, alpha=0.55)
arc(512, 470, 288, 310, 50, (255, 238, 190), width=2.5, alpha=0.5)
line(838, 210, 862, 300, (255, 230, 170), width=3.0, alpha=0.5)
# Soft shadow under the chin and scarf (purpose: the head sits on the
# body instead of floating on the background).
ellipse(512, 800, 200, 34, (120, 84, 48), alpha=0.22)
ellipse(512, 812, 160, 24, (120, 84, 48), alpha=0.15)

# ---------------------------------------------------------------- downsample + finish
# Average each 2x2 supersampled block into one output pixel.
out = bytearray(W * H * 3)
for y in range(H):
    for x in range(W):
        r = g = b = 0
        for dy in range(SS):
            base = _idx(x * SS, y * SS + dy)
            for dx in range(SS):
                i = base + dx * 3
                r += canvas[i]
                g += canvas[i + 1]
                b += canvas[i + 2]
        o = (y * W + x) * 3
        out[o] = r // 4
        out[o + 1] = g // 4
        out[o + 2] = b // 4

# Warm directional key light with falloff + vignette, applied once at
# full resolution (purpose: felt depth; the light strengthens toward
# the upper right and the corners fall away gently).
for y in range(H):
    for x in range(W):
        o = (y * W + x) * 3
        # Key light: strongest near the upper-right corner, fading out.
        kx = x / (W - 1)
        ky = 1.0 - y / (H - 1)
        f = (kx * 0.65 + ky * 0.45) / 1.1
        f = max(0.0, min(1.0, f))
        # Vignette: gentle darkening toward the corners.
        dx = (x - W / 2) / (W / 2)
        dy = (y - H / 2) / (H / 2)
        d = math.sqrt(dx * dx + dy * dy)
        v = 1.0 - 0.10 * max(0.0, d - 0.55) / 0.45
        r = int((out[o] + 20 * f) * v)
        g = int((out[o + 1] + 9 * f) * v)
        b = int((out[o + 2] - 6 * f) * v)
        # Round each channel to an even value: the float light pass
        # otherwise leaves invisible +/-1 staircase noise across every
        # smooth area, which costs tens of kilobytes in the PNG for
        # nothing the eye can see (max error 1 level).
        out[o] = max(0, min(255, r)) // 2 * 2
        out[o + 1] = max(0, min(255, g)) // 2 * 2
        out[o + 2] = max(0, min(255, b)) // 2 * 2


def _chunk(typ, data):
    c = struct.pack(">I", len(data)) + typ + data
    return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)


def _filter_row(f, row, prev):
    """One PNG scanline filter (bpp=3), bytes mod 256. Deterministic."""
    n = len(row)
    out = bytearray(n)
    if f == 0:
        return bytes(row)
    for i in range(n):
        left = row[i - 3] if i >= 3 else 0
        up = prev[i]
        if f == 1:
            pred = left
        elif f == 2:
            pred = up
        elif f == 3:
            pred = (left + up) // 2
        else:
            ul = prev[i - 3] if i >= 3 else 0
            p = left + up - ul
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - ul)
            pred = left if (pa <= pb and pa <= pc) else (
                up if pb <= pc else ul)
        out[i] = (row[i] - pred) & 0xFF
    return bytes(out)


def write_png(path):
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    raw = bytearray()
    prev = bytearray(W * 3)
    for y in range(H):
        row = out[y * W * 3:(y + 1) * W * 3]
        best = None
        for f in range(5):
            filt = _filter_row(f, row, prev)
            score = sum(min(b, 256 - b) for b in filt)
            if best is None or score < best[0]:
                best = (score, f, filt)
        raw.append(best[1])
        raw += best[2]
        prev = row
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", ihdr)
    png += _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


os.makedirs("/output", exist_ok=True)
size = write_png("/output/entry.png")
print(f"wrote /output/entry.png {W}x{H} {size} bytes")
