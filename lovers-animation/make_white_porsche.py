#!/usr/bin/env python3
"""Smooth pixel-art night drive: a white 911-style coupe cruising past a neon
city, inspired by the mood of Don Toliver's "Octane" era. No audio: add the
song in your app.

Smoothness: art is drawn on a 240x135 pixel grid, but every layer is
scrolled with sub-pixel precision in the 1920x1080 output (8x scale) and
rendered at 60 fps, so parallax and the car glide without stepping.

  0-4.5s   fade in, the car glides into frame and settles in the centre
  4.5-22s  cruising: parallax mountains, city, hills, streetlights sliding
           across the white paint, tail-light streaks
  22-26s   eases to a stop under a streetlight, brake lights glow
  26-30s   parked under the stars, a shooting star, slow fade

Usage:  python3 make_white_porsche.py [output.mp4]
"""
import math
import os
import subprocess
import sys
from multiprocessing import Pool

import numpy as np

W, H = 240, 135
S = 8  # upscale
OW, OH = W * S, H * S
FPS = 60
DURATION = 30.0
NFRAMES = int(FPS * DURATION)
V_CRUISE = 64.0  # low-res px per second

rng = np.random.default_rng(5)
YY, XX = np.mgrid[0:H, 0:W]
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def speed(t):
    return V_CRUISE * (1 - smooth((t - 22.0) / 4.0))


# scroll distance, integrated per frame
_dt = 1.0 / FPS
SCROLL = np.cumsum([0.0] + [speed(i * _dt) * _dt for i in range(NFRAMES)])


def car_screen_x(t):
    u = min(1.0, t / 4.5)
    e = 1 - (1 - u) ** 3
    return -75 + (86 + 75) * e


# --------------------------------------------------------------------- layers
# each layer: (rgba float32 array H x P x 4, y0, y1 rows used, parallax factor)

def new_layer(p):
    return np.zeros((H, p, 4), np.float32)


def fill(layer, ys, xs, c, a=1.0):
    layer[ys, xs, :3] = c
    layer[ys, xs, 3] = a


def periodic_profile(p, base, terms):
    x = np.arange(p)
    y = np.full(p, float(base))
    for amp, k, ph in terms:
        y += amp * np.sin(2 * np.pi * k * x / p + ph)
    return np.round(y).astype(int)


def make_clouds():
    p = 480
    L = new_layer(p)
    for cx, cy, w, h in ((40, 20, 60, 4), (170, 12, 80, 5), (300, 30, 50, 3), (400, 18, 70, 4)):
        for x in range(cx - w // 2, cx + w // 2):
            hh = h * math.sqrt(max(0.0, 1 - ((x - cx) / (w / 2)) ** 2))
            for y in range(int(cy - hh), int(cy + hh / 2) + 1):
                fill(L, y, x % p, (40, 30, 70), 0.9)
            fill(L, int(cy - hh), x % p, (104, 84, 150), 0.9)
    return L, 5, 40, 0.03


def make_mountains():
    p = 480
    L = new_layer(p)
    top = periodic_profile(p, 76, [(6, 2, 0.4), (4, 5, 1.7), (2, 11, 0.3)])
    for x in range(p):
        for y in range(top[x], 104):
            haze = (y - top[x]) / 30.0
            c = np.array((46, 34, 80)) * (1 - haze * 0.4) + np.array((90, 46, 100)) * haze * 0.4
            fill(L, y, x, c)
        fill(L, top[x], x, (78, 60, 120))
    return L, int(top.min()), 104, 0.04


def make_city():
    p = 480
    L = new_layer(p)
    x = 0
    while x < p:
        w = int(rng.integers(6, 16))
        top = int(rng.integers(62, 96))
        far = rng.random() < 0.4
        col = (44, 30, 70) if far else (22, 16, 40)
        for xx in range(x, x + w):
            fill(L, slice(top, 104), xx % p, col)
        for wy in range(top + 2, 102, 3):
            for wx in range(x + 1, x + w - 1, 2):
                if rng.random() < (0.2 if far else 0.36):
                    r = rng.random()
                    c = (255, 200, 120) if r < 0.6 else (255, 100, 190) if r < 0.8 else (110, 220, 255)
                    fill(L, wy, wx % p, np.array(c) * (0.55 if far else 1.0))
        if not far and rng.random() < 0.35:
            neon = (255, 80, 170) if rng.random() < 0.5 else (80, 230, 255)
            for xx in range(x, x + w):
                fill(L, top, xx % p, neon)
        if rng.random() < 0.2 and top < 80:
            fill(L, slice(top - 5, top), (x + w // 2) % p, col)
            fill(L, top - 6, (x + w // 2) % p, (255, 70, 80))
        x += w + int(rng.integers(0, 3))
    return L, 56, 104, 0.1


def make_hills():
    p = 480
    L = new_layer(p)
    top = periodic_profile(p, 100, [(3, 3, 0.2), (2, 7, 1.1), (1, 13, 2.0)])
    for x in range(p):
        for y in range(top[x], 111):
            c = (30, 74, 66) if (y - top[x]) / 10 + BAYER[y % 4, x % 4] * 0.6 < 0.7 else (22, 58, 54)
            fill(L, y, x, c)
        fill(L, top[x], x, (52, 112, 92))
        if rng.random() < 0.5:
            fill(L, top[x] - 1, x, (40, 96, 80))
    for tx in rng.choice(p, 9, replace=False):  # round tree silhouettes
        ty = top[tx] - 5
        for y in range(ty - 5, ty + 5):
            for x in range(tx - 5, tx + 6):
                if (x - tx) ** 2 + (y - ty) ** 2 * 1.3 <= 22:
                    fill(L, y, x % p, (16, 42, 42))
        fill(L, slice(ty + 3, top[tx] + 1), tx % p, (26, 22, 30))
    return L, int(top.min()) - 11, 111, 0.3


LAMP_PERIOD = 120
LAMP_XS = (30,)


def make_road():
    p = LAMP_PERIOD
    L = new_layer(p)
    for x in range(p):
        fill(L, 110, x, (70, 64, 92))
        for y in range(111, 127):
            c = (36, 34, 48) if BAYER[y % 4, x % 4] < 0.85 else (44, 42, 58)
            fill(L, y, x, c)
        fill(L, 127, x, (78, 74, 100))
        for y in range(128, H):
            fill(L, y, x, (18, 40, 40) if (x + y) % 5 else (24, 52, 48))
        if (x % 24) < 12:
            fill(L, 117, x, (214, 210, 190))
    for lx in LAMP_XS:
        # warm pool of light on the asphalt
        for y in range(111, 127):
            for x in range(lx - 14, lx + 30):
                d = ((x - (lx + 8)) / 22.0) ** 2 + ((y - 114) / 9.0) ** 2
                if d < 1:
                    base = L[y, x % p, :3]
                    L[y, x % p, :3] = base * (1 - 0.35 * (1 - d)) + np.array((255, 200, 140)) * 0.35 * (1 - d)
        # pole, arm, lamp
        fill(L, slice(56, 111), lx % p, (50, 46, 66))
        fill(L, slice(56, 111), (lx + 1) % p, (36, 32, 50))
        for x in range(lx, lx + 11):
            fill(L, 56, x % p, (50, 46, 66))
        for x in range(lx + 6, lx + 13):
            fill(L, 57, x % p, (64, 58, 84))
        for x in range(lx + 7, lx + 12):
            fill(L, 58, x % p, (255, 228, 170))
        # soft light cone (semi-transparent)
        for y in range(59, 111):
            half = (y - 58) * 0.36
            for x in range(int(lx + 9.5 - half), int(lx + 9.5 + half) + 1):
                if L[y, x % p, 3] < 1:
                    a = 0.13 * (1 - (y - 59) / 60)
                    L[y, x % p, :3] = (255, 214, 150)
                    L[y, x % p, 3] = a
    return L, 55, H, 1.0


def make_foreground():
    p = 256
    L = new_layer(p)
    x = 0
    while x < p:
        h = int(rng.integers(3, 9)) if rng.random() < 0.85 else int(rng.integers(12, 18))
        lean = rng.uniform(-0.25, 0.25)
        for k in range(h):
            fill(L, H - 1 - k, int(x + lean * k) % p, (8, 18, 20))
        x += int(rng.integers(2, 7))
    return L, H - 18, H, 1.6


LAYERS = None


def init_layers():
    global LAYERS
    LAYERS = [make_clouds(), make_mountains(), make_city(), make_hills(), make_road(), make_foreground()]


# --------------------------------------------------------------------- sky

def make_sky_hr():
    top = np.array((8, 8, 26), np.float32)
    bot = np.array((96, 40, 100), np.float32)
    v = np.clip(YY / 100.0, 0, 1) ** 1.2
    q = np.clip(np.floor(v * 12 + BAYER[YY % 4, XX % 4]) / 12, 0, 1)[..., None]
    sky = top * (1 - q) + bot * q
    # moon
    mx, my = 188, 24
    halo = (XX - mx) ** 2 + (YY - my) ** 2 <= 18 ** 2
    sky[halo] = sky[halo] * 0.85 + np.array((190, 170, 220)) * 0.15
    moon = (XX - mx) ** 2 + (YY - my) ** 2 <= 9 ** 2
    sky[moon] = (240, 234, 222)
    for cx, cy, r in ((185, 21, 2), (191, 27, 1.5), (192, 20, 1.2)):
        sky[(XX - cx) ** 2 + (YY - cy) ** 2 <= r * r] = (218, 210, 204)
    return sky.astype(np.float32)


SKY_LR = None
STARS = [(int(rng.integers(0, W)), int(rng.integers(2, 60)), float(rng.random() * 6), float(rng.random()))
         for _ in range(90)]


# --------------------------------------------------------------------- car

CAR_BW, CAR_H = 70, 24
TRAIL, BEAM = 44, 74
SPR_W = TRAIL + CAR_BW + BEAM
WHEELS = (14, 54)


def roof_y(x):
    """911-style profile: long fastback curve, steep screen, low hood,
    raised front fenders around the headlights."""
    if x <= 33:
        u = (33 - x) / 31.0
        return 4 + 9.2 * u ** 1.8
    if x < 43:
        return 4 + 5.6 * ((x - 33) / 10) ** 1.2
    y = 9.6 + 1.4 * ((x - 43) / 24)
    bump = max(0.0, 1 - abs(x - 59) / 5.5)  # fender + headlight bulge
    y -= 1.6 * bump ** 0.7
    if x > 64:
        y += (x - 64) * 0.7  # rounded nose
    return y


def build_car_base():
    rgb = np.zeros((CAR_H, CAR_BW, 3), np.float32)
    msk = np.zeros((CAR_H, CAR_BW), bool)
    body = np.zeros((CAR_H, CAR_BW), bool)
    glass = np.zeros((CAR_H, CAR_BW), bool)

    def f(x, y, c, part=None):
        if 0 <= x < CAR_BW and 0 <= y < CAR_H:
            rgb[y, x] = c
            msk[y, x] = True
            if part is body:
                body[y, x] = True

    for x in range(2, 68):
        top = int(round(roof_y(x)))
        bottom = 17 if x in (2, 3, 66, 67) else 18
        for y in range(top, bottom + 1):
            if y <= 10:
                c = (244, 246, 252)
            elif y <= 14:
                c = (230, 233, 242)
            elif y <= 16:
                c = (204, 210, 224)
            else:
                c = (150, 156, 176)
            f(x, y, c, body)
        f(x, top, (255, 255, 255), body)
        f(x, 10, (216, 220, 232), body)  # beltline
    # wheel arches
    for wx in WHEELS:
        for y in range(10, CAR_H):
            for x in range(wx - 8, wx + 9):
                if 0 <= x < CAR_BW and (x - wx) ** 2 + (y - 18) ** 2 <= 6.3 ** 2:
                    rgb[y, x] = 0
                    msk[y, x] = False
                    body[y, x] = False
        for x in range(wx - 7, wx + 8):  # arch lip
            for y in range(10, 19):
                d = math.hypot(x - wx, y - 18)
                if 6.3 < d <= 7.2 and msk[y, x]:
                    rgb[y, x] = (188, 194, 210)
    # ducktail lip
    for x in range(3, 8):
        f(x, int(round(roof_y(x))) - 1, (236, 238, 246), body)
    # windows (side glass follows the fastback curve)
    for x in range(12, 43):
        top = int(math.ceil(roof_y(x))) + 1
        for y in range(top, 10):
            if x < 20 and (x - 12) < (9 - y) * 1.3:
                continue
            rgb[y, x] = (24, 28, 46)
            glass[y, x] = True
            body[y, x] = False
    for y in range(4, 10):  # B-pillar
        rgb[y, 29] = (30, 30, 40)
        glass[y, 29] = False
    for x, y in ((22, 6), (23, 6), (24, 7), (37, 6), (38, 7), (39, 8)):  # glass glints
        rgb[y, x] = (90, 102, 140)
    # driver: head with locs behind tinted glass
    for x, y in ((34, 6), (35, 6), (34, 7), (35, 7), (36, 7), (34, 8), (35, 8)):
        rgb[y, x] = rgb[y, x] * 0.45 + np.array((110, 72, 52)) * 0.55
    for x, y in ((32, 6), (33, 6), (32, 7), (33, 7), (32, 8), (33, 8), (32, 9), (33, 9), (34, 5), (35, 5)):
        rgb[y, x] = rgb[y, x] * 0.4 + np.array((14, 10, 14)) * 0.6
    # details
    for y in range(10, 18):
        rgb[y, 29] = (184, 190, 206)
        rgb[y, 44] = (184, 190, 206)
    rgb[11, 40:42] = (160, 166, 184)  # handle
    f(43, 8, (232, 234, 242))
    f(44, 8, (232, 234, 242))
    f(43, 9, (190, 196, 210))
    for x in (5, 7, 9):  # engine-lid grille
        rgb[int(math.ceil(roof_y(x))) + 1, x] = (176, 182, 198)
    rgb[9:12, 60:63] = (255, 246, 214)  # round headlight
    rgb[10, 61] = (255, 255, 240)
    rgb[14, 66:68] = (255, 170, 60)  # indicator
    tail = [(2, 13), (3, 13), (2, 14), (3, 14), (4, 13)]
    for x, y in tail:
        rgb[y, x] = (220, 36, 50)
    rgb[17, 6:66] = np.where(msk[17, 6:66, None], (128, 134, 154), rgb[17, 6:66])
    return rgb, msk, body, glass, tail


CAR = None


def wheel_pixels(angle):
    pts = []
    for y in range(12, CAR_H):
        for x in range(-6, 7):
            d = math.hypot(x, y - 18)
            if d > 5.3:
                continue
            if d > 3.6:
                c = (20, 20, 26)
            elif d <= 1.1:
                c = (96, 100, 116)
            else:
                a = math.atan2(y - 18, x) - angle
                spoke = min(abs(((a * 5 / (2 * math.pi)) % 1) - 0.5), 0.5)
                c = (222, 226, 236) if spoke > 0.33 else (140, 146, 162)
                if d > 3.0:
                    c = (186, 190, 204)
            pts.append((x, y, c))
    return pts


def car_sprite(t, scroll, screen_x):
    rgb0, msk0, body, glass, tail = CAR
    v = speed(t)
    spr = np.zeros((CAR_H, SPR_W, 4), np.float32)
    rgb = rgb0.copy()
    msk = msk0.copy()
    # wheels
    ang = scroll / 5.0
    for wx in WHEELS:
        for x, y, c in wheel_pixels(ang):
            rgb[y, wx + x] = c
            msk[y, wx + x] = True
    # streetlight reflections sliding over the white paint
    cols = np.arange(CAR_BW)
    refl = np.zeros(CAR_BW, np.float32)
    for k in range(-2, 4):
        lamp_screen = LAMP_XS[0] + 9 + k * LAMP_PERIOD - (scroll % LAMP_PERIOD)
        rel = lamp_screen - screen_x
        refl += np.exp(-((cols - rel) / 6.0) ** 2)
    refl = np.clip(refl, 0, 1)
    rows = np.arange(CAR_H)[:, None]
    weight = np.clip(1 - (rows - 3) / 12.0, 0, 1)  # strongest on roof and shoulders
    glow = (refl[None, :] * weight)[..., None]
    rgb = np.where(body[..., None], rgb * (1 - 0.25 * glow) + np.array((255, 226, 180)) * 0.25 * glow, rgb)
    rgb = np.where(glass[..., None], rgb + np.array((120, 110, 100)) * 0.5 * glow, rgb)
    # brake lights
    brake = smooth((t - 21.6) / 0.6)
    for x, y in tail:
        rgb[y, x] = np.array((220, 36, 50)) * (1 - brake) + np.array((255, 90, 100)) * brake

    # outline
    dil = msk.copy()
    dil[1:] |= msk[:-1]
    dil[:-1] |= msk[1:]
    dil[:, 1:] |= msk[:, :-1]
    dil[:, :-1] |= msk[:, 1:]
    rgb[dil & ~msk] = (14, 12, 22)

    # ground shadow
    for x in range(2, 68):
        for y in (22, 23):
            spr[y, TRAIL + x] = (0, 0, 0, 0.45 if y == 23 else 0.25)
    # headlight beam
    for dx in range(1, BEAM):
        cy = 10.5 + dx * 0.14
        half = 0.8 + dx * 0.13
        a = 0.2 * (1 - dx / BEAM)
        for y in range(int(cy - half), int(cy + half) + 1):
            if 0 <= y < CAR_H:
                spr[y, TRAIL + 67 + dx - 1] = (255, 244, 212, a)
    # tail-light streaks while moving
    trail_len = int(TRAIL * v / V_CRUISE)
    for dx in range(1, trail_len):
        a = (0.5 + 0.3 * brake) * (1 - dx / max(1, trail_len)) ** 1.5
        for y in (13, 14):
            spr[y, TRAIL + 2 - dx] = (255, 50, 70, a)
    # brake glow
    if brake > 0:
        for y in range(9, 17):
            for x in range(-6, 4):
                d = math.hypot(x / 6.0, (y - 12.5) / 3.5)
                if d < 1 and x < 2:
                    a = 0.25 * brake * (1 - d)
                    spr[y, TRAIL + x] = (255, 60, 80, max(a, spr[y, TRAIL + x, 3]))
    m = dil
    spr[:, TRAIL:TRAIL + CAR_BW][m] = np.dstack([rgb, np.ones((CAR_H, CAR_BW), np.float32)])[m]
    return spr


# --------------------------------------------------------------------- compositing

def paste_layer(canvas, layer, y0, y1, offset):
    p = layer.shape[1]
    off_hr = int(round(offset * S)) % (p * S)
    start, sub = divmod(off_hr, S)
    idx = np.arange(start, start + W + 1) % p
    sl = layer[y0:y1, idx]
    hr = sl.repeat(S, 0).repeat(S, 1)[:, sub:sub + OW]
    a = hr[..., 3:4]
    region = canvas[y0 * S:y1 * S]
    region *= (1 - a)
    region += hr[..., :3] * a


def paste_sprite(canvas, spr, x_hr, y_hr):
    hr = spr.repeat(S, 0).repeat(S, 1)
    h, w = hr.shape[:2]
    x0, y0 = int(x_hr), int(y_hr)
    sx0, sy0 = max(0, -x0), max(0, -y0)
    sx1, sy1 = min(w, OW - x0), min(h, OH - y0)
    if sx0 >= sx1 or sy0 >= sy1:
        return
    sub = hr[sy0:sy1, sx0:sx1]
    a = sub[..., 3:4]
    reg = canvas[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1]
    reg *= (1 - a)
    reg += sub[..., :3] * a


def draw_line_hr(canvas, x0, y0, x1, y1, col, a0, width):
    n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    for i in range(n):
        u = i / max(1, n - 1)
        x = int(x0 + (x1 - x0) * u)
        y = int(y0 + (y1 - y0) * u)
        a = a0 * (1 - u)
        if 0 <= x < OW - width and 0 <= y < OH - width:
            reg = canvas[y:y + width, x:x + width]
            reg *= (1 - a)
            reg += np.array(col, np.float32) * a


def render(fi):
    t = fi / FPS
    scroll = SCROLL[fi]
    sky = SKY_LR.copy()
    for sx, sy, ph, b in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.2 + ph)
        a = tw * (0.35 + 0.65 * b)
        sky[sy, sx] = sky[sy, sx] * (1 - a) + np.array((255, 248, 230)) * a
    canvas = sky.repeat(S, 0).repeat(S, 1)

    for layer, y0, y1, factor in LAYERS[:-1]:
        drift = 1.5 * t if factor == 0.03 else 0.0
        paste_layer(canvas, layer, y0, y1, scroll * factor + drift)

    # shooting star once parked
    if 26.6 < t < 27.6:
        u = (t - 26.6) / 1.0
        hx, hy = (150 - 110 * u) * S, (8 + 30 * u) * S
        a = 1 - smooth((u - 0.6) / 0.4)
        draw_line_hr(canvas, hx, hy, hx + 90, hy - 26, (255, 250, 225), a, 6)

    cx = car_screen_x(t)
    bob = 1.5 * math.sin(t * 9.0) * (speed(t) / V_CRUISE) + 0.6 * math.sin(t * 3.1)
    spr = car_sprite(t, scroll, cx)
    paste_sprite(canvas, spr, round((cx - TRAIL) * S), round((123 - (CAR_H - 1)) * S + bob))

    layer, y0, y1, factor = LAYERS[-1]
    paste_layer(canvas, layer, y0, y1, scroll * factor)

    fade = smooth(t / 1.5) * (1 - smooth((t - 28.0) / 2.0))
    canvas *= fade
    return np.clip(canvas, 0, 255).astype(np.uint8).tobytes()


def init_worker():
    global SKY_LR, CAR
    init_layers()
    SKY_LR = make_sky_hr()
    CAR = build_car_base()


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "white_porsche_30s.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-tune", "animation",
           "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool(os.cpu_count(), initializer=init_worker) as pool:
        for buf in pool.imap(render, range(NFRAMES), chunksize=6):
            proc.stdin.write(buf)
    proc.stdin.close()
    proc.wait()
    print("wrote", out_path)


if __name__ == "__main__":
    main()
