#!/usr/bin/env python3
"""Vertical (9:16) pixel-art concert video: a stylized performer doing
"Secondhand" live on an "Octane"-themed stage with a white 911-style coupe.
No audio: add the song in your editor.

Shot list (30 s, 60 fps, 1080x1920):
  0-3    dark arena, phone lights, silhouette, title glitches in, slow push-in
  3-5    lights slam on: flash, sweeping beams through haze
  5-9    wide stage pan: performer at the mic, white 911, LED screen
  9-13   close-up: singing, locs swinging, chain glinting
 13-16   reverse shot over his shoulder: crowd, hands and phone lights
 16-18   blackout, single spotlight, he holds the mic out to the crowd
 18-22   drop: flash, fire columns, strobes, shake, crowd jumping (3 quick cuts)
 22-26   on the hood of the 911, lasers, slow-motion feel
 26-30   arms up facing the crowd, confetti, title card, fade out

Usage:  python3 make_concert.py [output.mp4]
"""
import math
import os
import subprocess
import sys
from multiprocessing import Pool

import numpy as np

import make_white_porsche as wp

OW, OH = 1080, 1920
FPS = 60
DURATION = 30.0
NFRAMES = int(FPS * DURATION)
BPM = 120.0  # crowd bounce / strobe rate; change to match the song
BEAT = 60.0 / BPM

SW, SH = 180, 240  # stage world
CRW, CRH = 135, 240  # crowd (reverse-shot) world
PX, PFEET = 98, 162  # performer on stage
CAR_X0, CAR_GROUND = 12, 157
HOOD_X, HOOD_Y = CAR_X0 + 54, CAR_GROUND - 23 + 10
LAMPS = [18, 48, 78, 108, 138, 166]
FIRE_X = [8, 36, 144, 172]
SCREEN = (28, 42, 152, 112)  # x0, y0, x1, y1

rng = np.random.default_rng(17)


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def beat_phase(t):
    return (t / BEAT) % 1.0


# --------------------------------------------------------------------- drawing helpers

def disc(img, cx, cy, r, col, a=1.0, add=False):
    h, w = img.shape[:2]
    x0, x1 = max(0, int(cx - r - 1)), min(w, int(cx + r + 2))
    y0, y1 = max(0, int(cy - r - 1)), min(h, int(cy + r + 2))
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    m = (xx - cx + 0.5) ** 2 + (yy - cy + 0.5) ** 2 <= r * r
    reg = img[y0:y1, x0:x1]
    c = np.array(col, np.float32)
    if add:
        reg[m] += c * a
    else:
        reg[m] = reg[m] * (1 - a) + c * a


def put(img, x, y, col, a=1.0, add=False):
    x, y = int(x), int(y)
    if 0 <= y < img.shape[0] and 0 <= x < img.shape[1]:
        if add:
            img[y, x] += np.array(col, np.float32) * a
        else:
            img[y, x] = img[y, x] * (1 - a) + np.array(col, np.float32) * a


def line(img, x0, y0, x1, y1, col, a=1.0, thick=1, add=False):
    n = int(max(abs(x1 - x0), abs(y1 - y0)) * 1.5) + 1
    for i in range(n + 1):
        u = i / n
        x, y = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u
        for dx in range(thick):
            for dy in range(thick):
                put(img, x + dx, y + dy, col, a, add)


# --------------------------------------------------------------------- pixel font

FONT = {
    "A": [" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "C": [" ####", "#    ", "#    ", "#    ", "#    ", "#    ", " ####"],
    "D": ["#### ", "#   #", "#   #", "#   #", "#   #", "#   #", "#### "],
    "E": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"],
    "H": ["#   #", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "I": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "#####"],
    "L": ["#    ", "#    ", "#    ", "#    ", "#    ", "#    ", "#####"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #", "#   #", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "R": ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"],
    "S": [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    "V": ["#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "],
    " ": ["     "] * 7,
}


def text_mask(s, scale=1):
    w = len(s) * 6 - 1
    m = np.zeros((7, w), bool)
    for i, ch in enumerate(s):
        for y, row in enumerate(FONT[ch]):
            for x, c in enumerate(row):
                if c == "#":
                    m[y, i * 6 + x] = True
    return m.repeat(scale, 0).repeat(scale, 1)


# --------------------------------------------------------------------- performer sprite

SKIN, SKIN_D = (108, 66, 46), (82, 50, 34)
HAIR, HAIR2 = (30, 22, 24), (56, 40, 40)
JACKET, JACKET_HI = (36, 34, 48), (74, 70, 96)
TRIM = (236, 236, 242)
PANTS = (50, 48, 64)
SHOES = (242, 242, 246)
CHAIN = (252, 210, 96)
MIC, MIC_HEAD = (24, 24, 28), (170, 170, 180)
PW, PH, POX, POY = 30, 42, 3, 2


def performer(pose, t, sing=True, back=False):
    """Front (or back) view performer. Returns albedo RGB, mask, chain-glint mask."""
    rgb = np.zeros((PH, PW, 3), np.float32)
    msk = np.zeros((PH, PW), bool)
    glint = np.zeros((PH, PW), bool)

    def p(x, y, c):
        x, y = int(round(x)) + POX, int(round(y)) + POY
        if 0 <= x < PW and 0 <= y < PH:
            rgb[y, x] = c
            msk[y, x] = True

    def r(x0, y0, x1, y1, c):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                p(x, y, c)

    def ln(x0, y0, x1, y1, c, th=2):
        n = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        for i in range(n + 1):
            u = i / n
            for d in range(th):
                p(x0 + (x1 - x0) * u + d, y0 + (y1 - y0) * u, c)

    sway = math.sin(t * 5.0) * 1.2
    sw = int(round(sway))

    # locs behind the head and shoulders
    for x in range(5, 19):
        for y in range(3, 18):
            dx = sw if y > 11 else 0
            if (x + (y // 3)) % 3 != 2 or back:
                p(x + dx, y, HAIR2 if (x % 2) else HAIR)
    # legs
    r(8, 24, 10, 33, PANTS)
    r(13, 24, 15, 33, PANTS)
    r(7, 34, 10, 35, SHOES)
    r(13, 34, 16, 35, SHOES)
    # torso
    r(7, 13, 16, 24, JACKET)
    r(7, 13, 7, 24, JACKET_HI)
    r(16, 13, 16, 24, JACKET_HI)
    if not back:
        r(11, 15, 11, 24, TRIM)
        r(9, 13, 14, 13, JACKET_HI)
        for x, y in ((9, 14), (10, 15), (11, 16), (12, 16), (13, 15), (14, 14), (11, 17), (12, 17)):
            p(x, y, CHAIN)
            glint[y + POY, x + POX] = True
    # head
    r(8, 3, 15, 12, SKIN if not back else HAIR)
    for x, y in ((8, 12), (15, 12), (8, 3), (15, 3)):
        p(x, y, HAIR2)
    r(7, 1, 16, 4, HAIR)
    r(9, 0, 14, 0, HAIR)
    if back:
        r(8, 5, 15, 16, HAIR)
        for x in range(8, 16, 2):
            r(x, 6, x, 16 + (1 if x % 4 else 0), HAIR2)
    else:
        p(7, 7, SKIN_D)
        p(16, 7, SKIN_D)
        p(9, 6, HAIR)
        p(10, 6, HAIR)
        p(13, 6, HAIR)
        p(14, 6, HAIR)
        p(10, 7, (20, 14, 16))
        p(13, 7, (20, 14, 16))
        p(11, 9, SKIN_D)
        p(12, 9, SKIN_D)
        open_mouth = sing and math.sin(t * 13) + math.sin(t * 7.3) > 0
        if open_mouth:
            r(11, 10, 12, 11, (52, 20, 26))
        else:
            r(11, 10, 12, 10, SKIN_D)
    # front locs framing the face
    for x in (6, 7, 16, 17):
        for y in range(4, 16):
            if back or x in (6, 17) or y > 9:
                p(x + (sw if y > 10 else 0), y, HAIR if y % 3 else HAIR2)

    # arms
    if pose == "mic":
        ln(5, 14, 5, 19, JACKET)
        ln(5, 19, 9, 14, JACKET)
        r(9, 13, 10, 14, SKIN)
        r(10, 11, 11, 13, MIC)
        r(10, 10, 12, 11, MIC_HEAD)
        swing = math.sin(t * 2 * math.pi / BEAT / 2)
        ex, ey = 19 + swing, 21 - abs(swing) * 2
        ln(17, 14, ex, ey, JACKET)
        r(int(ex), int(ey) + 1, int(ex) + 1, int(ey) + 2, SKIN)
    elif pose == "hype":  # mic at mouth, free arm raised
        ln(5, 14, 5, 19, JACKET)
        ln(5, 19, 9, 14, JACKET)
        r(9, 13, 10, 14, SKIN)
        r(10, 11, 11, 13, MIC)
        r(10, 10, 12, 11, MIC_HEAD)
        ln(17, 14, 20, 8, JACKET)
        ln(20, 8, 21, 3, JACKET)
        r(21, 1, 22, 2, SKIN)
    elif pose == "point":  # mic held out to the crowd
        ln(5, 14, 0, 13, JACKET)
        r(-2, 12, -1, 13, SKIN)
        r(-3, 10, -2, 12, MIC)
        r(-4, 9, -2, 9, MIC_HEAD)
        ln(17, 14, 19, 22, JACKET)
        r(19, 23, 20, 24, SKIN)
    elif pose == "arms_up":
        ln(6, 14, 3, 7, JACKET)
        ln(3, 7, 2, 2, JACKET)
        r(2, 0, 3, 1, SKIN)
        r(1, -2, 2, 0, MIC)
        ln(17, 14, 20, 7, JACKET)
        ln(20, 7, 21, 2, JACKET)
        r(21, 0, 22, 1, SKIN)
    return rgb, msk, glint


def outline_of(msk):
    dil = msk.copy()
    dil[1:] |= msk[:-1]
    dil[:-1] |= msk[1:]
    dil[:, 1:] |= msk[:, :-1]
    dil[:, :-1] |= msk[:, 1:]
    return dil & ~msk


# --------------------------------------------------------------------- static assets

HAZE = None
CAR_RGB = CAR_MSK = None
STAGE_CROWD = []
FLOOR_CROWD = []
STANDS = []
FIRE_PARTS = []
CONFETTI = []


def init_assets():
    global HAZE, CAR_RGB, CAR_MSK
    r = np.random.default_rng(3)
    n = r.random((16, 12))
    n = np.kron(n, np.ones((16, 16)))
    for _ in range(3):  # blur
        n = (n + np.roll(n, 5, 0) + np.roll(n, -5, 0) + np.roll(n, 5, 1) + np.roll(n, -5, 1)) / 5
    HAZE = ((n - n.min()) / (n.max() - n.min())).astype(np.float32)  # 256 x 192

    wp.CAR = wp.build_car_base()
    rgb, msk, body, glass, tail = wp.CAR
    rgb = rgb.copy()
    msk = msk.copy()
    for wx in wp.WHEELS:
        for x, y, c in wp.wheel_pixels(0.4):
            rgb[y, wx + x] = c
            msk[y, wx + x] = True
    edge = outline_of(msk)
    rgb[edge] = (14, 12, 22)
    CAR_RGB, CAR_MSK = rgb, msk | edge

    # crowd in front of the stage (5 rows, back to front)
    for row, (y, s, sp) in enumerate(((191, 0.9, 5), (199, 1.2, 6.5), (209, 1.6, 8), (221, 2.1, 10), (235, 2.8, 13))):
        x = float(r.uniform(-4, 2))
        while x < SW + 6:
            STAGE_CROWD.append((x + r.uniform(-1, 1), y + r.uniform(-1, 1), s, r.random() * 6,
                                r.random(), r.random() < 0.35))
            x += sp * r.uniform(0.8, 1.2)
    # crowd for the reverse shot (perspective rows)
    for row in range(15):
        u = row / 14
        y = 92 + 128 * u ** 1.25
        s = 0.55 + 2.4 * u ** 1.4
        sp = 3.2 + 9 * u ** 1.4
        x = float(r.uniform(-3, 2))
        while x < CRW + 6:
            FLOOR_CROWD.append((x + r.uniform(-1, 1), y + r.uniform(-1.5, 1.5), s, r.random() * 6,
                                r.random(), r.random() < 0.3))
            x += sp * r.uniform(0.75, 1.25)
    for _ in range(420):  # people in the stands: tiny lights
        y = r.uniform(26, 86)
        STANDS.append((r.uniform(0, CRW), y, r.random() * 6, r.random()))
    for fx in FIRE_X:
        for _ in range(46):
            FIRE_PARTS.append((fx, r.random(), r.uniform(-1.5, 1.5), r.uniform(0.8, 1.2)))
    cols = [(255, 255, 255), (255, 90, 170), (90, 220, 255), (255, 214, 90), (200, 120, 255)]
    for _ in range(260):
        CONFETTI.append((r.uniform(0, 1), r.uniform(0, 1), r.random() * 6, cols[int(r.integers(0, 5))],
                         r.uniform(0.7, 1.3)))


# --------------------------------------------------------------------- crowd people

def draw_person(img, x, y, s, rim, hands, phone_a, bounce, phone_col=(230, 240, 255)):
    y = y - bounce * s
    body = (10, 8, 16)
    disc(img, x, y + 3.4 * s, 2.2 * s, body)  # shoulders
    disc(img, x, y, 1.3 * s + 0.3, body)  # head
    put(img, x, y - 1.3 * s, rim, 0.9)
    if hands > 0:
        hx = x + (1.8 * s if hands > 0.5 else -1.8 * s)
        hy = y - 3.2 * s
        line(img, x + (1.2 * s if hands > 0.5 else -1.2 * s), y + 2.2 * s, hx, hy, body, 1.0, max(1, int(s * 0.6)))
        if phone_a > 0:
            put(img, hx, hy - 1, phone_col, phone_a, add=True)
            if s > 1.5:
                put(img, hx + 1, hy - 1, phone_col, phone_a * 0.6, add=True)


# --------------------------------------------------------------------- lighting pieces

def beam_field(h, w, sources, haze_img, intensity):
    """Volumetric light beams: list of (x, y, angle, half_width, color, strength)."""
    YY, XX = np.mgrid[0:h, 0:w].astype(np.float32)
    vol = np.zeros((h, w, 3), np.float32)
    light = np.zeros((h, w, 3), np.float32)
    for sx, sy, ang, hw, col, st in sources:
        dx, dy = XX - sx, YY - sy
        dist = np.sqrt(dx * dx + dy * dy) + 1e-3
        a = np.arctan2(dx, dy) - ang
        a = (a + np.pi) % (2 * np.pi) - np.pi
        m = np.clip(1 - np.abs(a) / hw, 0, 1) ** 1.5 * np.clip(1 - dist / 260, 0, 1)
        m *= (dy > 0)
        c = np.array(col, np.float32)
        vol += (m * (0.35 + 0.65 * haze_img))[..., None] * c * 0.22 * st * intensity
        light += m[..., None] * (c / 255.0) * 0.9 * st * intensity
    return vol, light


def lasers(img, origins, angles, col, a, length=320):
    h, w = img.shape[:2]
    YY, XX = np.mgrid[0:h, 0:w].astype(np.float32)
    for (ox, oy) in origins:
        for ang in angles:
            dx, dy = math.sin(ang), -math.cos(ang)
            px, py = XX - ox, YY - oy
            along = px * dx + py * dy
            perp = np.abs(px * dy - py * dx)
            m = (along > 0) & (along < length)
            core = np.clip(1 - perp / 0.7, 0, 1) * m
            glow = np.clip(1 - perp / 3.0, 0, 1) * m * 0.25
            img += ((core + glow) * a)[..., None] * np.array(col, np.float32)


def confetti(img, t, t0, w, h, slow=1.0):
    if t < t0:
        return
    tt = (t - t0) * slow
    for u, v, ph, col, sp in CONFETTI:
        y = -10 + (v * 60 + tt * 32 * sp) - 60 * (1 - v)
        if y < -5 or y > h + 5:
            continue
        x = u * w + math.sin(tt * 2.5 * sp + ph) * 6
        flip = math.sin(tt * 8 * sp + ph) > 0
        put(img, x, y, col)
        if flip:
            put(img, x + 1, y, col, 0.8)
        else:
            put(img, x, y + 1, col, 0.8)


# --------------------------------------------------------------------- scenes

def screen_content(t, mode):
    x0, y0, x1, y1 = SCREEN
    h, w = y1 - y0, x1 - x0
    YY, XX = np.mgrid[0:h, 0:w].astype(np.float32)
    if mode == "fire":
        base = np.array((255, 110, 30), np.float32)
        wave = 0.6 + 0.4 * np.sin(YY * 0.25 + t * 14 + np.sin(XX * 0.2) * 2)
        img = base * wave[..., None]
    else:
        c1 = np.array((120, 30, 120), np.float32)
        c2 = np.array((20, 10, 60), np.float32)
        wave = 0.5 + 0.5 * np.sin(YY * 0.12 - t * 2 + np.sin(XX * 0.06 + t) * 1.5)
        img = c1 * wave[..., None] + c2 * (1 - wave[..., None])
        img[(YY.astype(int) + int(t * 30)) % 6 == 0] *= 0.6  # scanlines
    tm = text_mask("OCTANE", 2)
    ty, tx = (h - tm.shape[0]) // 2, (w - tm.shape[1]) // 2
    img[ty:ty + tm.shape[0], tx:tx + tm.shape[1]][tm] = (255, 255, 255) if mode != "fire" else (255, 240, 200)
    # LED grid look
    img[::2, :] *= 0.85
    img[:, ::2] *= 0.85
    return img


def render_stage(t, st):
    A = np.zeros((SH, SW, 3), np.float32)  # albedo
    E = np.zeros((SH, SW, 3), np.float32)  # emission
    YY = np.arange(SH)[:, None]
    A[:] = np.where((YY < 150)[..., None], np.array((22, 16, 36), np.float32), A)
    # truss
    A[18:24, :] = (70, 70, 84)
    for x in range(0, SW, 4):
        A[19:23, x + 1:x + 3] = (30, 30, 40)
    # speaker stacks
    for sx in (0, SW - 14):
        A[96:150, sx:sx + 14] = (26, 24, 32)
        for y in range(98, 148, 6):
            A[y:y + 4, sx + 2:sx + 12] = (14, 12, 18)
    # LED screen (emissive)
    x0, y0, x1, y1 = SCREEN
    A[y0 - 2:y1 + 2, x0 - 2:x1 + 2] = (40, 40, 52)
    E[y0:y1, x0:x1] = screen_content(t, st["screen_mode"]) * st["screen"]
    A[y0:y1, x0:x1] = 0
    # stage floor with reflection of the screen
    A[150:175, :] = (24, 22, 32)
    refl = E[y0:y1, :][::-1][:25:1] * 0.18
    E[150:150 + refl.shape[0], :] += refl[:, :, :] * np.linspace(1, 0, refl.shape[0])[:, None, None]
    # car on a riser
    A[CAR_GROUND + 1:CAR_GROUND + 4, CAR_X0 - 2:CAR_X0 + 72] = (40, 38, 52)
    cy0 = CAR_GROUND - wp.CAR_H + 1
    sub = A[cy0:cy0 + wp.CAR_H, CAR_X0:CAR_X0 + wp.CAR_BW]
    sub[CAR_MSK] = CAR_RGB[CAR_MSK]
    E[cy0 + 9:cy0 + 12, CAR_X0 + 60:CAR_X0 + 63] += np.array((255, 246, 214)) * st["car_lights"]
    # performer
    pose = st["pose"]
    prgb, pmsk, glint = performer(pose, t, st["sing"])
    pedge = outline_of(pmsk)
    px, py = st["perf_pos"]
    ox, oy = int(round(px)) - 11 - POX, int(round(py)) - 35 - POY
    ys, xs = np.nonzero(pmsk | pedge)
    ok = (ys + oy >= 0) & (ys + oy < SH) & (xs + ox >= 0) & (xs + ox < SW)
    ys, xs = ys[ok], xs[ok]
    A[ys + oy, xs + ox] = np.where(pedge[ys, xs][:, None], np.array((10, 8, 14)), prgb[ys, xs])
    E[ys + oy, xs + ox] = np.where(pedge[ys, xs][:, None], np.array(st["rim"], np.float32), 0)
    gy, gx = np.nonzero(glint)
    sparkle = 0.5 + 0.5 * math.sin(t * 9)
    for y, x in zip(gy, gx):
        put(E, x + ox, y + oy, (255, 230, 150), 0.6 * sparkle, add=True)
    # stage front LED strip
    for x in range(SW):
        c = (255, 60, 160) if ((x // 6 + int(t * 8)) % 2) else (80, 200, 255)
        E[174:176, x] = np.array(c) * st["strip"]
        A[174:176, x] = 0
    A[176:184, :] = (16, 14, 20)
    A[180, :] = (60, 60, 70)  # barricade rail

    # lighting
    level = st["level"]
    tint = np.array(st["tint"], np.float32)
    light = np.broadcast_to(tint * level, (SH, SW, 3)).copy()
    hz = haze_slice(t, SH, SW)
    vol, blight = beam_field(SH, SW, st["beams"], hz, 1.0)
    light += blight
    fire_light = np.zeros_like(light)
    if st["fire"] > 0:
        Yg, Xg = np.mgrid[0:SH, 0:SW].astype(np.float32)
        for fx in FIRE_X:
            d = ((Xg - fx) / 70) ** 2 + ((Yg - 140) / 90) ** 2
            fire_light += (np.clip(1 - d, 0, 1) * st["fire"])[..., None] * np.array((1.0, 0.55, 0.22), np.float32)
    light += fire_light + st["strobe"]
    light = np.minimum(light, 1.15)
    img = A * light + E + vol + hz[..., None] * np.array((40, 24, 70), np.float32) * st["haze"]
    if st["lasers"] > 0:
        angs = [math.sin(t * 1.3 + k) * 0.9 + (k - 2) * 0.28 for k in range(5)]
        lasers(img, [(20, 174), (160, 174)], angs, (90, 255, 140), st["lasers"], 260)
    if st["fire"] > 0:
        fire_parts_draw(img, t, st["fire"])
    # crowd
    bp = beat_phase(t)
    for x, y, s, ph, hands_r, has_phone in STAGE_CROWD:
        hands = hands_r if hands_r < st["hands"] else 0
        bounce = st["jump"] * abs(math.sin(math.pi * (bp + ph * 0.05))) * 1.6
        phone_a = st["phones"] * (0.6 + 0.4 * math.sin(t * 2 + ph)) if has_phone else 0
        draw_person(img, x, y, s, np.array(st["rim"]) * 0.8 + 30, hands, phone_a, bounce)
    confetti(img, t, st["confetti_t0"], SW, SH, st["slow"])
    return img


def fire_parts_draw(img, t, strength):
    for fx, ph, jit, sp in FIRE_PARTS:
        life = (t * 1.6 * sp + ph) % 1.0
        y = 174 - life * 78
        x = fx + jit * (1 + life * 3) + math.sin(t * 9 + ph * 20) * life * 2
        rad = 3.2 * (1 - life) + 0.8
        if life < 0.25:
            c = (255, 250, 210)
        elif life < 0.55:
            c = (255, 190, 70)
        elif life < 0.8:
            c = (255, 100, 40)
        else:
            c = (120, 50, 50)
        disc(img, x, y, rad, c, 0.85 * strength * (1 - life * 0.6))


def haze_slice(t, h, w):
    hz = HAZE
    oy = int(t * 6) % hz.shape[0]
    ox = int(t * 9) % hz.shape[1]
    rows = (np.arange(h) + oy) % hz.shape[0]
    cols = (np.arange(w) + ox) % hz.shape[1]
    return hz[rows][:, cols]


def render_crowd(t, st):
    img = np.zeros((CRH, CRW, 3), np.float32)
    YY = np.arange(CRH)[:, None]
    img[:] = np.where((YY < 92)[..., None], np.array((10, 8, 22), np.float32), np.array((14, 10, 24), np.float32))
    # arena roof lights
    for x in range(6, CRW, 16):
        disc(img, x, 10, 1.5, (255, 220, 180), 0.7, add=True)
    # stands with phone lights
    img[24:90, :] = (18, 14, 30)
    for y in range(28, 90, 7):
        img[y, :] = (26, 20, 40)
    for x, y, ph, b in STANDS:
        a = st["phones"] * (0.4 + 0.6 * max(0.0, math.sin(t * 1.5 + ph))) * (0.5 + 0.5 * b)
        put(img, x, y, (220, 230, 255) if b > 0.3 else (255, 220, 140), a, add=True)
    hz = haze_slice(t + 3, CRH, CRW)
    level = st["level"]
    beams = [(x, -6, math.sin(t * 0.9 + i) * 0.5 + (0.3 if i % 2 else -0.3), 0.09, c, 1.0)
             for i, (x, c) in enumerate(((20, (180, 120, 255)), (67, (255, 90, 170)), (115, (90, 200, 255))))]
    vol, blight = beam_field(CRH, CRW, beams if st["beams"] else [], hz, level)
    img += vol + hz[..., None] * np.array((30, 20, 60), np.float32) * st["haze"]
    if st["lasers"] > 0:
        angs = [math.sin(t * 1.1 + k) * 0.6 + (k - 2) * 0.22 for k in range(5)]
        lasers(img, [(-6, 236), (CRW + 6, 236)], angs, (90, 255, 140), st["lasers"], 300)
    bp = beat_phase(t * st["slow"])
    for x, y, s, ph, hands_r, has_phone in FLOOR_CROWD:
        hands = hands_r if hands_r < st["hands"] else 0
        bounce = st["jump"] * abs(math.sin(math.pi * (bp + ph * 0.05))) * 1.4
        phone_a = st["phones"] * (0.5 + 0.5 * math.sin(t * 2 + ph)) if has_phone else 0
        rim = np.array((170, 110, 230)) * (0.3 + 0.7 * level) + st["strobe"] * 120
        draw_person(img, x, y, s, rim, hands, phone_a, bounce)
    # performer from behind, over-the-shoulder
    prgb, pmsk, _ = performer(st["pose"], t, False, back=True)
    edge = outline_of(pmsk)
    k = 3
    big = np.repeat(np.repeat(pmsk, k, 0), k, 1)
    bige = np.repeat(np.repeat(edge, k, 0), k, 1)
    bigc = np.repeat(np.repeat(prgb, k, 0), k, 1)
    ox, oy = CRW // 2 - (11 + POX) * k - k // 2, 150 + int(st["perf_jump"])
    for (m, col) in ((bige, None), (big, None)):
        ys, xs = np.nonzero(m)
        ok = (ys + oy < CRH) & (ys + oy >= 0) & (xs + ox >= 0) & (xs + ox < CRW)
        ys, xs = ys[ok], xs[ok]
        if m is bige:
            img[ys + oy, xs + ox] = np.array(st["rim"], np.float32) * 1.1
        else:
            img[ys + oy, xs + ox] = bigc[ys, xs] * 0.35
    confetti(img, t, st["confetti_t0"], CRW, CRH, st["slow"])
    img *= 1 + st["strobe"] * 0.6
    return img


# --------------------------------------------------------------------- shot list

def base_state():
    return dict(level=1.0, tint=(0.75, 0.62, 1.0), beams=[], haze=1.0, screen=1.0, screen_mode="normal",
                strip=1.0, pose="mic", sing=True, perf_pos=(PX, PFEET), rim=(150, 100, 230), fire=0.0,
                strobe=0.0, lasers=0.0, hands=0.4, phones=0.5, jump=0.3, confetti_t0=999.0, slow=1.0,
                car_lights=1.0, perf_jump=0)


def stage_beams(t, cols=((200, 140, 255), (255, 90, 170), (90, 200, 255)), speed=1.0, width=0.07, st=1.0):
    out = []
    for i, x in enumerate(LAMPS):
        ang = math.sin(t * 0.9 * speed + i * 1.3) * 0.55 + (x - SW / 2) / SW * -0.4
        out.append((x, 24, ang, width, cols[i % len(cols)], st))
    return out


def shot(t):
    """Return (scene, state, camera (cx, cy, scale), flash)."""
    s = base_state()
    flash = 0.0
    if t < 3:
        s.update(level=0.12, tint=(0.5, 0.5, 1.0), screen=0.12, strip=0.2, phones=1.0, hands=0.55, jump=0.0,
                 rim=(70, 90, 200), sing=False, haze=0.8, car_lights=0.2)
        z = 9.0 + 1.0 * smooth(t / 3)
        return "stage", s, (SW / 2 + 4, 150, z), flash
    if t < 5:
        s.update(beams=stage_beams(t, speed=2.2), hands=0.7, phones=0.6, jump=0.8, pose="arms_up" if t < 3.7 else "hype")
        flash = 0.9 * max(0.0, 1 - (t - 3) / 0.35)
        sh = max(0.0, 1 - (t - 3) / 0.6) * 2.5
        return "stage", s, (SW / 2 + 4 + sh * math.sin(t * 70), 146 + sh * math.cos(t * 60), 9.6), flash
    if t < 9:
        u = smooth((t - 5) / 4)
        s.update(beams=stage_beams(t))
        return "stage", s, (62 + 56 * u, 146, 9.8), flash
    if t < 13:
        u = (t - 9) / 4
        s.update(beams=stage_beams(t, width=0.09))
        cx = PX + 0.6 * math.sin(t * 1.7)
        cy = PFEET - 27 + 0.4 * math.sin(t * 2.3)
        return "stage", s, (cx, cy, 38 + 6 * u), flash
    if t < 16:
        s.update(beams=True, hands=0.75, phones=1.0, jump=1.0, pose="mic", rim=(190, 120, 255))
        return "crowd", s, (CRW / 2, CRH / 2 - 2 + 0.6 * math.sin(t * 6), 8.0), flash
    if t < 18:
        u = (t - 16) / 2
        spot = [(PX - 4, 10, 0.02, 0.06, (255, 250, 235), 1.4)]
        s.update(level=0.04, beams=spot, screen=0.05, strip=0.15, pose="point", sing=False, phones=1.0,
                 hands=0.8, jump=0.0, haze=0.6, rim=(120, 110, 160), car_lights=0.1)
        return "stage", s, (PX - 8, PFEET - 20, 13 + 3 * smooth(u)), flash
    if t < 22:
        bp = beat_phase(t)
        strobe = 0.9 if (t * 8) % 1 < 0.35 else 0.0
        flash = 1.0 * max(0.0, 1 - (t - 18) / 0.3)
        shake = (2.2 if t < 18.5 else 1.0) * max(0.25, 1 - bp)
        jump_y = -abs(math.sin(math.pi * bp)) * 3
        s.update(beams=stage_beams(t, speed=3, cols=((255, 255, 255), (255, 120, 60), (255, 60, 120))),
                 fire=1.0, strobe=strobe, screen_mode="fire", hands=0.95, phones=0.3, jump=2.0,
                 pose="arms_up" if bp < 0.5 else "hype", perf_pos=(PX, PFEET + jump_y), rim=(255, 150, 90))
        if 20 <= t < 21:
            s.update(beams=True, lasers=0.9, rim=(255, 150, 90), perf_jump=jump_y * 2)
            return "crowd", s, (CRW / 2 + shake * math.sin(t * 50), CRH / 2 + shake * math.cos(t * 43), 8.0), flash
        if t >= 21:
            return "stage", s, (PX - 6 + shake * math.sin(t * 50), PFEET - 28 + shake * math.cos(t * 43), 12.5), flash
        return "stage", s, (SW / 2 + 4 + shake * math.sin(t * 50), 146 + shake * math.cos(t * 43), 9.6), flash
    if t < 26:
        u = (t - 22) / 4
        flash = 0.5 * max(0.0, 1 - (t - 22) / 0.25)
        s.update(beams=stage_beams(t, speed=0.6), lasers=0.7, perf_pos=(HOOD_X, HOOD_Y),
                 pose="hype" if (t % 2) < 1 else "mic", hands=0.85, jump=0.8, slow=0.5, rim=(200, 130, 255))
        return "stage", s, (HOOD_X + 4 + 6 * u, HOOD_Y - 26, 10.5 + 1.8 * smooth(u)), flash
    flash = 0.4 * max(0.0, 1 - (t - 26) / 0.25)
    s.update(beams=True, lasers=0.5, pose="arms_up", hands=0.9, phones=1.0, jump=0.8, confetti_t0=26.0,
             rim=(255, 200, 240))
    return "crowd", s, (CRW / 2, CRH / 2 + 4 - 6 * smooth((t - 26) / 4), 8.0 + 0.4 * smooth((t - 26) / 4)), flash


# --------------------------------------------------------------------- output

_XO = np.arange(OW, dtype=np.float32) - OW / 2
_YO = np.arange(OH, dtype=np.float32) - OH / 2
VIGNETTE = None


def camera(img, cx, cy, scale):
    h, w = img.shape[:2]
    ix = np.clip(np.floor(cx + _XO / scale), 0, w - 1).astype(np.int32)
    iy = np.clip(np.floor(cy + _YO / scale), 0, h - 1).astype(np.int32)
    return img[iy[:, None], ix[None, :]]


def overlay_text(out, t):
    """Title cards in screen space (8x pixels), with a glitch-in."""
    cards = []
    if 0.6 < t < 3.2:
        a = smooth((t - 0.6) / 0.3) * (1 - smooth((t - 2.9) / 0.3))
        cards.append(("SECONDHAND", 2, 52, a, t - 0.6))
    if t > 26.8:
        a = smooth((t - 26.8) / 0.5)
        cards.append(("DON TOLIVER", 1, 40, a, t - 26.8))
        cards.append(("SECONDHAND", 2, 52, a, t - 27.0))
    for txt, sc, y, a, age in cards:
        m = text_mask(txt, sc)
        hr = np.repeat(np.repeat(m, 8, 0), 8, 1)
        h, w = hr.shape
        x0 = (OW - w) // 2
        y0 = y * 8
        glitch = age < 0.5 and int(age * 30) % 3 != 0
        rs = np.random.default_rng(int(t * 60))
        for band in range(0, h, 16):
            off = int(rs.integers(-40, 40)) if glitch else 0
            seg = hr[band:band + 16]
            ys, xs = np.nonzero(seg)
            ys = ys + y0 + band
            if glitch:
                out[ys, np.clip(xs + x0 + off + 8, 0, OW - 1)] = out[ys, np.clip(xs + x0 + off + 8, 0, OW - 1)] * (1 - a) + np.array((255, 40, 120)) * a
                out[ys, np.clip(xs + x0 + off - 8, 0, OW - 1)] = out[ys, np.clip(xs + x0 + off - 8, 0, OW - 1)] * (1 - a) + np.array((40, 220, 255)) * a
            sx = np.clip(xs + x0 + off, 0, OW - 1)
            out[np.clip(ys + 8, 0, OH - 1), np.clip(sx + 8, 0, OW - 1)] *= (1 - 0.7 * a)  # drop shadow
            out[ys, sx] = out[ys, sx] * (1 - a) + 255 * a


def render(fi):
    t = fi / FPS
    scene, st, (cx, cy, z), flash = shot(t)
    if scene == "stage":
        img = render_stage(t, st)
    else:
        img = render_crowd(t, st)
    out = camera(np.clip(img, 0, 255), cx, cy, z)
    out = out.astype(np.float32)
    overlay_text(out, t)
    out *= VIGNETTE
    if flash > 0:
        out = out * (1 - flash) + 255 * flash
    grain = np.random.default_rng(fi // 3).normal(0, 2.5, (OH // 8, OW // 8, 1)).astype(np.float32)
    out += np.repeat(np.repeat(grain, 8, 0), 8, 1)
    fade = smooth(t / 0.4) * (1 - smooth((t - 28.6) / 1.4))
    out *= fade
    return np.clip(out, 0, 255).astype(np.uint8).tobytes()


def init_worker():
    global VIGNETTE
    init_assets()
    yy = (_YO / (OH / 2))[:, None]
    xx = (_XO / (OW / 2))[None, :]
    VIGNETTE = (1 - 0.35 * np.clip(xx ** 2 * 0.8 + yy ** 2 * 0.6, 0, 1))[..., None].astype(np.float32)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "secondhand_concert_30s.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", "16M", "-bufsize", "32M", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool(os.cpu_count(), initializer=init_worker) as pool:
        for buf in pool.imap(render, range(NFRAMES), chunksize=4):
            proc.stdin.write(buf)
    proc.stdin.close()
    proc.wait()
    print("wrote", out_path)


if __name__ == "__main__":
    main()
