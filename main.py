#!/usr/bin/env python3
"""Wordless Rescue: a tiny hamster hauls a giant croissant.

Pure stdlib procedural illustration. Rendered at 2x and box-downsampled
for antialiasing, then encoded with a hand-rolled PNG writer (zlib).
No text anywhere in the picture, by design.

Reviser verification (2026-12-26): documentation-only note; the
deterministic seed and every drawing call are unchanged, so two runs
must produce a byte-identical PNG. Stdlib only, no Pillow.
"""
import math
import os
import random
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024
SW, SH = W * S, H * S
buf = bytearray(SW * SH * 3)
rng = random.Random(38275)


def C(hexstr):
    h = hexstr.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


_tables = {}


def span(y, xa, xb, col, a=1.0):
    """Fill one horizontal span (supersampled coords) at C speed."""
    if y < 0 or y >= SH:
        return
    xa, xb = max(0, xa), min(SW, xb)
    if xb <= xa:
        return
    base = y * SW * 3
    if a >= 1.0:
        buf[base + xa * 3:base + xb * 3] = bytes(col) * (xb - xa)
    else:
        key = (col, round(a, 3))
        tabs = _tables.get(key)
        if tabs is None:
            tabs = [bytes(int(v + (col[ch] - v) * a) for v in range(256))
                    for ch in range(3)]
            _tables[key] = tabs
        for ch in range(3):
            seg = slice(base + xa * 3 + ch, base + xb * 3, 3)
            buf[seg] = bytes(buf[seg]).translate(tabs[ch])


def rect(x0, y0, x1, y1, col, a=1.0):
    for y in range(int(y0 * S), int(y1 * S)):
        span(y, int(x0 * S), int(x1 * S), col, a)


def ellipse(cx, cy, rx, ry, col, a=1.0, rot=0.0):
    cr, sr = math.cos(rot), math.sin(rot)
    # Row span of a rotated ellipse: solve the quadratic per scanline.
    A = (cr / rx) ** 2 + (sr / ry) ** 2
    B0 = 2 * cr * sr * (1 / rx ** 2 - 1 / ry ** 2)
    Cc = (sr / rx) ** 2 + (cr / ry) ** 2
    ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2) + 2
    yext = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2) + 2
    for y in range(int((cy - yext) * S), int((cy + yext) * S)):
        py = y / S - cy
        B = B0 * py
        disc = B * B - 4 * A * (Cc * py * py - 1)
        if disc < 0:
            continue
        root = math.sqrt(disc)
        xa = cx + (-B - root) / (2 * A)
        xb = cx + (-B + root) / (2 * A)
        span(y, int(xa * S), int(xb * S) + 1, col, a)


def circle(cx, cy, r, col, a=1.0):
    ellipse(cx, cy, r, r, col, a)


def polygon(pts, col, a=1.0):
    ys = [p[1] for p in pts]
    n = len(pts)
    for y in range(int(min(ys) * S), int(max(ys) * S)):
        py = y / S
        nodes = []
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if (y0 <= py < y1) or (y1 <= py < y0):
                nodes.append(x0 + (py - y0) / (y1 - y0) * (x1 - x0))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, int(nodes[i] * S), int(nodes[i + 1] * S) + 1, col, a)


def line(x0, y0, x1, y1, w, col, a=1.0):
    """Thick capsule line, stamped circles along its length."""
    r = w / 2
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist / max(1.5, r * 0.45)))
    for i in range(steps + 1):
        t = i / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, col, a)


def arc(cx, cy, rx, ry, a0, a1, w, col, alpha=1.0, rot=0.0):
    steps = max(24, int(abs(a1 - a0) * max(rx, ry) / 3))
    cr, sr = math.cos(rot), math.sin(rot)
    prev = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        lx, ly = rx * math.cos(t), ry * math.sin(t)
        p = (cx + lx * cr - ly * sr, cy + lx * sr + ly * cr)
        if prev:
            line(prev[0], prev[1], p[0], p[1], w, col, alpha)
        prev = p


def curve(pts, w, col, alpha=1.0):
    """Quadratic-ish smooth polyline through pts (Catmull-Rom)."""
    P = [pts[0]] + list(pts) + [pts[-1]]
    prev = None
    for i in range(len(P) - 3):
        for j in range(17):
            t = j / 16
            x = 0.5 * ((2 * P[i + 1][0]) + (-P[i][0] + P[i + 2][0]) * t +
                       (2 * P[i][0] - 5 * P[i + 1][0] + 4 * P[i + 2][0] - P[i + 3][0]) * t * t +
                       (-P[i][0] + 3 * P[i + 1][0] - 3 * P[i + 2][0] + P[i + 3][0]) * t ** 3)
            y = 0.5 * ((2 * P[i + 1][1]) + (-P[i][1] + P[i + 2][1]) * t +
                       (2 * P[i][1] - 5 * P[i + 1][1] + 4 * P[i + 2][1] - P[i + 3][1]) * t * t +
                       (-P[i][1] + 3 * P[i + 1][1] - 3 * P[i + 2][1] + P[i + 3][1]) * t ** 3)
            if prev:
                line(prev[0], prev[1], x, y, w, col, alpha)
            prev = (x, y)


def lerp(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


# ---------------------------------------------------------------- palette
CREAM, PEACH = C('#f8e7c8'), C('#f3d3a4')
SAGE, SAGE_D = C('#a8bf9d'), C('#8fae84')
WOOD, WOOD_D, WOOD_L = C('#b57e4b'), C('#8f5f33'), C('#cf9a5f')
INK = C('#4a3220')
GOLD, GOLD_L, GOLD_D, GOLD_XD = C('#e09a3e'), C('#f4c168'), C('#b96f24'), C('#8f521a')
FUR, FUR_D, BELLY, PINK = C('#f2b26b'), C('#d98a3e'), C('#fff1da'), C('#f49a9a')
RED, RED_D = C('#d94f3d'), C('#b53a2a')
TEAL = C('#3e7d74')
ROPE, ROPE_D = C('#9a7448'), C('#75552f')

# ---------------------------------------------------------------- wall
for y in range(SH):
    span(y, 0, SW, lerp(CREAM, PEACH, y / SH))

# tiled backsplash band
rect(0, 470, 1024, 712, SAGE)
for tx in range(0, 1025, 128):
    line(tx, 470, tx, 712, 4, SAGE_D, 0.55)
for ty in (550, 632):
    line(0, ty, 1024, ty, 4, SAGE_D, 0.55)
rect(0, 470, 1024, 482, C('#ffffff'), 0.25)

# ---------------------------------------------------------------- window
wx, wy, ww, wh = 596, 56, 356, 356
rect(wx - 16, wy - 16, wx + ww + 16, wy + wh + 16, C('#fff6e3'))
rect(wx - 16, wy - 16, wx + ww + 16, wy + wh + 16, WOOD_D, 0.0)
# morning sky gradient inside
for yy in range(wy, wy + wh):
    t = (yy - wy) / wh
    rect(wx, yy, wx + ww, yy + 1, lerp(C('#ffe9b0'), C('#bfe0e8'), t))
circle(wx + 262, wy + 96, 52, C('#ffd94d'))            # sun
circle(wx + 262, wy + 96, 74, C('#ffe98a'), 0.35)
ellipse(wx + 92, wy + 84, 62, 24, C('#ffffff'), 0.9)   # clouds
ellipse(wx + 140, wy + 70, 44, 20, C('#ffffff'), 0.9)
ellipse(wx + 250, wy + 196, 54, 20, C('#ffffff'), 0.75)
# distant rooftops
polygon([(wx, wy + wh), (wx, wy + 288), (wx + 70, wy + 250), (wx + 150, wy + 288),
          (wx + 150, wy + wh)], C('#d98d63'), 0.8)
polygon([(wx + 170, wy + wh), (wx + 170, wy + 300), (wx + 260, wy + 262),
          (wx + ww, wy + 306), (wx + ww, wy + wh)], C('#c97b52'), 0.8)
# frame + mullions
for (x0, y0, x1, y1) in [(wx - 16, wy - 16, wx + ww + 16, wy), (wx - 16, wy + wh, wx + ww + 16, wy + wh + 16),
                          (wx - 16, wy, wx, wy + wh), (wx + ww, wy, wx + ww + 16, wy + wh),
                          (wx + ww // 2 - 7, wy, wx + ww // 2 + 7, wy + wh),
                          (wx, wy + wh // 2 - 7, wx + ww, wy + wh // 2 + 7)]:
    rect(x0, y0, x1, y1, C('#fff6e3'))
rect(wx - 26, wy + wh + 16, wx + ww + 26, wy + wh + 34, C('#fff6e3'))  # sill
# little plant on the sill
polygon([(wx + 24, wy + wh - 6), (wx + 76, wy + wh - 6), (wx + 68, wy + wh + 16),
         (wx + 32, wy + wh + 16)], C('#c96a4a'))
for ang, ln in [(-0.9, 44), (-0.4, 56), (0.1, 60), (0.6, 48)]:
    ex, ey = wx + 50 + ln * math.sin(ang), wy + wh - 8 - ln * math.cos(ang)
    line(wx + 50, wy + wh - 8, ex, ey, 7, TEAL)
    ellipse(ex, ey, 16, 9, C('#5da08e'), 1.0, ang)
# sunbeam across the counter
polygon([(wx + 30, wy + wh), (wx + 300, wy + wh), (760, 1024), (300, 1024)],
        C('#fff3c4'), 0.16)

# shelf with jars, upper left
rect(56, 252, 392, 270, WOOD)
rect(56, 270, 392, 278, WOOD_D)
for jx, jw, jh, jc in [(84, 62, 96, C('#e8b4a0')), (168, 54, 76, C('#a9c6b8')),
                       (244, 70, 110, C('#f0d49a')), (330, 46, 66, C('#b9c9e2'))]:
    rect(jx, 252 - jh, jx + jw, 252, jc)
    ellipse(jx + jw / 2, 252 - jh, jw / 2, 10, jc)
    rect(jx + 4, 252 - jh - 16, jx + jw - 4, 252 - jh - 2, WOOD_D)
    rect(jx + 8, 252 - jh + 14, jx + 18, 244, C('#ffffff'), 0.35)
# hanging utensils (shapes only)
line(120, 300, 120, 356, 6, WOOD_D)
ellipse(120, 378, 24, 30, WOOD_L)
line(196, 300, 196, 352, 6, C('#9aa3a8'))
circle(196, 374, 24, C('#c3ccd1'))
circle(196, 374, 16, C('#aeb8bd'))

# ---------------------------------------------------------------- counter
polygon([(0, 712), (1024, 712), (1024, 1024), (0, 1024)], WOOD)
for i, py in enumerate(range(712, 1025, 78)):
    rect(0, py, 1024, py + 5, WOOD_D, 0.7)
    rect(0, py + 5, 1024, py + 78, WOOD_L if i % 2 else WOOD, 0.35)
for gx in range(30, 1024, 150):   # grain
    curve([(gx, 730), (gx + 60, 800), (gx + 20, 890), (gx + 80, 1000)], 3, WOOD_D, 0.28)
rect(0, 700, 1024, 716, C('#e8c08a'))          # counter lip highlight
rect(0, 712, 1024, 720, WOOD_D, 0.5)

# tiny arched doorway in the backsplash: the destination (far left)
dx, dy = 96, 712
polygon([(dx - 58, dy), (dx - 58, dy - 96)] +
        [(dx + 58 * math.cos(math.pi - t * math.pi / 14),
          dy - 96 - 58 * math.sin(math.pi - t * math.pi / 14)) for t in range(15)] +
        [(dx + 58, dy)], C('#5d4030'))
polygon([(dx - 44, dy), (dx - 44, dy - 92)] +
        [(dx + 44 * math.cos(math.pi - t * math.pi / 14),
          dy - 92 - 44 * math.sin(math.pi - t * math.pi / 14)) for t in range(15)] +
        [(dx + 44, dy)], C('#3d2a1e'))
ellipse(dx, dy - 14, 40, 16, RED, 0.9)          # blanket inside
ellipse(dx - 8, dy - 20, 30, 12, RED_D, 0.8)
arc(dx, dy - 96, 58, 58, math.pi, 2 * math.pi, 7, WOOD_L)   # trim
line(dx - 58, dy, dx - 58, dy - 96, 7, WOOD_L)
line(dx + 58, dy, dx + 58, dy - 96, 7, WOOD_L)

# ---------------------------------------------------------------- shadows
ellipse(700, 806, 300, 40, C('#6e4520'), 0.35)     # croissant shadow
ellipse(292, 862, 130, 26, C('#6e4520'), 0.35)     # hamster shadow
ellipse(905, 828, 105, 22, C('#6e4520'), 0.3)      # plate shadow

# abandoned plate, croissant already dragged off it
ellipse(905, 800, 118, 34, C('#fdf3e0'))
ellipse(905, 796, 118, 34, C('#ffffff'))
ellipse(905, 796, 88, 24, C('#f3e2c4'))
arc(905, 796, 104, 29, 0.15 * math.pi, 0.85 * math.pi, 5, C('#d9c49c'))

# tipped coffee cup + puddle (visual gag, no lettering)
ellipse(806, 902, 78, 18, C('#6b4226'), 0.85)
ellipse(782, 892, 40, 11, C('#845631'), 0.8)
polygon([(724, 852), (796, 832), (808, 880), (736, 900)], C('#fdf3e0'))
polygon([(724, 852), (796, 832), (800, 852), (730, 872)], TEAL)
ellipse(802, 856, 12, 25, C('#5d3a20'), 1.0, 0.25)
arc(738, 844, 24, 17, 2.6, 5.6, 8, C('#fdf3e0'))

# skid marks + crumb trail behind the croissant
for sy in (792, 818):
    curve([(470, sy), (640, sy - 8), (830, sy + 2)], 6, C('#7a4e24'), 0.35)
for i in range(46):
    t = i / 45
    cx = 470 + t * 470 + rng.uniform(-16, 16)
    cy = 800 + math.sin(t * 9) * 26 + rng.uniform(-14, 22)
    r = rng.uniform(3, 9) * (0.5 + t)
    ellipse(cx, cy, r, r * 0.7, rng.choice([GOLD, GOLD_L, GOLD_D]), 0.95, rng.uniform(0, 3))

# ---------------------------------------------------------------- croissant
# Lobes along a crescent spine: fat middle, tapered curving tips.
lobes = []
for i in range(9):
    t = -1 + i / 4
    cx = 706 + t * 258
    cy = 652 - (abs(t) ** 1.7) * 108 + t * 22
    rx = 46 + (1 - abs(t)) * 82
    ry = 40 + (1 - abs(t)) * 92
    lobes.append((cx, cy, rx, ry, t * 0.62))
order = sorted(range(9), key=lambda i: -abs(lobes[i][4]))  # tips first
for i in order:
    cx, cy, rx, ry, rot = lobes[i]
    ellipse(cx, cy + 8, rx, ry, GOLD_XD, 1.0, rot)                 # baked underside
    ellipse(cx, cy, rx, ry, GOLD, 1.0, rot)                        # body
    ellipse(cx - rx * 0.18, cy - ry * 0.34, rx * 0.72, ry * 0.52,
            GOLD_L, 0.85, rot)                                     # top light
    ellipse(cx - rx * 0.30, cy - ry * 0.48, rx * 0.38, ry * 0.26,
            C('#ffd98f'), 0.8, rot)                                # gloss
    arc(cx, cy, rx * 0.8, ry * 0.8, 0.25, 2.4, 6, GOLD_D, 0.5, rot)   # flaky layers
    arc(cx, cy, rx * 0.58, ry * 0.58, 0.4, 2.2, 5, GOLD_D, 0.4, rot)
    for _ in range(26):                                            # toasted speckles
        a, rr = rng.uniform(0, 6.28), math.sqrt(rng.uniform(0, 1))
        px = cx + rr * rx * 0.85 * math.cos(a)
        py = cy + rr * ry * 0.85 * math.sin(a)
        ellipse(px, py, rng.uniform(2.5, 6), rng.uniform(1.8, 4),
                rng.choice([GOLD_D, GOLD_XD, GOLD_L]), 0.55, rng.uniform(0, 3))
# deep grooves between lobes
for i in range(8):
    (x0, y0, rx0, ry0, _), (x1, y1, rx1, ry1, _) = lobes[i], lobes[i + 1]
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    gh = (ry0 + ry1) / 2 * 0.92
    curve([(mx - 30, my - gh), (mx + 16, my - gh * 0.25), (mx + 18, my + gh * 0.45),
           (mx - 24, my + gh)], 8, GOLD_XD, 0.55)
    curve([(mx - 42, my - gh * 0.95), (mx + 4, my - gh * 0.25), (mx + 6, my + gh * 0.45),
           (mx - 36, my + gh * 0.95)], 5, C('#ffd98f'), 0.45)

# ---------------------------------------------------------------- rope
# Taut double line from the hamster's paws to a wrap around the near tip.
tip = (466, 566)
for off in (-7, 7):
    line(348, 668 + off, tip[0], tip[1] + off, 9, ROPE)
    line(348, 668 + off, tip[0], tip[1] + off, 3, ROPE_D, 0.6)
for k in range(16):   # rope twist ticks
    t = k / 15
    px, py = 360 + t * 100, 662 - t * 92
    line(px - 6, py + 8, px + 6, py - 8, 4, ROPE_D, 0.7)
arc(tip[0] + 6, tip[1] + 4, 46, 58, -1.2, 2.6, 13, ROPE, 1.0, -0.5)   # wrap
arc(tip[0] + 6, tip[1] + 4, 46, 58, -1.2, 2.6, 4, ROPE_D, 0.6, -0.5)
circle(tip[0] - 34, tip[1] - 34, 15, ROPE)                            # knot
circle(tip[0] - 34, tip[1] - 34, 8, ROPE_D)

# ---------------------------------------------------------------- hamster
# Leaning hard to the left, hauling over one shoulder. Centre ~ (292, 712).
lean = -0.42
# back foot braced, front foot digging in
ellipse(352, 848, 44, 18, FUR_D, 1.0, 0.25)
ellipse(238, 856, 46, 18, FUR_D, 1.0, -0.15)
for fx in (214, 240, 266):
    line(fx, 848, fx - 6, 862, 5, PINK)
# tail puff
circle(372, 768, 26, BELLY)
circle(372, 768, 26, FUR_D, 0.25)
# body
ellipse(300, 742, 92, 108, FUR, 1.0, lean)
ellipse(272, 762, 62, 82, BELLY, 1.0, lean)                 # belly
ellipse(338, 690, 52, 66, FUR_D, 0.55, lean)                # back patch
# scarf tail streaming behind (motion): one tapered ribbon
polygon([(272, 618), (384, 574), (396, 592), (310, 650), (286, 642)], RED)
polygon([(310, 650), (396, 592), (390, 618), (322, 664)], RED_D)
for fx in range(3):
    line(390, 596 + fx * 9, 408, 590 + fx * 9, 5, RED)
# head, turned toward viewer, cheeks puffed with effort
hx, hy = 252, 606
circle(hx - 52, hy - 62, 34, FUR_D)                          # ears
circle(hx + 58, hy - 58, 32, FUR_D)
circle(hx - 52, hy - 62, 19, PINK)
circle(hx + 58, hy - 58, 17, PINK)
circle(hx, hy, 84, FUR)
ellipse(hx + 34, hy - 44, 46, 38, FUR_D, 0.5, 0.4)           # head patch
ellipse(hx - 58, hy + 30, 40, 34, BELLY)                     # puffed cheeks
ellipse(hx + 56, hy + 32, 40, 34, BELLY)
ellipse(hx, hy + 44, 46, 36, BELLY)                          # muzzle
circle(hx - 66, hy + 18, 17, PINK, 0.55)                     # blush
circle(hx + 68, hy + 20, 17, PINK, 0.55)
# squeezed-shut determined eyes + angled brows
arc(hx - 36, hy - 6, 17, 12, 0.15 * math.pi, 0.9 * math.pi, 8, INK)
arc(hx + 38, hy - 6, 17, 12, 0.1 * math.pi, 0.85 * math.pi, 8, INK)
line(hx - 56, hy - 44, hx - 18, hy - 28, 9, INK)
line(hx + 58, hy - 44, hx + 20, hy - 28, 9, INK)
ellipse(hx, hy + 26, 11, 8, C('#e2707a'))                    # nose
# gritted teeth
rect(hx - 20, hy + 44, hx + 20, hy + 66, C('#ffffff'))
rect(hx - 20, hy + 44, hx + 20, hy + 66, INK, 0.0)
for tx in (hx - 20, hx - 7, hx + 6, hx + 19):
    line(tx, hy + 44, tx, hy + 66, 3, INK, 0.75)
line(hx - 20, hy + 44, hx + 20, hy + 44, 4, INK)
line(hx - 20, hy + 66, hx + 20, hy + 66, 4, INK)
line(hx - 20, hy + 55, hx + 20, hy + 55, 3, INK, 0.6)
# whiskers straining forward
for wy, tilt in [(hy + 30, -8), (hy + 44, 2), (hy + 58, 12)]:
    line(hx - 34, wy, hx - 104, wy + tilt, 3.5, C('#8a6a4a'), 0.8)
    line(hx + 34, wy, hx + 100, wy + tilt - 4, 3.5, C('#8a6a4a'), 0.8)
# scarf ring at the neck
arc(hx + 16, hy + 78, 62, 30, 0.05 * math.pi, 0.95 * math.pi, 26, RED)
arc(hx + 16, hy + 78, 62, 30, 0.05 * math.pi, 0.95 * math.pi, 8, RED_D, 0.7)
# arms hauling the rope over the shoulder
line(322, 700, 352, 664, 34, FUR)
line(300, 726, 344, 684, 32, FUR_D)
circle(352, 662, 21, BELLY)                                  # paws gripping
circle(344, 686, 20, BELLY)
for px, py in [(352, 662), (344, 686)]:
    arc(px, py, 13, 13, -0.4, 2.4, 4, PINK, 0.9)

# sweat drops flying + dust puffs at the digging feet
for sx, sy, sr, tilt in [(150, 512, 15, -0.7), (196, 470, 12, -0.5),
                         (330, 486, 13, 0.5), (120, 576, 11, -0.9)]:
    ellipse(sx, sy, sr * 0.62, sr, C('#7ec8e3'), 0.95, tilt)
    polygon([(sx - sr * 0.5, sy - sr * 0.5), (sx + sr * 0.5, sy - sr * 0.5),
             (sx + tilt * sr, sy - sr * 1.9)], C('#7ec8e3'), 0.95)
    circle(sx - sr * 0.2, sy + sr * 0.2, sr * 0.22, C('#ffffff'), 0.9)
for px, py, pr in [(196, 852, 26), (158, 866, 19), (398, 850, 22), (430, 864, 15)]:
    circle(px, py, pr, C('#e9d3ac'), 0.75)
    circle(px - pr * 0.5, py + 6, pr * 0.6, C('#e9d3ac'), 0.6)
# effort marks: two short ticks above the head only (not lettering)
for ang in (5.75, 6.05):
    x0, y0 = 252 + 132 * math.cos(ang), 620 + 132 * math.sin(ang)
    x1, y1 = 252 + 160 * math.cos(ang), 620 + 160 * math.sin(ang)
    line(x0, y0, x1, y1, 8, C('#c96a4a'), 0.8)

# a few crumbs near the hamster's feet: the prize is shedding
for i in range(14):
    cx, cy = rng.uniform(180, 470), rng.uniform(820, 900)
    ellipse(cx, cy, rng.uniform(3, 8), rng.uniform(2, 5),
            rng.choice([GOLD, GOLD_L, GOLD_D]), 0.9, rng.uniform(0, 3))

# ---------------------------------------------------------------- output
def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            i = (y * W + x) * 3
            for ch in range(3):
                s = 0
                for dy in range(S):
                    base = ((y * S + dy) * SW + x * S) * 3 + ch
                    for dx in range(S):
                        s += buf[base + dx * 3]
                out[i + ch] = s // (S * S)
    return out


def chunk(tag, data):
    return (struct.pack('>I', len(data)) + tag + data +
            struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))


def main():
    px = downsample()
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += px[y * W * 3:(y + 1) * W * 3]
    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)) +
           chunk(b'IDAT', zlib.compress(bytes(raw), 9)) +
           chunk(b'IEND', b''))
    os.makedirs('/output', exist_ok=True)
    with open('/output/entry.png', 'wb') as f:
        f.write(png)


if __name__ == '__main__':
    main()
