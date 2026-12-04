"""
Map 3 "Logging valley" (winter): the land and layout as data, shared by the design
sheet and the Blender renders (and later the C# GroundShape port).

Coordinates: x east, z north, metres, y up. Ally base south, enemy north.
A wide glacial valley runs north-south between the bases. The floor carries a frozen
river and the sawmill; forested slopes climb to a ridge on each side. The west ridge
was clear-cut (open, stumps, log landings); the east ridge holds a small dammed lake.
The map is point-symmetric (rotate 180 degrees about the centre).
"""
import math
import random
import numpy as np

HALF = 600.0
BASE_Z = 520.0
FLOOR_W = 140.0          # half width of the flat valley floor
RIDGE_X = 390.0          # ridge crest distance from the valley axis
RIDGE_H = 62.0           # ridge height above the floor
OUTER_H = 40.0           # land beyond the ridge falls back to this
LAKE = (330.0, 0.0, 70.0, 95.0)     # east-ridge lake: centre x, z, radii
LAKE_Y = 34.0            # ice level of the lake
DAM_Z = (-95.0, -60.0)   # (unused here: dam spans the lake outlet on its west lip)
SAWMILL = (0.0, 0.0)
CAMP = (-330.0, 0.0)     # logging camp / log landing on the west ridge (clear-cut)
RIVER_W = 16.0           # half width of the river channel
RIVER_DEPTH = 3.0
ROAD_W = 12.0

ZONES = [(CAMP[0], CAMP[1], "A  LOG LANDING"), (SAWMILL[0], SAWMILL[1], "B  SAWMILL"), (LAKE[0] - 60.0, 0.0, "C  DAM")]


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


_PERM = np.random.default_rng(4321).permutation(256)
_PERM = np.concatenate([_PERM, _PERM])
_GRAD = np.array([[np.cos(a), np.sin(a)] for a in np.arange(16) * (2 * np.pi / 16)])


def _perlin(x, y):
    xi = np.floor(x).astype(np.int64)
    yi = np.floor(y).astype(np.int64)
    xf, yf = x - xi, y - yi
    xi &= 255
    yi &= 255
    u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
    v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)

    def g(ix, iy, dx, dy):
        h = _PERM[_PERM[ix] + iy] & 15
        return _GRAD[h, 0] * dx + _GRAD[h, 1] * dy
    a = g(xi, yi, xf, yf) + u * (g(xi + 1, yi, xf - 1, yf) - g(xi, yi, xf, yf))
    b = g(xi, yi + 1, xf, yf - 1) + u * (g(xi + 1, yi + 1, xf - 1, yf - 1) - g(xi, yi + 1, xf, yf - 1))
    return (a + v * (b - a)) * 1.41


def noise(x, z, f, seed, octaves=4):
    n, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        n = n + amp * _perlin(x * f + seed * 17.31 + o * 31.7, z * f - seed * 9.73 - o * 17.3)
        tot += amp
        amp *= 0.5
        f *= 2.03
    return n / tot * 1.6


def river_x(z):
    """Frozen river meandering down the valley floor."""
    z = np.asarray(z, float)
    # near each base the river swings to the side so the bases sit on dry ground (odd function: fair map)
    swing = -135.0 * np.sign(z) * smooth(300.0, 470.0, np.abs(z))
    return 38.0 * np.sin(z / 170.0) + 12.0 * np.sin(z / 61.0) + swing


def valley(X, Z):
    """Base land: flat floor, slopes up to a ridge on each side, outer land beyond."""
    ax = np.abs(X)
    up = smooth(FLOOR_W, RIDGE_X, ax)
    slope = RIDGE_H * (up ** 1.25)
    beyond = smooth(RIDGE_X, RIDGE_X + 120, ax)
    H = slope * (1 - beyond) + (RIDGE_H * (1 - beyond) + OUTER_H * beyond) * beyond
    # spurs and gullies down the slopes so the sides are not one smooth trough
    H = H + up * (1 - up) * 4 * 9.0 * noise(X, Z, 0.006, 2.1)
    # bases: valley ends rise gently to terraces
    H = H + smooth(400, 560, np.abs(Z)) * 6.0 * (1 - up)
    return H


def ground(X, Z):
    X = np.asarray(X, float)
    Z = np.asarray(Z, float)
    H = valley(X, Z)
    # river channel cut into the floor
    d = np.abs(X - river_x(Z))
    H = H - RIVER_DEPTH * (1 - smooth(RIVER_W - 4, RIVER_W + 3, d))
    # east-ridge lake basin (and its point-symmetric twin on the west is the camp's open flat)
    for sx in (1,):
        cx, cz, rx, rz = LAKE
        q = ((X - cx * sx) / rx) ** 2 + ((Z - cz) / rz) ** 2
        H = np.where(q < 1.6, H * smooth(0.6, 1.6, q) + (LAKE_Y - 4) * (1 - smooth(0.6, 1.6, q)), H)
    # west-ridge log landing: levelled clear-cut terrace
    q = ((X - CAMP[0]) / 85.0) ** 2 + ((Z - CAMP[1]) / 110.0) ** 2
    H = H * smooth(0.5, 1.4, q) + 40.0 * (1 - smooth(0.5, 1.4, q))
    # small roughness everywhere
    H = H + 0.8 * noise(X, Z, 0.05, 5.5, 3)
    return H


def ice_level():
    return -RIVER_DEPTH + 0.6


def roads():
    """Polylines (x, z) of the logging roads: the valley road along the floor, and from each
    base a switchback road up each ridge (west to the log landing, east to the dam)."""
    zz = np.linspace(-540, 540, 140)
    out = [('valley', np.stack([river_x(zz) - 55.0, zz], 1))]
    west = np.array([(-60, -500), (-170, -470), (-230, -420), (-180, -380), (-280, -330), (-330, -250), (-345, -150), (-335, -60)], float)
    east = np.array([(60, -500), (170, -470), (240, -420), (205, -360), (280, -300), (290, -200), (262, -110)], float)
    out += [('west', west), ('east', east), ('west_n', -west), ('east_n', -east)]
    return out


def bases():
    ally = [(0, -BASE_Z), (-34, -BASE_Z - 6), (34, -BASE_Z - 6), (-68, -BASE_Z - 16), (68, -BASE_Z - 16)]
    enemy = [(-x, -z) for x, z in ally]
    ra = [(-300, -500), (300, -500)]
    re = [(-x, -z) for x, z in ra]
    return ally, enemy, ra, re


def forest_density(X, Z):
    """0..1 tree cover: dense on the slopes, none on the floor, roads, clear-cut, lake, bases."""
    ax = np.abs(X)
    d = smooth(FLOOR_W - 10, FLOOR_W + 40, ax) * (1 - smooth(RIDGE_X + 60, RIDGE_X + 140, ax))
    d = d * (0.75 + 0.25 * noise(X, Z, 0.02, 8.8))
    # clear-cut on the west ridge around the landing (and its twin on the east ridge's far side is the lake)
    q = ((X - CAMP[0]) / 160.0) ** 2 + ((Z - CAMP[1]) / 230.0) ** 2
    d = d * smooth(0.7, 1.1, q)
    cx, cz, rx, rz = LAKE
    q = ((X - cx) / (rx + 20)) ** 2 + ((Z - cz) / (rz + 20)) ** 2
    d = d * smooth(0.9, 1.2, q)
    d = d * (1 - smooth(420, 470, np.abs(Z)) * smooth(0, 1, 1 - smooth(200, 260, ax)))
    # a few groves on the floor for cover between the sawmill and the bases
    for gx, gz, r in ((-70, -260, 38), (90, -330, 30), (60, -170, 26)):
        for s in (1, -1):
            dd = np.hypot(X - gx * s, Z - gz * s)
            d = np.maximum(d, 0.9 * (1 - smooth(r * 0.6, r, dd)))
    return np.clip(d, 0, 1)


def sawmill_buildings():
    """(x, z, w, d, h, kind) for the sawmill complex on the valley floor, mirrored 180 degrees."""
    half = [(-20, -45, 70, 26, 14, 'mill'), (45, -40, 30, 18, 9, 'boiler'), (52, -68, 6, 6, 32, 'chimney'),
            (-75, -20, 40, 22, 10, 'shed'), (-60, -95, 34, 14, 7, 'kiln')]
    out = half + [(-x, -z, w, d, h, k) for x, z, w, d, h, k in half]
    out.append((0, 0, 18, 18, 22, 'burner'))       # conical waste burner in the yard centre
    return out


def log_decks():
    """Log stacks: (x, z, length, rows, heading_deg). Cover on the floor and at the landing."""
    rnd = random.Random(9)
    half = []
    for k in range(6):
        half.append((rnd.uniform(-110, 110), rnd.uniform(-150, -70), rnd.uniform(16, 26), rnd.randint(3, 5), rnd.choice([0, 90]) + rnd.uniform(-8, 8)))
    for k in range(5):
        half.append((CAMP[0] + rnd.uniform(-40, 40), CAMP[1] - rnd.uniform(10, 90), rnd.uniform(14, 22), rnd.randint(3, 6), rnd.uniform(0, 180)))
    return half + [(-x, -z, L, r, h + 180) for x, z, L, r, h in half]


def grid(step=4.0, half=HALF + 80):
    xs = np.arange(-half, half + 0.1, step)
    X, Z = np.meshgrid(xs, xs)
    return xs, X, Z, ground(X, Z)
