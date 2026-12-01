#!/usr/bin/env python3
"""Milo v2 -- golden puppy waving hello in a red scarf.

Cutest Dog Picture Showdown entry (program/v1). Pure Python stdlib:
rasterizes a flat-vector portrait at 2x supersampling, downsamples to
1024x1024, writes a hand-rolled PNG to /output/entry.png.

Design decisions (one line each, per antislop R-31):
- Warm cream background: calm field, nothing distracts from the dog.
- Golden fur family: warm window-lit portrait, suits a cute puppy.
- Red scarf + yarn ball: the ONE accent; gives Milo character and a story.
- Raised paw + two motion arcs: a specific moment (waving hello), not a pose.
- Head tilt, glossy eyes, fur strokes: kept from v1, they won Duel A.
- No text, no watermark, no invented claims anywhere in the image.

Deterministic: every coordinate is a fixed constant; no clock, no
randomness, so two runs produce byte-identical output.
"""

import math
import os
import struct
import zlib

W, H = 1024, 1024
SS = 2
S = W * SS
OUT = "/output/entry.png"

# Palette: cream base, golden fur family, one red accent.
CREAM_BG = (250, 241, 222)
GOLD = (232, 169, 76)
GOLD_LIGHT = (246, 201, 121)
GOLD_DARK = (192, 127, 46)
GOLD_DEEP = (160, 102, 32)
BROWN = (74, 46, 24)
BROWN_SOFT = (140, 100, 60)
CREAM_FUR = (251, 239, 210)
RED = (217, 79, 61)
RED_DARK = (178, 56, 42)
PINK = (242, 160, 160)
PINK_DARK = (217, 123, 123)
BLUSH = (244, 170, 150)
WHITE = (255, 255, 255)
NOSTRIL = (30, 18, 8)

HEAD = (512.0, 400.0)
TILT = -10.0  # degrees; Milo tilts his head to his right (viewer left)

buf = bytearray(S * S * 3)


def rot(px, py, cx, cy, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    dx, dy = px - cx, py - cy
    return (cx + dx * c - dy * s, cy + dx * s + dy * c)


def local(lx, ly):
    """Head-local point -> canvas point (head tilt applied)."""
    return rot(HEAD[0] + lx, HEAD[1] + ly, HEAD[0], HEAD[1], TILT)


def _row(y):
    return y * S * 3


def span(y, x0, x1, color):
    """Fill [x0, x1) on row y (supersampled coords) with a solid color."""
    if y < 0 or y >= S:
        return
    x0 = max(0, int(x0))
    x1 = min(S, int(x1))
    if x1 <= x0:
        return
    base = _row(y) + x0 * 3
    n = x1 - x0
    buf[base:base + n * 3] = bytes(color) * n


def span_alpha(y, x0, x1, color, alpha):
    if y < 0 or y >= S or alpha <= 0:
        return
    x0 = max(0, int(x0))
    x1 = min(S, int(x1))
    if x1 <= x0:
        return
    a = alpha
    r, g, b = color
    base = _row(y) + x0 * 3
    for x in range(x0, x1):
        i = base + (x - x0) * 3
        buf[i] = int(r * a + buf[i] * (1 - a))
        buf[i + 1] = int(g * a + buf[i + 1] * (1 - a))
        buf[i + 2] = int(b * a + buf[i + 2] * (1 - a))


def ellipse(cx, cy, rx, ry, color, alpha=1.0):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0 = max(0, int(cy - ry))
    y1 = min(S, int(cy + ry) + 1)
    for y in range(y0, y1):
        dy = (y + 0.5 - cy) / ry
        d = 1.0 - dy * dy
        if d <= 0:
            continue
        dx = rx * math.sqrt(d)
        if alpha >= 1.0:
            span(y, cx - dx, cx + dx, color)
        else:
            span_alpha(y, cx - dx, cx + dx, color, alpha)


def disc(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, alpha)


def rellipse(cx, cy, rx, ry, deg, color):
    """Rotated ellipse, per-pixel test (small shapes only)."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    rad = math.hypot(rx, ry)
    x0 = max(0, int(cx - rad))
    x1 = min(S, int(cx + rad) + 1)
    y0 = max(0, int(cy - rad))
    y1 = min(S, int(cy + rad) + 1)
    r, g, b = color
    for y in range(y0, y1):
        for x in range(x0, x1):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            u = (dx * c + dy * s) / rx
            v = (-dx * s + dy * c) / ry
            if u * u + v * v <= 1.0:
                i = _row(y) + x * 3
                buf[i], buf[i + 1], buf[i + 2] = r, g, b


def polygon(points, color):
    """Even-odd scanline fill. Points in 1024-space."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0 = max(0, int(min(ys)))
    y1 = min(S, int(max(ys)) + 1)
    n = len(pts)
    for y in range(y0, y1):
        yy = y + 0.5
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yy < y2p) or (y2p <= yy < y1p):
                t = (yy - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for j in range(0, len(xs) - 1, 2):
            span(y, xs[j], xs[j + 1], color)


def polyline(points, color, width):
    """Thick line: stamp discs along each segment."""
    r = width / 2.0
    step = max(1.0, r / 2.0)
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        dist = math.hypot(x2 - x1, y2 - y1)
        n = max(1, int(dist / step))
        for i in range(n + 1):
            t = i / n
            disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)


def arc(cx, cy, r, a0, a1, color, width):
    pts = []
    steps = max(8, int(abs(a1 - a0) / 4))
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    polyline(pts, color, width)


def fur_stroke(cx, cy, deg, length, width, color):
    """One short tapered fur hair: a thin rotated ellipse."""
    rellipse(cx, cy, length / 2.0, width / 2.0, deg, color)


def draw():
    # 1. Background: one flat warm cream field.
    for y in range(S):
        base = _row(y)
        buf[base:base + S * 3] = bytes(CREAM_BG) * S

    # 2. Body / chest.
    ellipse(512, 900, 340, 270, GOLD)
    ellipse(512, 930, 205, 185, GOLD_LIGHT)
    for (x, y, deg, ln) in [(470, 790, 92, 26),
                            (520, 782, 88, 26), (570, 790, 84, 26)]:
        fur_stroke(x, y, deg, ln, 4, GOLD)

    # Yarn ball (Milo's toy, drawn after the body so it rests in front).
    disc(140, 905, 58, RED)
    arc(140, 905, 44, 15, 165, RED_DARK, 5)
    arc(140, 905, 32, 200, 340, RED_DARK, 5)
    arc(140, 905, 52, 250, 330, RED_DARK, 5)

    # 4. Raised arm + waving paw (viewer right, clear of the head).
    # Darker rim first so the arm reads apart from the body.
    polyline([(712, 880), (758, 782), (798, 692)], GOLD_DARK, 74)
    polyline([(712, 880), (758, 782), (798, 692)], GOLD, 62)
    rellipse(812, 600, 66, 82, -18, GOLD_DARK)
    rellipse(812, 600, 60, 76, -18, GOLD)
    # Three toe separations on the paw's top edge.
    polyline([(786, 536), (792, 568)], GOLD_DARK, 6)
    polyline([(812, 528), (812, 562)], GOLD_DARK, 6)
    polyline([(838, 536), (832, 568)], GOLD_DARK, 6)
    # Two motion arcs hugging the paw: the wave itself.
    arc(812, 600, 100, -62, 6, GOLD_DARK, 7)
    arc(812, 600, 124, -52, -2, GOLD_DARK, 7)

    # 5. Floppy ears (before the head, so the head overlaps their base).
    polygon([(340, 300), (235, 330), (175, 420), (168, 545),
             (215, 625), (305, 610), (345, 480), (360, 370)], GOLD_DARK)
    polygon([(305, 345), (250, 395), (228, 480),
             (252, 560), (300, 535), (320, 420)], GOLD_DEEP)
    # Right ear perks up shorter: the head tilts left, this ear lifts.
    polygon([(688, 295), (785, 318), (845, 395), (850, 480),
             (810, 515), (745, 505), (700, 440), (684, 370)], GOLD_DARK)
    polygon([(712, 340), (765, 375), (790, 445),
             (778, 495), (738, 480), (714, 400)], GOLD_DEEP)

    # 6. Head.
    disc(512, 400, 280, GOLD)

    # 7. Scarf: red band across the neck, knot + two tails on the chest.
    polygon([(300, 645), (400, 678), (512, 688), (624, 678), (730, 645),
             (730, 705), (620, 738), (512, 746), (400, 736), (300, 702)], RED)
    # Knit ribs across the band.
    for (x, y0, y1) in [(345, 660, 712), (405, 682, 728), (465, 688, 736),
                        (520, 692, 740), (580, 688, 736), (640, 682, 728),
                        (695, 660, 712)]:
        polyline([(x, y0), (x, y1)], RED_DARK, 4)
    # Tails (back tail darker for depth).
    polygon([(598, 726), (638, 732), (634, 812), (600, 820), (586, 756)],
            RED_DARK)
    polygon([(628, 724), (678, 730), (692, 816), (656, 834), (640, 792)], RED)
    # Fringe at the tail ends.
    for (x, y0, y1) in [(656, 834, 850), (674, 828, 844), (642, 820, 836),
                        (600, 820, 834), (616, 816, 830)]:
        polyline([(x, y0), (x, y1)], RED_DARK, 4)
    # Knot.
    rellipse(655, 714, 34, 26, 12, RED_DARK)
    disc(645, 706, 9, RED)

    # 8. Face (head-local coords, tilt applied).
    # Muzzle.
    mx, my = local(0, 95)
    rellipse(mx, my, 135, 92, TILT, CREAM_FUR)
    # Eyes: big, glossy, with catchlights; left brow raised for expression.
    for sx in (-110, 110):
        ex, ey = local(sx, -40)
        ellipse(ex, ey, 40, 50, BROWN)
        disc(ex - 13, ey - 17, 13, WHITE)
        disc(ex + 14, ey + 16, 5, WHITE)
        arc(ex, ey, 54, 195, 345, GOLD_DARK, 7)
        brow_y = ey - 12 if sx < 0 else ey - 4
        arc(ex, brow_y, 72, 200, 340, GOLD_DEEP, 9)
    # Nose.
    nx, ny = local(0, 52)
    rellipse(nx, ny, 56, 38, TILT, BROWN)
    ellipse(nx - 16, ny - 12, 14, 8, BROWN_SOFT)
    disc(nx - 20, ny + 8, 6, NOSTRIL)
    disc(nx + 20, ny + 8, 6, NOSTRIL)
    # Philtrum + smile.
    px, py = local(6, 88)
    polyline([(nx, ny + 34), (px, py)], BROWN, 5)
    sx_, sy_ = local(10, 100)
    arc(sx_, sy_, 58, 20, 160, BROWN, 7)
    # Tongue peeking below the smile.
    tx, ty = local(18, 148)
    rellipse(tx, ty, 30, 40, TILT + 8, PINK)
    polyline([(tx - 4, ty - 28), (tx + 2, ty + 30)], PINK_DARK, 4)
    # Blush.
    for sx in (-155, 155):
        bx, by = local(sx, 88)
        ellipse(bx, by, 46, 28, BLUSH, alpha=0.32)

    # 9. Fur: forehead tuft crossing the crown edge. (Cheek strokes were
    # cut in cold review: on the face they read as scratches, not fur.)
    for (x, y, deg) in [(452, 130, -45), (500, 120, -8), (550, 130, 38)]:
        fur_stroke(x, y, deg, 58, 7, GOLD_DARK)


def postprocess():
    """Downsample 2x2 box average, then warm top-left light + vignette."""
    out = bytearray(W * H * 3)
    for y in range(H):
        sy = y * 2
        row0 = sy * S * 3
        row1 = row0 + S * 3
        for x in range(W):
            sx = x * 2
            i0 = row0 + sx * 3
            i1 = i0 + 3
            j0 = row1 + sx * 3
            j1 = j0 + 3
            r = (buf[i0] + buf[i1] + buf[j0] + buf[j1]) // 4
            g = (buf[i0 + 1] + buf[i1 + 1] + buf[j0 + 1] + buf[j1 + 1]) // 4
            b = (buf[i0 + 2] + buf[i1 + 2] + buf[j0 + 2] + buf[j1 + 2]) // 4
            dx = (x - 380) / 1100.0
            dy = (y - 280) / 1100.0
            k = 1.0 - math.sqrt(dx * dx + dy * dy)
            if k > 0:
                r = min(255, int(r + 6 * k))
                g = min(255, int(g + 3 * k))
            vx = (x - 512) / 512.0
            vy = (y - 512) / 512.0
            f = 1.0 - 0.05 * (vx * vx + vy * vy) / 2.0
            # Quantize to even values: max error 1 per channel (invisible),
            # but far fewer distinct bytes for zlib (tie-break is bytes).
            o = (y * W + x) * 3
            out[o] = min(254, ((int(r * f) + 1) // 2) * 2)
            out[o + 1] = min(254, ((int(g * f) + 1) // 2) * 2)
            out[o + 2] = min(254, ((int(b * f) + 1) // 2) * 2)
    return out


def write_png(rgb, path):
    # Filter 0 for every row: measured best for this flat art (61.5 KB vs
    # 76.2 KB with filter 2), and the bytes stay deterministic.
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", comp) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw()
    rgb = postprocess()
    n = write_png(rgb, OUT)
    print("wrote %s: %dx%d, %d bytes" % (OUT, W, H, n))


if __name__ == "__main__":
    main()
