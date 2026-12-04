"""
Map 4 "Cliff harbour" (coastal cliff town): the land and layout as data, shared by the
design sheet and the Blender renders (and later the C# GroundShape port).

Coordinates: x east, z north, metres, y up. Ally base south, enemy north.
The sea lies to the east. A plateau of stone-walled fields ends in sea cliffs; in the
middle the cliffs open into a bay where a fishing town climbs in terraces from the
harbour quay to a church square on the cliff top. Headlands north and south carry old
coastal gun batteries. A beach and rock shelf runs under the cliffs.
The map is mirror-symmetric about z = 0 (north half = south half flipped), which keeps it
fair while the sea stays on one side.
"""
import math
import random
import numpy as np
from snow import smooth, noise   # same smoothstep and Perlin noise as map 3

HALF = 600.0
BASE_Z = 520.0
PL = 45.0               # plateau (cliff top) height above the sea
SEA = 0.0
WADE = 4.5              # deepest water inside the battlefield: robots wade it leg-deep (knee to thigh)
DROP_X = 575.0          # beyond this the shelf drops away to deep water (outside the battlefield)
BEACH = 34.0            # beach / rock shelf width under the cliffs
CLIFF = 13.0            # horizontal run of the cliff face
TOWN_Z = 160.0          # half length of the town along the coast
TERR = [(130.0, 3.0), (98.0, 12.0), (58.0, 21.0), (16.0, 30.0), (-30.0, 38.0), (-82.0, PL)]   # (east edge x, height): quay, 4 terraces, cliff top
RAMP_Z = (-78.0, 78.0)  # the two ramp streets climbing straight up through the town
CHURCH = (-56.0, 0.0)
FARM = (-390.0, 0.0)
BATT = (372.0, 380.0)   # coastal battery on each headland (z = +-380)
ZONES = [(FARM[0], FARM[1], "A  FARM"), (CHURCH[0], CHURCH[1], "B  CHURCH SQUARE"), (112.0, 0.0, "C  HARBOUR")]


def coast_x(z):
    """x of the waterline: wavy coast, headlands at z = +-380, the harbour bay in the middle."""
    a = np.abs(np.asarray(z, float))
    base = 300.0 + 22.0 * np.sin(a / 90.0 + 0.7) + 10.0 * np.sin(a / 37.0)
    head = 135.0 * np.exp(-((a - 380.0) / 75.0) ** 2)
    bay = -172.0 * np.exp(-(a / 150.0) ** 4)
    return base + head + bay


def town_half(x):
    """Half length of the town along the coast: wide at the quay, narrowing uphill (an amphitheatre in the cliffs)."""
    return 112.0 + 48.0 * np.clip((np.asarray(x, float) + 100.0) / 230.0, 0.0, 1.0)


def _town_h(X):
    """Terrace heights across the town, with a steep retaining wall between terraces."""
    # walk west: each terrace starts at its east edge; a 1.5 m wide retaining wall drop
    out = np.full(X.shape, TERR[0][1])
    for (xe, h), (xe_prev, h_prev) in zip(TERR[1:], TERR[:-1]):
        t = smooth(xe + 0.75, xe - 0.75, X)
        out = out + (h - h_prev) * t
    return out


def _ramp_h(X):
    """Ramp streets: a steady climb from the quay (x = 130) to the cliff top (x = -110)."""
    return np.interp(X, [-110.0, 130.0], [PL, TERR[0][1]])


FARM_HILLS = [   # (x, |z|, radius, height): rolling ground on the farm side, mirrored so both teams get the same
    (-300.0, 235.0, 62.0, 11.0), (-505.0, 245.0, 75.0, 15.0), (-245.0, 470.0, 52.0, 8.0), (-440.0, 470.0, 60.0, 10.0),
    (-570.0, 120.0, 55.0, 9.0), (-260.0, 120.0, 45.0, 7.0), (-420.0, 340.0, 48.0, -5.0), (-345.0, 395.0, 40.0, 6.0),
]


def farm_hills(X, A):
    """Hills and hollows on the west plateau: hull-down positions and dead ground around the farm."""
    out = np.zeros_like(np.asarray(X, float))
    for hx, hz, r, h in FARM_HILLS:
        d2 = ((X - hx) / r) ** 2 + ((A - hz) / (r * 0.8)) ** 2
        out = out + h * np.exp(-d2) * (1 + 0.12 * np.sin(X * 0.05 + hz))
    return out


def ground(X, Z):
    X = np.asarray(X, float)
    Z = np.asarray(Z, float)
    a = np.abs(Z)
    cx = coast_x(Z)
    d = cx - X                                              # + inland, - out to sea
    # plateau: gentle swells, rising a little to the west
    plat = PL + 3.0 * noise(X, Z, 0.004, 1.3) + 1.5 * noise(X, Z, 0.012, 2.2) + 8.0 * smooth(-150, -600, X)
    plat = plat + farm_hills(X, a)
    # beach -> cliff -> plateau
    bw = BEACH - 14.0 * np.exp(-((a - 380.0) / 60.0) ** 2)      # the beach narrows round the headlands
    beach = 0.6 + d * 0.07
    cliff_t = smooth(bw, bw + CLIFF, d + 2.5 * noise(X, Z, 0.03, 3.1))
    H = beach * (1 - cliff_t) + plat * cliff_t
    # shore village: no cliff here - behind the sea wall the land climbs smoothly in terraces to the plateau
    vz = village_t(Z)
    sw = smooth(SEAWALL - 0.8, SEAWALL + 0.8, d)
    hill = (0.6 + d * 0.07) * (1 - sw) + hill_h(d, plat) * sw
    top_ = smooth(HILL_D0 + HILL_RUN - 6.0, HILL_D0 + HILL_RUN + 18.0, d)      # past the top terrace the plateau carries on as it is
    hill = hill * (1 - top_) + plat * top_
    H = H * (1 - vz) + hill * vz
    # sea bed
    H = np.where(d < 0, seabed(X, Z, d), H)
    # the town: terraces replace the cliff inside the bay
    zt = town_half(X)
    tw = 1 - smooth(zt - 18, zt + 22 + 4.0 * noise(X, Z, 0.02, 8.1), a)
    land = d > 0
    town = _town_h(X)
    for zr in RAMP_Z:
        r = 1 - smooth(5.0, 9.0, np.abs(Z - zr))
        town = town * (1 - r) + _ramp_h(X) * r
    tb = smooth(-84.0, -112.0, X)                      # town top blends into the plateau
    town = town * (1 - tb) + plat * tb
    bay_beach = np.where(X > 131.0, 0.6 + d * 0.07, town)                 # round the sides of the bay the quay gives way to shingle
    town = np.where((X > 131.0) & (a > 115.0), np.minimum(bay_beach, town), town)
    # harbour basin: deep enough to moor the boats against the quay wall (x = 131.5), still wadeable
    q = smooth(131.0, 133.0, X) * (1 - smooth(108.0, 124.0, a))
    basin = np.minimum(seabed(X, Z, np.minimum(d, -30.0)), -3.0 + 0.3 * noise(X, Z, 0.05, 7.3))
    town = town * (1 - q) + basin * q
    H = np.where(land, H * (1 - tw) + town * tw, H * (1 - tw) + np.minimum(H, seabed(X, Z, d)) * tw)
    # breakwaters: rubble mounds closing the bay, harbour mouth in the middle
    for p in breakwaters():
        dd = _poly_dist(X, Z, p)
        H = np.maximum(H, 4.0 * (1 - smooth(5.0, 11.0, dd)) + H * smooth(5.0, 11.0, dd))
    # roads cut down the cliffs: ramps to the beach (z = +-470) and a ravine track (z = +-265)
    for p in ramps():
        P = np.asarray(p, float)
        dd, hh = _poly_dist_h(X, Z, P)
        w = 1 - smooth(6.0, 13.0, dd)
        H = H * (1 - w) + hh * w
    # small roughness
    H = H + 0.5 * noise(X, Z, 0.06, 5.5, 3) * smooth(-0.5, 2.0, H) * (1 - 0.6 * vz * sw)
    return H


SEAWALL = 14.0          # shore village: sea wall this far inland from the waterline
VILLAGE_W = 74.0        # shelf width under the cliffs where the village stands
VILLAGE_H = 4.4         # platform height (sea wall top)
VILLAGE_Z = (126.0, 352.0)


HILL_D0 = SEAWALL + 10.0   # the hillside starts this far inland (promenade and first row on the flat)
HILL_RUN = 175.0           # ... and reaches the plateau this much further inland
HSTEP = 6.0                # terrace step (retaining wall height)


def hill_u(d, top=PL):
    """Continuous hillside height above the promenade, in terrace steps."""
    t = np.clip((np.asarray(d, float) - HILL_D0) / HILL_RUN, 0.0, 1.0)
    s = t * t * (3 - 2 * t)
    return s * (top - VILLAGE_H) / HSTEP


def hill_h(d, top=PL):
    """Terraced hillside: level garden/house terraces with a steep retaining wall at each step."""
    u = hill_u(d, top)
    k = np.floor(u)
    f = u - k
    return VILLAGE_H + 0.02 * np.clip(np.asarray(d, float) - SEAWALL, 0, HILL_D0) + HSTEP * (k + smooth(0.86, 1.0, f))


def hill_levels(top=PL):
    """Inland distance of the middle of each retaining wall (step k -> k+1)."""
    dd = np.linspace(HILL_D0, HILL_D0 + HILL_RUN, 4000)
    u = hill_u(dd, top)
    out = []
    for k in range(int(u.max())):
        i = np.searchsorted(u, k + 0.93)
        if i < len(dd):
            out.append(float(dd[i]))
    return out


def village_t(Z):
    a = np.abs(np.asarray(Z, float))
    return smooth(VILLAGE_Z[0] - 14, VILLAGE_Z[0] + 8, a) * (1 - smooth(VILLAGE_Z[1] - 20, VILLAGE_Z[1] + 12, a))


def shelf_w(Z):
    """Width of the beach / shelf under the cliffs: narrow round the headlands, wide where the shore village stands."""
    a = np.abs(np.asarray(Z, float))
    bw = BEACH - 14.0 * np.exp(-((a - 380.0) / 60.0) ** 2)
    return bw * (1 - village_t(Z)) + (HILL_D0 + HILL_RUN) * village_t(Z)


def hill_rows():
    """House rows on the hillside: (front distance inland, back limit, heights).
    The first row stands on the promenade, a second on the lowest terrace, then one row
    on every terrace with a lane along the wall top in front and gardens behind."""
    walls = hill_levels()
    rows = [(SEAWALL + 8.5, HILL_D0 + 8.0, (7.0, 10.0, 10.0)), (HILL_D0 + 18.0, walls[0] - 12.0, (7.0, 10.0, 10.0, 13.0))]
    for k, dw in enumerate(walls):
        nxt = walls[k + 1] if k + 1 < len(walls) else HILL_D0 + HILL_RUN - 6.0
        rows.append((dw + 4.0, nxt - 4.5, (7.0, 7.0, 10.0, 10.0, 13.0)))
    return rows


def shore_buildings():
    """Houses of the hillside village north and south of the harbour: (x, z, w, d, h, kind, rot).
    w = depth (towards the sea), d = frontage. Rows follow the terrace contours; a stair and
    slipways break them."""
    rnd = random.Random(91)
    half = []
    for row, (front, back, hs) in enumerate(hill_rows()):
        a = VILLAGE_Z[0] + 4.0 + rnd.uniform(0, 5)
        lim = VILLAGE_Z[1] - 20.0 - row * 2.0
        while a < lim:
            fr = rnd.uniform(6.5, 11.0)
            zc = -(a + fr / 2)
            if (row == 0 and any(abs(abs(zc) - sl) < 7.0 for sl in SLIPS)) or abs(abs(zc) - STAIRS_Z) < 7.0:
                a += 3.0
                continue
            dz = 0.5
            tx = (float(coast_x(zc + dz)) - float(coast_x(zc - dz))) / (2 * dz)
            rot = math.atan2(-tx, 1.0)                     # local +x points out to sea, square to the coast
            kk = math.hypot(1.0, tx)
            zc = -(a + fr / (2 * kk))                       # terraces follow x-offset contours: depth d along the normal spans d*kk of them
            dep = max(5.5, min(rnd.uniform(7.5, 10.5), (back - front) / kk))
            Dc = front + dep * kk / 2 + rnd.uniform(0, 0.4)
            xc = float(coast_x(zc)) - Dc
            zc2 = zc
            near_track = min(float(_poly_dist(np.array([xc]), np.array([zc2]), np.array([(x_, z_) for x_, z_, h_ in ramps()[j_]]))[0]) for j_ in (0, 2))
            if rnd.random() < 0.9 and near_track > 10.0 + dep / 2:
                half.append((xc, zc2, dep, fr - 0.3, rnd.choice(hs), 'cottage', rot))
            fr = fr / kk                                   # step along z by the frontage's z-extent
            a += fr + (0.0 if rnd.random() < 0.8 else rnd.uniform(2.5, 5.0))
    return half + [(x, -z, w, d, h, k, -r) for x, z, w, d, h, k, r in half]


SLIPS = (175.0, 225.0, 295.0)    # slipways through the sea wall down to the beach
STAIRS_Z = 232.0                 # a long public stair straight up the hillside (and a second lane at the ravine track)


def seabed(X, Z, d):
    """Shallow, wadeable shelf: sand bars and rock flats shelving gently to WADE metres, then a drop-off
    to deep water just outside the battlefield edge."""
    shelf = np.maximum(-WADE, -0.4 + d * 0.05) + 0.6 * noise(X, Z, 0.015, 9.9) * smooth(0.0, -40.0, d)
    shelf = np.minimum(shelf, -0.2)
    deep = smooth(DROP_X, DROP_X + 60.0, X)
    return shelf * (1 - deep) + (-22.0) * deep


def _poly_dist(X, Z, P):
    P = np.asarray(P, float)
    best = np.full(np.shape(X), 1e9)
    for a, b in zip(P[:-1], P[1:]):
        ab = b[:2] - a[:2]
        t = np.clip(((X - a[0]) * ab[0] + (Z - a[1]) * ab[1]) / (ab @ ab), 0, 1)
        best = np.minimum(best, np.hypot(X - a[0] - t * ab[0], Z - a[1] - t * ab[1]))
    return best


def _poly_dist_h(X, Z, P):
    best = np.full(np.shape(X), 1e9)
    hh = np.zeros(np.shape(X))
    for a, b in zip(P[:-1], P[1:]):
        ab = b[:2] - a[:2]
        t = np.clip(((X - a[0]) * ab[0] + (Z - a[1]) * ab[1]) / (ab @ ab), 0, 1)
        d = np.hypot(X - a[0] - t * ab[0], Z - a[1] - t * ab[1])
        m = d < best
        best = np.where(m, d, best)
        hh = np.where(m, a[2] + (b[2] - a[2]) * t, hh)
    return best, hh


def breakwaters():
    south = [(262.0, -150.0), (300.0, -112.0), (322.0, -70.0), (328.0, -34.0)]
    return [south, [(x, -z) for x, z in south]]


def ramps():
    """Cliff roads as (x, z, height) polylines; south ones, mirrored north."""
    south = [
        [(-40.0, -500.0, PL + 1), (120.0, -470.0, PL - 2), (220.0, -425.0, PL - 4), (268.0, -352.0, 30.0), (305.0, -322.0, 14.0), (330.0, -306.0, VILLAGE_H + 0.3)],   # base road down through the hillside village to the promenade
        [(80.0, -300.0, PL), (180.0, -270.0, 30.0), (232.0, -258.0, 12.0), (262.0, -255.0, VILLAGE_H + 0.3)],                                  # ravine track
    ]
    out = []
    for p in south:
        out.append(p)
        out.append([(x, -z, h) for x, z, h in p])
    return out


def roads():
    """Polylines (x, z) for drawing: coast road on the plateau, town streets, cliff roads."""
    zz = np.linspace(-560, 560, 80)
    out = [('coast', np.stack([-150 - 30 * np.cos(zz / 260.0), zz], 1))]
    for (xe, h) in TERR[1:]:
        zt = float(town_half(xe - 6.0)) - 12.0
        out.append(('terrace', np.array([(xe - 6.0, -zt), (xe - 6.0, zt)])))
    out.append(('quay', np.array([(122.0, -TOWN_Z + 25), (122.0, TOWN_Z - 25)])))
    for zr in RAMP_Z:
        out.append(('ramp', np.array([(-140.0, zr), (130.0, zr)])))
    for p in ramps():
        out.append(('cliff', np.array([(x, z) for x, z, h in p])))
    out.append(('farm', np.array([(-160.0, 0.0), (-300.0, 10.0), (FARM[0], FARM[1])])))
    return out


def bases():
    BX = 0.0                # spawn centred on the map's north-south centre line (he asked for it more in the middle)
    ally = [(BX, -BASE_Z), (BX - 34, -BASE_Z - 6), (BX + 34, -BASE_Z - 6), (BX - 68, -BASE_Z - 16), (BX + 68, -BASE_Z - 16)]
    enemy = [(x, -z) for x, z in ally]
    ra = [(-200, -505), (200, -505)]
    re = [(x, -z) for x, z in ra]
    return ally, enemy, ra, re


def town_buildings():
    """(x, z, w, d, h, kind): houses on each terrace (uphill side), warehouses and fish market on the quay,
    church and its tower on the top square. w along x, d along z."""
    rnd = random.Random(44)
    half = []
    for (xe, h0), (xe_next, _) in zip(TERR[1:], TERR[2:] + [(-110.0, PL)]):
        depth = xe - xe_next - 15.0          # street on the east 14 m of each terrace
        rows = 2 if depth > 24 else 1
        for row in range(rows):
            x_back = xe_next + 1.0 + row * depth / rows       # row 0 against the retaining wall above, row 1 facing the street
            z = -TOWN_Z + 10.0 + rnd.uniform(0, 6)
            while z < -3.0:
                w = rnd.uniform(7.0, 12.0)
                if abs(z + w / 2 - RAMP_Z[0]) < w / 2 + 8 or (xe_next < -80 and z + w > -32) or abs(z) > float(town_half(x_back)) - 14:
                    z += 3.0
                    continue
                hh = rnd.choice((7.0, 10.0, 10.0, 13.0))
                dd = min(depth / rows - 1.0, rnd.uniform(9.0, 13.0))
                half.append((x_back + dd / 2, z + w / 2, dd, w - 0.4, hh, 'house'))
                z += w + (0.0 if rnd.random() < 0.7 else rnd.uniform(2.5, 5.0))
    # quay: warehouses and the fish market hall
    half += [(108.0, -128.0, 16.0, 22.0, 9.0, 'warehouse'), (108.0, -100.0, 16.0, 18.0, 8.0, 'warehouse'),
             (106.0, -40.0, 18.0, 30.0, 8.0, 'market')]
    # top terrace (38 m) south of the square: a few bigger houses and the harbour office
    out = half + [(x, -z, w, d, h, k) for x, z, w, d, h, k in half]
    out.append((CHURCH[0] - 8.0, CHURCH[1], 26.0, 14.0, 14.0, 'church'))
    out.append((CHURCH[0] - 26.0, CHURCH[1], 7.0, 7.0, 34.0, 'tower'))
    return out


def field_walls():
    """Dry-stone walls dividing the plateau fields (south half, mirrored)."""
    rnd = random.Random(7)
    half = []
    for x0 in (-560.0, -470.0, -360.0, -250.0):
        half.append([(x0 + rnd.uniform(-8, 8), -40.0), (x0 + rnd.uniform(-10, 10), -220.0), (x0 + rnd.uniform(-10, 10), -420.0)])
    for z0 in (-60.0, -150.0, -250.0, -350.0):
        half.append([(-590.0, z0 + rnd.uniform(-8, 8)), (-420.0, z0 + rnd.uniform(-10, 10)), (-200.0, z0 + rnd.uniform(-10, 10))])
    for z0 in (-250.0, -350.0, -420.0):
        half.append([(-120.0, z0), (60.0, z0 + rnd.uniform(-15, 15)), (190.0, z0 + rnd.uniform(-15, 15))])
    return half + [[(x, -z) for x, z in p] for p in half]


def farm_buildings():
    """The farm at objective A, laid out symmetrically about z = 0 so neither team gets the better cover."""
    x, z = FARM
    return [(x, z, 24, 10, 8, 'farmhouse'), (x + 28, z - 27, 30, 16, 10, 'barn'), (x + 28, z + 27, 30, 16, 10, 'barn'),
            (x - 32, z - 31, 18, 12, 7, 'barn'), (x - 32, z + 31, 18, 12, 7, 'barn'),
            (x - 42, z, 9, 9, 18, 'windmill'), (x + 6, z - 31, 7, 7, 9, 'silo'), (x + 6, z + 31, 7, 7, 9, 'silo')]


def grid(step=4.0, half=HALF + 80):
    xs = np.arange(-half, half + 0.1, step)
    X, Z = np.meshgrid(xs, xs)
    return xs, X, Z, ground(X, Z)


def covers():
    """Cover for the open ground outside the town (south half, mirrored north):
    (kind, x, z, rot_deg, size). Robots stand about 13 m tall, so the hard cover is big:
    granite tors, ruined cottages and a chapel, pillboxes, container stacks, a wrecked trawler."""
    half = [
        # base: container stacks, fuel tanks, sandbagged gun pits, a comms mast, a water tower
        ('containers', -112.0, -488.0, 10.0, 3), ('containers', 125.0, -500.0, -14.0, 3), ('containers', -20.0, -462.0, 85.0, 2),
        ('tanks', 150.0, -530.0, 0.0, 2), ('sandbags', -95.0, -515.0, 0.0, 1), ('sandbags', 95.0, -512.0, 0.0, 1),
        ('mast', -250.0, -548.0, 0.0, 1), ('watertower', -150.0, -540.0, 0.0, 1),
        # plateau: granite tors (hard cover in the open), ruined cottages and a ruined chapel
        ('tor', 25.0, -318.0, 0.0, 1.3), ('tor', -300.0, -300.0, 40.0, 1.1), ('tor', -505.0, -470.0, 120.0, 1.2),
        ('tor', -410.0, -200.0, 200.0, 0.9), ('tor', 140.0, -388.0, 300.0, 0.8), ('tor', -150.0, -432.0, 60.0, 1.0), ('tor', -578.0, -122.0, 10.0, 1.1),
        ('chapel', -195.0, -330.0, 15.0, 1), ('ruin', -305.0, -402.0, -10.0, 1), ('ruin', -525.0, -300.0, 80.0, 1),
        ('ruin', -205.0, -205.0, 5.0, 1), ('ruin', -440.0, -110.0, -30.0, 1), ('ruin', -380.0, -480.0, 25.0, 1), ('ruin', 80.0, -440.0, -75.0, 1), ('ruin', -60.0, -282.0, 70.0, 1),
        ('haystack', -330.0, -115.0, 20.0, 1), ('haystack', -485.0, -390.0, 70.0, 1), ('haystack', -120.0, -300.0, -20.0, 1),
        ('dutchbarn', -322.0, -72.0, 5.0, 1), ('dutchbarn', -505.0, -188.0, 95.0, 1), ('shed', -455.0, -34.0, 88.0, 1), ('shed', -282.0, -180.0, 2.0, 1),
        ('slurry', -345.0, -165.0, 0.0, 1), ('balewall', -398.0, -262.0, 20.0, 1), ('balewall', -540.0, -395.0, 75.0, 1), ('balewall', -300.0, -32.0, 90.0, 1),
        ('tor', -515.0, -278.0, 30.0, 1.0), ('ruin', -300.0, -235.0, 50.0, 1),
        ('truck', -180.0, -262.0, 95.0, 1), ('truck', -164.0, -425.0, 80.0, 1), ('truck', -25.0, -395.0, 30.0, 1),
        # cliff top: wartime pillboxes and dragon's-teeth lines covering the approaches from the sea
        ('pillbox', 70.0, -215.0, 90.0, 1), ('pillbox', 205.0, -410.0, 70.0, 1), ('pillbox', -95.0, -175.0, 120.0, 1),
        ('teeth', -50.0, -200.0, 0.0, 9), ('teeth', 160.0, -330.0, 35.0, 7), ('teeth', -400.0, -30.0, 90.0, 6),
        # beach and shallows: a wrecked trawler, a stranded landing craft, anti-landing hedgehogs
        ('wreck', 440.0, -262.0, 25.0, 1), ('lcraft', 398.0, -352.0, 60.0, 1), ('wreck2', 500.0, -118.0, -70.0, 1),
        ('hedgehogs', 405.0, -330.0, 0.0, 14), ('hedgehogs', 300.0, -150.0, 0.0, 8),
    ]
    return half + [(k, x, -z, -r, s) for k, x, z, r, s in half]
