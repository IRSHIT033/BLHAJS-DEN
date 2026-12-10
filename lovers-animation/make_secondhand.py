#!/usr/bin/env python3
"""Pixel-art late-night love scene, inspired by the mood of Don Toliver's
"Secondhand" (feat. Rema). No lyrics or audio included: add the song as
the post's sound in your app.

Story (30 s):
  0-6s   rainy night on a grassy hill above a neon city. She waits under a
         flickering streetlamp; a white car pulls up with its headlights on.
  6-12s  he steps out and walks to her as the rain stops.
 12-16s  they hold hands.
 16-22s  slow dance while music drifts from the car radio.
 22-30s  they sit on the hood watching the city; a shooting star; fade.

Usage:  python3 make_secondhand.py [output.mp4]
"""
import math
import os
import subprocess
import sys

import numpy as np

from make_lovers import (
    W, H, SCALE, FPS, DURATION, NFRAMES, FOOT, XX, YY, DITHER,
    smooth, put, rect, disk_mask, shade, draw_heart,
    H_FG, BLADE_H, TUFTS, FRONT_BLADES, FLOWERS, OUTLINE,
)
from make_delilah import make_char, place, shadow, draw_note, NOTE_COLS

rng = np.random.default_rng(23)

# timeline
CAR_T1 = 5.0
DOOR_T0, DOOR_T1 = 6.0, 7.0
WALK_T0, WALK_T1 = 7.2, 11.6
HOLD_T0 = 12.0
DANCE_T0 = 16.0
SIT_T = 22.0
STAR_T = 24.2

CAR_PARK = 40.0
CAR_GROUND = 120
A_MEET, B_MEET = 140.0, 156.0
LAMP_X = 178
NIGHT = 0.38  # how dark the meadow is

# --------------------------------------------------------------------- car

CAR_W, CAR_H = 48, 19
BODY = (232, 234, 240)  # white car
BODY_HI = (255, 255, 255)
BODY_D = (170, 174, 190)
PRIMER = (222, 224, 232)  # door panel
RUST = (196, 200, 212)  # small scuffs
GLASS = (30, 36, 58)  # tinted windows
GLASS_HI = (120, 150, 190)
CHROME = (180, 182, 196)
TIRE = (28, 24, 32)


def make_car(wheel_angle, door_open, headlights, dark):
    rgb = np.zeros((CAR_H, CAR_W, 3), float)
    msk = np.zeros((CAR_H, CAR_W), bool)

    def f(x0, y0, x1, y1, c):
        rgb[y0:y1 + 1, x0:x1 + 1] = shade(c, dark)
        msk[y0:y1 + 1, x0:x1 + 1] = True

    # cabin with sloped windows (car faces right)
    for r in range(2, 9):
        left = 15 - (r - 2)
        right = 31 + (r - 2)
        f(left, r, right, r, BODY)
    f(15, 2, 31, 2, BODY_HI)
    for r in range(3, 8):  # windows
        left = 16 - (r - 3)
        right = 30 + (r - 3)
        f(left, r, 22, r, GLASS)
        f(25, r, right, r, GLASS)
    f(23, 3, 24, 7, BODY)  # pillar
    f(27, 4, 28, 4, GLASS_HI)
    f(17, 4, 18, 4, GLASS_HI)
    # lower body
    f(2, 9, 45, 14, BODY)
    f(2, 9, 45, 9, BODY_HI)
    f(2, 14, 45, 14, BODY_D)
    f(22, 9, 31, 13, PRIMER)  # mismatched secondhand door
    f(22, 9, 22, 13, (150, 154, 170))
    f(31, 9, 31, 13, (150, 154, 170))
    f(3, 11, 44, 11, (200, 204, 216))  # side crease
    f(29, 11, 30, 11, CHROME)  # handle
    for rx, ry in ((6, 12), (7, 13), (39, 13), (40, 12), (13, 11)):
        f(rx, ry, rx, ry, RUST)
    f(0, 12, 3, 14, CHROME)  # bumpers
    f(44, 12, 47, 14, CHROME)
    f(2, 10, 2, 11, (255, 60, 70))  # tail light
    f(45, 10, 46, 11, (255, 236, 170) if headlights else (150, 140, 110))
    if door_open:
        f(23, 3, 31, 13, (16, 12, 24))  # dark doorway
    # wheels
    for wx in (11, 37):
        for y in range(12, 19):
            for x in range(wx - 4, wx + 5):
                if (x - wx) ** 2 + (y - 15) ** 2 <= 13:
                    f(x, y, x, y, TIRE)
        f(wx - 1, 14, wx + 1, 16, CHROME)
        hx = wx + round(1.6 * math.cos(wheel_angle))
        hy = 15 + round(1.6 * math.sin(wheel_angle))
        f(hx, hy, hx, hy, (80, 80, 90))
    # outline
    dil = msk.copy()
    dil[1:] |= msk[:-1]
    dil[:-1] |= msk[1:]
    dil[:, 1:] |= msk[:, :-1]
    dil[:, :-1] |= msk[:, 1:]
    rgb[dil & ~msk] = shade(OUTLINE, dark * 0.5)
    return np.dstack([rgb, dil.astype(float)])


def blit_rgba(img, spr, x, y):
    h, w = spr.shape[:2]
    x0, y0 = int(round(x)), int(round(y))
    sx0, sy0 = max(0, -x0), max(0, -y0)
    sx1, sy1 = min(w, W - x0), min(h, H - y0)
    if sx0 >= sx1 or sy0 >= sy1:
        return
    sub = spr[sy0:sy1, sx0:sx1]
    a = sub[..., 3:4]
    reg = img[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1]
    reg[:] = reg * (1 - a) + sub[..., :3] * a


def car_x(t):
    if t >= CAR_T1:
        return CAR_PARK
    u = max(0.0, t / CAR_T1)
    e = 1 - (1 - u) ** 2.2
    return -60 + (CAR_PARK + 60) * e


# --------------------------------------------------------------------- city

def build_skyline():
    layer = np.zeros((H, W, 3), float)
    mask = np.zeros((H, W), bool)
    lights = []
    for depth, col, hmin, hmax, wmin, wmax, p_lit in (
            (0, (66, 34, 92), 14, 40, 6, 14, 0.18),
            (1, (32, 20, 54), 6, 30, 7, 16, 0.32)):
        x = -3
        while x < W:
            w = int(rng.integers(wmin, wmax))
            top = 108 - int(rng.integers(hmin, hmax))
            x0, x1 = max(0, x), min(W, x + w)
            layer[top:108, x0:x1] = col
            mask[top:108, x0:x1] = True
            for wy in range(top + 2, 106, 3):
                for wx in range(x + 1, x + w - 1, 2):
                    if 0 <= wx < W and rng.random() < p_lit:
                        r = rng.random()
                        c = (255, 206, 120) if r < 0.6 else (255, 110, 190) if r < 0.8 else (110, 220, 255)
                        layer[wy, wx] = np.array(c) * (0.6 if depth == 0 else 1.0)
            if depth == 1 and rng.random() < 0.3:
                neon = (255, 80, 170) if rng.random() < 0.5 else (80, 230, 255)
                lights.append(("neon", x0, top, x1, neon))
            if rng.random() < 0.25 and top < 90:
                lights.append(("beacon", x + w // 2, top - 1, 0, None))
            x += w + int(rng.integers(0, 3))
    return layer, mask, lights


SKY_LAYER, SKY_MASK, SKY_LIGHTS = build_skyline()
STARS = [(int(rng.integers(0, W)), int(rng.integers(2, 64)), float(rng.random() * 6), float(rng.random()))
         for _ in range(80)]
CLOUDS = [(10, 18, 1.0, 36, 5), (110, 10, 0.6, 46, 6), (180, 30, 1.4, 28, 4), (60, 48, 0.8, 30, 3)]
TRAFFIC = [(float(rng.random() * W), float(rng.uniform(18, 34)), 1 if rng.random() < 0.5 else -1)
           for _ in range(14)]
RAIN = [(float(rng.random() * W), float(rng.random() * 150), float(rng.uniform(0.8, 1.2))) for _ in range(170)]
SPARKS = [(float(rng.random() * W), float(rng.uniform(80, 126)), float(rng.random() * 6), float(rng.uniform(0.5, 1)))
          for _ in range(16)]
SPARK_COLS = [(255, 120, 200), (120, 230, 255), (255, 230, 150)]

RADIO_NOTES = []
_t = DANCE_T0 - 0.5
while _t < SIT_T + 6:
    RADIO_NOTES.append((_t, int(rng.integers(0, 2)), [(255, 110, 190), (110, 220, 255), (255, 214, 140)][int(rng.integers(0, 3))],
                        float(rng.random() * 6)))
    _t += float(rng.uniform(0.6, 1.0))
HEARTS = []
_t = HOLD_T0 + 0.5
while _t < 28.5:
    HEARTS.append((_t, float(rng.normal(0, 4)), float(rng.random() * 6), float(rng.uniform(6, 9))))
    _t += float(rng.uniform(0.9, 1.6))


def lamp_on(t):
    for a, b in ((2.0, 2.15), (2.3, 2.4), (9.1, 9.25), (19.6, 19.7)):
        if a < t < b:
            return False
    return True


# --------------------------------------------------------------------- frame

def background(t):
    img = np.zeros((H, W, 3), float)
    top = np.array((12, 10, 34), float)
    bot = np.array((124, 46, 108), float)
    v = np.clip(YY / 106.0, 0, 1) ** 1.3
    q = np.clip(np.floor(v * 10 + DITHER) / 10, 0, 1)[..., None]
    img[:] = top * (1 - q) + bot * q

    clear = smooth((t - 8) / 6)  # stars come out as the rain clears
    for sx, sy, ph, b in STARS:
        tw = 0.55 + 0.45 * math.sin(t * 2.6 + ph)
        put(img, sx, sy, (255, 248, 230), (0.25 + 0.75 * clear) * tw * (0.4 + 0.6 * b))

    # moon with halo
    mx, my = 44, 28
    halo = disk_mask(mx, my, 19)
    img[halo] = img[halo] * 0.85 + np.array((200, 170, 220)) * 0.15
    img[disk_mask(mx, my, 10)] = (242, 234, 218)
    for cx, cy, r in ((40, 25, 2), (47, 31, 1.6), (48, 23, 1.2)):
        img[disk_mask(cx, cy, r)] = (220, 210, 200)

    # drifting dark clouds with moonlit rims, thinning when the rain stops
    cloud_a = 0.95 - 0.45 * clear
    for cx, cy, sp, w, h in CLOUDS:
        x = (cx + sp * t) % (W + 60) - 50
        m = (((XX - x - w / 2) / (w / 2)) ** 2 + ((YY - cy) / h) ** 2) <= 1
        img[m] = img[m] * (1 - cloud_a) + np.array((46, 30, 70)) * cloud_a
        rim = m & ~np.roll(m, 1, axis=0)
        img[rim] = img[rim] * (1 - cloud_a) + np.array((130, 104, 160)) * cloud_a

    # shooting star
    if STAR_T < t < STAR_T + 0.9:
        u = (t - STAR_T) / 0.9
        sx, sy = 210 - 120 * u, 10 + 34 * u
        for k in range(10):
            put(img, sx + k * 1.7, sy - k * 0.5, (255, 250, 220), (1 - k / 10) * (1 - smooth((u - 0.7) / 0.3)))

    # neon skyline + highway
    img[SKY_MASK] = SKY_LAYER[SKY_MASK]
    for kind, x, y, extra, c in SKY_LIGHTS:
        if kind == "neon":
            img[y, x:extra] = np.array(c) * (0.7 + 0.3 * math.sin(t * 5 + x))
        elif kind == "beacon" and int(t * 1.5 + x) % 2 == 0:
            put(img, x, y, (255, 70, 80))
    rect(img, 0, 106, W - 1, 107, (22, 14, 36))
    for x0, sp, dirn in TRAFFIC:
        x = (x0 + dirn * sp * t) % (W + 10) - 5
        y = 106 if dirn > 0 else 107
        c = (255, 240, 200) if dirn > 0 else (255, 60, 80)
        put(img, x, y, c)
        put(img, x - dirn, y, c, 0.5)
        put(img, x - 2 * dirn, y, c, 0.25)

    # grassy hill
    d = NIGHT
    fg = np.array(shade((58, 150, 112), d))
    fg2 = np.array(shade((44, 124, 100), d))
    fg3 = np.array(shade((32, 100, 88), d))
    m = YY >= H_FG[XX]
    gv = np.clip((YY - H_FG[XX]) / 26.0, 0, 1) * 2 + DITHER
    col = np.where((gv < 1.0)[..., None], fg, np.where((gv < 2.0)[..., None], fg2, fg3))
    img[m] = col[m]
    blade = shade((90, 190, 140), d)
    for x in range(W):
        h = BLADE_H[x]
        wind = math.sin(t * 1.6 - x * 0.12)
        for k in range(1, h + 1):
            off = round(wind * 0.9) if k == h and h >= 2 else 0
            put(img, x + off, H_FG[x] - k, blade)
    tuft = shade((30, 96, 80), d)
    for tx, ty in TUFTS:
        off = round(math.sin(t * 1.6 - tx * 0.12) * 0.8)
        put(img, tx, ty, tuft)
        put(img, tx - 1 + off, ty - 1, tuft)
        put(img, tx + 1 + off, ty - 1, tuft)
    for fx, fy, fc, ph in FLOWERS:
        if fy <= FOOT:
            draw_flower(img, t, fx, fy, fc, ph)
    return img


def draw_flower(img, t, fx, fy, fc, ph):
    d = NIGHT
    off = round(math.sin(t * 1.6 - fx * 0.12 + ph * 0.2) * 0.9)
    stem = shade((40, 110, 70), d)
    put(img, fx, fy, stem)
    put(img, fx, fy - 1, stem)
    c = shade(fc, d * 0.8)
    for ddx, ddy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
        put(img, fx + off + ddx, fy - 3 + ddy, c)
    put(img, fx + off, fy - 3, shade((255, 214, 80), d * 0.8))


def streetlamp(img, t):
    pole = (44, 36, 60)
    rect(img, LAMP_X, 72, LAMP_X + 1, FOOT, pole)
    rect(img, LAMP_X - 9, 72, LAMP_X + 1, 72, pole)
    rect(img, LAMP_X - 12, 73, LAMP_X - 6, 74, (60, 50, 80))
    on = lamp_on(t)
    rect(img, LAMP_X - 11, 75, LAMP_X - 7, 75, (255, 220, 150) if on else (90, 80, 70))
    rect(img, LAMP_X - 2, FOOT - 1, LAMP_X + 3, FOOT, (36, 30, 50))


def lamp_light(img, t):
    if not lamp_on(t):
        return
    cx = LAMP_X - 9
    dy = YY - 76
    m = (dy > 0) & (YY <= FOOT + 3) & (np.abs(XX - cx) <= dy * 0.42)
    a = (0.16 * (1 - np.clip(dy / 60.0, 0, 1)) + 0.04)[..., None]
    img[:] = np.where(m[..., None], img * (1 - a) + np.array((255, 210, 140)) * a, img)
    pool = (((XX - cx) / 16.0) ** 2 + ((YY - FOOT - 1) / 3.0) ** 2) <= 1
    img[pool] = img[pool] * 0.85 + np.array((255, 214, 150)) * 0.15


def headlight_beam(img, t, cx):
    if t > DOOR_T0 + 0.3:
        return
    a0 = 0.22 * (1 - smooth((t - DOOR_T0 + 0.2) / 0.5))
    hx, hy = cx + 47, CAR_GROUND - 8
    dx = XX - hx
    m = (dx > 0) & (dx < 80) & (np.abs(YY - (hy + dx * 0.1)) <= 1 + dx * 0.14)
    a = (a0 * (1 - np.clip(dx / 80.0, 0, 1)))[..., None]
    img[:] = np.where(m[..., None], img * (1 - a) + np.array((255, 240, 190)) * a, img)


def rain(img, t):
    inten = 1 - smooth((t - 7.5) / 3.5)
    if inten <= 0:
        return
    for x0, y0, sp in RAIN:
        y = (y0 + t * 150 * sp) % 150 - 10
        x = (x0 - (y0 + t * 150 * sp) * 0.25) % W
        for k in range(3):
            put(img, x + k * 0.25, y - k, (170, 190, 235), 0.45 * inten * (1 - k / 3))
    f = int(t * FPS)
    r = np.random.default_rng(f)
    for _ in range(int(18 * inten)):  # splashes
        x = int(r.integers(0, W))
        y = int(r.integers(H_FG[x], H))
        put(img, x - 1, y, (190, 210, 240), 0.5 * inten)
        put(img, x + 1, y, (190, 210, 240), 0.5 * inten)


def foreground(img, t):
    d = NIGHT
    front = shade((26, 84, 70), d)
    front_hi = shade((54, 130, 104), d)
    for fx, fh, ph in FRONT_BLADES:
        wind = math.sin(t * 1.6 - fx * 0.12 + ph * 0.1)
        for k in range(fh):
            u = k / fh
            put(img, fx + round(wind * 2.0 * u * u), H - 1 - k, front_hi if k == fh - 1 else front)
    for fx, fy, fc, ph in FLOWERS:
        if fy > FOOT:
            draw_flower(img, t, fx, fy, fc, ph)
    sa = smooth((t - 10) / 4)
    if sa > 0:  # glowing sparks drifting in the air
        for i, (fx, fy, ph, sp) in enumerate(SPARKS):
            x = (fx + math.sin(t * 0.5 * sp + ph) * 12 + t * 2) % W
            y = fy + math.sin(t * 0.8 * sp + ph * 2) * 5
            ga = sa * max(0.0, math.sin(t * 2 * sp + ph)) ** 2
            if ga > 0.02:
                c = SPARK_COLS[i % 3]
                put(img, x, y, c, ga)
                for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    put(img, x + ddx, y + ddy, c, ga * 0.3)


CD = 0.25  # character darkness at night
DON_SKIN = (128, 82, 58)
DON = dict(hair=(34, 24, 26), hair2=(58, 40, 40), shirt=(70, 68, 88), shirt2=(52, 50, 68),
           pants=(54, 54, 70), pants2=(42, 42, 56), shoes=(236, 236, 240), chain=(250, 206, 90))
HIM = dict(skin=DON_SKIN, pal=DON, locs=True)


def render(t):
    img = background(t)
    streetlamp(img, t)
    cx = car_x(t)
    moving = t < CAR_T1
    door = DOOR_T0 < t < DOOR_T1
    car_spr = make_car(-cx / 3.5, door, t < DOOR_T0 + 0.3, 0.12)

    if t < SIT_T:
        # car behind the lovers
        blit_rgba(img, car_spr, cx, CAR_GROUND - CAR_H + 1)
        headlight_beam(img, t, cx)

        # him
        if t >= DOOR_T0 + 0.35:
            if t < WALK_T0:
                ax, walking, phase = CAR_PARK + 26, False, 0.0
            elif t < WALK_T1:
                u = (t - WALK_T0) / (WALK_T1 - WALK_T0)
                e = u if u < 0.85 else 0.85 + (1 - (1 - (u - 0.85) / 0.15) ** 2) * 0.15
                ax, walking, phase = CAR_PARK + 26 + (A_MEET - CAR_PARK - 26) * e, u < 1, t * 2 * math.pi * 1.5
            else:
                ax, walking, phase = A_MEET, False, 0.0
        else:
            ax = None
        bx = B_MEET
        hold = HOLD_T0 <= t < DANCE_T0
        dance = t >= DANCE_T0
        sway = round(1.2 * math.sin((t - DANCE_T0) * math.pi / 2)) if dance else 0
        if dance:
            close = smooth((t - DANCE_T0) / 0.6)
            ax = A_MEET + 3 * close + sway
            bx = B_MEET - 3 * close + sway
        if ax is not None:
            shadow(img, ax)
        shadow(img, bx)
        lamp_light(img, t)
        if ax is not None:
            bob = 1 if walking and math.cos(2 * phase) > 0.3 else 0
            place(img, make_char("boy", **HIM, phase=phase, walking=walking, hold=hold, kiss=dance and t > DANCE_T0 + 0.6,
                                 blush=t > WALK_T1, closed=dance, dark=CD), ax, bob=bob)
        girl_closed = (t < CAR_T1 and (t % 3.0) > 2.7) or dance
        place(img, make_char("girl", hold=hold, kiss=dance and t > DANCE_T0 + 0.6, blush=t > DOOR_T1,
                             closed=girl_closed, dark=CD), bx, flip=True)
        rain(img, t)
    else:
        lamp_light(img, t)
        blit_rgba(img, car_spr, cx, CAR_GROUND - CAR_H + 1)
        hood = CAR_GROUND - CAR_H + 1 + 9
        place(img, make_char("girl", sit=True, kiss=True, blush=True, closed=(t % 5) < 3.5 and t < STAR_T,
                             dark=CD), cx + 29, foot=hood + 1)
        place(img, make_char("boy", **HIM, sit=True, blush=True, closed=(t % 4.5) > 3.6, dark=CD), cx + 40, foot=hood + 1)

    # music from the car radio
    if t > DANCE_T0 - 0.5:
        for t0, kind, col, ph in RADIO_NOTES:
            age = t - t0
            if 0 <= age < 3.4:
                a = smooth(age / 0.3) * (1 - smooth((age - 2.4) / 1.0))
                if t0 < SIT_T:  # from the open window while they dance
                    x = cx + 24 + age * 6 + math.sin(age * 2.4 + ph) * 3
                else:  # drifting up behind them on the hood
                    x = cx + 12 - age * 5 + math.sin(age * 2.4 + ph) * 3
                y = CAR_GROUND - 18 - age * 7
                draw_note(img, x, y, kind, col, a * 0.9)

    # a few soft hearts
    for t0, dx, ph, sp in HEARTS:
        age = t - t0
        if 0 <= age < 3.2:
            a = smooth(age / 0.4) * (1 - smooth((age - 2.0) / 1.2))
            base = (A_MEET + B_MEET) / 2 if t < SIT_T else cx + 35
            top = FOOT - 32 if t < SIT_T else CAR_GROUND - 34
            draw_heart(img, base + dx + math.sin(age * 2.5 + ph) * 3, top - age * sp, 1, a * 0.85)

    foreground(img, t)

    # slow dip to black between the dance and the hood scene
    dip = 1 - 0.85 * max(0.0, 1 - abs(t - SIT_T) / 0.45)
    fade = smooth(t / 1.0) * (1 - smooth((t - (DURATION - 1.8)) / 1.8)) * dip
    return np.clip(img * fade, 0, 255).astype(np.uint8)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "secondhand_30s.mp4")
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
