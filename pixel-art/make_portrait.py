"""Generate a pixel-art portrait: man with long box braids in a white puffer jacket.
Run: python3 make_portrait.py  ->  writes portrait.png (64x64 art, scaled 10x) next to this script.
"""
from pathlib import Path
from PIL import Image

N = 64
SCALE = 10
P = {
    "bg1": (92, 76, 140), "bg2": (112, 96, 168), "bg3": (138, 122, 196), "sun": (246, 196, 120),
    "out": (24, 16, 20),
    "hair": (30, 20, 16), "hair2": (58, 40, 30), "bead": (214, 170, 70),
    "skin": (104, 64, 40), "skin_d": (78, 46, 28), "skin_l": (132, 86, 56),
    "eye_w": (236, 228, 220), "pupil": (20, 12, 10), "lip": (70, 36, 30), "brow": (26, 16, 12),
    "w": (246, 246, 244), "g": (214, 218, 226), "d": (168, 174, 188), "zip": (120, 126, 140),
}
grid = [[None] * N for _ in range(N)]

def put(x, y, c):
    if 0 <= x < N and 0 <= y < N:
        grid[y][x] = c

def in_ellipse(x, y, cx, cy, rx, ry):
    return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0

def braid(x0, y0, length, sway=0):
    """2px-wide braid with a twisted texture and a gold bead at the end."""
    for i in range(length):
        y = y0 + i
        x = x0 + (sway if i > length // 2 else 0)
        for dx in range(2):
            put(x + dx, y, "hair2" if (i + dx) % 3 == 0 else "hair")
    put(x0 + sway, y0 + length, "bead"); put(x0 + sway + 1, y0 + length, "bead")

# 1. back braids (behind everything)
for i, x in enumerate(range(19, 45, 3)):
    braid(x, 20, 30 + (i % 2) * 2)

# 2. puffer jacket
for y in range(42, N):
    for x in range(N):
        half = 14 + min((y - 42) * 2, 10)      # widens into shoulders
        if abs(x - 32 + 0.5) <= half and in_ellipse(x, y, 31.5, 66, 25, 23):
            row = (y - 42) % 6
            c = "d" if row == 0 else ("g" if row in (1, 5) else "w")
            if x < 32 - half + 3 or x > 32 + half - 4:   # side shading
                c = "g" if c == "w" else "d"
            put(x, y, c)
# arm seams
for y in range(50, N):
    put(13, y, "d"); put(50, y, "d")
# high puffy collar
for y in range(40, 47):
    for x in range(22, 42):
        if in_ellipse(x, y, 31.5, 43, 11.5, 4.2):
            put(x, y, "d" if y >= 46 else ("g" if y >= 44 else "w"))
# zipper down the middle
for y in range(44, N):
    put(31, y, "zip")
    if y % 2: put(32, y, "d")
put(31, 47, "eye_w"); put(32, 47, "zip")   # zipper pull

# 3. neck
for y in range(35, 42):
    for x in range(28, 36):
        put(x, y, "skin_d" if x > 33 or y < 37 else "skin")

# 4. head + ears
cx, cy, rx, ry = 31.5, 25, 9.6, 11.6
for y in range(N):
    for x in range(N):
        if in_ellipse(x, y, cx, cy, rx, ry):
            c = "skin"
            if x >= cx + rx * 0.55 or y >= cy + ry * 0.75:
                c = "skin_d"
            elif x <= cx - rx * 0.55 and y < cy + 4:
                c = "skin_l"
            put(x, y, c)
for y in range(25, 30):
    put(21, y, "skin"); put(42, y, "skin_d")
put(21, 27, "skin_d"); put(42, 27, "out")

# 5. cornrows on top of head (braids running back from hairline)
for y in range(N):
    for x in range(N):
        if in_ellipse(x, y, cx, cy - 1, rx + 1, ry) and y <= 18 - (1 if abs(x - cx) < 4 else 0) + (abs(x - cx) > 7) * 2:
            put(x, y, "hair2" if (x % 3 == 0 or (x + y) % 4 == 0) else "hair")

# 6. front braids draped over the shoulders
for x, sway in ((20, -1), (23, -1), (40, 1), (43, 1)):
    braid(x, 20 if x in (20, 43) else 18, 26, sway)

# 7. face
for x in (26, 27, 28): put(x, 23, "brow")
for x in (35, 36, 37): put(x, 23, "brow")
put(27, 26, "eye_w"); put(28, 26, "pupil")
put(35, 26, "pupil"); put(36, 26, "eye_w")
put(31, 29, "skin_d"); put(31, 30, "skin_d"); put(30, 31, "skin_d"); put(33, 31, "skin_d"); put(32, 31, "skin_d")
for x in range(29, 35): put(x, 33, "lip")
put(30, 34, "skin_d"); put(31, 34, "lip"); put(32, 34, "lip"); put(33, 34, "skin_d")
# light chin stubble
for x in (29, 30, 33, 34): put(x, 35, "skin_d")

# 8. background + outline
img = Image.new("RGB", (N, N))
for y in range(N):
    for x in range(N):
        c = grid[y][x]
        if c is None:
            near = any(0 <= x + dx < N and 0 <= y + dy < N and grid[y + dy][x + dx] is not None
                       and grid[y + dy][x + dx] != "out"
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if near:
                rgb = P["out"]
            elif in_ellipse(x, y, 32, 24, 22, 22):
                rgb = P["bg3"] if (x + y) % 2 else P["bg2"]
            else:
                rgb = P["bg1"]
        else:
            rgb = P[c]
        img.putpixel((x, y), rgb)

out = Path(__file__).with_name("portrait.png")
img.resize((N * SCALE, N * SCALE), Image.NEAREST).save(out)
print("wrote", out)
