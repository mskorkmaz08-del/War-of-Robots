"""
Map 2 "Flooded downtown": layout as data (buildings, decks, water, gameplay points)
plus the ground as pure maths, shared by the design sheet and the Blender renders.

Coordinates: x east, z north, metres, y up. Ally base south, enemy north.
Water surface at y = 0. Flooded streets have their road surface 2.5 m under water,
so a 13 m robot wades shin-deep; the old river channel is 14 m deep (impassable
except at the three crossings).
"""
import math
import random
import numpy as np

HALF = 600.0
WATER = 0.0
STREET = -2.5
RIVER_BED = -14.0
RIVER_W = 56.0            # half width of the river channel
BASE_Z = 520.0
TERRACE = 8.0             # dry hill districts the bases sit on
TERRACE_EDGE = 420.0      # where the terrace drops into the flood

BLOCK = 62.0              # city block size
STREET_W = 32.0           # street width (giant robots need room)
PITCH = BLOCK + STREET_W

MOTORWAY_X = -400.0
MOTORWAY_Y = 15.0         # deck height
RAIL_X = 395.0
RAIL_Y = 10.0


def river_z(x):
    return 28.0 * np.sin(np.asarray(x) / 260.0)


def ZONES():
    return [(MOTORWAY_X, float(river_z(MOTORWAY_X)), "A  MOTORWAY BRIDGE"),
            (0.0, 0.0, "B  FALLEN TOWER"),
            (RAIL_X, float(river_z(RAIL_X)), "C  RAIL BRIDGE")]


def bases():
    ally = [(0, -BASE_Z), (-34, -BASE_Z - 6), (34, -BASE_Z - 6), (-68, -BASE_Z - 16), (68, -BASE_Z - 16)]
    enemy = [(-x, -z) for x, z in ally]
    ra = [(-430, -500), (430, -500)]
    re = [(-x, -z) for x, z in ra]
    return ally, enemy, ra, re


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ground(X, Z):
    """Ground height (y). Streets under water, river channel, dry base terraces."""
    H = np.full(np.shape(X), STREET, dtype=float)
    dz = np.abs(Z - river_z(X))
    # river: vertical quay walls (steep ramp over 3 m)
    H = np.where(dz < RIVER_W, RIVER_BED + (STREET - RIVER_BED) * smooth(RIVER_W - 3, RIVER_W, dz), H)
    # base terraces: dry ground rising from the flood
    az = np.abs(Z)
    t = smooth(TERRACE_EDGE - 25, TERRACE_EDGE + 25, az)
    H = H * (1 - t) + TERRACE * t
    # map edge: land rises a little behind the outer buildings
    e = np.maximum(np.abs(X), np.abs(Z))
    H = H + smooth(560, 640, e) * 14
    return H


# ---------------------------------------------------------------------------
# Buildings
# ---------------------------------------------------------------------------

class Bld:
    def __init__(self, x, z, w, d, h, kind="block", lean=(0.0, 0.0), rot=0.0):
        self.x, self.z, self.w, self.d, self.h = x, z, w, d, h
        self.kind = kind          # block, tower, rubble, fallen, leaning
        self.lean = lean          # degrees about x and z
        self.rot = rot


FALLEN = dict(x0=-24.0, z0=-120.0, x1=18.0, z1=118.0, w=30.0, h=26.0)   # toppled tower across the river
LEANING = (118.0, -95.0, 34.0, 34.0, 170.0, (9.0, -3.0))                 # x, z, w, d, h, lean


def _clear(x, z, w, d):
    """True if a lot would block a designed open space."""
    hw, hd = w / 2 + 4, d / 2 + 4
    # river and quays
    for xx in (x - hw, x, x + hw):
        if abs(z - float(river_z(xx))) < RIVER_W + hd + 6:
            return False
    # base terraces kept open for the bases
    if abs(z) + hd > TERRACE_EDGE - 30:
        return False
    # motorway and rail corridors
    if abs(x - MOTORWAY_X) < hw + 22 or abs(x - RAIL_X) < hw + 18:
        return False
    # central plaza around the fallen tower ends
    for px, pz in ((FALLEN["x0"], FALLEN["z0"]), (FALLEN["x1"], FALLEN["z1"])):
        if abs(x - px) < hw + 36 and abs(z - pz) < hd + 36:
            return False
    lx, lz = LEANING[0], LEANING[1]
    if abs(x - lx) < hw + LEANING[2] / 2 + 8 and abs(z - lz) < hd + LEANING[3] / 2 + 8:
        return False
    return True


def buildings(seed=3):
    rnd = random.Random(seed)
    out = []
    # the south half is generated, then rotated 180 degrees for the north half (fair map)
    for half in (-1,):
        shift = 0.0
        for j in range(0, 6):
            zc = -(PITCH * j + 22)
            for i in range(-6, 7):
                xc = i * PITCH + (PITCH / 2 if j % 2 else 0) + shift
                if abs(xc) > HALF - 30:
                    continue
                r = math.hypot(xc, zc)
                core = max(0.0, 1 - r / 420)
                # split the block into lots
                lots = rnd.choice([1, 2, 2, 4]) if core < 0.6 else rnd.choice([1, 1, 2])
                if lots == 1:
                    subs = [(xc, zc, BLOCK, BLOCK)]
                elif lots == 2:
                    if rnd.random() < 0.5:
                        subs = [(xc - BLOCK / 4, zc, BLOCK / 2 - 3, BLOCK), (xc + BLOCK / 4, zc, BLOCK / 2 - 3, BLOCK)]
                    else:
                        subs = [(xc, zc - BLOCK / 4, BLOCK, BLOCK / 2 - 3), (xc, zc + BLOCK / 4, BLOCK, BLOCK / 2 - 3)]
                else:
                    q = BLOCK / 4
                    subs = [(xc + sx * q, zc + sz * q, BLOCK / 2 - 3, BLOCK / 2 - 3) for sx in (-1, 1) for sz in (-1, 1)]
                for (x, z, w, d) in subs:
                    if not _clear(x, z, w, d):
                        continue
                    roll = rnd.random()
                    if roll < 0.12:
                        out.append(Bld(x, z, w * 0.95, d * 0.95, rnd.uniform(5, 11), "rubble"))
                        continue
                    if core > 0.2 and roll < 0.62:
                        h = rnd.uniform(50, 80 + 90 * core)
                        kind = "tower"
                    else:
                        h = rnd.uniform(14, 30 + 25 * core)
                        kind = "block"
                    lean = (0.0, 0.0)
                    if kind == "tower" and rnd.random() < 0.12:
                        lean = (rnd.uniform(-4, 4), rnd.uniform(-4, 4))
                        kind = "leaning"
                    out.append(Bld(x, z, w * rnd.uniform(0.9, 0.98), d * rnd.uniform(0.9, 0.98), h, kind, lean))
    # dry hill district around the base: low warehouses and houses on the terrace flanks
    for k in range(14):
        for tries in range(20):
            x = rnd.uniform(-560, 560)
            z = -rnd.uniform(455, 575)
            w, d = rnd.uniform(26, 44), rnd.uniform(18, 30)
            if abs(x) < 170 or abs(x - MOTORWAY_X) < w / 2 + 24 or abs(x - RAIL_X) < w / 2 + 20 or abs(abs(x) - 430) < w / 2 + 22:
                continue
            if any(abs(b.x - x) < (b.w + w) / 2 + 6 and abs(b.z - z) < (b.d + d) / 2 + 6 for b in out):
                continue
            out.append(Bld(x, z, w, d, rnd.uniform(8, 16), "low"))
            break
    north = [Bld(-b.x, -b.z, b.w, b.d, b.h, b.kind, (-b.lean[0], -b.lean[1])) for b in out]
    out += north
    lx, lz, lw, ld, lh, ll = LEANING
    out.append(Bld(lx, lz, lw, ld, lh, "leaning", ll))
    out.append(Bld(-lx, -lz, lw * 0.9, ld * 0.9, lh * 0.7, "tower"))
    return out


def motorway_spans():
    """Elevated motorway on the west: list of (z0, z1, broken) spans."""
    spans = []
    z = -HALF + 20
    while z < HALF - 20:
        z1 = z + 40
        broken = (abs(z - 150) < 20) or (abs(z1 + 150) < 20)
        spans.append((z, z1, broken))
        z = z1
    return spans


def rail_spans():
    spans = []
    z = -HALF + 20
    while z < HALF - 20:
        spans.append((z, z + 30))
        z += 30
    return spans


def grid(step=2.0, half=HALF + 40):
    xs = np.arange(-half, half + 0.1, step)
    X, Z = np.meshgrid(xs, xs)
    return xs, X, Z, ground(X, Z)
