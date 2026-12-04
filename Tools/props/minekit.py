"""
Map 1 "Open-pit mine" scenery (2026-12-03): an abandoned mine. Same vertex-colour
mesh format as proplib/kits (metres, Z up, origin on the ground, front = +X here).

  bucket_wheel_excavator  95 m landmark, boom collapsed onto the bench below
  haul_truck              mining dump truck, variants: flat/missing tyres, raised body
  drill_rig               crawler blast-hole drill with lattice mast
  crusher_house           steel-framed primary crusher with missing cladding
  silo                    ore bin on legs (optionally buckled and leaning)
  workshop                truck maintenance shed, roof sheets missing
  mining_tyre, drums, light_tower, pole, fence, crate_stack, scrap_pile
"""
import math, random
from mathutils import Vector, Matrix, noise
from proplib import (M, col, vary, mix, box, beam, tube, cyl, blob, CONC, CONC_D, STEEL, STEEL_D, GLASS)
from kits import railing, conveyor, container, RUST

PAINT = col(0.70, 0.53, 0.17, 0.25)        # faded machine yellow
PAINT_D = col(0.55, 0.40, 0.13, 0.2)
RUSTY = col(0.40, 0.23, 0.13, 0.1)
RUST_D = col(0.24, 0.14, 0.09, 0.08)
TYRE = col(0.075, 0.072, 0.07, 0.15)
GREYP = col(0.46, 0.47, 0.46, 0.2)         # faded grey paint
CLAD = col(0.56, 0.55, 0.50, 0.2)          # old galvanised sheeting
CLAD_R = col(0.47, 0.33, 0.24, 0.12)
CLAD_B = col(0.42, 0.46, 0.47, 0.2)          # blue-grey painted sheeting
DARK = col(0.05, 0.05, 0.05, 0.1)          # empty window / interior
DUST = col(0.62, 0.53, 0.42, 0.05)


def weathered(c, rnd, rust=0.35):
    """Pick a paint colour that has aged: faded, sometimes a rusted-through panel."""
    r = rnd.random()
    if r < rust * 0.35:
        return vary(RUST_D, rnd, 0.1)
    if r < rust:
        return vary(mix(c, RUSTY, rnd.uniform(0.35, 0.8)), rnd, 0.08)
    return vary(mix(c, DUST, rnd.uniform(0.0, 0.25)), rnd, 0.06)


def truss(m, a, b, w, h, c, rnd=None, seg=4.0, chord=0.45, lace=0.2, up=(0, 0, 1), skip=0.0, taper=1.0):
    """Rectangular lattice girder from a to b (w wide, h tall), Warren laced."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    upv = Vector(up)
    x = d.cross(upv).normalized()
    y = x.cross(d).normalized()
    L = (b - a).length
    n = max(1, int(L / seg))

    def corner(t, i, j):
        s = 1 + (taper - 1) * t
        return a.lerp(b, t) + x * (w / 2 * i * s) + y * (h / 2 * j * s)
    cs = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for i, j in cs:
        beam(m, corner(0, i, j), corner(1, i, j), chord, c)
    for k in range(n + 1):
        t = k / n
        for q in range(4):
            i0, j0 = cs[q]
            i1, j1 = cs[(q + 1) % 4]
            beam(m, corner(t, i0, j0), corner(t, i1, j1), lace, c)
        if k == n:
            continue
        t1 = (k + 1) / n
        for q in range(4):
            if rnd and rnd.random() < skip:
                continue   # a missing brace
            i0, j0 = cs[q]
            i1, j1 = cs[(q + 1) % 4]
            if k % 2 == 0:
                beam(m, corner(t, i0, j0), corner(t1, i1, j1), lace, c)
            else:
                beam(m, corner(t, i1, j1), corner(t1, i0, j0), lace, c)
    return x, y


def clad_wall(m, p0, p1, z0, z1, c, rnd, panel=2.4, missing=0.2, out=None, hang=0.08):
    """Corrugated wall sheets between two ground points: some missing, some hanging loose."""
    p0, p1 = Vector((p0[0], p0[1], 0)), Vector((p1[0], p1[1], 0))
    d = (p1 - p0)
    L = d.length
    d.normalize()
    nrm = Vector((d.y, -d.x, 0)) if out is None else Vector(out)
    n = max(1, int(L / panel))
    R = Matrix((d, nrm, Vector((0, 0, 1)))).transposed()
    for k in range(n):
        r = rnd.random()
        if r < missing:
            continue
        cc = weathered(c, rnd, 0.3)
        mid = p0 + d * ((k + 0.5) * L / n)
        hgt = z1 - z0
        if r < missing + hang:
            # sheet torn off its top fixings, hanging from one corner
            ang = rnd.uniform(0.2, 0.7) * (1 if rnd.random() < 0.5 else -1)
            Rh = R @ Matrix.Rotation(ang, 3, 'Y')
            box(m, mid + nrm * 0.15 + Vector((0, 0, z0 + hgt * 0.45)), (L / n * 0.98, 0.06, hgt * 0.9), cc, rot=Rh, bottom=True)
            continue
        # sheet with corrugation ribs
        box(m, mid + Vector((0, 0, (z0 + z1) / 2)), (L / n * 0.985, 0.08, hgt), cc, rot=R, bottom=True)
        w = L / n
        for q in range(max(2, int(w / 0.6))):
            off = (q + 0.5) / max(2, int(w / 0.6)) - 0.5
            box(m, mid + d * (off * w) + nrm * 0.07 + Vector((0, 0, (z0 + z1) / 2)), (0.12, 0.08, hgt), mix(cc, DARK, 0.12), rot=R, bottom=True)


def bucket_wheel_excavator(seed=1, boom_deg=-17.0):
    rnd = random.Random(seed)
    m = M()
    # --- crawlers: three groups of two tracks
    for cx, cy in ((16, 0), (-12, 13), (-12, -13)):
        for sy in (-3.2, 3.2):
            box(m, (cx, cy + sy, 2.2), (17, 3.6, 4.4), weathered(GREYP, rnd, 0.6))
            for k in range(-8, 9):   # track plates
                box(m, (cx + k, cy + sy, 0.25), (0.75, 3.8, 0.5), RUST_D)
                box(m, (cx + k, cy + sy, 4.45), (0.75, 3.8, 0.2), RUST_D)
        box(m, (cx, cy, 5.2), (8, 9, 2.0), weathered(PAINT, rnd))
    # frame joining the crawlers
    for (x0, y0), (x1, y1) in (((16, 0), (-12, 13)), ((16, 0), (-12, -13)), ((-12, 13), (-12, -13))):
        beam(m, (x0, y0, 6.0), (x1, y1, 6.0), 2.2, weathered(PAINT, rnd), h=2.0)
    cyl(m, (0, 0, 6.2), 13, 13, 1.6, weathered(PAINT_D, rnd), sides=32)
    cyl(m, (0, 0, 7.8), 12.5, 12.5, 1.2, RUST_D, sides=32)        # slew ring
    # --- superstructure deck and machinery house
    box(m, (-2, 0, 10), (40, 26, 2.2), weathered(PAINT, rnd), bottom=True)
    hx, hy, hw, hd, hz0, hz1 = -10, 0, 24, 18, 11.1, 22
    for i in (-1, 1):
        for j in (-1, 1):
            beam(m, (hx + i * hw / 2, hy + j * hd / 2, hz0), (hx + i * hw / 2, hy + j * hd / 2, hz1), 0.5, STEEL_D)
    for k in range(-5, 6):
        beam(m, (hx + k * hw / 10.0, hy - hd / 2, hz1), (hx + k * hw / 10.0, hy + hd / 2, hz1), 0.4, STEEL_D)
    clad_wall(m, (hx - hw / 2, hy - hd / 2), (hx + hw / 2, hy - hd / 2), hz0, hz1, PAINT, rnd, missing=0.25, out=(0, -1, 0))
    clad_wall(m, (hx + hw / 2, hy + hd / 2), (hx - hw / 2, hy + hd / 2), hz0, hz1, PAINT, rnd, missing=0.2, out=(0, 1, 0))
    clad_wall(m, (hx - hw / 2, hy + hd / 2), (hx - hw / 2, hy - hd / 2), hz0, hz1, PAINT, rnd, missing=0.3, out=(-1, 0, 0))
    clad_wall(m, (hx + hw / 2, hy - hd / 2), (hx + hw / 2, hy + hd / 2), hz0, hz1, PAINT, rnd, missing=0.2, out=(1, 0, 0))
    box(m, (hx, hy, hz0 + 1), (hw - 1, hd - 1, 2), DARK)          # dark interior floor + machinery
    for k in range(3):
        cyl(m, (hx - 6 + k * 6, hy + rnd.uniform(-3, 3), hz0), 1.8, 1.8, 4.5, RUST_D, sides=10, axis=(0, 1, 0.0001))
    # roof sheets, half of them gone
    for k in range(12):
        if rnd.random() < 0.45:
            continue
        box(m, (hx - hw / 2 + (k + 0.5) * hw / 12, hy, hz1 + 0.2), (hw / 12 * 0.97, hd + 0.6, 0.12), weathered(CLAD, rnd, 0.5))
    # operator cab at the front corner, windows smashed
    cxb, cyb = 12, -10
    box(m, (cxb, cyb, 14.5), (6, 4.5, 4.5), weathered(PAINT, rnd))
    for k in range(3):
        box(m, (cxb + 3.02, cyb - 1.4 + k * 1.4, 15.2), (0.1, 1.2, 2.2), DARK if rnd.random() < 0.7 else GLASS)
    railing(m, [(-22, -13, 11.1), (18, -13, 11.1), (18, 13, 11.1), (-22, 13, 11.1)], h=1.2, c=weathered(PAINT, rnd, 0.6))
    # --- A-frame mast and stays
    apex = Vector((-2, 0, 58))
    for sy in (-7, 7):
        beam(m, (4, sy, 11), apex + Vector((0, sy * 0.15, 0)), 1.5, weathered(PAINT, rnd))
        beam(m, (-14, sy, 11), apex + Vector((0, sy * 0.15, 0)), 1.3, weathered(PAINT, rnd))
    for z in range(18, 56, 8):
        t = (z - 11) / 47
        beam(m, (4 - 6 * t, -7 * (1 - t * 0.85), z), (4 - 6 * t, 7 * (1 - t * 0.85), z), 0.5, weathered(PAINT, rnd))
    box(m, apex + Vector((0, 0, 1)), (4, 4, 3), weathered(PAINT_D, rnd))
    # --- bucket-wheel boom
    piv = Vector((14, 0, 19))
    L = 74.0
    ang = math.radians(boom_deg)
    tip = piv + Vector((math.cos(ang) * L, 0, math.sin(ang) * L))
    truss(m, piv, tip, 7.0, 6.5, weathered(PAINT, rnd, 0.5), rnd, seg=4.6, chord=0.6, lace=0.28, skip=0.06, taper=0.7)
    # belt and walkway inside the boom
    beam(m, piv + Vector((0, 0, -1.8)), tip + Vector((0, 0, -1.2)), 1.6, RUST_D, h=0.4)
    railing(m, [piv + Vector((0, -3.6, 3.3)), tip + Vector((0, -2.6, 2.4))], c=weathered(PAINT, rnd, 0.7))
    # stays from the apex: one to the boom tip, one snapped and hanging
    for sy in (-2.5, 2.5):
        if sy > 0:
            pts = [apex.lerp(tip + Vector((0, sy, 3)), t) + Vector((0, 0, -3.5 * math.sin(math.pi * t))) for t in [i / 16 for i in range(17)]]
            tube(m, pts, [0.25] * 17, RUST_D, sides=5)
        else:
            mid = apex.lerp(tip, 0.45)
            pts = [apex + Vector((0, sy, 0))] + [mid + Vector((0, sy, -i * 6.0 - (i * i) * 0.5)) for i in range(6)]
            tube(m, pts, [0.25] * len(pts), RUST_D, sides=5)
    # --- bucket wheel
    R = 10.5
    wc = tip + Vector((math.cos(ang) * 2.0, 0, 0))
    ax = Vector((0, 1, 0))
    for sy in (-2.0, 2.0):
        ring = [wc + Vector((math.cos(a) * R, sy, math.sin(a) * R)) for a in [2 * math.pi * k / 36 for k in range(37)]]
        tube(m, ring, [0.6] * 37, weathered(PAINT, rnd, 0.5), sides=6, cap_end=False)
    cyl(m, wc + Vector((0, -3.5, 0)), 2.2, 2.2, 7, RUST_D, sides=16, axis=(0, 1, 0))
    for k in range(9):
        a = 2 * math.pi * k / 9 + 0.2
        for sy in (-2.0, 2.0):
            beam(m, wc + Vector((0, sy, 0)), wc + Vector((math.cos(a) * R, sy, math.sin(a) * R)), 0.7, weathered(PAINT, rnd, 0.5))
    missing = {2, 3, 10}
    for k in range(18):
        a = 2 * math.pi * k / 18
        if k in missing:
            continue
        c = Vector((math.cos(a), 0, math.sin(a)))
        t = Vector((-math.sin(a), 0, math.cos(a)))
        Rb = Matrix((t, ax, c)).transposed()
        p = wc + c * (R + 1.2)
        tilt = Matrix.Rotation(rnd.uniform(-0.15, 0.15), 3, 'Y') if k in (4, 11) else Matrix.Identity(3)
        bc = weathered(PAINT, rnd, 0.7)
        box(m, p, (3.4, 4.0, 0.3), bc, rot=Rb @ tilt, bottom=True)                  # back plate
        box(m, p + t * 1.6 + c * 1.3, (0.3, 4.0, 2.6), bc, rot=Rb @ tilt, bottom=True)  # lip
        for q in range(4):
            beam(m, p + t * 1.8 + c * 2.6 + ax * (-1.5 + q), p + t * 2.6 + c * 3.2 + ax * (-1.5 + q), 0.3, RUST_D)
    # --- counterweight boom and counterweight
    cw = Vector((-52, 0, 30))
    truss(m, Vector((-12, 0, 21)), cw, 6.0, 5.5, weathered(PAINT, rnd, 0.5), rnd, seg=4.5, chord=0.55, lace=0.25, skip=0.05)
    box(m, cw + Vector((-4, 0, -4)), (12, 11, 10), weathered(CONC_D, rnd, 0.2), bottom=True)
    pts = [apex.lerp(cw, t) + Vector((0, 0, -2.0 * math.sin(math.pi * t))) for t in [i / 12 for i in range(13)]]
    tube(m, pts, [0.25] * 13, RUST_D, sides=5)
    # --- discharge boom off to the side, chute hanging
    d0 = Vector((-6, -12, 12))
    d1 = Vector((-26, -52, 9))
    truss(m, d0, d1, 4.0, 3.5, weathered(PAINT, rnd, 0.5), rnd, seg=4.0, chord=0.4, lace=0.2, skip=0.08)
    box(m, d1 + Vector((0, 0, -3)), (4, 4, 5), weathered(PAINT_D, rnd, 0.7))
    return m


def bucket(seed):
    """A loose excavator bucket lying on the ground."""
    rnd = random.Random(seed)
    m = M()
    c = weathered(PAINT, rnd, 0.8)
    box(m, (0, 0, 0.2), (3.4, 4.0, 0.4), c)
    box(m, (1.6, 0, 1.3), (0.3, 4.0, 2.6), c)
    box(m, (-1.6, 0, 0.9), (0.3, 4.0, 1.8), c)
    for sy in (-2, 2):
        box(m, (0, sy, 1.1), (3.4, 0.3, 2.2), c)
    for q in range(4):
        beam(m, (1.8, -1.5 + q, 2.6), (2.7, -1.5 + q, 3.1), 0.3, RUST_D)
    return m


def mining_tyre(seed, r=2.0, w=1.5, flat=0.0, sides=28):
    """Huge earthmover tyre on its side axis (Y), tread blocks, rim. flat squashes the bottom."""
    rnd = random.Random(seed)
    m = M()
    ri = r * 0.5
    verts, faces, cols = [], [], []
    rings = [(-w / 2, ri), (-w / 2, r * 0.92), (-w * 0.42, r), (w * 0.42, r), (w / 2, r * 0.92), (w / 2, ri)]
    for k in range(sides):
        a = 2 * math.pi * k / sides
        for y, rr in rings:
            tread = 1.0 if rr < r else (1.0 + 0.035 * (k % 2))
            z = math.sin(a) * rr * tread
            x = math.cos(a) * rr * tread
            if flat and z < -r * (1 - flat):
                z = -r * (1 - flat) + (z + r * (1 - flat)) * 0.3
                x *= 1 + flat * 0.4
            verts.append((x, y, z + r * (1 - flat * 0.75)))
            cols.append(vary(TYRE, rnd, 0.1))
    nr = len(rings)
    for k in range(sides):
        k1 = (k + 1) % sides
        for j in range(nr - 1):
            faces.append((k * nr + j, k1 * nr + j, k1 * nr + j + 1, k * nr + j + 1))
    m.add(verts, faces, cols)
    zc = r * (1 - flat * 0.75)
    cyl(m, (0, -w * 0.45, zc), ri, ri, w * 0.9, weathered(PAINT, rnd, 0.8), sides=16, axis=(0, 1, 0))
    cyl(m, (0, -w * 0.5, zc), ri * 0.35, ri * 0.35, w, RUST_D, sides=10, axis=(0, 1, 0))
    return m


def haul_truck(seed, flat=(), missing=(), raise_deg=0.0, rust=0.45):
    """Mining dump truck (~14.5 m long, 8.5 m wide, 7.5 m tall), +X forward."""
    rnd = random.Random(seed)
    m = M()
    paint = weathered(PAINT, rnd, rust)
    paint2 = weathered(PAINT, rnd, rust)
    tr = 1.95
    wheels = [(4.6, 3.3, 'F'), (4.6, -3.3, 'F'), (-3.6, 2.6, 'R'), (-3.6, 3.95, 'R'), (-3.6, -2.6, 'R'), (-3.6, -3.95, 'R')]
    for i, (x, y, kind) in enumerate(wheels):
        if i in missing:
            # axle on timber blocks where the tyre was taken
            for q in range(3):
                box(m, (x, y, 0.25 + q * 0.5), (1.6 if q % 2 else 0.5, 0.5 if q % 2 else 1.6, 0.5), col(0.3, 0.22, 0.15))
            cyl(m, (x, y - 0.6, 1.7), 0.7, 0.7, 1.2, RUST_D, sides=12, axis=(0, 1, 0))
            continue
        t = mining_tyre(seed * 10 + i, tr, 1.35, flat=0.28 if i in flat else 0.0)
        t.transform(Matrix.Translation((x, y - (0 if y > 0 else 0), 0)))
        m.merge(t)
    # chassis rails, axles, rear axle housing
    for sy in (-1.2, 1.2):
        box(m, (0.2, sy, 2.4), (12.5, 0.6, 1.3), RUST_D)
    box(m, (-3.6, 0, 2.1), (1.4, 6.4, 1.3), RUST_D)
    box(m, (4.6, 0, 2.1), (1.0, 5.6, 0.9), RUST_D)
    # engine bay, radiator, front bumper
    box(m, (5.2, 0, 3.4), (3.2, 2.8, 2.6), paint)
    box(m, (6.9, 0, 3.6), (0.4, 3.6, 2.8), col(0.12, 0.12, 0.12))
    for k in range(9):
        box(m, (7.12, -1.6 + k * 0.4, 3.6), (0.06, 0.12, 2.6), RUST_D)
    box(m, (7.0, 0, 1.6), (0.8, 7.2, 1.0), paint2)
    # upper deck across the front, cab on the left, ladder
    box(m, (5.7, 0, 4.9), (3.0, 8.4, 0.35), paint2, bottom=True)
    railing(m, [(7.2, -4.2, 5.1), (7.2, 4.2, 5.1)], h=1.1, c=paint2, post=1.4)
    box(m, (5.6, 2.6, 6.4), (2.6, 2.6, 2.6), paint)
    for sy, w in ((2.6, 2.2),):
        box(m, (6.92, sy, 6.8), (0.05, w, 1.4), DARK)      # windscreen gone
    box(m, (5.6, 3.92, 6.8), (2.0, 0.05, 1.3), DARK if rnd.random() < 0.6 else GLASS)
    for k in range(6):
        beam(m, (7.6, -2.8, 0.9 + k * 0.7), (6.9, -2.2, 1.2 + k * 0.7), 0.12, RUST_D)
    # air filters + exhausts on the deck
    for sy in (-2.0, -0.8):
        cyl(m, (6.2, sy, 5.1), 0.4, 0.4, 1.3, RUST_D, sides=8)
    # dump body: floor, sides, front wall, canopy over the cab; pivots at the back
    body = M()
    bc = weathered(PAINT, rnd, rust + 0.2)
    box(body, (-1.2, 0, 3.9), (11.5, 7.4, 0.5), bc)
    for sy in (-3.7, 3.7):
        box(body, (-1.0, sy, 5.3), (11.5, 0.35, 2.8), bc)
        for k in range(6):   # side ribs
            box(body, (-6 + k * 2.1, sy * 1.03, 5.3), (0.3, 0.3, 2.8), weathered(PAINT, rnd, 0.7))
    box(body, (4.4, 0, 5.6), (0.35, 7.4, 3.4), bc)
    box(body, (5.9, 0, 7.4), (3.6, 8.0, 0.3), bc)                 # canopy
    # load left in the body: dusty ore heap
    blob(body, (-1.5, 0, 4.6), (4.2, 3.0, 1.3), DUST, rnd, lumpy=0.3, sub=2, flatten_bottom=0.3)
    if raise_deg:
        piv = Vector((-6.6, 0, 3.2))
        Rm = Matrix.Translation(piv) @ Matrix.Rotation(math.radians(raise_deg), 4, 'Y') @ Matrix.Translation(-piv)
        body.transform(Rm)
        for sy in (-1.0, 1.0):   # hoist rams
            beam(m, (0.5, sy, 2.4), Rm @ Vector((0.5, sy, 3.9)), 0.35, STEEL)
    m.merge(body)
    return m


def drill_rig(seed, mast_deg=78.0):
    rnd = random.Random(seed)
    m = M()
    paint = weathered(PAINT, rnd, 0.5)
    for sy in (-1.9, 1.9):
        box(m, (0, sy, 0.7), (7.5, 1.0, 1.4), RUST_D)
    box(m, (0, 0, 2.0), (8.0, 4.4, 1.3), paint)
    box(m, (-2.0, 0, 3.6), (4.0, 4.0, 2.0), paint)
    box(m, (1.6, 1.4, 3.6), (2.0, 1.6, 2.2), paint)
    box(m, (2.62, 1.4, 3.9), (0.05, 1.3, 1.1), DARK)
    piv = Vector((3.4, 0, 2.8))
    a = math.radians(mast_deg)
    top = piv + Vector((-math.cos(a) * 19, 0, math.sin(a) * 19))
    truss(m, piv, top, 1.3, 1.3, weathered(PAINT, rnd, 0.6), rnd, seg=1.6, chord=0.2, lace=0.08, skip=0.05)
    beam(m, piv.lerp(top, 0.1), piv.lerp(top, 0.95), 0.25, STEEL_D)   # drill string
    box(m, top + Vector((0, 0, 0.6)), (1.4, 1.4, 1.2), paint)
    return m


def crusher_house(seed, w=44.0, d=30.0, h=40.0):
    """Primary crusher building: steel frame, floors, cladding falling off, dump pocket walls."""
    rnd = random.Random(seed)
    m = M()
    nx, ny = 4, 3
    xs = [-w / 2 + i * w / nx for i in range(nx + 1)]
    ys = [-d / 2 + j * d / ny for j in range(ny + 1)]
    for x in xs:
        for y in ys:
            beam(m, (x, y, 0), (x, y, h), 0.7, weathered(STEEL_D, rnd, 0.6))
    for z in (10, 20, h):
        for x in xs:
            beam(m, (x, ys[0], z), (x, ys[-1], z), 0.55, weathered(STEEL_D, rnd, 0.6))
        for y in ys:
            beam(m, (xs[0], y, z), (xs[-1], y, z), 0.55, weathered(STEEL_D, rnd, 0.6))
        if z < h:
            box(m, (0, 0, z + 0.1), (w * 0.9, d * 0.9, 0.3), weathered(CONC_D, rnd, 0.3))
    for (x0, y0), (x1, y1), o in (((xs[0], ys[0]), (xs[-1], ys[0]), (0, -1, 0)), ((xs[-1], ys[-1]), (xs[0], ys[-1]), (0, 1, 0)),
                                  ((xs[0], ys[-1]), (xs[0], ys[0]), (-1, 0, 0)), ((xs[-1], ys[0]), (xs[-1], ys[-1]), (1, 0, 0))):
        clad_wall(m, (x0, y0), (x1, y1), 10, h, CLAD_B, rnd, panel=2.6, missing=0.24, out=o, hang=0.1)
        clad_wall(m, (x0, y0), (x1, y1), 0, 10, CONC_D, rnd, panel=4.0, missing=0.05, out=o, hang=0.0)
    for k in range(16):
        if rnd.random() < 0.4:
            continue
        box(m, (-w / 2 + (k + 0.5) * w / 16, 0, h + 0.5), (w / 16 * 0.96, d + 1, 0.15), weathered(CLAD_B, rnd, 0.5))
    # crusher machinery inside
    cyl(m, (0, 0, 10.4), 5, 3.5, 7, RUST_D, sides=16)
    box(m, (0, 0, 2.5), (10, 10, 5), weathered(CONC_D, rnd, 0.2))
    # dump pocket: concrete walls and a ramp where trucks tipped into the crusher
    for sy in (-7, 7):
        box(m, (w / 2 + 9, sy, 6), (18, 1.6, 12), weathered(CONC, rnd, 0.2))
    box(m, (w / 2 + 2, 0, 9), (2, 15.6, 6), weathered(CONC, rnd, 0.2))
    railing(m, [(w / 2 + 18, -7.8, 12), (w / 2 + 1, -7.8, 12)], c=weathered(PAINT, rnd, 0.6))
    # stair tower up the side
    for z in range(0, int(h), 3):
        box(m, (-w / 2 - 3, -d / 2 + 3 + (z // 3 % 2) * 3, z + 1.5), (3, 2.6, 0.2), weathered(STEEL_D, rnd, 0.6))
    for x in (-w / 2 - 4.5, -w / 2 - 1.5):
        for y in (-d / 2 + 1, -d / 2 + 7):
            beam(m, (x, y, 0), (x, y, h), 0.25, weathered(STEEL_D, rnd, 0.6))
    return m


def silo(seed, r=7.5, h=26.0, legs=10.0, buckled=0.0):
    rnd = random.Random(seed)
    m = M()
    sides = 28
    rings = 12
    verts, faces, cols = [], [], []
    for j in range(rings + 1):
        z = legs + 4 + h * j / rings
        for k in range(sides):
            a = 2 * math.pi * k / sides
            rr = r
            if buckled:
                # crushed in on one side near the bottom, crumpled folds
                dent = max(0.0, math.cos(a - 0.6)) ** 2 * max(0.0, 1 - j / (rings * 0.6))
                rr = r * (1 - buckled * 0.35 * dent * (0.7 + 0.3 * math.sin(k * 2.3 + j * 1.7)))
            verts.append((math.cos(a) * rr, math.sin(a) * rr, z))
            ccol = weathered(GREYP, rnd, 0.25) if (k // 4 + j) % 3 else weathered(GREYP, rnd, 0.7)
            cols.append(ccol)
    for j in range(rings):
        for k in range(sides):
            k1 = (k + 1) % sides
            faces.append((j * sides + k, j * sides + k1, (j + 1) * sides + k1, (j + 1) * sides + k))
    m.add(verts, faces, cols, flat=bool(buckled))
    cyl(m, (0, 0, legs + 4 + h), r, 1.2, 3.0, weathered(GREYP, rnd, 0.4), sides=sides)    # roof cone
    cyl(m, (0, 0, legs), 0.9, r, 4.0, weathered(GREYP, rnd, 0.6), sides=sides)            # hopper
    for k in range(6):
        a = 2 * math.pi * k / 6
        p = Vector((math.cos(a) * r * 0.9, math.sin(a) * r * 0.9, 0))
        beam(m, p, p + Vector((0, 0, legs + 4)), 0.6, weathered(STEEL_D, rnd, 0.6))
        q = Vector((math.cos(a + 1.05) * r * 0.9, math.sin(a + 1.05) * r * 0.9, 0))
        if rnd.random() > 0.2:
            beam(m, p + Vector((0, 0, 1)), q + Vector((0, 0, legs)), 0.25, weathered(STEEL_D, rnd, 0.6))
    # cage ladder
    for z in range(int(legs + 4), int(legs + 4 + h), 1):
        beam(m, (r + 0.4, -0.4, z), (r + 0.4, 0.4, z), 0.06, RUST_D)
    if buckled:
        lean = Matrix.Rotation(math.radians(7 * buckled), 4, Vector((math.sin(0.6), -math.cos(0.6), 0)))
        m.transform(lean)
    return m


def workshop(seed, w=48.0, d=28.0, h=16.0):
    """Truck maintenance shed: portal frames, big door bays on the front, roof sheets missing."""
    rnd = random.Random(seed)
    m = M()
    n = 8
    for k in range(n + 1):
        x = -w / 2 + k * w / n
        fc = weathered(STEEL_D, rnd, 0.6)
        for sy in (-1, 1):
            beam(m, (x, sy * d / 2, 0), (x, sy * d / 2, h), 0.6, fc)
            beam(m, (x, sy * d / 2, h), (x, 0, h + 3.5), 0.55, fc)
        if k < n:
            for sy in (-1, 1):
                beam(m, (x, sy * d / 2, h), (x + w / n, sy * d / 2, h), 0.3, fc)
    # roof: sheets with gaps
    for k in range(24):
        for sy in (-1, 1):
            if rnd.random() < 0.3:
                continue
            x = -w / 2 + (k + 0.5) * w / 24
            pitch = math.atan2(3.5, d / 2)
            R = Matrix.Rotation(-sy * pitch, 3, 'X')
            box(m, (x, sy * d / 4, h + 1.75), (w / 24 * 0.97, d / 2 / math.cos(pitch) + 0.6, 0.1), weathered(CLAD, rnd, 0.5), rot=R, bottom=True)
    # back and side walls; front has three open bays
    clad_wall(m, (w / 2, d / 2), (-w / 2, d / 2), 0, h, CLAD, rnd, panel=1.3, missing=0.18, out=(0, 1, 0))
    clad_wall(m, (-w / 2, d / 2), (-w / 2, -d / 2), 0, h, CLAD, rnd, panel=1.3, missing=0.25, out=(-1, 0, 0))
    clad_wall(m, (w / 2, -d / 2), (w / 2, d / 2), 0, h, CLAD, rnd, panel=1.3, missing=0.15, out=(1, 0, 0))
    for k in range(3):
        x0 = -w / 2 + k * w / 3
        clad_wall(m, (x0, -d / 2), (x0 + 3, -d / 2), 0, h, CLAD, rnd, panel=1.3, missing=0.1, out=(0, -1, 0))
        clad_wall(m, (x0 + 3, -d / 2), (x0 + w / 3, -d / 2), h - 3, h, CLAD, rnd, panel=1.3, missing=0.2, out=(0, -1, 0))
        if k == 1:   # one roller door jammed half down
            box(m, (x0 + 3 + (w / 3 - 3) / 2, -d / 2 + 0.3, h - 6), ((w / 3 - 3) * 0.98, 0.15, 6), weathered(CLAD_R, rnd, 0.6))
    box(m, (0, 0, 0.05), (w, d, 0.1), weathered(CONC_D, rnd, 0.2))
    return m


def drums(seed, n=9):
    rnd = random.Random(seed)
    m = M()
    cs = [col(0.18, 0.28, 0.4, 0.2), col(0.45, 0.12, 0.08, 0.2), col(0.3, 0.32, 0.2, 0.2), RUST_D]
    for k in range(n):
        c = weathered(rnd.choice(cs), rnd, 0.6)
        x, y = rnd.uniform(-2.5, 2.5), rnd.uniform(-2.5, 2.5)
        if rnd.random() < 0.3:   # tipped over
            a = rnd.uniform(0, 6.28)
            cyl(m, (x, y, 0.3), 0.3, 0.3, 0.9, c, sides=10, axis=(math.cos(a), math.sin(a), 0))
        else:
            cyl(m, (x, y, 0), 0.3, 0.3, 0.9, c, sides=10)
    return m


def light_tower(seed, fallen=True):
    rnd = random.Random(seed)
    m = M()
    paint = weathered(PAINT, rnd, 0.6)
    box(m, (0, 0, 1.0), (4.5, 2.0, 1.4), paint)
    for sy in (-1, 1):
        cyl(m, (-0.8, sy * 1.1, 0.45), 0.45, 0.45, 0.3, TYRE, sides=10, axis=(0, sy, 0))
    base = Vector((1.8, 0, 1.7))
    top = base + (Vector((7.5, 1.5, -1.0)) if fallen else Vector((0, 0, 9)))
    beam(m, base, top, 0.25, STEEL)
    for k in range(4):
        box(m, top + Vector((0.4, -0.9 + k * 0.6, 0.3)), (0.4, 0.5, 0.5), DARK)
    return m


def pole(seed, h=12.0, lean=6.0):
    rnd = random.Random(seed)
    m = M()
    a = math.radians(lean)
    top = Vector((math.sin(a) * h, 0, math.cos(a) * h))
    cyl(m, (0, 0, 0), 0.18, 0.13, h, col(0.28, 0.22, 0.17), sides=8, axis=tuple(top.normalized()))
    beam(m, top + Vector((0, -1.4, -0.5)), top + Vector((0, 1.4, -0.5)), 0.12, col(0.28, 0.22, 0.17))
    return m


def fence(seed, length=30.0, h=2.4):
    rnd = random.Random(seed)
    m = M()
    n = int(length / 3)
    for k in range(n + 1):
        lean = rnd.uniform(-0.15, 0.15) if rnd.random() < 0.4 else 0
        p = Vector((k * 3.0, 0, 0))
        beam(m, p, p + Vector((0, math.sin(lean) * h, h)), 0.08, STEEL_D)
        if k < n and rnd.random() > 0.25:
            # sagging mesh panel (dark, see-through-ish strips)
            for q in range(5):
                z = 0.3 + q * 0.45
                beam(m, p + Vector((0, 0, z)), p + Vector((3, 0, z - (0.15 if q > 2 else 0))), 0.03, STEEL)
    return m


def crate_stack(seed):
    rnd = random.Random(seed)
    m = M()
    for k in range(rnd.randint(3, 7)):
        s = rnd.uniform(1.0, 1.8)
        x, y = rnd.uniform(-2, 2), rnd.uniform(-2, 2)
        z = s / 2 if k < 4 else s / 2 + 1.4
        box(m, (x, y, z), (s, s * rnd.uniform(0.8, 1.2), s), vary(col(0.42, 0.32, 0.22), rnd, 0.15),
            rot=Matrix.Rotation(rnd.uniform(0, 1.5), 3, 'Z'))
    return m


def scrap_pile(seed, r=6.0):
    rnd = random.Random(seed)
    m = M()
    blob(m, (0, 0, 0), (r, r * 0.8, r * 0.35), RUST_D, rnd, lumpy=0.4, sub=2, flatten_bottom=0.1)
    for k in range(26):
        a = rnd.uniform(0, 6.28)
        d = rnd.uniform(0, r * 0.9)
        p = Vector((math.cos(a) * d, math.sin(a) * d, r * 0.35 * (1 - d / r) + 0.2))
        q = p + Vector((rnd.uniform(-3, 3), rnd.uniform(-3, 3), rnd.uniform(-0.5, 1.5)))
        if rnd.random() < 0.5:
            beam(m, p, q, rnd.uniform(0.15, 0.4), weathered(rnd.choice([PAINT, GREYP, STEEL_D]), rnd, 0.8))
        else:
            box(m, p, (rnd.uniform(1, 3), rnd.uniform(0.05, 1.5), rnd.uniform(0.05, 1)), weathered(rnd.choice([PAINT, CLAD, STEEL_D]), rnd, 0.8),
                rot=Matrix.Rotation(rnd.uniform(0, 3), 3, Vector((rnd.random(), rnd.random(), rnd.random())).normalized()))
    return m


def conveyor_run(seed, a, b, h=8.0, collapsed=None):
    """Long ground conveyor on trestles from a to b (local metres). collapsed = (t0, t1) part fallen."""
    rnd = random.Random(seed)
    m = M()
    a, b = Vector(a), Vector(b)
    d = b - a
    L = d.length
    dn = d.normalized()
    side = Vector((-dn.y, dn.x, 0))
    n = int(L / 12)
    for k in range(n + 1):
        t = k / n
        p = a.lerp(b, t)
        if collapsed and collapsed[0] < t < collapsed[1]:
            continue
        for s in (-1.3, 1.3):
            beam(m, p + side * s * 1.6, p + side * s + Vector((0, 0, h)), 0.3, weathered(STEEL_D, rnd, 0.6))
        beam(m, p + side * -1.5 + Vector((0, 0, h)), p + side * 1.5 + Vector((0, 0, h)), 0.3, weathered(STEEL_D, rnd, 0.6))

    def gallery(p, q, zp, zq):
        P, Q = p + Vector((0, 0, zp)), q + Vector((0, 0, zq))
        truss(m, P + Vector((0, 0, 1.2)), Q + Vector((0, 0, 1.2)), 3.0, 2.2, weathered(GREYP, rnd, 0.6), rnd, seg=3.0, chord=0.2, lace=0.08, skip=0.05)
        beam(m, P + Vector((0, 0, 0.5)), Q + Vector((0, 0, 0.5)), 1.3, RUST_D, h=0.3)
    if collapsed:
        t0, t1 = collapsed
        gallery(a, a.lerp(b, t0), h, h)
        gallery(a.lerp(b, t1), b, h, h)
        # the fallen span: one end still hooked on at the top, the other in the dirt
        gallery(a.lerp(b, t0), a.lerp(b, t1), h, -1.0)
    else:
        gallery(a, b, h, h)
    return m


def dry_shrub(seed, r=1.2):
    """Low desert scrub: a clump of grey-brown twiggy balls."""
    rnd = random.Random(seed)
    m = M()
    base = rnd.choice([col(0.34, 0.31, 0.22), col(0.30, 0.28, 0.20), col(0.40, 0.34, 0.24), col(0.28, 0.30, 0.22)])
    for k in range(rnd.randint(3, 6)):
        a = rnd.uniform(0, 6.28)
        d = rnd.uniform(0, r * 0.6)
        s = r * rnd.uniform(0.35, 0.65)
        blob(m, (math.cos(a) * d, math.sin(a) * d, s * 0.45), (s, s, s * 0.75), vary(base, rnd, 0.15), rnd, lumpy=0.55, sub=2, flatten_bottom=0.4)
    return m


def screen_house(seed, w=26.0, d=16.0, h=22.0):
    """Screening plant: tall clad box on a steel frame with chutes, mostly stripped."""
    rnd = random.Random(seed)
    m = M()
    for x in (-w / 2, 0, w / 2):
        for y in (-d / 2, d / 2):
            beam(m, (x, y, 0), (x, y, h), 0.6, weathered(STEEL_D, rnd, 0.6))
    for z in (8, h):
        for y in (-d / 2, d / 2):
            beam(m, (-w / 2, y, z), (w / 2, y, z), 0.5, weathered(STEEL_D, rnd, 0.6))
        for x in (-w / 2, 0, w / 2):
            beam(m, (x, -d / 2, z), (x, d / 2, z), 0.5, weathered(STEEL_D, rnd, 0.6))
    box(m, (0, 0, 8.2), (w, d, 0.4), weathered(CONC_D, rnd, 0.3))
    for (x0, y0), (x1, y1), o in (((-w / 2, -d / 2), (w / 2, -d / 2), (0, -1, 0)), ((w / 2, d / 2), (-w / 2, d / 2), (0, 1, 0)),
                                  ((-w / 2, d / 2), (-w / 2, -d / 2), (-1, 0, 0)), ((w / 2, -d / 2), (w / 2, d / 2), (1, 0, 0))):
        clad_wall(m, (x0, y0), (x1, y1), 8.4, h, CLAD_B, rnd, panel=2.4, missing=0.22, out=o, hang=0.12)
    for k in range(10):
        if rnd.random() < 0.35:
            continue
        box(m, (-w / 2 + (k + 0.5) * w / 10, 0, h + 0.3), (w / 10 * 0.96, d + 0.8, 0.15), weathered(CLAD_B, rnd, 0.5))
    for k in range(3):   # discharge chutes under the floor
        cyl(m, (-8 + k * 8, 0, 2.5), 1.0, 2.2, 5.5, weathered(RUSTY, rnd, 0.5), sides=8)
    return m


def transfer_tower(seed, h=30.0, s=8.0):
    rnd = random.Random(seed)
    m = M()
    for i in (-1, 1):
        for j in (-1, 1):
            beam(m, (i * s / 2, j * s / 2, 0), (i * s / 2 * 0.8, j * s / 2 * 0.8, h), 0.5, weathered(STEEL_D, rnd, 0.6))
    for z in range(4, int(h), 5):
        t = z / h
        e = s / 2 * (1 - 0.2 * t)
        for (x0, y0), (x1, y1) in (((-e, -e), (e, -e)), ((e, -e), (e, e)), ((e, e), (-e, e)), ((-e, e), (-e, -e))):
            beam(m, (x0, y0, z), (x1, y1, z), 0.3, weathered(STEEL_D, rnd, 0.6))
            if rnd.random() > 0.15:
                beam(m, (x0, y0, z), (x1, y1, min(h, z + 5)), 0.2, weathered(STEEL_D, rnd, 0.6))
    box(m, (0, 0, h + 3), (s + 2, s + 2, 6), weathered(CLAD_B, rnd, 0.5))
    box(m, (s / 2 + 1.02, 0, h + 3), (0.05, 3, 2), DARK)
    return m


# ---------------------------------------------------------------------------
# Cover (2026-12-04): things a real mine has standing around, placed where a
# real mine would put them (see mine.covers()).
# ---------------------------------------------------------------------------
GRAVEL = col(0.50, 0.42, 0.33, 0.04)
GRAVEL_D = col(0.40, 0.33, 0.26, 0.04)


def windrow_piece(seed, length=9.0, h=3.4):
    """Safety berm segment: a ridge of pushed-up gravel and broken rock,
    the kind dozers leave along the open edge of every haul road."""
    rnd = random.Random(seed)
    m = M()
    from proplib import rock

    def cf(p, v):
        t = max(0.0, min(1.0, p.z / h))
        return vary(mix(GRAVEL_D, GRAVEL, t), rnd, 0.07)
    # long, low core that overlaps its neighbours so the ridge reads as one bank
    blob(m, (0, 0, 0), (length * 0.85, h * 1.7, h * 0.85), GRAVEL, rnd, lumpy=0.12, sub=3, flatten_bottom=0.02, cols_fn=cf)
    for k in range(rnd.randint(16, 24)):
        x = rnd.uniform(-length * 0.6, length * 0.6)
        y = rnd.uniform(-1, 1) * h * 1.5
        prof = max(0.0, 1 - (y / (h * 1.7)) ** 2) ** 0.5 * max(0.0, 1 - (x / (length * 0.85)) ** 2) ** 0.5
        r = rock(seed * 7 + k, rnd.uniform(0.5, 1.4), base=(0.45, 0.38, 0.31), top=(0.58, 0.49, 0.38), top_amt=0.5)
        mat = Matrix.Translation((x, y, h * 0.85 * prof - 0.35)) @ Matrix.Rotation(rnd.uniform(0, 6.28), 4, 'Z')
        m.merge(r, mat)
    return m


def lego_bays(seed, bays=3, bay_w=16.0, depth=16.0, rows=6):
    """Stockpile bays built from interlocking precast concrete blocks (1.6 x 0.8 x 0.8 m):
    back wall plus dividers, open front facing -X, ore heaped inside, some blocks knocked off."""
    rnd = random.Random(seed)
    m = M()
    bl, bw, bh = 1.6, 0.8, 0.8
    cc = col(0.58, 0.56, 0.52, 0.05)

    def block(x, y, z, along_x):
        if rnd.random() < 0.03:
            return
        c = vary(mix(cc, DUST, rnd.uniform(0.0, 0.5)), rnd, 0.06)
        jit = Matrix.Rotation(rnd.uniform(-0.03, 0.03), 3, 'Z')
        box(m, (x + rnd.uniform(-0.04, 0.04), y + rnd.uniform(-0.04, 0.04), z + bh / 2), (bl, bw, bh) if along_x else (bw, bl, bh), c, rot=jit)
    W = bays * bay_w
    # back wall along Y at x = +depth/2
    for r in range(rows):
        n = int(W / bl)
        off = (bl / 2) * (r % 2)
        for i in range(n):
            block(depth / 2, -W / 2 + bl / 2 + i * bl + off - (bl / 2 if r % 2 else 0), r * bh, False)
    # dividers along X, stepping down toward the open front
    for j in range(bays + 1):
        y = -W / 2 + j * bay_w
        for i in range(int(depth / bl)):
            x = depth / 2 - bw - bl / 2 - i * bl
            top = rows - max(0, i - int(depth / bl) + 3)
            for r in range(top):
                block(x + (bl / 2) * (r % 2) * 0.5, y, r * bh, True)
    # ore heaped against the back wall of each bay
    for j in range(bays):
        y = -W / 2 + (j + 0.5) * bay_w
        if rnd.random() < 0.85:
            blob(m, (depth * 0.15, y, 0), (depth * 0.45, bay_w * 0.4, rows * bh * rnd.uniform(0.5, 0.9)),
                 vary(col(0.34, 0.26, 0.2, 0.04), rnd, 0.05), rnd, lumpy=0.22, sub=3, flatten_bottom=0.02)
    # knocked-off blocks lying in front
    for k in range(rnd.randint(3, 7)):
        a = Matrix.Rotation(rnd.uniform(0, 6.28), 3, 'Z') @ Matrix.Rotation(rnd.uniform(-0.4, 0.4), 3, 'X')
        box(m, (-depth / 2 - rnd.uniform(1, 6), rnd.uniform(-W / 2, W / 2), bh / 2), (bl, bw, bh), vary(cc, rnd, 0.06), rot=a)
    return m


def tyre_stack(seed, n=None):
    """Worn-out haul truck tyres laid flat and stacked, the way tyre bays store them."""
    rnd = random.Random(seed)
    m = M()
    n = n or rnd.randint(2, 4)
    z = 0.0
    for k in range(n):
        t = mining_tyre(seed * 13 + k, flat=0.0)
        mat = Matrix.Translation((rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3), z + 0.75)) @ Matrix.Rotation(math.pi / 2, 4, 'X') @ Matrix.Translation((0, 0, -2.0))
        m.merge(t, Matrix.Rotation(rnd.uniform(0, 6.28), 4, 'Z') @ mat)
        z += 1.5
    return m


def fuel_farm(seed, tanks=3):
    """Bulk diesel tanks (horizontal, on saddles) inside a concrete bund wall."""
    rnd = random.Random(seed)
    m = M()
    L, W, wall = 30.0, 10.0 + 6.5 * (tanks - 1), 1.8
    cc = col(0.6, 0.58, 0.54, 0.05)
    for (cx, cy, sx, sy) in ((0, -W / 2, L, 0.4), (0, W / 2, L, 0.4), (-L / 2, 0, 0.4, W), (L / 2, 0, 0.4, W)):
        box(m, (cx, cy, wall / 2), (sx, sy, wall), vary(mix(cc, DUST, 0.4), rnd, 0.05))
    for k in range(tanks):
        y = -W / 2 + 5 + k * 6.5
        paint = weathered(col(0.82, 0.82, 0.78, 0.2) if k % 2 == 0 else GREYP, rnd, 0.45)
        cyl(m, (-12, y, 3.0), 2.6, 2.6, 24, paint, sides=20, axis=(1, 0, 0))
        for sx in (-8, 0, 8):
            box(m, (sx, y, 0.6), (0.8, 4.0, 1.2), vary(cc, rnd, 0.05))
        box(m, (0, y, 5.8), (2.0, 0.6, 0.4), RUST_D)
    # pipe rack and dispensing island just outside the bund
    for k in range(4):
        box(m, (L / 2 + 3, -W / 2 + 2 + k * (W - 4) / 3, 1.8), (0.3, 0.3, 3.6), RUST_D)
    beam(m, (L / 2 + 3, -W / 2 + 2, 3.5), (L / 2 + 3, W / 2 - 2, 3.5), 0.4, RUSTY)
    return m


def magazine(seed):
    """Explosives magazine: a small concrete store sunk in an earth bund with a dog-leg entry."""
    rnd = random.Random(seed)
    m = M()
    for k in range(14):      # earth bund all round, open only at the dog-leg entry on -X
        ang = k / 14 * 2 * math.pi
        if abs(math.atan2(math.sin(ang), math.cos(ang)) - math.pi) < 0.35 or abs(math.atan2(math.sin(ang), math.cos(ang)) + math.pi) < 0.35:
            continue
        blob(m, (math.cos(ang) * 13, math.sin(ang) * 10, 0), (6.5, 6.5, 6.0), GRAVEL_D, rnd, lumpy=0.15, sub=2, flatten_bottom=0.02,
             cols_fn=lambda p, v: vary(mix(GRAVEL_D, GRAVEL, max(0, min(1, p.z / 6))), rnd, 0.06))
    # flat floor cut inside the bund: the store sits on it, its roof just above the berm
    box(m, (0, 0, 3.5), (10, 7, 4.2), vary(col(0.55, 0.54, 0.5, 0.05), rnd, 0.05), bottom=True)
    box(m, (0, 0, 5.7), (11, 8, 0.3), RUSTY)
    box(m, (-5.05, 0, 3.0), (0.1, 2.4, 2.6), RUST_D)
    box(m, (-14, 3, 2.4), (8, 1.0, 4.8), GRAVEL_D)
    return m


def muck_pile(seed, r=15.0, h=6.0):
    """Blasted rock left at the toe of a face: a low spread of broken rock with big lumps on top."""
    rnd = random.Random(seed)
    m = M()
    from proplib import rock
    blob(m, (0, 0, 0), (r, r * 0.7, h), col(0.42, 0.35, 0.28, 0.04), rnd, lumpy=0.25, sub=3, flatten_bottom=0.02,
         cols_fn=lambda p, v: vary(mix(col(0.36, 0.3, 0.24, 0.04), col(0.5, 0.42, 0.33, 0.04), max(0, min(1, p.z / h))), rnd, 0.08))
    for k in range(rnd.randint(9, 15)):
        a = rnd.uniform(0, 6.28)
        d = rnd.uniform(0, 0.85)
        x, y = math.cos(a) * r * d, math.sin(a) * r * 0.7 * d
        z = h * math.sqrt(max(0, 1 - d * d)) * 0.85
        rk = rock(seed * 31 + k, rnd.uniform(1.0, 2.6), base=(0.44, 0.37, 0.3), top=(0.56, 0.47, 0.37), top_amt=0.4)
        m.merge(rk, Matrix.Translation((x, y, z - 0.6)) @ Matrix.Rotation(rnd.uniform(0, 6.28), 4, 'Z'))
    return m
