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


_PERM = np.random.default_rng(1234).permutation(256)
_PERM = np.concatenate([_PERM, _PERM])
_GRAD = np.array([[np.cos(a), np.sin(a)] for a in np.arange(16) * (2 * np.pi / 16)])


def _perlin(x, y):
    """Classic 2D gradient noise in [-1, 1] (fixed permutation table, easy to port)."""
    xi = np.floor(x).astype(np.int64)
    yi = np.floor(y).astype(np.int64)
    xf = x - xi
    yf = y - yi
    xi &= 255
    yi &= 255
    u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
    v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)

    def g(ix, iy, dx, dy):
        h = _PERM[_PERM[ix] + iy] & 15
        return _GRAD[h, 0] * dx + _GRAD[h, 1] * dy

    n00 = g(xi, yi, xf, yf)
    n10 = g(xi + 1, yi, xf - 1, yf)
    n01 = g(xi, yi + 1, xf, yf - 1)
    n11 = g(xi + 1, yi + 1, xf - 1, yf - 1)
    a = n00 + u * (n10 - n00)
    b = n01 + u * (n11 - n01)
    return (a + v * (b - a)) * 1.41


def _noise(x, z, f, seed):
    """Fractal gradient noise, 4 octaves, roughly [-1, 1]."""
    n = 0.0
    amp = 1.0
    tot = 0.0
    ox, oz = seed * 17.31, seed * -9.73
    for o in range(4):
        n = n + amp * _perlin(x * f + ox + o * 31.7, z * f + oz - o * 17.3)
        tot += amp
        amp *= 0.5
        f *= 2.03
    return n / tot * 1.6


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


# ---------------------------------------------------------------------------
# Wear and flaws (2026-12-03 "abandoned, realistic flaws, dusty")
# ---------------------------------------------------------------------------

def smoothstep(e0, e1, x):
    return smooth(e0, e1, x)


def detail(X, Z, H, step):
    """Erosion and decay on top of the designed shape. Returns (H, masks dict).
    - gullies: rain-cut channels running down every bench face
    - talus: scree aprons and rockfall cones at the foot of the faces
    - slumps: places where a bench edge has collapsed onto the bench below
    - roughness: lumpy, unmaintained bench tops"""
    from scipy.ndimage import gaussian_filter
    gz, gx = np.gradient(H, step)
    slope = np.hypot(gx, gz)
    face = smooth(0.55, 1.1, slope)
    r = rho(X, Z)
    inpit = smooth(1.04, 0.98, r)
    ang = np.arctan2(Z / PIT_B, X / PIT_A)
    u = ang * PIT_A          # metres around the pit
    v = r * PIT_A            # metres outwards
    # gullies: ridged noise, long down the slope, narrow across it
    g1 = 1 - np.abs(_noise(u * 1.0, v * 0.18, 0.11, 5.0))
    g2 = 1 - np.abs(_noise(u * 1.0, v * 0.25, 0.23, 9.0))
    gully = np.clip(g1, 0, 1) ** 6 * 2.6 + np.clip(g2, 0, 1) ** 8 * 1.2
    Hn = H - face * inpit * gully
    # slumps: patches where the face has slid outwards (crest pulled back, toe pushed out)
    slump = smooth(0.45, 0.75, _noise(X, Z, 0.012, 7.7)) * inpit
    blurred = gaussian_filter(Hn, 7.0 / step)
    Hn = Hn + (blurred - Hn) * slump * 0.85
    # talus aprons at the foot of the faces
    b2 = gaussian_filter(Hn, 3.5 / step)
    apron = np.clip(b2 - Hn - 0.2, 0, 5.0)
    patchy = smooth(-0.3, 0.5, _noise(X, Z, 0.035, 3.3))
    talus = apron * (0.5 + 0.9 * patchy) * inpit
    Hn = Hn + talus
    # rough, unmaintained surfaces
    rough = 0.35 * _noise(X, Z, 0.09, 11.0) + 0.15 * _noise(X, Z, 0.27, 12.0)
    Hn = Hn + rough * (1 - face)
    gz, gx = np.gradient(Hn, step)
    slope = np.hypot(gx, gz)
    masks = dict(face=smooth(0.6, 1.2, slope), gully=gully * face * inpit, talus=np.clip(talus / 2.5, 0, 1),
                 slump=slump, inpit=inpit, slope=slope)
    return Hn, masks


STRATA = np.array([
    [0.60, 0.36, 0.22],   # iron-stained orange
    [0.50, 0.47, 0.43],   # grey host rock
    [0.66, 0.52, 0.33],   # ochre
    [0.37, 0.32, 0.32],   # dark purple-grey
    [0.70, 0.63, 0.52],   # pale altered rock
    [0.55, 0.41, 0.30],   # brown
    [0.44, 0.44, 0.40],   # green-grey
])


def land_colour(X, Z, H, masks, roads_d=None):
    """sRGB tint per vertex + material masks (rock, road, damp)."""
    face = masks["face"]
    inpit = masks["inpit"]
    # strata: horizontal bands warped by noise, visible on the faces
    hb = H + 2.2 * _noise(X, Z, 0.008, 2.0) + 0.6 * _noise(X, Z, 0.05, 6.0)
    band = np.floor(hb / 3.7).astype(int) % len(STRATA)
    band2 = (band + 1) % len(STRATA)
    t = smooth(0.6, 1.0, (hb / 3.7) % 1.0)[..., None]
    rockc = STRATA[band] * (1 - t) + STRATA[band2] * t
    # dust: pale, settles on flat ground everywhere
    dust = np.array([0.67, 0.57, 0.45])
    dust2 = np.array([0.58, 0.47, 0.36])
    dn = smooth(-0.6, 0.6, _noise(X, Z, 0.02, 1.0))[..., None]
    dustc = dust * (1 - dn) + dust2 * dn
    flat = (1 - face)[..., None]
    dust_amt = flat * (0.55 + 0.45 * (1 - inpit))[..., None]
    col = rockc * (1 - dust_amt) + dustc * dust_amt
    # streaks: dark water/oxide stains running down the gullies, copper-green near the floor
    g = np.clip(masks["gully"] / 2.5, 0, 1)[..., None]
    col = col * (1 - 0.35 * g)
    copper = (smooth(-40, -64, H) * smooth(0.5, 0.9, _noise(X, Z, 0.02, 8.0)) * face)[..., None]
    col = col * (1 - 0.45 * copper) + np.array([0.33, 0.50, 0.44]) * 0.45 * copper
    # scree: broken rock, slightly darker and greyer
    ta = masks["talus"][..., None]
    col = col * (1 - 0.5 * ta) + np.array([0.47, 0.42, 0.38]) * 0.5 * ta
    # sump: pale mineral crust rings around the lake, dark wet mud at the edge
    cx, cz, rx, rz = SUMP
    sr = np.sqrt(((X - cx) / rx) ** 2 + ((Z - cz) / rz) ** 2) * (1 + 0.06 * _noise(X, Z, 0.05, 4.0))
    crust = (smooth(1.35, 1.05, sr) * (0.6 + 0.4 * np.sin(sr * 40) ** 2))[..., None]
    col = col * (1 - 0.6 * crust) + np.array([0.80, 0.78, 0.70]) * 0.6 * crust
    damp = smooth(1.12, 1.0, sr)
    col = col * (1 - 0.45 * damp[..., None])
    # roads: compacted pale gravel with two dark tyre ruts per lane
    road = np.zeros_like(H)
    if roads_d is not None:
        road = smooth(RAMP_W * 0.48, RAMP_W * 0.40, roads_d)
        ruts = np.zeros_like(H)
        for off in (3.5, 6.0, 10.5, 13.0):
            ruts = np.maximum(ruts, smooth(1.1, 0.3, np.abs(roads_d - off)))
        ruts *= road * smooth(-0.4, 0.4, _noise(X, Z, 0.03, 13.0))
        rc = np.array([0.72, 0.64, 0.53])
        col = col * (1 - road[..., None] * 0.6) + rc * road[..., None] * 0.6
        col = col * (1 - 0.25 * ruts[..., None])
        damp = np.maximum(damp, ruts * 0.3)
    # large-scale variation so it never looks flat-shaded
    col = col * (0.88 + 0.12 * _noise(X, Z, 0.006, 21.0))[..., None]
    col = col * (0.94 + 0.06 * _noise(X, Z, 0.07, 22.0))[..., None]
    rockm = np.clip(face + masks["talus"] * 0.6, 0, 1)
    return np.clip(col, 0, 1), np.stack([rockm, road, damp], -1)


def road_distance(X, Z, H):
    d = np.full(H.shape, 1e9)
    for team in (0, 1):
        pts, hs = ramp_path(team)
        _, dd = _apply_road(H, X, Z, pts, hs, RAMP_W)
        d = np.minimum(d, dd)
    return d


def full(step=1.0, half=HALF + 80):
    """Designed shape + wear: xs, X, Z, H, colour, material masks."""
    xs = np.arange(-half, half + 0.1, step)
    X, Z = np.meshgrid(xs, xs)
    H, roads = height(X, Z)
    # dig the sump 3 m deeper so the water has depth
    cx, cz, rx, rz = SUMP
    sr = np.sqrt(((X - cx) / rx) ** 2 + ((Z - cz) / rz) ** 2)
    H = H - 3.0 * smooth(1.0, 0.7, sr)
    d = road_distance(X, Z, H)
    Hd, masks = detail(X, Z, H, step)
    # roads stay drivable: keep most of the wear off them
    rm = smooth(RAMP_W * 0.55, RAMP_W * 0.35, d)
    Hd = Hd * (1 - rm) + (H + 0.15 * _noise(X, Z, 0.2, 3.0)) * rm
    col, mat = land_colour(X, Z, Hd, masks, d)
    return xs, X, Z, Hd, col, mat, masks


# ---------------------------------------------------------------------------
# Cover (2026-12-04): placed the way a working mine lays these things out, then
# mirrored so both teams get the same cover. Each entry: (kind, x, z, heading_deg, extra)
# ---------------------------------------------------------------------------

def _rot180(c):
    kind, x, z, h, ex = c
    if kind == 'windrow':
        x1, z1 = ex
        return (kind, -x, -z, h + 180.0, (-x1, -z1))
    return (kind, -x, -z, h + 180.0, ex)


def covers():
    out = []
    # 1. safety windrows along the open (pit-side) edge of each haul road, broken by drainage gaps
    pts, hs = ramp_path(0)
    trucks_at = (60, 95, 150, 230)
    i = 18
    while i + 20 < len(pts) - 22:
        j = i + 20
        if not any(i - 1 <= t <= j + 1 for t in trucks_at):
            seg = []
            for k in (i, j):
                p = pts[k]
                n = -p / np.linalg.norm(p)
                seg.append(p + n * (RAMP_W / 2 - 3.0))
            out.append(('windrow', float(seg[0][0]), float(seg[0][1]), 0.0, (float(seg[1][0]), float(seg[1][1]))))
        i = j + 7
    # 2. muck piles of blasted rock left at the toe of the last face on the pit floor
    for ang, rr in ((200.0, 0.30), (247.0, 0.31), (288.0, 0.30)):
        a = np.radians(ang)
        out.append(('muck', float(np.cos(a) * PIT_A * rr), float(np.sin(a) * PIT_B * rr), ang + 90.0, None))
    # 3. base yards on the rim land: container laydown rows, tyre bay, fuel farm, explosives magazine
    bz = -BASE_Z
    for k, (x, z, h) in enumerate(((-118, bz + 112, 0.0), (-92, bz + 140, 12.0), (34, bz + 92, 62.0))):
        out.append(('containers', float(x), float(z), h, 2))
    out.append(('tyres', 118.0, bz + 62.0, 0.0, 6))
    out.append(('fuel', -160.0, bz + 42.0, 0.0, 3))
    out.append(('magazine', 330.0, -335.0, 35.0, None))
    out += [_rot180(c) for c in list(out)]
    # 4. the Saddle: windrows down both edges of the spine road (mirrored north/south)
    for zc in (-120.0, -80.0, -40.0, 0.0, 40.0, 80.0, 120.0):
        for side in (-1, 1):
            x = SPINE_X + side * (SPINE_W / 2 - 3.0)
            out.append(('windrow', x, zc - 14.0, 0.0, (x, zc + 14.0)))
    # 5. the plant's run-of-mine pad: block-wall stockpile bays and jersey barriers on the
    #    pad road, mirrored north/south about the plant
    for s in (-1, 1):
        out.append(('bays', PLANT[0] + 62.0, s * 98.0, 180.0, None))
        for k in range(6):
            out.append(('jersey', PLANT[0] + 95.0, s * (40.0 + k * 3.2), 90.0, None))
    return out
