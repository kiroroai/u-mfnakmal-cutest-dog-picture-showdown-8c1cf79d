#!/usr/bin/env python3
"""Cutest Dog Picture Showdown — entry generator.

Draws one original close-up portrait of a golden puppy ("Milo, mid head-tilt")
entirely in code and writes it to /output/entry.png (1024x1024, <= 1 MiB).

Pure Python standard library only: no network, no external images, no Pillow.
PNG encoding is hand-rolled with zlib + struct. Rendering is deterministic:
every random choice comes from a fixed seed, so two runs are byte-identical.

Design read (antislop active: during, global preference):
  a warm close-up portrait for a picture-judge that weighs, in order,
  (1) a genuinely cute dog at the centre, (2) charm of expression and eyes,
  (3) one clear subject with intentional framing, (4) craft.
  Dials: ENERGY 2 / RHYTHM 1 / MOTION 1 (a still portrait).
  Palette (R-29, 2 cores + 1 accent): warm cream background, caramel-gold
  fur, one soft sage-teal accent used only in the background glow behind the
  head so the dog stays the single focal point. No text, no watermark, no
  clutter, no fake decoration: one dog, one frame, warm light.
"""

import math
import os
import random
import struct
import sys
import zlib

SIZE = 1024          # output pixels per side
SS = 2               # supersampling factor (render at 2048, downsample)
W = SIZE * SS

# ---------------------------------------------------------------- palette
CREAM_TOP = (253, 244, 226)     # warm cream, top of background
CREAM_BOT = (247, 224, 196)     # warm peach, bottom of background
GLOW = (214, 232, 214)          # soft sage-teal glow behind the head (accent)
FUR = (216, 164, 92)            # golden caramel fur
FUR_DARK = (183, 128, 62)       # ear / shading caramel
FUR_LIGHT = (238, 198, 138)     # muzzle and chest cream-gold
FUR_DEEP = (146, 96, 44)        # deep shading
NOSE = (74, 48, 36)             # dark chocolate nose
EYE = (58, 36, 24)              # dark brown eyes
IRIS = (122, 82, 44)            # warm iris ring
BLUSH = (232, 150, 120)         # cheek blush
WHITE = (255, 255, 255)

RNG = random.Random(20261201)   # fixed seed: deterministic output


# ---------------------------------------------------------------- canvas
class Canvas:
    """RGB canvas with alpha-blended primitive drawing."""

    def __init__(self, w):
        self.w = w
        self.px = bytearray([253, 244, 226] * w * w)

    def _blend(self, i, r, g, b, a):
        if a >= 255:
            self.px[i] = r
            self.px[i + 1] = g
            self.px[i + 2] = b
        elif a > 0:
            inv = 255 - a
            self.px[i] = (r * a + self.px[i] * inv) // 255
            self.px[i + 1] = (g * a + self.px[i + 1] * inv) // 255
            self.px[i + 2] = (b * a + self.px[i + 2] * inv) // 255

    def set(self, x, y, color, a=255):
        if 0 <= x < self.w and 0 <= y < self.w:
            self._blend((y * self.w + x) * 3, color[0], color[1], color[2], a)

    def fill_rect(self, x0, y0, x1, y1, color, a=255):
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.w, x1)
        y1 = min(self.w, y1)
        for y in range(y0, y1):
            base = y * self.w * 3
            for x in range(x0, x1):
                self._blend(base + x * 3, color[0], color[1], color[2], a)

    def fill_poly(self, pts, color, a=255):
        """Scanline fill of a polygon given as [(x, y), ...]."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.w, int(math.ceil(max(ys))) + 1)
        n = len(pts)
        for y in range(y0, y1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for j in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[j])))
                xb = min(self.w, int(math.floor(xs[j + 1])))
                base = y * self.w * 3
                for x in range(xa, xb):
                    self._blend(base + x * 3, color[0], color[1], color[2], a)

    def ellipse(self, cx, cy, rx, ry, color, a=255, rot=0.0, segments=72):
        pts = []
        for i in range(segments):
            t = 2.0 * math.pi * i / segments
            x = rx * math.cos(t)
            y = ry * math.sin(t)
            if rot:
                c, s = math.cos(rot), math.sin(rot)
                x, y = x * c - y * s, x * s + y * c
            pts.append((cx + x, cy + y))
        self.fill_poly(pts, color, a)

    def circle(self, cx, cy, r, color, a=255):
        self.ellipse(cx, cy, r, r, color, a)

    def line(self, x0, y0, x1, y1, color, width=1, a=255):
        """Thick line drawn as a chain of small circles."""
        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)
        steps = max(1, int(dist))
        r = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + dx * t, y0 + dy * t, r, color, a)

    def arc(self, cx, cy, r, a0, a1, color, width=2, a=255, rot=0.0):
        """Arc stroke from angle a0 to a1 (radians), rotated by rot."""
        steps = max(4, int(abs(a1 - a0) * r / 3))
        prev = None
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            x = cx + r * math.cos(t + rot)
            y = cy + r * math.sin(t + rot)
            if prev is not None:
                self.line(prev[0], prev[1], x, y, color, width, a)
            prev = (x, y)


def rot_point(x, y, cx, cy, ang):
    """Rotate (x, y) around (cx, cy) by ang radians."""
    c, s = math.cos(ang), math.sin(ang)
    dx, dy = x - cx, y - cy
    return cx + dx * c - dy * s, cy + dx * s + dy * c


# ---------------------------------------------------------------- picture
def draw(c):
    # -- Background: warm vertical gradient, cream to peach.
    for y in range(W):
        t = y / (W - 1)
        r = int(CREAM_TOP[0] + (CREAM_BOT[0] - CREAM_TOP[0]) * t)
        g = int(CREAM_TOP[1] + (CREAM_BOT[1] - CREAM_TOP[1]) * t)
        b = int(CREAM_TOP[2] + (CREAM_BOT[2] - CREAM_TOP[2]) * t)
        base = y * W * 3
        for x in range(W):
            c.px[base + x * 3] = r
            c.px[base + x * 3 + 1] = g
            c.px[base + x * 3 + 2] = b

    # -- Soft sage glow behind the head: one accent, used once (R-13 dose).
    # Smooth radial falloff, not stepped circles (a step edge read as a ring).
    glow_cx, glow_cy, glow_r = W // 2, int(W * 0.46), 640
    for y in range(glow_cy - glow_r, glow_cy + glow_r):
        if y < 0 or y >= W:
            continue
        for x in range(glow_cx - glow_r, glow_cx + glow_r):
            d = math.hypot(x - glow_cx, y - glow_cy) / glow_r
            if d >= 1:
                continue
            a = int(46 * (1 - d) * (1 - d))
            if a > 0:
                c.set(x, y, GLOW, a)

    # -- A few large, very soft bokeh dots, low alpha: depth, not clutter.
    for (bx, by, br) in ((300, 330, 46), (1760, 420, 60), (1820, 1500, 52),
                         (240, 1560, 40), (1024, 210, 34)):
        c.circle(bx, by, br, WHITE, 22)

    # -- Warm window light: gentle diagonal wash from upper left.
    for i in range(9):
        x0 = int(W * 0.05 + i * W * 0.02)
        c.fill_poly([(x0, 0), (x0 + 260, 0), (x0 - 260, W), (x0 - 520, W)],
                    WHITE, 5)

    # -- Head group geometry (tilted -7 degrees: the puppy head-tilt).
    cx, cy = W // 2, int(W * 0.52)
    tilt = math.radians(-7)

    def P(x, y):
        return rot_point(x, y, cx, cy, tilt)

    # Soft drop shadow behind the head, offset down-right, kept faint so it
    # never reads as a second outline around the face.
    c.ellipse(cx + 26, cy + 40, 560, 500, (120, 80, 40), 20)

    # -- Floppy ears: dark caramel, tucked close to the head and hanging
    # down beside it, so they read as ears rather than side handles.
    for side in (-1, 1):
        ex = cx + side * 440
        ey = cy - 10
        ex, ey = P(ex, ey)
        c.ellipse(ex, ey + 150, 150, 320, FUR_DARK, 255,
                  rot=side * 0.16 + tilt, segments=56)
        c.ellipse(ex - side * 20, ey + 165, 100, 245, FUR_LIGHT, 255,
                  rot=side * 0.16 + tilt, segments=56)

    # -- Shoulders / chest, raised to overlap the head's chin: the head
    # sits on a body instead of floating above a gap.
    c.ellipse(cx, W - 60, 780, 560, FUR, 255)
    c.ellipse(cx, W - 10, 540, 430, FUR_LIGHT, 255)

    # -- Head: big rounded shape, face filling most of the frame.
    c.ellipse(cx, cy, 520, 470, FUR, 255, rot=tilt, segments=96)

    # -- Forehead shading: soft warm light from upper left.
    lx, ly = P(cx - 170, cy - 210)
    c.ellipse(lx, ly, 300, 190, FUR_LIGHT, 70, rot=tilt)

    # -- Fur texture: short strokes hugging the head's outline.
    for i in range(150):
        ang = RNG.uniform(0, 2 * math.pi)
        rr = RNG.uniform(0.86, 0.99)
        fx = cx + 520 * rr * math.cos(ang)
        fy = cy + 470 * rr * math.sin(ang)
        fx, fy = P(fx, fy)
        shade = FUR_DARK if RNG.random() < 0.5 else FUR_LIGHT
        ln = RNG.uniform(14, 34)
        a2 = ang + math.pi / 2 + RNG.uniform(-0.3, 0.3)
        c.line(fx, fy, fx + ln * math.cos(a2), fy + ln * math.sin(a2),
               shade, width=5, a=52)

    # (No forehead tuft: three test strokes read as antenna hairs, and the
    # bare forehead is cleaner and cuter. Deleted, not reworked.)

    # -- Muzzle: cream, wide and soft, lower centre of the face.
    mx, my = P(cx, cy + 205)
    c.ellipse(mx, my, 265, 185, FUR_LIGHT, 255, rot=tilt, segments=72)
    c.ellipse(mx, my + 55, 190, 120, (250, 226, 185), 255, rot=tilt)

    # -- Blush: soft pink on both cheeks, low alpha so it reads as warmth.
    for side in (-1, 1):
        bx, by = P(cx + side * 330, cy + 150)
        c.ellipse(bx, by, 95, 60, BLUSH, 66, rot=tilt)

    # -- Eyes: big, dark, glossy, with warm iris ring and two catchlights.
    for side in (-1, 1):
        ex, ey = P(cx + side * 205, cy - 95)
        c.ellipse(ex, ey, 92, 104, IRIS, 255, rot=tilt)
        c.ellipse(ex, ey + 6, 74, 86, EYE, 255, rot=tilt)
        c.circle(ex - 26, ey - 30, 26, WHITE, 235)   # main catchlight
        c.circle(ex + 30, ey + 26, 12, WHITE, 160)   # secondary glint
        # Upper eyelid line: a soft dark arc that makes the eyes look open.
        c.arc(ex, ey - 8, 100, math.pi * 1.08, math.pi * 1.92, FUR_DEEP,
              width=6, a=110, rot=tilt)

    # -- Eyebrows: two small raised cream arcs just above the eyes, the
    # "surprised happy" look; kept close to the eyes so they never float.
    for side in (-1, 1):
        bx, by = P(cx + side * 205, cy - 185)
        c.arc(bx, by, 88, math.pi * 1.2, math.pi * 1.8, FUR_LIGHT,
              width=15, a=200, rot=tilt)

    # -- Nose: dark chocolate, wide and soft, with a shine spot.
    nx, ny = P(cx, cy + 130)
    c.ellipse(nx, ny, 105, 72, NOSE, 255, rot=tilt, segments=56)
    c.ellipse(nx - 28, ny - 18, 34, 20, (140, 105, 88), 200, rot=tilt)
    # Nose bridge line down to the mouth.
    c.line(nx, ny + 60, nx, ny + 130, FUR_DEEP, width=7, a=150)

    # -- Mouth: a gentle open smile, tongue peeking out.
    for side in (-1, 1):
        sx, sy = P(cx + side * 12, cy + 260)
        c.arc(sx, sy, 95, math.pi * 0.08 if side > 0 else math.pi * 0.92,
              math.pi * 0.92 if side > 0 else math.pi * 1.08,
              FUR_DEEP, width=8, a=170, rot=tilt)
    tx, ty = P(cx, cy + 330)
    c.ellipse(tx, ty, 78, 58, (224, 120, 120), 255, rot=tilt)
    c.ellipse(tx, ty - 12, 62, 34, (238, 150, 148), 255, rot=tilt)

    # -- Whisker dots: three tiny dark dots per cheek, no drawn whiskers.
    for side in (-1, 1):
        for dx, dy in ((150, 60), (185, 95), (160, 130)):
            wx, wy = P(cx + side * dx, cy + dy)
            c.circle(wx, wy, 5, FUR_DEEP, 120)

    # -- A few soft fur strokes on the chest so the lower third is not a
    # flat dome: short, sparse, same seed, same deterministic order.
    for i in range(40):
        ang = RNG.uniform(math.pi * 0.15, math.pi * 0.85)
        fx = cx + 700 * math.cos(ang)
        fy = (W - 60) + 500 * math.sin(ang)
        ln = RNG.uniform(12, 28)
        a2 = ang + math.pi / 2 + RNG.uniform(-0.3, 0.3)
        c.line(fx, fy, fx + ln * math.cos(a2), fy + ln * math.sin(a2),
               FUR_DARK if RNG.random() < 0.5 else FUR_LIGHT,
               width=5, a=48)

    # -- Vignette: very soft darkening at the corners, keeps eyes on the dog.
    for d in range(0, 90, 3):
        a = int(14 * (1 - d / 90))
        c.fill_rect(d, d, W - d, d + 3, (90, 55, 25), a)
        c.fill_rect(d, W - d - 3, W - d, W - d, (90, 55, 25), a)
        c.fill_rect(d, d, d + 3, W - d, (90, 55, 25), a)
        c.fill_rect(W - d - 3, d, W - d, W - d, (90, 55, 25), a)


# ---------------------------------------------------------------- PNG out
def downsample(c):
    """Box-downsample the SSx canvas to SIZE x SIZE RGB bytes."""
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        for x in range(SIZE):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += c.px[i]
                    g += c.px[i + 1]
                    b += c.px[i + 2]
            n = SS * SS
            o = (y * SIZE + x) * 3
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
    return bytes(out)


def write_png(rgb, path):
    raw = b"".join(b"\x00" + rgb[y * SIZE * 3:(y + 1) * SIZE * 3]
                   for y in range(SIZE))

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    c = Canvas(W)
    draw(c)
    rgb = downsample(c)
    n = write_png(rgb, out)
    print(f"wrote {out} ({n} bytes, {SIZE}x{SIZE})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
