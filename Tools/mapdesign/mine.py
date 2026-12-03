"""
Map 1 "Open-pit mine": the land as pure maths (numpy), shared by the design sheet,
the Blender renders and, later, the C# GroundShape port.

Coordinates: x east, z north, metres; y up. Ally base south (-z), enemy north (+z).
The map is point-symmetric (rotate 180 degrees about the centre) so both teams get
the same routes.
"""
import numpy as np

HALF = 600.0            # 1.2 km x 1.2 km battlefield
PIT_A, PIT_B = 360.0, 300.0   # pit ellipse half-axes at the rim (x, z)
DEPTH = 72.0            # rim to pit floor
BENCHES = 6             # 12 m benches
FLOOR = 0.35            # floor radius as a fraction of the rim ellipse
FACE = 0.22             # part of each bench step that is the steep face

BASE_Z = 520.0
SPINE_X = 230.0         # the Saddle: unmined rock spine across the east side
SPINE_TOP = 26.0        # metres below the rim at its lowest
SPINE_W = 56.0          # flat top width

RAMP_W = 34.0

ZONES = [(-450.0, 0.0, "A  PLANT"), (-40.0, 0.0, "B  PIT FLOOR"), (SPINE_X, 0.0, "C  SADDLE")]


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _noise(x, z, f, seed):
    # cheap smooth noise from rotated sines (deterministic, easy to port to C#)
    n = 0.0
    amp = 1.0
    tot = 0.0
    for o in range(4):
        a = seed * 2.39 + o * 1.7
        u = x * np.cos(a) - z * np.sin(a)
        v = x * np.sin(a) + z * np.cos(a)
        n = n + amp * np.sin(u * f + seed * 3.1 + o) * np.cos(v * f * 1.13 - seed + o * 2.0)
        tot += amp
        amp *= 0.5
        f *= 2.03
    return n / tot


def rho(x, z):
    """Normalised elliptic radius with a wobble so the rim is not a perfect ellipse."""
    r = np.sqrt((x / PIT_A) ** 2 + (z / PIT_B) ** 2)
    return r * (1.0 + 0.035 * _noise(x, z, 0.012, 1.3))


def pit_depth(x, z):
    """Terraced pit: flat benches, steep faces, flat floor. Returns height (<= 0)."""
    p = rho(x, z)
    t = np.clip((1.0 - p) / (1.0 - FLOOR), 0.0, 1.0) * BENCHES
    k = np.floor(t)
    f = t - k
    steps = np.minimum(k + smooth(1.0 - FACE, 1.0, f), BENCHES)
    return -steps * (DEPTH / BENCHES)


def ramp_path(team):
    """Haul road from a team's rim gate spiralling down the wall to the floor.
    Returns (angles, heights): angle on the ellipse and road height at it."""
    # ally: starts south-south-east at the rim, runs clockwise past the west wall
    a0, a1 = np.radians(290.0), np.radians(140.0)
    if team == 1:
        a0, a1 = a0 + np.pi, a1 + np.pi
    n = 400
    a = np.linspace(a0, a1, n)
    h = np.linspace(0.0, -DEPTH, n)
    # the road sits where the plain pit wall has that height, pushed a bit inwards
    frac = 1.0 - (-h / DEPTH) * (1.0 - FLOOR) - 0.02
    frac = np.clip(frac, FLOOR + 0.04, 1.02)
    px = np.cos(a) * PIT_A * frac
    pz = np.sin(a) * PIT_B * frac
    return np.stack([px, pz], 1), h


def _apply_road(H, X, Z, pts, hs, width):
    """Cut/fill the terrain to a road along a polyline with per-point heights."""
    best_d = np.full(H.shape, 1e9)
    best_h = np.zeros(H.shape)
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        ab = b - a
        L2 = max(ab @ ab, 1e-6)
        # only touch cells near this segment
        lo = np.minimum(a, b) - width * 2
        hi = np.maximum(a, b) + width * 2
        m = (X >= lo[0]) & (X <= hi[0]) & (Z >= lo[1]) & (Z <= hi[1])
        if not m.any():
            continue
        px, pz = X[m], Z[m]
        t = np.clip(((px - a[0]) * ab[0] + (pz - a[1]) * ab[1]) / L2, 0, 1)
        d = np.hypot(px - (a[0] + ab[0] * t), pz - (a[1] + ab[1] * t))
        hh = hs[i] + (hs[i + 1] - hs[i]) * t
        cur = best_d[m]
        better = d < cur
        cur[better] = d[better]
        bh = best_h[m]
        bh[better] = hh[better]
        best_d[m] = cur
        best_h[m] = bh
    w = 1.0 - smooth(width * 0.5, width * 0.5 + 10.0, best_d)
    return H * (1 - w) + best_h * w, best_d


def spine(x, z):
    """The Saddle: a rock spine left standing across the east of the pit."""
    top = -SPINE_TOP * (1.0 - smooth(70.0, 235.0, np.abs(z)))
    side = np.abs(x - SPINE_X) - SPINE_W * 0.5
    # terraced sides dropping 12 m per 20 m out from the top edge
    drop = np.where(side <= 0, 0.0, np.floor(side / 20.0) * 12.0 + smooth(14.0, 20.0, side % 20.0) * 12.0)
    return top - drop


SPOILS = [(-250.0, -400.0, 100.0, 42.0), (175.0, -392.0, 80.0, 38.0), (-480.0, -250.0, 55.0, 75.0)]


def spoil(x, z):
    """Waste dumps: terraced, flat-topped heaps of mine rock. Two in front of each
    base block rim-to-rim sightlines (the gate between them lets the haul road through),
    one on each outer flank shelters the reserve base."""
    h = np.zeros_like(x)
    for cx, cz, rx, rz in SPOILS + [(-a, -b, c, d) for a, b, c, d in SPOILS]:
        r = np.sqrt(((x - cx) / rx) ** 2 + ((z - cz) / rz) ** 2)
        r = r * (1.0 + 0.10 * _noise(x, z, 0.03, cx * 0.01))
        # two 12 m lifts with a bench between, flat top
        t = np.clip((1.25 - r) / 0.95, 0, 1) * 2.0
        k = np.floor(t)
        f = t - k
        h = np.maximum(h, np.minimum(k + smooth(0.0, 0.45, f), 2.0) * 12.0)
    return h


def outer(x, z):
    """Gentle land outside the pit, rising to hills at the map edge."""
    e = (np.abs(x) ** 4 + np.abs(z) ** 4) ** 0.25
    rim_hills = smooth(480.0, 640.0, e) * 35.0 * (0.7 + 0.3 * _noise(x, z, 0.008, 4.0))
    swell = 3.0 * _noise(x, z, 0.01, 2.2)
    return rim_hills + swell * smooth(1.05, 1.25, rho(x, z))


def height(X, Z):
    H = pit_depth(X, Z)
    H = np.where(rho(X, Z) > 1.0, outer(X, Z), H)
    H = np.where(rho(X, Z) < 1.0, np.maximum(H, spine(X, Z)), H)
    H = np.maximum(H, spoil(X, Z) + np.where(rho(X, Z) > 1.0, outer(X, Z), H))
    roads = []
    for team in (0, 1):
        pts, hs = ramp_path(team)
        H, _ = _apply_road(H, X, Z, pts, hs, RAMP_W)
        roads.append(pts)
    # sump lake on the floor (water surface)
    return H, roads


def grid(step=4.0, half=HALF + 80):
    xs = np.arange(-half, half + 0.1, step)
    X, Z = np.meshgrid(xs, xs)
    H, roads = height(X, Z)
    return xs, X, Z, H, roads


# Gameplay layout (x, z)
def bases():
    ally = [(0, -BASE_Z), (-34, -BASE_Z - 6), (34, -BASE_Z - 6), (-68, -BASE_Z - 16), (68, -BASE_Z - 16)]
    enemy = [(-x, -z) for x, z in ally]
    reserve_ally = [(-420, -470), (420, -470)]
    reserve_enemy = [(-x, -z) for x, z in reserve_ally]
    return ally, enemy, reserve_ally, reserve_enemy


SUMP = (70.0, -20.0, 55.0, 38.0)          # lake on the floor: centre x,z, radii
EXCAVATOR = (-292.0, 60.0, 15.0)           # bucket-wheel excavator body x,z, boom heading (deg from +x)
PLANT = (-470.0, 0.0)                      # crusher + silos on the west rim
