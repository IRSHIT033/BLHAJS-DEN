#!/usr/bin/env python3
"""Pixel-art long-distance love story, inspired by "Hey There Delilah".

Story (30 s, no lyrics or song audio included -- add the track as the
post's sound in your app; strumming is timed to ~104 BPM):

  0-14s  split screen: he sits in a sunset meadow playing guitar; she is on
         a city rooftop at night. His music notes drift across the divide to
         her, then he sends a paper-plane letter, which she catches.
 14-16s  the meadow pushes the city away: the distance closes.
 16-25s  she runs to him across the grass, they meet, blush, and kiss.
 25-30s  they sit together under the stars while he plays for her.

Usage:  python3 make_delilah.py [output.mp4]
"""
import math
import os
import subprocess
import sys

import numpy as np

from make_lovers import (
    W, H, SCALE, FPS, DURATION, NFRAMES, FOOT, XX, YY, DITHER,
    smooth, keyed, put, rect, disk_mask, shade, blit, draw_heart,
    SKY_TOP, SKY_BOT, DARK, H_FAR, H_MID, H_FG, BLADE_H, TUFTS, FRONT_BLADES,
    FLOWERS, CLOUDS, STARS, FIREFLIES, OUTLINE, SKIN, EYE, BLUSH, BOY, GIRL,
    CW, CH, OX,
)

BPM = 104.0
BEAT = 60.0 / BPM
rng = np.random.default_rng(11)

# timeline (seconds)
PLANE_T0, PLANE_T1 = 10.4, 12.8
WIPE_T0, WIPE_T1 = 14.0, 15.6
STAND_T = 15.8
RUN_T0, RUN_T1 = 16.0, 20.0
CLOSE_T0, KISS_T0, KISS_T1 = 21.2, 21.8, 25.2
BOY_X = 112.0
GIRL_MEET = 128.0
SIT_BOY, SIT_GIRL = 118.0, 107.0


def meadow_time(t):
    """Map video time to the meadow's time-of-day (sunset -> night)."""
    return 8.0 + 22.0 * t / DURATION


# --------------------------------------------------------------------- characters

GUITAR = (206, 130, 64)
GUITAR_D = (150, 86, 44)
NECK = (104, 68, 42)
PAPER = (248, 248, 255)


def make_char(kind, phase=0.0, walking=False, hold=False, kiss=False, blush=False,
              closed=False, dark=0.0, sit=False, guitar=False, strum=0, letter=False,
              skin=SKIN, pal=None, locs=False):
    """RGBA sprite (CH x CW) facing right, feet/seat on row 26."""
    rgb = np.zeros((CH, CW, 3), float)
    msk = np.zeros((CH, CW), bool)
    sy = 6 if sit else 0

    def f0(x0, y0, x1, y1, c):  # raw (unshifted) rows
        y0, y1 = max(0, y0), min(CH - 1, y1)
        rgb[y0:y1 + 1, x0 + OX:x1 + OX + 1] = shade(c, dark)
        msk[y0:y1 + 1, x0 + OX:x1 + OX + 1] = True

    def f(x0, y0, x1, y1, c):  # body rows, lowered when sitting
        f0(x0, y0 + sy, x1, y1 + sy, c)

    def p(x, y, c):
        f(x, y, x, y, c)

    def p0(x, y, c):
        f0(x, y, x, y, c)

    swing = math.sin(phase) if walking else 0.0
    lean = 1 if kiss else 0
    if pal is None:
        pal = BOY if kind == "boy" else GIRL

    # ---- legs
    if sit:
        if kind == "boy":
            f0(5, 24, 10, 25, pal["pants"])
            f0(10, 23, 12, 24, pal["pants"])
            f0(12, 22, 13, 22, pal["pants"])
            f0(13, 23, 14, 24, pal["pants2"])
            f0(13, 25, 16, 26, pal["shoes"])
        else:
            f0(11, 24, 13, 25, skin)
            f0(13, 25, 15, 26, pal["shoes"])
    else:
        hip = 19 if kind == "boy" else 22
        leg_w = 2 if kind == "boy" else 1
        for leg, base, sgn in (("back", 5 if kind == "boy" else 6, -1), ("front", 7, 1)):
            off = round(2.5 * swing * sgn)
            if kind == "boy":
                col = pal["pants2"] if leg == "back" else pal["pants"]
            else:
                col = (226, 182, 152) if leg == "back" else skin
            for y in range(hip, 25):
                u = (y - hip) / (24 - hip)
                x = base + round(off * u)
                f0(x, y, x + leg_w - 1, y, col)
            fx = base + off
            f0(fx, 25, fx + 2, 26, pal["shoes"])

    # ---- body
    if kind == "boy":
        f(5, 12, 10, 18, pal["shirt"])
        f(5, 12, 5, 18, pal["shirt2"])
        if not sit:
            f(5, 18, 10, 19, pal["pants"])
    else:
        for y in range(12, 22):
            if y + sy > 26:
                break
            spread = (y - 12) // 3 + (1 if sit and y > 17 else 0)
            f(5 - spread, y, 10 + spread, y, pal["dress"])
            p(5 - spread, y, pal["dress2"])
        f(5, 15, 10, 15, pal["dress2"])
    f(7 + lean, 11, 8 + lean, 11, skin)

    # ---- arms
    arm = pal["shirt2"] if kind == "boy" else pal["dress2"]
    s = round(1.2 * swing)
    f(4, 12, 4, 14, arm)
    f(4 - s, 15, 4 - s, 17, arm)
    p(4 - s, 18, skin)

    if guitar:  # guitar on the lap, strumming hand moves on the beat
        f0(9, 19, 11, 19, GUITAR)
        f0(8, 20, 12, 23, GUITAR)
        for cx, cy in ((8, 20), (12, 20), (8, 23), (12, 23)):
            rgb[cy, cx + OX] = 0
            msk[cy, cx + OX] = False
        f0(9, 23, 11, 23, GUITAR_D)
        p0(10, 21, (70, 40, 30))
        for nx, ny in ((13, 20), (14, 19), (15, 18)):
            p0(nx, ny, NECK)
        p0(16, 17, (70, 44, 30))
        p0(16, 16, (70, 44, 30))
        p0(15, 19, skin)  # fretting hand
        f(9, 12, 9, 13, arm)
        p0(9, 20, arm)
        p0(10, 20 + strum, skin)
    elif hold:
        f(9, 12, 10, 13, arm)
        f(10, 14, 14, 15, arm if kind == "boy" else skin)
        f(15, 14, 15, 15, skin)
        if letter:
            f(14, 11, 16, 13, PAPER)
            p(15, 12, (230, 120, 140))  # little heart seal
    else:
        f(9, 12, 9, 14, arm)
        f(9 + s, 15, 9 + s, 17, arm)
        p(9 + s, 18, skin)

    # ---- head
    hx = lean
    if kind == "girl":
        f(3 + hx, 4, 6 + hx, 14, pal["hair2"])
        f(3 + hx, 4, 5 + hx, 13, pal["hair"])
    if locs:
        f(2 + hx, 3, 6 + hx, 13, pal["hair"])
        for lx in range(2, 7, 2):
            f(lx + hx, 5, lx + hx, 13, pal.get("hair2", pal["hair"]))
    f(4 + hx, 3, 11 + hx, 10, skin)
    for cx, cy in ((4, 3), (11, 3), (4, 10), (11, 10)):
        rgb[cy + sy, cx + hx + OX] = 0
        msk[cy + sy, cx + hx + OX] = False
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
    if closed:
        f(9 + hx, 7, 10 + hx, 7, EYE)
    else:
        f(10 + hx, 6, 10 + hx, 7, EYE)
    if pal.get("chain") and not guitar:
        f(7 + hx, 12, 9 + hx, 12, pal["chain"])
        p(8 + hx, 13, pal["chain"])
    if blush:
        p(9 + hx, 8, BLUSH)
        p(8 + hx, 8, BLUSH)

    # ---- outline
    dil = msk.copy()
    dil[1:] |= msk[:-1]
    dil[:-1] |= msk[1:]
    dil[:, 1:] |= msk[:, :-1]
    dil[:, :-1] |= msk[:, 1:]
    edge = dil & ~msk
    rgb[edge] = shade(OUTLINE, dark * 0.5)
    return np.dstack([rgb, dil.astype(float)])


def place(img, spr, x, flip=False, bob=0, foot=FOOT):
    blit(img, spr, round(x) - 10, foot - 26 - bob, flip=flip)


def shadow(img, x, w=6.0, foot=FOOT):
    sh = (((XX - x) / w) ** 2 + ((YY - foot - 1) / 1.5) ** 2) <= 1
    img[sh] = img[sh] * 0.72 + np.array((30, 40, 40)) * 0.28


def strum_at(t):
    """Down-up strum: hand position 0..2, two strokes per beat."""
    k = int(t / (BEAT / 2)) % 2
    frac = (t / (BEAT / 2)) % 1
    return (2 if frac > 0.4 else 1) if k == 0 else (0 if frac > 0.4 else 1)


# --------------------------------------------------------------------- music notes

NOTE_SHAPES = [
    [".XX.", ".X.X", ".X..", "XX..", "XX.."],          # eighth note
    [".XXXX", ".X..X", ".X..X", "XX.XX", "XX.XX"],     # beamed pair
]
NOTE_COLS = [(255, 246, 200), (255, 190, 210), (200, 236, 255), (255, 226, 150)]


def draw_note(img, x, y, kind, col, a):
    for j, row in enumerate(NOTE_SHAPES[kind]):
        for i, ch in enumerate(row):
            if ch == "X":
                put(img, x + i, y + j, col, a)


# notes that travel from him to her across the split screen
SPLIT_NOTES = []
_t = 1.2
while _t < 10.0:
    SPLIT_NOTES.append((_t, int(rng.integers(0, 2)), NOTE_COLS[int(rng.integers(0, 4))], float(rng.random() * 6)))
    _t += BEAT
# notes rising from the guitar at the end
END_NOTES = []
_t = 25.6
while _t < 29.5:
    END_NOTES.append((_t, int(rng.integers(0, 2)), NOTE_COLS[int(rng.integers(0, 4))], float(rng.random() * 6)))
    _t += BEAT
PARTICLES = []
_t = 21.0
while _t < 29.0:
    PARTICLES.append((_t, float(rng.normal(0, 5)), float(rng.random() * 6), float(rng.uniform(7, 11))))
    _t += float(rng.uniform(0.35, 0.75))


# --------------------------------------------------------------------- meadow

def meadow_background(tm, t):
    img = np.zeros((H, W, 3), float)
    d = keyed(tm, DARK)[0]
    top = np.array(keyed(tm, SKY_TOP))
    bot = np.array(keyed(tm, SKY_BOT))
    v = np.clip(YY / 100.0, 0, 1)
    q = np.clip(np.floor(v * 9 + DITHER) / 9, 0, 1)[..., None]
    img[:] = top * (1 - q) + bot * q

    star_a = smooth((tm - 18) / 7)
    if star_a > 0:
        for sx, sy, ph, b in STARS:
            tw = 0.55 + 0.45 * math.sin(t * 3 + ph)
            put(img, sx, sy, (255, 250, 220), star_a * tw * (0.5 + 0.5 * b))
            if b > 0.85 and tw > 0.8:
                for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    put(img, sx + ddx, sy + ddy, (255, 250, 220), star_a * 0.35)

    sun_y = 46 + 52 * smooth(tm / 24.0)
    sun_x = 150
    glow = disk_mask(sun_x, sun_y, 17)
    img[glow] = img[glow] * 0.75 + np.array((255, 200, 140)) * 0.25
    sun = disk_mask(sun_x, sun_y, 11)
    stripes = ((YY - sun_y) > 1) & (((YY - int(sun_y) + int(t * 4)) % 4) == 0)
    sv = np.clip((YY - (sun_y - 11)) / 22.0, 0, 1)[..., None]
    sun_col = np.array((255, 244, 176)) * (1 - sv) + np.array((255, 140, 92)) * sv
    m = sun & ~stripes
    img[m] = sun_col[m]

    cloud_c = keyed(tm, [(0, (255, 248, 240)), (12, (255, 200, 190)), (21, (190, 130, 170)), (30, (70, 60, 110))])
    cloud_s = keyed(tm, [(0, (240, 200, 200)), (12, (230, 150, 160)), (21, (140, 90, 140)), (30, (50, 44, 90))])
    for cx, cy, sp, parts in CLOUDS:
        x = (cx + sp * t) % (W + 50) - 40
        for rx, ry, rw, rh in parts:
            rect(img, x + rx, cy + ry, x + rx + rw - 1, cy + ry + rh - 1, cloud_c)
        rx, ry, rw, rh = parts[0]
        rect(img, x + rx + 1, cy + ry + rh - 1, x + rx + rw - 2, cy + ry + rh - 1, cloud_s)

    if t < 9.0:  # birds heading home
        for i, (ox, oy) in enumerate(((0, 0), (7, -3), (12, 3))):
            bx = 60 + t * 16 + ox
            by = 34 + oy + math.sin(t * 2 + i) * 1.5
            flap = int(t * 6 + i) % 2
            c = shade((60, 46, 70), d)
            put(img, bx, by, c)
            put(img, bx - 1, by - flap, c)
            put(img, bx + 1, by - flap, c)

    img[YY >= H_FAR[XX]] = np.array(shade((128, 136, 186), d * 0.9))
    img[YY == H_FAR[XX]] = np.array(shade((156, 160, 204), d * 0.9))

    mid_c = np.array(shade((82, 146, 92), d))
    mid_d = np.array(shade((64, 120, 80), d))
    m = YY >= H_MID[XX]
    mv = np.clip((YY - H_MID[XX]) / 10.0, 0, 1)
    img[m] = np.where((mv + DITHER * 0.6 > 0.8)[..., None], mid_d, mid_c)[m]
    img[YY == H_MID[XX]] = np.array(shade((120, 180, 104), d))

    tb = H_MID[30] + 1
    rect(img, 28, tb - 16, 31, tb, shade((96, 64, 48), d))
    rect(img, 28, tb - 16, 28, tb, shade((72, 48, 38), d))
    sway = math.sin(t * 1.3) * 0.8
    for (cx, cy, r), (lx, ly, lr) in zip(((30, tb - 22, 9), (21, tb - 17, 6), (39, tb - 17, 6), (30, tb - 28, 6)),
                                         ((29, tb - 23, 7), (20, tb - 18, 4), (38, tb - 18, 4), (29, tb - 29, 4))):
        img[disk_mask(cx + sway, cy, r)] = np.array(shade((40, 104, 64), d))
    for lx, ly, lr in ((29, tb - 23, 7), (20, tb - 18, 4), (38, tb - 18, 4), (29, tb - 29, 4)):
        img[disk_mask(lx + sway, ly - 1, lr)] = np.array(shade((60, 138, 76), d))
    for cx, cy in ((26, tb - 27), (18, tb - 20), (34, tb - 31), (36, tb - 21)):
        img[disk_mask(cx + sway, cy, 1.6)] = np.array(shade((110, 178, 92), d))

    fg = np.array(shade((112, 184, 84), d))
    fg2 = np.array(shade((92, 160, 72), d))
    fg3 = np.array(shade((74, 136, 64), d))
    m = YY >= H_FG[XX]
    gv = np.clip((YY - H_FG[XX]) / 26.0, 0, 1) * 2 + DITHER
    col = np.where((gv < 1.0)[..., None], fg, np.where((gv < 2.0)[..., None], fg2, fg3))
    img[m] = col[m]

    blade = shade((136, 204, 96), d)
    for x in range(W):
        h = BLADE_H[x]
        wind = math.sin(t * 2.2 - x * 0.12)
        for k in range(1, h + 1):
            off = round(wind * 0.9) if k == h and h >= 2 else 0
            put(img, x + off, H_FG[x] - k, blade)
    tuft = shade((70, 128, 60), d)
    for tx, ty in TUFTS:
        off = round(math.sin(t * 2.2 - tx * 0.12) * 0.8)
        put(img, tx, ty, tuft)
        put(img, tx - 1 + off, ty - 1, tuft)
        put(img, tx + 1 + off, ty - 1, tuft)
    for fx, fy, fc, ph in FLOWERS:
        if fy <= FOOT:
            draw_flower(img, t, d, fx, fy, fc, ph)
    return img, d


def draw_flower(img, t, d, fx, fy, fc, ph):
    off = round(math.sin(t * 2.2 - fx * 0.12 + ph * 0.2) * 0.9)
    stem = shade((60, 120, 56), d)
    put(img, fx, fy, stem)
    put(img, fx, fy - 1, stem)
    c = shade(fc, d * 0.8)
    cx, cy = fx + off, fy - 3
    for ddx, ddy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
        put(img, cx + ddx, cy + ddy, c)
    put(img, cx, cy, shade((255, 214, 80), d * 0.8))


def meadow_foreground(img, t, tm, d):
    front = shade((64, 124, 58), d)
    front_hi = shade((96, 164, 76), d)
    for fx, fh, ph in FRONT_BLADES:
        wind = math.sin(t * 2.2 - fx * 0.12 + ph * 0.1)
        for k in range(fh):
            u = k / fh
            put(img, fx + round(wind * 2.0 * u * u), H - 1 - k, front_hi if k == fh - 1 else front)
    for fx, fy, fc, ph in FLOWERS:
        if fy > FOOT:
            draw_flower(img, t, d, fx, fy, fc, ph)
    ff_a = smooth((tm - 17) / 4)
    if ff_a > 0:
        for fx, fy, ph, sp in FIREFLIES:
            x = (fx + math.sin(t * 0.5 * sp + ph) * 14 + t * 1.5) % W
            y = fy + math.sin(t * 0.9 * sp + ph * 2) * 6
            ga = ff_a * max(0.0, math.sin(t * 2.5 * sp + ph)) ** 2
            if ga > 0.02:
                put(img, x, y, (255, 250, 160), ga)
                for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    put(img, x + ddx, y + ddy, (220, 255, 120), ga * 0.35)


def guitar_on_grass(img, x, y, d):
    """A guitar lying in the grass (after he stands up)."""
    rect(img, x, y - 2, x + 4, y, shade(GUITAR, d))
    rect(img, x + 1, y - 3, x + 3, y - 3, shade(GUITAR, d))
    rect(img, x + 1, y + 1, x + 3, y + 1, shade(GUITAR_D, d))
    put(img, x + 2, y - 1, shade((70, 40, 30), d))
    rect(img, x + 5, y - 2, x + 11, y - 2, shade(NECK, d))
    rect(img, x + 12, y - 3, x + 13, y - 2, shade((70, 44, 30), d))


def render_meadow(t):
    tm = meadow_time(t)
    img, d = meadow_background(tm, t)
    cd = d * 0.7
    strum = strum_at(t)

    if t < STAND_T:  # sitting, serenading from afar
        shadow(img, BOY_X + 2, 7)
        place(img, make_char("boy", dark=cd, sit=True, guitar=True, strum=strum,
                             closed=(t % 5.0) > 3.6, blush=t > PLANE_T0), BOY_X)
    elif t < KISS_T1:
        guitar_on_grass(img, 94, 121, d)
        st = reunion_state(t)
        shadow(img, st["ax"])
        shadow(img, st["bx"])
        place(img, make_char("boy", phase=st["phase"], walking=False, kiss=st["kiss"], blush=st["blush"],
                             closed=st["closed"], dark=cd), st["ax"])
        bob = 1 if st["walking"] and math.cos(2 * st["phase"]) > 0.3 else 0
        place(img, make_char("girl", phase=st["phase"], walking=st["walking"], kiss=st["kiss"],
                             blush=st["blush"], closed=st["closed"], dark=cd), st["bx"], flip=True, bob=bob)
        if GIRL_MEET + 0.5 > st["bx"] and RUN_T1 < t < CLOSE_T0:  # "there you are" hearts
            u = (t - RUN_T1) / (CLOSE_T0 - RUN_T1)
            a = 1 - smooth((u - 0.7) / 0.3)
            draw_heart(img, st["ax"] + 1, FOOT - 36 - 3 * u, 1, a)
            draw_heart(img, st["bx"] - 1, FOOT - 36 - 3 * u, 1, a)
        if KISS_T0 - 0.2 < t:
            a = smooth((t - KISS_T0 + 0.2) / 0.6) * (1 - smooth((t - KISS_T1 + 0.4) / 0.4))
            beat = ((t - KISS_T0) / BEAT) % 1.0
            sc = 3 if beat < 0.2 else 2
            draw_heart(img, 120.5, FOOT - 54 - (sc - 2) * 3, sc, a)
    else:  # together, he plays for her
        shadow(img, SIT_GIRL + 2, 7)
        shadow(img, SIT_BOY + 2, 7)
        place(img, make_char("girl", dark=cd, sit=True, kiss=True, blush=True, closed=True), SIT_GIRL)
        place(img, make_char("boy", dark=cd, sit=True, guitar=True, strum=strum, blush=True,
                             closed=(t % 4.0) > 2.8), SIT_BOY)
        for t0, kind, col, ph in END_NOTES:
            age = t - t0
            if 0 <= age < 3.0:
                a = smooth(age / 0.3) * (1 - smooth((age - 2.0) / 1.0))
                draw_note(img, SIT_BOY + 5 + math.sin(age * 2.5 + ph) * 3 + age * 3, FOOT - 14 - age * 8, kind, col, a)

    for t0, dx, ph, sp in PARTICLES:
        age = t - t0
        if 0 <= age < 3.2:
            a = smooth(age / 0.3) * (1 - smooth((age - 2.2) / 1.0))
            cx = (114 if t > KISS_T1 else 120) + dx
            draw_heart(img, cx + math.sin(age * 3 + ph) * 3, FOOT - 30 - age * sp, 1, a)

    meadow_foreground(img, t, tm, d)
    return img


def reunion_state(t):
    if t < RUN_T0:
        return dict(ax=BOY_X, bx=260.0, walking=False, phase=0, kiss=False, blush=False, closed=False)
    if t < RUN_T1:
        u = (t - RUN_T0) / (RUN_T1 - RUN_T0)
        e = u if u < 0.85 else 0.85 + (1 - (1 - (u - 0.85) / 0.15) ** 2) * 0.15
        return dict(ax=BOY_X, bx=252 + (GIRL_MEET - 252) * e, walking=u < 1, phase=t * 2 * math.pi * 2.3,
                    kiss=False, blush=u > 0.7, closed=False)
    if t < CLOSE_T0:
        return dict(ax=BOY_X, bx=GIRL_MEET, walking=False, phase=0, kiss=False, blush=True, closed=False)
    if t < KISS_T0:
        u = smooth((t - CLOSE_T0) / (KISS_T0 - CLOSE_T0))
        return dict(ax=BOY_X + 3 * u, bx=GIRL_MEET - 3 * u, walking=True, phase=t * 14,
                    kiss=False, blush=True, closed=False)
    return dict(ax=BOY_X + 3, bx=GIRL_MEET - 3, walking=False, phase=0, kiss=True, blush=True, closed=True)


# --------------------------------------------------------------------- city at night

CITY_TOP = np.array((12, 14, 42), float)
CITY_BOT = np.array((96, 56, 120), float)
ROOF_Y = FOOT + 1


def build_city():
    layer = np.zeros((H, W, 3), float)
    mask = np.zeros((H, W), bool)
    windows = []
    # far, hazy towers
    x = -4
    while x < W:
        w = int(rng.integers(8, 18))
        top = int(rng.integers(50, 86))
        layer[top:, max(0, x):x + w] = (62, 46, 100)
        mask[top:, max(0, x):x + w] = True
        for wy in range(top + 3, 118, 5):
            for wx in range(x + 2, x + w - 1, 3):
                if 0 <= wx < W and rng.random() < 0.25:
                    layer[wy, wx] = (170, 120, 140)
        x += w + int(rng.integers(0, 3))
    # near towers
    x = -6
    while x < W:
        w = int(rng.integers(12, 26))
        top = int(rng.integers(62, 100))
        x0, x1 = max(0, x), min(W, x + w)
        layer[top:, x0:x1] = (30, 26, 58)
        layer[top, x0:x1] = (52, 44, 86)
        mask[top:, x0:x1] = True
        if rng.random() < 0.35:  # neon trim
            neon = (255, 96, 172) if rng.random() < 0.5 else (90, 220, 255)
            layer[top, x0:x1] = neon
            windows.append(("neon", x0, top, x1, neon))
        if rng.random() < 0.4 and w > 14:  # antenna
            ax = x + w // 2
            if 0 <= ax < W:
                layer[top - 6:top, ax] = (52, 44, 86)
                mask[top - 6:top, ax] = True
                windows.append(("beacon", ax, top - 7, 0, None))
        for wy in range(top + 3, 118, 4):
            for wx in range(x + 2, x + w - 2, 3):
                if 0 <= wx < W and rng.random() < 0.42:
                    c = (255, 214, 120) if rng.random() < 0.8 else (190, 226, 255)
                    layer[wy, wx] = c
                    if rng.random() < 0.08:
                        windows.append(("flicker", wx, wy, float(rng.random() * 6), c))
        x += w + int(rng.integers(1, 4))
    # rooftop she stands on
    layer[ROOF_Y:, :] = (46, 40, 74)
    layer[ROOF_Y, :] = (84, 72, 116)
    mask[ROOF_Y:, :] = True
    # railing behind her
    layer[ROOF_Y - 9, :] = (96, 86, 130)
    mask[ROOF_Y - 9, :] = True
    for px in range(2, W, 7):
        layer[ROOF_Y - 9:ROOF_Y, px] = (80, 70, 112)
        mask[ROOF_Y - 9:ROOF_Y, px] = True
    # little potted plant & string lights on the roof
    layer[ROOF_Y - 4:ROOF_Y, 150:155] = (150, 84, 60)
    mask[ROOF_Y - 4:ROOF_Y, 150:155] = True
    for (px, py) in ((151, ROOF_Y - 6), (152, ROOF_Y - 7), (153, ROOF_Y - 6), (150, ROOF_Y - 5), (154, ROOF_Y - 5)):
        layer[py, px] = (90, 170, 90)
        mask[py, px] = True
    return layer, mask, windows


CITY_LAYER, CITY_MASK, CITY_LIGHTS = build_city()
CITY_STARS = [(int(rng.integers(0, W)), int(rng.integers(2, 50)), float(rng.random() * 6)) for _ in range(40)]
STRING_LIGHTS = [(x, ROOF_Y - 16 + round(3 * math.sin((x - 60) / 120 * math.pi * 3) ** 2)) for x in range(60, 180, 5)]


def render_city(t):
    img = np.zeros((H, W, 3), float)
    v = np.clip(YY / 110.0, 0, 1)
    q = np.clip(np.floor(v * 9 + DITHER) / 9, 0, 1)[..., None]
    img[:] = CITY_TOP * (1 - q) + CITY_BOT * q
    for sx, sy, ph in CITY_STARS:
        put(img, sx, sy, (255, 250, 230), 0.4 + 0.4 * math.sin(t * 2.5 + ph))
    # crescent moon
    glow = disk_mask(196, 24, 13)
    img[glow] = img[glow] * 0.8 + np.array((200, 190, 230)) * 0.2
    moon = disk_mask(196, 24, 8) & ~disk_mask(200, 21, 7)
    img[moon] = (250, 244, 214)
    img[CITY_MASK] = CITY_LAYER[CITY_MASK]
    for kind, x, y, extra, c in CITY_LIGHTS:
        if kind == "flicker" and math.sin(t * 1.7 + extra * 3) > 0.6:
            img[y, x] = (30, 26, 58)
        elif kind == "beacon" and int(t * 2) % 2 == 0:
            put(img, x, y, (255, 70, 70))
        elif kind == "neon":
            a = 0.75 + 0.25 * math.sin(t * 6)
            img[y, x:extra] = np.array(c) * a
    for i, (lx, ly) in enumerate(STRING_LIGHTS):
        on = (i + int(t / BEAT)) % 3 != 0
        put(img, lx, ly, (255, 226, 140) if on else (150, 120, 90))

    # she stands on the roof, swaying gently to the beat
    sway = round(0.6 * math.sin(t / BEAT * math.pi))
    hearing = t > 4.0  # his notes have reached her
    catch = t > PLANE_T1 - 0.5
    shadow(img, 120 + sway, foot=FOOT)
    girl = make_char("girl", blush=hearing, closed=(5.5 < t < 8.0) or (t > 13.4 and t % 2 > 1.6),
                     hold=catch, letter=t > PLANE_T1, kiss=5.5 < t < 8.0)
    place(img, girl, 120 + sway, flip=True)
    if PLANE_T1 + 0.2 < t < WIPE_T0 + 0.5:
        u = (t - PLANE_T1 - 0.2) / 1.5
        draw_heart(img, 121, FOOT - 36 - 3 * u, 1, 1 - smooth((u - 0.7) / 0.3))
    return img


# --------------------------------------------------------------------- compositing

def render(t):
    meadow = render_meadow(t)
    if t >= WIPE_T1:
        img = meadow
        div = W
    else:
        city = render_city(t)
        u = smooth((t - WIPE_T0) / (WIPE_T1 - WIPE_T0)) if t > WIPE_T0 else 0.0
        div = int(round(120 + 120 * u))
        moff = int(round(60 * (1 - u)))
        img = np.zeros((H, W, 3), float)
        img[:, :div] = meadow[:, moff:moff + div]
        if div < W:
            img[:, div:] = city[:, 60:60 + (W - div)]
            img[:, max(0, div - 1):div + 1] = (26, 18, 36)

    # his song drifting across the distance to her
    if t < WIPE_T0:
        sx, sy = BOY_X - 60 + 6, FOOT - 14
        ex, ey = 176, FOOT - 30
        for t0, kind, col, ph in SPLIT_NOTES:
            age = t - t0
            dur = 3.8
            if 0 <= age < dur:
                u = age / dur
                x = sx + (ex - sx) * u
                y = sy + (ey - sy) * u - 16 * math.sin(math.pi * u) + math.sin(age * 4 + ph) * 2
                a = smooth(age / 0.3) * (1 - smooth((u - 0.85) / 0.15))
                draw_note(img, x, y, kind, col, a)

    # paper-plane love letter
    if PLANE_T0 < t < PLANE_T1:
        u = (t - PLANE_T0) / (PLANE_T1 - PLANE_T0)
        x0, y0 = BOY_X - 60 + 8, FOOT - 16
        x1, y1 = 173, FOOT - 14
        x = x0 + (x1 - x0) * u
        y = y0 + (y1 - y0) * u - 26 * math.sin(math.pi * u) + math.sin(u * 20) * 1.2
        rows = ["XX.....", ".XXXX..", "XXXXXXX", ".SSSS..", "..SS..."]  # nose points right
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch != ".":
                    put(img, x - 6 + i, y - 2 + j, PAPER if ch == "X" else (196, 196, 222))
        put(img, x - 3, y, (230, 110, 140))  # heart seal
        for k in range(1, 7):  # sparkle trail
            put(img, x - 6 - k * 3, y + math.sin(u * 20 - k) * 2, (255, 240, 180), 0.6 * (1 - k / 7))

    fade = smooth(t / 0.8) * (1 - smooth((t - (DURATION - 1.5)) / 1.5))
    img = img * fade
    return np.clip(img, 0, 255).astype(np.uint8)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "hey_there_delilah_30s.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W * SCALE}x{H * SCALE}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-tune", "animation",
           "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(NFRAMES):
        frame = render(fi / FPS)
        proc.stdin.write(frame.repeat(SCALE, axis=0).repeat(SCALE, axis=1).tobytes())
    proc.stdin.close()
    proc.wait()
    print("wrote", out_path)


if __name__ == "__main__":
    main()
