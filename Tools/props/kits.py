"""
Map-specific scenery kits (2026-12-02), same vertex-colour format as proplib:
  industry  - storage tank with stair and bund, pipe rack, flare stack, chimney, conveyor bridge
  harbour   - quay wall with fenders and bollards, detailed shipping container, lighthouse
  arctic    - research module on stilts, radar dome
  ruins     - bombed-out apartment shell
Each builder returns an M in metres (Z up, origin on the ground).
"""
import math, random
from mathutils import Vector, Matrix
from proplib import (M, col, vary, mix, box, beam, tube, cyl, blob, window, wall_windows,
                     CONC, CONC_D, STEEL, STEEL_D, GLASS, FRAME_W, WOOD_D)

RUST = col(0.42, 0.24, 0.15, 0.15)
RAIL_Y = col(0.85, 0.65, 0.1, 0.3)


def railing(m, pts, h=1.1, c=RAIL_Y, post=1.8):
    pts = [Vector(p) for p in pts]
    for a, b in zip(pts, pts[1:]):
        L = (b - a).length
        n = max(1, int(L / post))
        for k in range(n + 1):
            p = a.lerp(b, k / n)
            beam(m, p, p + Vector((0, 0, h)), 0.05, c)
        beam(m, a + Vector((0, 0, h)), b + Vector((0, 0, h)), 0.05, c)
        beam(m, a + Vector((0, 0, h * 0.5)), b + Vector((0, 0, h * 0.5)), 0.04, c)


def ring_rail(m, centre, r, z, h=1.1, c=RAIL_Y, n=24):
    pts = [Vector(centre) + Vector((math.cos(2 * math.pi * k / n) * r, math.sin(2 * math.pi * k / n) * r, z)) for k in range(n + 1)]
    railing(m, pts, h, c, post=2.4)


# ------------------------------------------------------------------ industry

def storage_tank(seed, r=11.0, h=14.0):
    """Floating-roof style oil tank: plated shell with weld seams, wind girder, spiral stair,
    roof railing, nozzles and a low earth bund around it."""
    rnd = random.Random(seed)
    m = M()
    shell = vary(rnd.choice([col(0.86, 0.86, 0.84, 0.3), col(0.7, 0.72, 0.68, 0.3), col(0.55, 0.6, 0.56, 0.3)]), rnd, 0.03)
    cyl(m, (0, 0, 0), r + 0.5, r + 0.5, 0.5, CONC_D, sides=40)
    cyl(m, (0, 0, 0.5), r, r, h, shell, sides=40)
    cyl(m, (0, 0, h + 0.5), r, r * 0.2, r * 0.12, mix(shell, STEEL_D, 0.2), sides=40)
    for k in range(1, int(h / 2.4)):                     # plate courses (weld seams)
        cyl(m, (0, 0, 0.5 + k * 2.4), r + 0.02, r + 0.02, 0.06, mix(shell, STEEL_D, 0.35), sides=40, cap=False)
    cyl(m, (0, 0, h - 0.4), r + 0.6, r + 0.6, 0.25, STEEL_D, sides=40)  # wind girder
    ring_rail(m, (0, 0, 0), r - 0.3, h + 0.5 + r * 0.02)
    # spiral stair: treads climbing a quarter turn of the shell
    steps = int(h / 0.25)
    a0 = rnd.uniform(0, 6.28)
    for k in range(steps):
        a = a0 + k / steps * math.pi * 0.6
        z = 0.5 + k * h / steps
        p = Vector((math.cos(a) * (r + 0.6), math.sin(a) * (r + 0.6), z))
        t = Vector((-math.sin(a), math.cos(a), 0))
        box(m, p, (0.8, 0.3, 0.05), STEEL_D, rot=Matrix((Vector((math.cos(a), math.sin(a), 0)), t, Vector((0, 0, 1)))).transposed())
        if k % 4 == 0:
            q = Vector((math.cos(a) * (r + 1.0), math.sin(a) * (r + 1.0), z))
            beam(m, q, q + Vector((0, 0, 1.1)), 0.05, RAIL_Y)
    # nozzles and a pipe leaving the tank at the bottom
    for k in range(3):
        a = a0 + math.pi + k * 0.5
        cyl(m, (math.cos(a) * r, math.sin(a) * r, 1.4), 0.4, 0.4, 1.4, STEEL, sides=10, axis=(math.cos(a), math.sin(a), 0))
    a = a0 + math.pi
    tube(m, [(math.cos(a) * (r + 1.3), math.sin(a) * (r + 1.3), 1.4), (math.cos(a) * (r + 6), math.sin(a) * (r + 6), 1.4), (math.cos(a) * (r + 6), math.sin(a) * (r + 6), 0.4)], [0.35] * 3, STEEL_D, sides=8)
    # logo band
    for k in range(10):
        aa = a0 + 1.2 + k * 0.06
        box(m, (math.cos(aa) * (r + 0.03), math.sin(aa) * (r + 0.03), h * 0.6), (0.06, r * 0.07, 1.6), col(0.75, 0.15, 0.1, 0.2), rot=Matrix.Rotation(aa, 3, 'Z'))
    # earth bund (low ring wall)
    R2 = r + 9
    for k in range(32):
        a = 2 * math.pi * k / 32
        box(m, (math.cos(a) * R2, math.sin(a) * R2, 0.6), (0.9, 2 * math.pi * R2 / 32 + 0.1, 1.2), mix(CONC, col(0.5, 0.44, 0.36), 0.5), rot=Matrix.Rotation(a, 3, 'Z'))
    return m


def pipe_rack(seed, length=36.0, tiers=2):
    """Steel pipe rack: portal bents every 6 m, two tiers of pipes in several colours, a cable tray on top."""
    rnd = random.Random(seed)
    m = M()
    steel = col(0.32, 0.36, 0.38, 0.3)
    w, h0 = 6.0, 5.0
    n = int(length / 6)
    for i in range(n + 1):
        x = -length / 2 + i * 6
        for sy in (-1, 1):
            beam(m, (x, sy * w / 2, 0), (x, sy * w / 2, h0 + (tiers - 1) * 2.5 + 0.3), 0.35, steel)
            box(m, (x, sy * w / 2, 0.15), (0.8, 0.8, 0.3), CONC)
        for t in range(tiers):
            beam(m, (x, -w / 2 - 0.4, h0 + t * 2.5), (x, w / 2 + 0.4, h0 + t * 2.5), 0.3, steel)
        if i < n:
            for sy in (-1, 1):
                beam(m, (x, sy * w / 2, h0), (x + 6, sy * w / 2, h0), 0.22, steel)
                beam(m, (x, sy * w / 2, 1.2), (x + 6, sy * w / 2, h0 - 0.2), 0.12, steel)
    pcols = [col(0.72, 0.7, 0.66, 0.3), col(0.3, 0.42, 0.55, 0.3), col(0.75, 0.6, 0.15, 0.3), col(0.45, 0.2, 0.15, 0.25), col(0.3, 0.45, 0.3, 0.3)]
    for t in range(tiers):
        y = -w / 2 + 0.6
        while y < w / 2 - 0.4:
            r = rnd.choice((0.18, 0.25, 0.35, 0.5))
            c = rnd.choice(pcols)
            z = h0 + t * 2.5 + 0.15 + r
            cyl(m, (-length / 2 - 0.5, y + r, z), r, r, length + 1, c, sides=10, axis=(1, 0, 0))
            for k in range(int(length / 12) + 1):  # flanges
                cyl(m, (-length / 2 + k * 12 - 0.1, y + r, z), r + 0.08, r + 0.08, 0.2, mix(c, STEEL_D, 0.4), sides=10, axis=(1, 0, 0))
            y += 2 * r + 0.25
    box(m, (0, 0, h0 + (tiers - 1) * 2.5 + 1.0), (length + 1, 1.0, 0.15), STEEL_D)  # cable tray
    # a pipe dropping down at one end
    tube(m, [(length / 2 + 0.5, -1.5, h0 + 0.5), (length / 2 + 2, -1.5, h0 + 0.5), (length / 2 + 2, -1.5, 0.6), (length / 2 + 5, -1.5, 0.6)], [0.35] * 4, pcols[1], sides=10)
    return m


def flare_stack(seed, h=55.0):
    """Lattice flare tower with the burner at the top, platforms and an aircraft warning band."""
    rnd = random.Random(seed)
    m = M()
    steel = col(0.5, 0.5, 0.48, 0.3)
    red, white = col(0.8, 0.18, 0.12, 0.3), col(0.9, 0.9, 0.88, 0.3)
    bays = 10
    def corner(z, sx, sy):
        w = 7 - 5 * z / h
        return Vector((sx * w / 2, sy * w / 2, z))
    cs = ((1, 1), (-1, 1), (-1, -1), (1, -1))
    for sx, sy in cs:
        beam(m, corner(0, sx, sy), corner(h, sx, sy), 0.35, steel)
    for k in range(bays):
        za, zb = h * k / bays, h * (k + 1) / bays
        for i in range(4):
            a, b = cs[i], cs[(i + 1) % 4]
            beam(m, corner(zb, *a), corner(zb, *b), 0.2, steel)
            beam(m, corner(za, *a), corner(zb, *b), 0.14, steel)
    # the flare pipe itself, banded red/white near the top
    cyl(m, (0, 0, 0), 0.8, 0.7, h * 0.8, STEEL, sides=12)
    for k in range(6):
        cyl(m, (0, 0, h * 0.8 + k * h * 0.035), 0.7, 0.7, h * 0.035, red if k % 2 == 0 else white, sides=12)
    cyl(m, (0, 0, h * 1.01), 0.9, 1.1, 1.6, col(0.15, 0.13, 0.12, 0.2), sides=12)
    for z in (h * 0.5, h * 0.98):
        w = 7 - 5 * z / h + 2
        box(m, (0, 0, z), (w, w, 0.15), STEEL_D, bottom=True)
        railing(m, [(-w / 2, -w / 2, z), (w / 2, -w / 2, z), (w / 2, w / 2, z), (-w / 2, w / 2, z), (-w / 2, -w / 2, z)], c=RAIL_Y)
    return m


def chimney(seed, h=70.0):
    """Tall concrete chimney: tapered shell, red/white bands at the top, maintenance ladder, soot."""
    rnd = random.Random(seed)
    m = M()
    concrete = vary(col(0.64, 0.62, 0.58, 0.06), rnd, 0.04)
    r0, r1 = 4.2, 2.6
    segs = 10
    for k in range(segs):
        za, zb = h * k / segs, h * (k + 1) / segs
        ra, rb = r0 + (r1 - r0) * k / segs, r0 + (r1 - r0) * (k + 1) / segs
        c = concrete
        if k >= segs - 3:
            c = col(0.75, 0.18, 0.12, 0.1) if k % 2 else col(0.88, 0.88, 0.86, 0.1)
        if k == segs - 1:
            c = mix(c, col(0.08, 0.07, 0.07), 0.6)      # soot at the lip
        cyl(m, (0, 0, za), ra, rb, zb - za, c, sides=24, cap=False)
    cyl(m, (0, 0, h), r1 + 0.3, r1 + 0.3, 0.6, col(0.1, 0.09, 0.09), sides=24)
    for k in range(int(h / 0.4)):
        z = k * 0.4
        rr = r0 + (r1 - r0) * z / h + 0.3
        beam(m, (rr, -0.3, z), (rr, 0.3, z), 0.04, STEEL_D)
    for sy in (-1, 1):
        beam(m, (r0 + 0.3, sy * 0.3, 0), (r1 + 0.3, sy * 0.3, h), 0.06, STEEL_D)
    for z in (h * 0.45, h * 0.9):
        rr = r0 + (r1 - r0) * z / h
        cyl(m, (0, 0, z), rr + 1.4, rr + 1.4, 0.15, STEEL_D, sides=24)
        ring_rail(m, (0, 0, 0), rr + 1.3, z + 0.15)
    box(m, (0, 0, 2.5), (r0 * 2.6, 3.0, 5.0), col(0.5, 0.36, 0.28))   # flue inlet building
    return m


def conveyor(seed, length=60.0, rise=22.0):
    """Covered conveyor bridge on two trestles, rising from a transfer tower."""
    rnd = random.Random(seed)
    m = M()
    steel = col(0.4, 0.42, 0.42, 0.3)
    clad = col(0.62, 0.6, 0.52, 0.2)
    a, b = Vector((-length / 2, 0, 6)), Vector((length / 2, 0, 6 + rise))
    d = (b - a).normalized()
    # truss: top/bottom chords both sides, verticals and diagonals
    for sy in (-1.6, 1.6):
        for zz in (0, 2.6):
            beam(m, a + Vector((0, sy, zz)), b + Vector((0, sy, zz)), 0.18, steel)
        n = int(length / 4)
        for k in range(n):
            p, q = a.lerp(b, k / n), a.lerp(b, (k + 1) / n)
            beam(m, p + Vector((0, sy, 0)), p + Vector((0, sy, 2.6)), 0.1, steel)
            beam(m, p + Vector((0, sy, 0)), q + Vector((0, sy, 2.6)), 0.08, steel)
    # roof cladding
    L = (b - a).length
    R = Matrix((d, Vector((0, 1, 0)), d.cross(Vector((0, 1, 0))) * -1)).transposed()
    box(m, (a + b) / 2 + Vector((0, 0, 2.9)), (L, 3.8, 0.12), clad, rot=R, bottom=True)
    # trestles
    for t in (0.35, 0.75):
        p = a.lerp(b, t)
        for sy in (-2.2, 2.2):
            beam(m, Vector((p.x - 1.5, sy, 0)), Vector((p.x, sy * 0.8, p.z)), 0.3, steel)
            beam(m, Vector((p.x + 1.5, sy, 0)), Vector((p.x, sy * 0.8, p.z)), 0.3, steel)
    # transfer tower at the top end
    box(m, (b.x + 3, 0, (b.z + 4) / 2), (6, 6, b.z + 4), clad)
    for z in range(4, int(b.z), 4):
        box(m, (b.x + 3, -3.02, z), (5.4, 0.04, 0.4), mix(clad, STEEL_D, 0.5))
    return m


# ------------------------------------------------------------------ harbour

def container(seed, colour=None, doors=True):
    """A 40 ft container (12.2 x 2.44 x 2.6 m): corrugated walls, door bars, corner castings."""
    rnd = random.Random(seed)
    m = M()
    cols = [col(0.6, 0.12, 0.08, 0.2), col(0.12, 0.25, 0.45, 0.2), col(0.15, 0.4, 0.3, 0.2), col(0.78, 0.55, 0.1, 0.2), col(0.75, 0.75, 0.72, 0.2), col(0.42, 0.22, 0.12, 0.2)]
    c = vary(colour or rnd.choice(cols), rnd, 0.05)
    L, W, H = 12.19, 2.44, 2.59
    box(m, (0, 0, H / 2), (L - 0.2, W - 0.2, H - 0.2), c)
    for x in range(int(L / 0.65)):               # corrugation ribs
        xx = -L / 2 + 0.4 + x * 0.65
        for sy in (-1, 1):
            box(m, (xx, sy * (W / 2 - 0.08), H / 2), (0.32, 0.08, H - 0.3), mix(c, (0, 0, 0, 0.2), 0.12))
    for sx in (-1, 1):
        for sy in (-1, 1):
            beam(m, (sx * (L / 2 - 0.08), sy * (W / 2 - 0.08), 0), (sx * (L / 2 - 0.08), sy * (W / 2 - 0.08), H), 0.18, mix(c, (0, 0, 0, 0.2), 0.25))
            for z in (0.08, H - 0.08):
                box(m, (sx * (L / 2 - 0.09), sy * (W / 2 - 0.09), z), (0.2, 0.2, 0.17), STEEL_D)
    for sy in (-1, 1):
        for z in (0.1, H - 0.1):
            beam(m, (-L / 2, sy * (W / 2 - 0.08), z), (L / 2, sy * (W / 2 - 0.08), z), 0.16, mix(c, (0, 0, 0, 0.2), 0.2))
    if doors:
        for k in range(4):
            y = -W / 2 + 0.35 + k * (W - 0.7) / 3
            beam(m, (L / 2 - 0.02, y, 0.2), (L / 2 - 0.02, y, H - 0.2), 0.05, STEEL)
        box(m, (L / 2 - 0.04, 0, H / 2), (0.02, 0.02, H - 0.3), STEEL_D)
    # a big carrier name band on the sides
    for sy in (-1, 1):
        box(m, (0, sy * (W / 2 - 0.02), H * 0.62), (L * 0.55, 0.02, 0.55), col(0.92, 0.92, 0.9, 0.2) if c[0] < 0.6 else col(0.1, 0.1, 0.1, 0.2))
    return m


def quay(seed, length=40.0, depth=6.0):
    """Quay wall edge: concrete cope with rubber fenders on the water side, bollards, rail, ladders."""
    rnd = random.Random(seed)
    m = M()
    box(m, (0, 0, -depth / 2 + 1.5), (length, 3.0, depth + 3), mix(CONC, col(0.45, 0.42, 0.38), 0.4))
    box(m, (0, -0.1, 1.55), (length, 3.2, 0.2), CONC)
    for k in range(int(length / 8)):
        x = -length / 2 + 4 + k * 8
        box(m, (x, -1.75, -0.5), (1.4, 0.5, 2.6), col(0.08, 0.08, 0.08, 0.1))       # fender
        cyl(m, (x + 2, 0.6, 1.65), 0.32, 0.3, 0.6, col(0.2, 0.2, 0.22, 0.3), sides=10)  # bollard
        cyl(m, (x + 2, 0.6, 2.25), 0.42, 0.42, 0.12, col(0.2, 0.2, 0.22, 0.3), sides=10)
        if k % 2:
            for j in range(10):
                beam(m, (x - 3, -1.55, 1.4 - j * 0.35), (x - 2.4, -1.55, 1.4 - j * 0.35), 0.05, STEEL_D)
    # waterline slime band
    box(m, (0, -1.52, -0.4), (length, 0.04, 1.2), col(0.18, 0.2, 0.14, 0.4))
    # crane rails
    for y in (2.0, -0.6):
        box(m, (0, y, 1.67), (length, 0.15, 0.05), STEEL)
    return m


def lighthouse(seed, h=28.0):
    rnd = random.Random(seed)
    m = M()
    red, white = col(0.75, 0.15, 0.12, 0.15), col(0.9, 0.89, 0.86, 0.12)
    box(m, (0, 0, 1.0), (9, 9, 2.0), CONC_D)
    n = 6
    for k in range(n):
        z0, z1 = 2 + (h - 2) * k / n, 2 + (h - 2) * (k + 1) / n
        r0, r1 = 3.2 - 1.2 * k / n, 3.2 - 1.2 * (k + 1) / n
        cyl(m, (0, 0, z0), r0, r1, z1 - z0, red if k % 2 else white, sides=20, cap=False)
    cyl(m, (0, 0, h), 3.0, 3.0, 0.3, STEEL_D, sides=20)
    ring_rail(m, (0, 0, 0), 2.9, h + 0.3, c=STEEL_D)
    cyl(m, (0, 0, h + 0.3), 1.4, 1.4, 2.4, col(0.6, 0.62, 0.55, 0.9), sides=12)  # lantern glass
    cyl(m, (0, 0, h + 2.7), 1.6, 0.2, 1.4, red, sides=12)
    for k in range(3):
        window(m, (math.cos(k * 2.1) * (3.2 - 1.2 * (k * 2 + 1) / 6) , math.sin(k * 2.1) * (3.2 - 1.2 * (k * 2 + 1) / 6), 6 + k * 7), (math.cos(k * 2.1), math.sin(k * 2.1), 0), 0.8, 1.2, rnd=rnd, sill=False, mullion=False)
    return m


# ------------------------------------------------------------------ arctic

def research_module(seed):
    """Arctic research module on stilts: insulated box with ribbed panels, round-cornered windows,
    stair, antenna mast and roof plant."""
    rnd = random.Random(seed)
    m = M()
    shell = rnd.choice([col(0.8, 0.22, 0.14, 0.3), col(0.9, 0.9, 0.88, 0.3), col(0.92, 0.62, 0.12, 0.3)])
    L, W, H, lift = 18.0, 6.0, 3.6, 2.6
    for x in (-L / 2 + 1, -L / 6, L / 6, L / 2 - 1):
        for sy in (-1, 1):
            beam(m, (x, sy * (W / 2 - 0.6), 0), (x, sy * (W / 2 - 0.6), lift), 0.35, STEEL_D)
            box(m, (x, sy * (W / 2 - 0.6), 0.15), (1.0, 1.0, 0.3), CONC_D)
    box(m, (0, 0, lift + H / 2), (L, W, H), shell, bottom=True)
    for k in range(int(L / 1.2)):                         # panel ribs
        x = -L / 2 + 0.6 + k * 1.2
        for sy in (-1, 1):
            box(m, (x, sy * (W / 2 + 0.02), lift + H / 2), (0.08, 0.05, H - 0.1), mix(shell, (0, 0, 0, 0.3), 0.15))
    box(m, (0, 0, lift + H + 0.25), (L + 0.3, W + 0.3, 0.5), col(0.3, 0.3, 0.32, 0.3))
    for k in range(5):
        x = -L / 2 + 2.5 + k * 3.2
        window(m, (x, -W / 2 - 0.02, lift + H * 0.55), (0, -1, 0), 1.2, 0.9, rnd=rnd, frame=col(0.2, 0.2, 0.22, 0.3), sill=False, lit=0.4, mullion=False)
    # door, stair
    box(m, (L / 2 - 2.5, -W / 2 - 0.03, lift + 1.1), (1.0, 0.06, 2.1), col(0.25, 0.25, 0.27, 0.3))
    box(m, (L / 2 - 2.5, -W / 2 - 0.8, lift - 0.05), (2.0, 1.6, 0.1), STEEL_D, bottom=True)
    for k in range(int(lift / 0.22)):
        z = lift - 0.22 * (k + 1)
        box(m, (L / 2 - 2.5 - 1.6 - k * 0.26, -W / 2 - 0.8, z), (0.26, 1.2, 0.05), STEEL_D, bottom=True)
    railing(m, [(L / 2 - 3.5, -W / 2 - 1.6, lift), (L / 2 - 1.5, -W / 2 - 1.6, lift)], c=RAIL_Y)
    # roof: plant box, mast with dishes
    box(m, (-L / 4, 0, lift + H + 1.2), (3, 2.2, 1.5), col(0.6, 0.62, 0.64, 0.3))
    beam(m, (L / 3, 1.0, lift + H + 0.5), (L / 3, 1.0, lift + H + 9), 0.12, STEEL_D)
    for z in (lift + H + 5, lift + H + 8):
        beam(m, (L / 3 - 1, 1.0, z), (L / 3 + 1, 1.0, z), 0.06, STEEL_D)
    cyl(m, (L / 3 + 0.3, 1.0, lift + H + 6.5), 0.7, 0.2, 0.4, col(0.85, 0.85, 0.85, 0.3), sides=12, axis=(1, 0, 0.3))
    # snow on the roof
    box(m, (0, 0, lift + H + 0.62), (L, W, 0.25), col(0.9, 0.92, 0.95, 0.3))
    return m


def radome(seed, r=7.0):
    """Radar dome: faceted geodesic ball on a concrete drum."""
    rnd = random.Random(seed)
    m = M()
    from proplib import ICO
    cyl(m, (0, 0, 0), r * 0.85, r * 0.85, 4.0, CONC, sides=20)
    for k in range(4):
        a = k * math.pi / 2
        window(m, (math.cos(a) * r * 0.85, math.sin(a) * r * 0.85, 2.2), (math.cos(a), math.sin(a), 0), 1.0, 1.2, rnd=rnd, sill=False)
    verts, faces = ICO[2]
    pts = [Vector((v.x * r, v.y * r, 4.0 + r * 0.45 + v.z * r)) for v in verts]
    keep = [f for f in faces if min(pts[i].z for i in f) > 3.8]
    cols = [vary(col(0.92, 0.92, 0.9, 0.25), rnd, 0.03) for _ in pts]
    m.add(pts, keep, cols, flat=True)
    return m


# ------------------------------------------------------------------ ruins

def ruin_block(seed, floors=6, w=24.0, d=14.0):
    """A bombed-out apartment block: concrete frame with fallen slabs, a torn-open corner,
    broken walls with empty window holes, hanging slabs and rubble."""
    rnd = random.Random(seed)
    m = M()
    fh = 3.0
    wallc = vary(rnd.choice([col(0.68, 0.64, 0.58), col(0.6, 0.58, 0.55), col(0.72, 0.62, 0.52)]), rnd, 0.04)
    burnt = col(0.12, 0.11, 0.1)
    nx, ny = 5, 3
    def alive(ix, iy, f):
        # the torn corner: higher floors missing near (+x, -y)
        dx, dy = ix / nx, 1 - iy / ny
        return f < floors - int((dx * dy) * floors * 1.6) - (1 if rnd.random() < 0.08 else 0)
    for f in range(floors):
        z = f * fh
        for ix in range(nx + 1):
            for iy in range(ny + 1):
                if alive(ix, iy, f):
                    x, y = -w / 2 + ix * w / nx, -d / 2 + iy * d / ny
                    box(m, (x, y, z + fh / 2), (0.5, 0.5, fh), CONC)
        # slab: per bay, some fallen (tilted down) or missing
        for ix in range(nx):
            for iy in range(ny):
                if not alive(ix, iy, f + 1) and not alive(ix + 1, iy + 1, f + 1):
                    continue
                cx, cy = -w / 2 + (ix + 0.5) * w / nx, -d / 2 + (iy + 0.5) * d / ny
                if rnd.random() < 0.12 and f > 0:
                    R = Matrix.Rotation(rnd.uniform(0.25, 0.5) * rnd.choice((-1, 1)), 3, 'X') @ Matrix.Rotation(rnd.uniform(-0.2, 0.2), 3, 'Y')
                    box(m, (cx, cy, z + fh - 1.2), (w / nx, d / ny, 0.25), CONC_D, rot=R, bottom=True)
                else:
                    box(m, (cx, cy, z + fh), (w / nx, d / ny, 0.25), CONC, bottom=True)
        # façade walls with window holes on the long sides (built as piers between windows)
        for sy in (-1, 1):
            for ix in range(nx):
                if not alive(ix, 0 if sy < 0 else ny, f) and not alive(ix + 1, 0 if sy < 0 else ny, f):
                    continue
                x0 = -w / 2 + ix * w / nx
                bw = w / nx
                c = mix(wallc, burnt, rnd.random() * 0.6 if rnd.random() < 0.3 else 0.0)
                box(m, (x0 + bw / 2, sy * d / 2, z + 0.5), (bw, 0.3, 1.0), c)               # sill wall
                box(m, (x0 + bw / 2, sy * d / 2, z + fh - 0.3), (bw, 0.3, 0.6), c)          # lintel
                for px in (0.15, 0.5, 0.85):
                    box(m, (x0 + bw * px, sy * d / 2, z + 1.7), (bw * 0.14, 0.3, 1.4), c)    # piers
                box(m, (x0 + bw * 0.325, sy * d / 2 - sy * 0.6, z + 1.7), (bw * 0.21, 0.05, 1.4), col(0.05, 0.05, 0.05))
                box(m, (x0 + bw * 0.675, sy * d / 2 - sy * 0.6, z + 1.7), (bw * 0.21, 0.05, 1.4), col(0.05, 0.05, 0.05))
    # rebar sticking out at the torn edge, rubble piles
    for k in range(18):
        x = rnd.uniform(0, w / 2)
        y = rnd.uniform(-d / 2, 0)
        z = rnd.uniform(fh, floors * fh * 0.7)
        beam(m, (x, y, z), (x + rnd.uniform(-1, 1), y + rnd.uniform(-1, 1), z + rnd.uniform(0.5, 2)), 0.04, RUST)
    for k in range(8):
        blob(m, (rnd.uniform(-w / 2, w / 2 + 6), rnd.uniform(-d / 2 - 6, -d / 2 + 2), 0.2), (rnd.uniform(2, 4), rnd.uniform(1.5, 3), rnd.uniform(0.8, 2)), vary(CONC_D, rnd, 0.2), rnd, lumpy=0.4, flatten_bottom=0.3)
    return m


# ------------------------------------------------------------------ desert landforms

def mesa(seed, r=40.0, h=55.0, layers=5):
    """A sandstone mesa/butte: stacked strata, each a noisy ring a little smaller than the one
    below, near-vertical cliffs with ledges, a scree apron at the foot and a flat cap."""
    from mathutils import noise
    rnd = random.Random(seed)
    m = M()
    off = Vector((rnd.uniform(0, 50), rnd.uniform(0, 50), 0))
    N = 72
    bands = [col(0.72, 0.42, 0.28), col(0.8, 0.52, 0.34), col(0.66, 0.36, 0.24), col(0.84, 0.6, 0.42), col(0.7, 0.44, 0.3)]

    def radius(a, z, shrink):
        p = Vector((math.cos(a), math.sin(a), 0)) * 2.0 + off
        gully = abs(noise.noise(p * 7.0 + Vector((0, 0, z * 0.02))))      # vertical erosion gullies
        return r * shrink * (1 + 0.3 * noise.noise(p) + 0.12 * noise.noise(p * 3.1 + Vector((0, 0, z * 0.05))) - 0.08 * gully)

    rings = []
    z = 0.0
    lh = h / layers
    for L in range(layers):
        shrink = 1.0 - 0.07 * L - rnd.uniform(0.0, 0.06)
        # each layer: a ledge (step in), then a cliff band with 3 rows for wiggle
        for k, (dz, s) in enumerate(((0.0, 1.0), (0.05, 0.965), (0.4, 0.955), (0.75, 0.945), (1.0, 0.93))):
            zz = z + lh * dz
            ring = [Vector((math.cos(2 * math.pi * i / N) * radius(2 * math.pi * i / N, zz, shrink * s), math.sin(2 * math.pi * i / N) * radius(2 * math.pi * i / N, zz, shrink * s), zz)) for i in range(N)]
            c = bands[(L + seed) % len(bands)]
            rings.append((ring, c))
        z += lh
    verts, faces, cols = [], [], []
    for ring, c in rings:
        for p in ring:
            verts.append(p)
            g = 0.5 + 0.5 * noise.noise(p * 0.15 + off)
            k = 0.82 + 0.3 * g
            cols.append((c[0] * k, c[1] * k, c[2] * k, 0.05))
    R = len(rings)
    for j in range(R - 1):
        for i in range(N):
            a, b = j * N + i, j * N + (i + 1) % N
            faces.append((a, b, b + N, a + N))
    top = len(verts)
    verts.append(Vector((0, 0, z + 0.5)))
    cols.append(mix(bands[0], col(0.86, 0.68, 0.5), 0.6))
    for i in range(N):
        faces.append(((R - 1) * N + i, (R - 1) * N + (i + 1) % N, top))
    m.add(verts, faces, cols, flat=True)
    # scree apron: a low cone of broken rock round the foot
    apron = []
    for i in range(N):
        a = 2 * math.pi * i / N
        r0 = radius(a, 0, 1.0)
        apron.append((Vector((math.cos(a) * r0 * 0.98, math.sin(a) * r0 * 0.98, lh * 0.35)), Vector((math.cos(a) * (r0 + h * 0.35), math.sin(a) * (r0 + h * 0.35), -0.5))))
    av = [p for pair in apron for p in pair]
    af = [(2 * i + 1, 2 * ((i + 1) % N) + 1, 2 * ((i + 1) % N), 2 * i) for i in range(N)]
    m.add(av, af, [col(0.76, 0.56, 0.4, 0.04)] * len(av), flat=True)
    for k in range(30):
        a = rnd.uniform(0, 6.28)
        d = radius(a, 0, 1.0) + rnd.uniform(2, h * 0.3)
        s = rnd.uniform(1.0, 3.5)
        blob(m, (math.cos(a) * d, math.sin(a) * d, s * 0.3), (s, s * 0.8, s * 0.6), vary(bands[k % 5], rnd, 0.1), rnd, lumpy=0.35)
    return m
