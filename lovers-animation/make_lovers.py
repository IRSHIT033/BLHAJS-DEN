#!/usr/bin/env python3
"""Pixel-art animation: two lovers meet in a grassy meadow at sunset.

Renders a 30 second, 1920x1080, 24 fps MP4 (with a soft chiptune track)
by drawing every frame on a 240x135 pixel canvas and scaling it up 8x
with nearest-neighbour so the pixels stay crisp.

Usage:  python3 make_lovers.py [output.mp4]
Needs:  numpy, ffmpeg on PATH.
"""
import math
import os
import subprocess
import sys
import wave

import numpy as np

W, H = 240, 135
SCALE = 8
FPS = 24
DURATION = 30.0
NFRAMES = int(FPS * DURATION)
FOOT = 122  # y of the lovers' feet

rng = np.random.default_rng(7)

# --------------------------------------------------------------------- helpers

def lerp(a, b, u):
    return tuple(a[i] + (b[i] - a[i]) * u for i in range(len(a)))


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def keyed(t, keys):
    """Interpolate a colour/value through (time, value) keyframes."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            return lerp(v0, v1, smooth((t - t0) / (t1 - t0)))
    return keys[-1][1]


BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0
YY, XX = np.mgrid[0:H, 0:W]
DITHER = BAYER[YY % 4, XX % 4]


def put(img, x, y, c, a=1.0):
    x, y = int(round(x)), int(round(y))
    if 0 <= x < W and 0 <= y < H:
        if a >= 1:
            img[y, x] = c
        else:
            img[y, x] = img[y, x] * (1 - a) + np.array(c) * a


def rect(img, x0, y0, x1, y1, c):
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    x1, y1 = min(W - 1, int(x1)), min(H - 1, int(y1))
    if x0 <= x1 and y0 <= y1:
        img[y0:y1 + 1, x0:x1 + 1] = c


def disk_mask(cx, cy, r):
    return (XX - cx) ** 2 + (YY - cy) ** 2 <= r * r


# --------------------------------------------------------------------- time of day

SKY_TOP = [(0, (96, 160, 214)), (12, (92, 104, 176)), (21, (54, 48, 112)), (30, (16, 18, 48))]
SKY_BOT = [(0, (255, 218, 156)), (12, (255, 156, 112)), (21, (236, 112, 124)), (30, (84, 58, 108))]
DARK = [(0, (0.0,)), (12, (0.12,)), (21, (0.38,)), (30, (0.62,))]
NIGHT_TINT = np.array((28, 26, 72), float)


def shade(c, d):
    """Darken a colour toward dusky blue by amount d (0..1)."""
    return tuple(np.array(c, float) * (1 - d) + NIGHT_TINT * d)


# --------------------------------------------------------------------- static terrain

xs = np.arange(W)
H_FAR = np.round(84 + 5 * np.sin(xs * 0.035 + 0.5) + 3 * np.sin(xs * 0.09 + 2)).astype(int)
H_MID = np.round(98 + 4 * np.sin(xs * 0.05 + 1.3) + 2 * np.sin(xs * 0.13)).astype(int)
H_FG = np.round(109 + 1.5 * np.sin(xs * 0.04)).astype(int)
BLADE_H = rng.integers(1, 4, W)
TUFTS = [(int(rng.integers(0, W)), int(rng.integers(114, 134))) for _ in range(55)]
FRONT_BLADES = [(x, int(rng.integers(4, 10)), float(rng.random() * 6)) for x in range(0, W, 2)]

FLOWER_COLS = [(255, 120, 150), (255, 230, 110), (250, 250, 255), (190, 140, 255), (255, 160, 90)]
FLOWERS = []
for _ in range(40):
    fx = int(rng.integers(2, W - 2))
    fy = int(rng.integers(113, 133))
    if 100 < fx < 140 and 114 < fy < 126:  # keep the lovers' spot clear
        continue
    FLOWERS.append((fx, fy, FLOWER_COLS[int(rng.integers(0, len(FLOWER_COLS)))], float(rng.random() * 6)))

CLOUDS = [  # (x, y, speed, list of rects relative)
    (20, 22, 1.2, [(0, 2, 22, 5), (4, 0, 14, 2), (16, 1, 8, 2)]),
    (120, 14, 0.8, [(0, 2, 30, 5), (6, -1, 12, 3), (18, 0, 9, 2)]),
    (190, 34, 1.5, [(0, 1, 16, 4), (4, -1, 8, 2)]),
    (70, 44, 1.0, [(0, 1, 20, 3), (5, -1, 9, 2)]),
]

STARS = [(int(rng.integers(0, W)), int(rng.integers(2, 70)), float(rng.random() * 6), float(rng.random()))
         for _ in range(70)]
FIREFLIES = [(float(rng.random() * W), float(rng.integers(72, 126)), float(rng.random() * 6),
              float(rng.random() * 0.6 + 0.4)) for _ in range(16)]

HEART = [".XX.XX.", "XXXXXXX", "XXHXXXX", ".XXXXX.", "..XXX..", "...X..."]
HEART_RED = (255, 84, 120)
HEART_HI = (255, 206, 216)
HEART_DARK = (170, 40, 80)

# heart particles that float up from the couple
PARTICLES = []
_t = 12.5
while _t < 28.5:
    PARTICLES.append((_t, 120 + float(rng.normal(0, 5)), float(rng.random() * 6), float(rng.uniform(7, 11))))
    _t += float(rng.uniform(0.35, 0.7))


def draw_heart(img, cx, cy, scale=1, a=1.0):
    w = len(HEART[0]) * scale
    x0 = int(round(cx - w / 2))
    y0 = int(round(cy))
    for j, row in enumerate(HEART):
        for i, ch in enumerate(row):
            if ch == ".":
                continue
            c = HEART_HI if ch == "H" else HEART_RED
            for sy in range(scale):
                for sx in range(scale):
                    put(img, x0 + i * scale + sx, y0 + j * scale + sy, c, a)


# --------------------------------------------------------------------- characters

OUTLINE = (42, 26, 42)
SKIN = (250, 206, 172)
EYE = (40, 30, 44)
BLUSH = (242, 128, 140)
BOY = dict(hair=(96, 58, 40), shirt=(84, 136, 206), shirt2=(60, 102, 168),
           pants=(58, 60, 92), pants2=(44, 44, 70), shoes=(72, 46, 36))
GIRL = dict(hair=(212, 104, 58), hair2=(176, 78, 44), dress=(246, 124, 156), dress2=(212, 92, 128),
            shoes=(130, 50, 64), flower=(255, 244, 150))
CW, CH, OX = 20, 28, 2  # local sprite canvas, x offset for outline margin


def make_char(kind, phase, walking, hold, kiss, blush, eyes_closed, dark):
    """Return an RGBA sprite (CH x CW) facing right, feet on row 26."""
    rgb = np.zeros((CH, CW, 3), float)
    msk = np.zeros((CH, CW), bool)

    def f(x0, y0, x1, y1, c):
        rgb[y0:y1 + 1, x0 + OX:x1 + OX + 1] = shade(c, dark)
        msk[y0:y1 + 1, x0 + OX:x1 + OX + 1] = True

    def p(x, y, c):
        f(x, y, x, y, c)

    swing = math.sin(phase) if walking else 0.0
    lean = 1 if kiss else 0
    pal = BOY if kind == "boy" else GIRL

    # ---- legs (drawn first, body covers the hips)
    hip = 19 if kind == "boy" else 22
    leg_w = 2 if kind == "boy" else 1
    for leg, base, sgn in (("back", 5 if kind == "boy" else 6, -1), ("front", 7, 1)):
        off = round(2.5 * swing * sgn)
        if kind == "boy":
            col = pal["pants2"] if leg == "back" else pal["pants"]
        else:
            col = (226, 182, 152) if leg == "back" else SKIN
        for y in range(hip, 25):
            u = (y - hip) / (24 - hip)
            x = base + round(off * u)
            f(x, y, x + leg_w - 1, y, col)
        fx = base + off
        f(fx, 25, fx + 2, 26, pal["shoes"])

    # ---- body
    if kind == "boy":
        f(5, 12, 10, 18, pal["shirt"])
        f(5, 12, 5, 18, pal["shirt2"])
        f(5, 18, 10, 19, pal["pants"])
    else:
        for y in range(12, 22):
            spread = (y - 12) // 3
            f(5 - spread, y, 10 + spread, y, pal["dress"])
            p(5 - spread, y, pal["dress2"])
        f(5, 15, 10, 15, pal["dress2"])  # waist ribbon
    f(7 + lean, 11, 8 + lean, 11, SKIN)  # neck

    # ---- arms
    arm = pal["shirt2"] if kind == "boy" else pal["dress2"]
    s = round(1.2 * swing)
    # back arm
    f(4, 12, 4, 14, arm)
    f(4 - s, 15, 4 - s, 17, arm)
    p(4 - s, 18, SKIN)
    # front arm
    if hold:
        f(9, 12, 10, 13, arm)
        f(10, 14, 14, 15, arm if kind == "boy" else SKIN)
        f(15, 14, 15, 15, SKIN)
    else:
        f(9, 12, 9, 14, arm)
        f(9 + s, 15, 9 + s, 17, arm)
        p(9 + s, 18, SKIN)

    # ---- head (shifted forward by lean when kissing)
    hx = lean
    if kind == "girl":  # long hair falls behind
        f(3 + hx, 4, 6 + hx, 14, pal["hair2"])
        f(3 + hx, 4, 5 + hx, 13, pal["hair"])
    f(4 + hx, 3, 11 + hx, 10, SKIN)
    for cx, cy in ((4, 3), (11, 3), (4, 10), (11, 10)):
        rgb[cy, cx + hx + OX] = 0
        msk[cy, cx + hx + OX] = False
    f(4 + hx, 1, 11 + hx, 4, pal["hair"])
    f(5 + hx, 0, 10 + hx, 0, pal["hair"])
    f(4 + hx, 5, 6 + hx, 8, pal["hair"])
    if kind == "boy":
        p(12 + hx, 2, pal["hair"])
        p(11 + hx, 5, pal["hair"])
    else:
        p(5 + hx, 1, pal["flower"])
        p(4 + hx, 2, pal["flower"])
        p(6 + hx, 2, pal["flower"])
        p(5 + hx, 2, (255, 150, 170))
        p(11 + hx, 4, pal["hair"])
    # face
    if eyes_closed:
        f(9 + hx, 7, 10 + hx, 7, EYE)
    else:
        f(10 + hx, 6, 10 + hx, 7, EYE)
    if blush:
        p(9 + hx, 8, BLUSH)
        p(8 + hx, 8, BLUSH)

    # ---- automatic dark outline
    dil = msk.copy()
    dil[1:] |= msk[:-1]
    dil[:-1] |= msk[1:]
    dil[:, 1:] |= msk[:, :-1]
    dil[:, :-1] |= msk[:, 1:]
    edge = dil & ~msk
    rgb[edge] = shade(OUTLINE, dark * 0.5)
    alpha = dil.astype(float)
    return np.dstack([rgb, alpha])


def blit(img, spr, x, y, flip=False):
    if flip:
        spr = spr[:, ::-1]
    h, w = spr.shape[:2]
    x0, y0 = int(x), int(y)
    sx0, sy0 = max(0, -x0), max(0, -y0)
    sx1, sy1 = min(w, W - x0), min(h, H - y0)
    if sx0 >= sx1 or sy0 >= sy1:
        return
    sub = spr[sy0:sy1, sx0:sx1]
    a = sub[..., 3:4]
    region = img[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1]
    region[:] = region * (1 - a) + sub[..., :3] * a


# --------------------------------------------------------------------- story

A_START, A_MEET = -12.0, 112.0
B_START, B_MEET = 252.0, 128.0
WALK_T0, WALK_T1 = 1.5, 10.0
KISS_T0, KISS_T1 = 18.5, 23.5


def lovers_state(t):
    """Positions and poses of both lovers at time t."""
    if t < WALK_T1:
        u = max(0.0, (t - WALK_T0) / (WALK_T1 - WALK_T0))
        # ease out over the last stretch so they slow as they meet
        e = u if u < 0.85 else 0.85 + (1 - (1 - (u - 0.85) / 0.15) ** 2) * 0.15
        ax = A_START + (A_MEET - A_START) * e
        bx = B_START + (B_MEET - B_START) * e
        walking = t >= WALK_T0 and u < 1
        phase = t * 2 * math.pi * 1.7
        return dict(ax=ax, bx=bx, walking=walking, phase=phase, hold=False, kiss=False,
                    blush=False, closed=False)
    if t < 12.0:  # stop, look at each other, blush
        return dict(ax=A_MEET, bx=B_MEET, walking=False, phase=0, hold=False, kiss=False,
                    blush=t > 10.8, closed=False)
    if t < KISS_T0 - 0.6:  # holding hands
        return dict(ax=A_MEET, bx=B_MEET, walking=False, phase=0, hold=True, kiss=False,
                    blush=True, closed=(t % 4.0) > 3.85)
    if t < KISS_T0:  # step closer
        u = smooth((t - (KISS_T0 - 0.6)) / 0.6)
        return dict(ax=A_MEET + 3 * u, bx=B_MEET - 3 * u, walking=True, phase=t * 14, hold=False,
                    kiss=False, blush=True, closed=False)
    if t < KISS_T1:  # kiss
        return dict(ax=A_MEET + 3, bx=B_MEET - 3, walking=False, phase=0, hold=False, kiss=True,
                    blush=True, closed=True)
    if t < KISS_T1 + 0.6:  # step back
        u = smooth((t - KISS_T1) / 0.6)
        return dict(ax=A_MEET + 3 - 3 * u, bx=B_MEET - 3 + 3 * u, walking=True, phase=t * 14,
                    hold=False, kiss=False, blush=True, closed=False)
    return dict(ax=A_MEET, bx=B_MEET, walking=False, phase=0, hold=True, kiss=False,
                blush=True, closed=(t % 3.5) > 3.3)


# --------------------------------------------------------------------- frame

def render(t):
    img = np.zeros((H, W, 3), float)
    d = keyed(t, DARK)[0]

    # sky with ordered-dither bands
    top = np.array(keyed(t, SKY_TOP))
    bot = np.array(keyed(t, SKY_BOT))
    v = np.clip(YY / 100.0, 0, 1)
    levels = 9
    q = np.clip(np.floor(v * levels + DITHER) / levels, 0, 1)[..., None]
    img[:] = top * (1 - q) + bot * q

    # stars
    star_a = smooth((t - 18) / 7)
    if star_a > 0:
        for sx, sy, ph, b in STARS:
            tw = 0.55 + 0.45 * math.sin(t * 3 + ph)
            put(img, sx, sy, (255, 250, 220), star_a * tw * (0.5 + 0.5 * b))
            if b > 0.85 and tw > 0.8:
                for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    put(img, sx + ddx, sy + ddy, (255, 250, 220), star_a * 0.35)

    # sun (retro striped), sets behind the hills
    sun_y = 46 + 52 * smooth(t / 24.0)
    sun_x = 178
    glow = disk_mask(sun_x, sun_y, 17)
    img[glow] = img[glow] * 0.75 + np.array((255, 200, 140)) * 0.25
    sun = disk_mask(sun_x, sun_y, 11)
    stripes = ((YY - sun_y) > 1) & (((YY - int(sun_y) + int(t * 4)) % 4) == 0)
    sv = np.clip((YY - (sun_y - 11)) / 22.0, 0, 1)[..., None]
    sun_col = np.array((255, 244, 176)) * (1 - sv) + np.array((255, 140, 92)) * sv
    m = sun & ~stripes
    img[m] = sun_col[m]

    # clouds
    cloud_c = keyed(t, [(0, (255, 248, 240)), (12, (255, 200, 190)), (21, (190, 130, 170)), (30, (70, 60, 110))])
    cloud_s = keyed(t, [(0, (240, 200, 200)), (12, (230, 150, 160)), (21, (140, 90, 140)), (30, (50, 44, 90))])
    for cx, cy, sp, parts in CLOUDS:
        x = (cx + sp * t) % (W + 50) - 40
        for rx, ry, rw, rh in parts:
            rect(img, x + rx, cy + ry, x + rx + rw - 1, cy + ry + rh - 1, cloud_c)
        rx, ry, rw, rh = parts[0]
        rect(img, x + rx + 1, cy + ry + rh - 1, x + rx + rw - 2, cy + ry + rh - 1, cloud_s)

    # birds early on
    if 1.0 < t < 11.0:
        for i, (ox, oy) in enumerate(((0, 0), (7, -3), (12, 3))):
            bx = 250 - (t - 1.0) * 28 + ox
            by = 30 + oy + math.sin(t * 2 + i) * 1.5
            flap = int(t * 6 + i) % 2
            c = shade((60, 46, 70), d)
            put(img, bx, by, c)
            put(img, bx - 1, by - flap, c)
            put(img, bx + 1, by - flap, c)

    # far hills
    far_c = np.array(shade((128, 136, 186), d * 0.9))
    far_hi = np.array(shade((156, 160, 204), d * 0.9))
    m = YY >= H_FAR[XX]
    img[m] = far_c
    img[YY == H_FAR[XX]] = far_hi

    # mid hills
    mid_c = np.array(shade((82, 146, 92), d))
    mid_d = np.array(shade((64, 120, 80), d))
    m = YY >= H_MID[XX]
    mv = np.clip((YY - H_MID[XX]) / 10.0, 0, 1)
    img[m] = np.where((mv + DITHER * 0.6 > 0.8)[..., None], mid_d, mid_c)[m]
    img[YY == H_MID[XX]] = np.array(shade((120, 180, 104), d))

    # tree on the mid hill
    tb = H_MID[30] + 1
    rect(img, 28, tb - 16, 31, tb, shade((96, 64, 48), d))
    rect(img, 28, tb - 16, 28, tb, shade((72, 48, 38), d))
    sway = math.sin(t * 1.3) * 0.8
    leaf_d = np.array(shade((40, 104, 64), d))
    leaf = np.array(shade((60, 138, 76), d))
    leaf_hi = np.array(shade((110, 178, 92), d))
    for cx, cy, r in ((30, tb - 22, 9), (21, tb - 17, 6), (39, tb - 17, 6), (30, tb - 28, 6)):
        img[disk_mask(cx + sway, cy, r)] = leaf_d
    for cx, cy, r in ((29, tb - 23, 7), (20, tb - 18, 4), (38, tb - 18, 4), (29, tb - 29, 4)):
        img[disk_mask(cx + sway, cy - 1, r)] = leaf
    for cx, cy in ((26, tb - 27), (18, tb - 20), (34, tb - 31), (36, tb - 21)):
        img[disk_mask(cx + sway, cy, 1.6)] = leaf_hi

    # foreground meadow
    fg = np.array(shade((112, 184, 84), d))
    fg2 = np.array(shade((92, 160, 72), d))
    fg3 = np.array(shade((74, 136, 64), d))
    m = YY >= H_FG[XX]
    gv = np.clip((YY - H_FG[XX]) / 26.0, 0, 1) * 2 + DITHER
    col = np.where((gv < 1.0)[..., None], fg, np.where((gv < 2.0)[..., None], fg2, fg3))
    img[m] = col[m]

    # grass blades along the meadow edge, swaying in the wind
    blade = shade((136, 204, 96), d)
    for x in range(W):
        h = BLADE_H[x]
        wind = math.sin(t * 2.2 - x * 0.12)
        for k in range(1, h + 1):
            off = round(wind * 0.9) if k == h and h >= 2 else 0
            put(img, x + off, H_FG[x] - k, blade)
    # tufts
    tuft = shade((70, 128, 60), d)
    for tx, ty in TUFTS:
        off = round(math.sin(t * 2.2 - tx * 0.12) * 0.8)
        put(img, tx, ty, tuft)
        put(img, tx - 1 + off, ty - 1, tuft)
        put(img, tx + 1 + off, ty - 1, tuft)

    # flowers (behind the lovers' feet line)
    def draw_flower(fx, fy, fc, ph):
        off = round(math.sin(t * 2.2 - fx * 0.12 + ph * 0.2) * 0.9)
        stem = shade((60, 120, 56), d)
        put(img, fx, fy, stem)
        put(img, fx, fy - 1, stem)
        c = shade(fc, d * 0.8)
        cx, cy = fx + off, fy - 3
        for ddx, ddy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
            put(img, cx + ddx, cy + ddy, c)
        put(img, cx, cy, shade((255, 214, 80), d * 0.8))

    for fx, fy, fc, ph in FLOWERS:
        if fy <= FOOT:
            draw_flower(fx, fy, fc, ph)

    # butterflies in the daylight
    if t < 15:
        for i, (bx0, by0, c) in enumerate(((60, 104, (255, 236, 120)), (180, 108, (180, 200, 255)))):
            bx = bx0 + math.sin(t * 0.7 + i * 2) * 26
            by = by0 + math.sin(t * 1.9 + i) * 6
            a = 1 - smooth((t - 12) / 3)
            flap = int(t * 10 + i) % 2
            put(img, bx, by, (60, 40, 50), a)
            put(img, bx - 1, by - flap, c, a)
            put(img, bx + 1, by - flap, c, a)
            if flap == 0:
                put(img, bx - 1, by + 1, c, a)
                put(img, bx + 1, by + 1, c, a)

    # ---- lovers
    st = lovers_state(t)
    for x in (st["ax"], st["bx"]):
        sh = (((XX - x) / 6.0) ** 2 + ((YY - FOOT - 1) / 1.5) ** 2) <= 1
        img[sh] = img[sh] * 0.72 + np.array((30, 40, 40)) * 0.28
    boy = make_char("boy", st["phase"], st["walking"], st["hold"], st["kiss"],
                    st["blush"], st["closed"], d * 0.7)
    girl = make_char("girl", st["phase"] + math.pi * 0.5, st["walking"], st["hold"], st["kiss"],
                     st["blush"], st["closed"], d * 0.7)
    bob_a = 1 if st["walking"] and math.cos(2 * st["phase"]) > 0.3 else 0
    bob_b = 1 if st["walking"] and math.cos(2 * st["phase"] + math.pi) > 0.3 else 0
    blit(img, boy, round(st["ax"]) - 10, FOOT - 26 - bob_a)
    blit(img, girl, round(st["bx"]) - 10, FOOT - 26 - bob_b, flip=True)

    # little "noticed you" hearts above their heads
    if 10.2 < t < 12.2:
        u = (t - 10.2) / 2.0
        pop = 1 if u < 0.15 else 0
        a = 1 - smooth((u - 0.7) / 0.3)
        draw_heart(img, st["ax"] + 1, FOOT - 36 - 3 * u - pop, 1, a)
        draw_heart(img, st["bx"] - 1, FOOT - 36 - 3 * u - pop, 1, a)

    # floating heart particles
    for t0, px, ph, sp in PARTICLES:
        age = t - t0
        if 0 <= age < 3.2:
            a = smooth(age / 0.3) * (1 - smooth((age - 2.2) / 1.0))
            draw_heart(img, px + math.sin(age * 3 + ph) * 3, FOOT - 30 - age * sp, 1, a)

    # big pulsing heart during the kiss
    if KISS_T0 - 0.2 < t < KISS_T1 + 0.8:
        a = smooth((t - KISS_T0 + 0.2) / 0.6) * (1 - smooth((t - KISS_T1) / 0.8))
        beat = (t - KISS_T0) * 1.6 % 1.0
        sc = 3 if beat < 0.18 else 2
        draw_heart(img, 120.5, FOOT - 54 - (sc - 2) * 3, sc, a)

    # front grass (in front of everyone, for depth)
    front = shade((64, 124, 58), d)
    front_hi = shade((96, 164, 76), d)
    for fx, fh, ph in FRONT_BLADES:
        wind = math.sin(t * 2.2 - fx * 0.12 + ph * 0.1)
        for k in range(fh):
            u = k / fh
            off = round(wind * 2.0 * u * u)
            put(img, fx + off, H - 1 - k, front_hi if k == fh - 1 else front)
    for fx, fy, fc, ph in FLOWERS:
        if fy > FOOT:
            draw_flower(fx, fy, fc, ph)

    # fireflies at dusk
    ff_a = smooth((t - 17) / 4)
    if ff_a > 0:
        for fx, fy, ph, sp in FIREFLIES:
            x = (fx + math.sin(t * 0.5 * sp + ph) * 14 + t * 1.5) % W
            y = fy + math.sin(t * 0.9 * sp + ph * 2) * 6
            glow_a = ff_a * max(0.0, math.sin(t * 2.5 * sp + ph)) ** 2
            if glow_a > 0.02:
                put(img, x, y, (255, 250, 160), glow_a)
                for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    put(img, x + ddx, y + ddy, (220, 255, 120), glow_a * 0.35)

    # fade in / out
    fade = smooth(t / 0.8) * (1 - smooth((t - (DURATION - 1.5)) / 1.5))
    img *= fade
    return np.clip(img, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------- music

def make_music(path, sr=44100):
    bpm = 90
    beat = 60.0 / bpm
    n = int(sr * DURATION)
    out = np.zeros(n)

    def mtof(m):
        return 440.0 * 2 ** ((m - 69) / 12)

    def tone(start, dur, freq, amp, decay, kind):
        i0 = int(start * sr)
        i1 = min(n, int((start + dur) * sr))
        if i0 >= n:
            return
        tt = np.arange(i1 - i0) / sr
        if kind == "tri":
            w = 2 * np.abs(2 * ((tt * freq) % 1) - 1) - 1
        elif kind == "box":
            w = np.sin(2 * np.pi * freq * tt) + 0.3 * np.sin(4 * np.pi * freq * tt)
        else:
            w = np.sin(2 * np.pi * freq * tt)
        env = np.minimum(1, tt / 0.008) * np.exp(-tt / decay)
        rel = np.minimum(1, (dur - tt) / 0.03)
        out[i0:i1] += amp * w * env * np.clip(rel, 0, 1)

    chords = {"C": [48, 55, 60, 64], "G": [43, 50, 55, 59], "Am": [45, 52, 57, 60], "F": [41, 48, 53, 57]}
    prog = ["C", "G", "Am", "F", "C", "G", "F", "G", "C", "Am", "F", "C"]
    melody = [76, 79, 76, 74, 74, -1, 71, 74, 72, 76, 81, 79, 77, 76, 72, -1,
              76, 79, 84, 83, 83, 81, 79, 74, 81, 79, 77, 76, 74, -1, 71, 74,
              76, 79, 76, 72, 72, 76, 81, -1, 81, 79, 77, 81, 79, -1, -1, -1]
    bar = 4 * beat
    for b, name in enumerate(prog):
        t0 = b * bar
        root, fifth, octv, third = chords[name]
        tone(t0, bar, mtof(root - 12 + 12), 0.16, 1.6, "sine")
        arp = [root + 12, fifth + 12, octv + 12, third + 12, octv + 12, fifth + 12, third + 12, fifth + 12]
        for k, m in enumerate(arp):
            tone(t0 + k * beat / 2, beat / 2, mtof(m - 12), 0.07, 0.35, "tri")
    i = 0
    while i < len(melody):
        m = melody[i]
        j = i + 1
        while j < len(melody) and melody[j] == -1:
            j += 1
        if m > 0:
            dur = (j - i) * beat
            tone(i * beat, dur, mtof(m), 0.14, 0.6 + 0.3 * (j - i), "box")
        i = j

    # gentle echo for a dreamy feel
    dly = int(0.33 * sr)
    out[dly:] += 0.3 * out[:-dly].copy()
    tt = np.arange(n) / sr
    out *= np.minimum(1, tt / 0.8) * np.clip((DURATION - tt) / 2.5, 0, 1)
    out = out / (np.abs(out).max() + 1e-9) * 0.8
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((out * 32767).astype(np.int16).tobytes())


# --------------------------------------------------------------------- main

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "lovers_meadow_30s.mp4")
    wav_path = out_path.rsplit(".", 1)[0] + "_music.wav"
    make_music(wav_path)

    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W * SCALE}x{H * SCALE}", "-r", str(FPS), "-i", "-",
           "-i", wav_path,
           "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-tune", "animation",
           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(NFRAMES):
        frame = render(fi / FPS)
        big = frame.repeat(SCALE, axis=0).repeat(SCALE, axis=1)
        proc.stdin.write(big.tobytes())
    proc.stdin.close()
    proc.wait()
    os.remove(wav_path)
    print("wrote", out_path)


if __name__ == "__main__":
    main()
