"""
Trees and shrubs for the map props: modelled wood (trunk, limbs, twigs) plus leaf
cards that use the photo-scanned foliage atlas (foliage_atlas.py). Each builder
returns (wood, leaves): wood is an ordinary vertex-coloured mesh (AO baked by
proplib.finalize), leaves is a card mesh with UVs, drawn by the alpha-cutout,
two-sided RobotArena/Foliage shader.

Leaf card normals point away from the crown's centre rather than along the card,
so a crown is lit like one soft volume (bright on the sunny side, dark inside and
underneath) instead of showing every flat card. Vertex colour = leaf tint times
crown occlusion; vertex alpha = how much the vertex sways in the wind (0 at the
twig, 1 at the card tip).
"""
import math, random
from mathutils import Vector, Matrix
from proplib import M, col, vary, mix, tube, cyl, blob, _branch_path, BARK, BARK_GREY

# Atlas quadrants (u0, v0); each is 0.5 x 0.5
BEECH, FIR, SMALL, TUFT = (0.0, 0.0), (0.5, 0.0), (0.0, 0.5), (0.5, 0.5)
PAD = 0.004


class Leaves(M):
    def __init__(self):
        super().__init__()
        self.uv = []
        self.centres = []   # crown masses (centre, radius) for shading

    def card(self, centre, right, up, w, h, quad, tint, anchor_bottom=False, sway=(0.2, 1.0), snow=False):
        """One leaf card: w x h metres, spanning right/up; the image's bottom edge is the twig end."""
        c = Vector(centre)
        r = Vector(right).normalized() * w / 2
        u = Vector(up).normalized()
        if anchor_bottom:
            b0, b1 = c, c + u * h
        else:
            b0, b1 = c - u * h / 2, c + u * h / 2
        pts = [b0 - r, b0 + r, b1 + r, b1 - r]
        u0, v0 = quad
        if snow:
            u0 += 1.0  # u past 1 = snow lying on the needles (shader: white, keeps the needle shape)
        uvs = [(u0 + PAD, v0 + PAD), (u0 + 0.5 - PAD, v0 + PAD), (u0 + 0.5 - PAD, v0 + 0.5 - PAD), (u0 + PAD, v0 + 0.5 - PAD)]
        cols = [(tint[0], tint[1], tint[2], sway[0]), (tint[0], tint[1], tint[2], sway[0]), (tint[0], tint[1], tint[2], sway[1]), (tint[0], tint[1], tint[2], sway[1])]
        self.add(pts, [(0, 1, 2, 3)], cols)
        self.uv.extend(uvs)


def shade_leaves(lf, top_z, sun_bias=0.15):
    """Normals from the nearest crown mass, colour darkened deep inside / under the crown."""
    lf.n = []
    out_c = []
    for p, c in zip(lf.v, lf.c):
        best, bc, br = 1e9, None, 1.0
        for cc, rr in lf.centres:
            d = (p - cc).length / rr
            if d < best:
                best, bc, br = d, cc, rr
        dirn = (p - bc) if bc is not None else Vector((0, 0, 1))
        if dirn.length < 1e-6:
            dirn = Vector((0, 0, 1))
        n = (dirn.normalized() + Vector((0, 0, sun_bias))).normalized()
        lf.n.append(n)
        depth = min(1.0, best)                      # 0 at the crown centre .. 1 at its skin
        k = 0.58 + 0.42 * depth ** 0.8              # inner leaves get less sky
        k *= 0.78 + 0.22 * max(0.0, min(1.0, p.z / max(1.0, top_z)))  # lower crown darker
        out_c.append((c[0] * k, c[1] * k, c[2] * k, c[3]))
    lf.c = out_c
    return lf


def _rand_dir(rnd):
    while True:
        v = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))
        if 0.1 < v.length <= 1:
            return v.normalized()


def _cluster(lf, centre, radius, n, size, quad, tint, rnd, flat=0.8):
    """A mass of crossed cards filling an ellipsoid (radius, radius, radius*flat)."""
    lf.centres.append((Vector(centre), radius))
    for k in range(n):
        d = _rand_dir(rnd)
        p = Vector(centre) + Vector((d.x * radius, d.y * radius, d.z * radius * flat)) * rnd.uniform(0.35, 0.95)
        out = (p - Vector(centre))
        out = out.normalized() if out.length > 1e-3 else Vector((0, 0, 1))
        # the twig grows outward: card 'up' leans along the outward direction
        up = (out + Vector((rnd.uniform(-.5, .5), rnd.uniform(-.5, .5), rnd.uniform(-.2, .6)))).normalized()
        right = up.cross(_rand_dir(rnd))
        if right.length < 1e-3:
            right = Vector((1, 0, 0))
        s = size * rnd.uniform(0.8, 1.2)
        lf.card(p - up * s * 0.3, right, up, s, s, quad, vary(tint, rnd, 0.1))


# ---------------------------------------------------------------------------

def broadleaf(seed, h=12.0, leaf=(0.42, 0.5, 0.3), autumn=0.0, density=1.0):
    """Oak/beech-like: flared trunk, limbs forking twice, a leaf mass on every twig."""
    rnd = random.Random(seed)
    m, lf = M(), Leaves()
    tips = []

    def grow(a, d, L, r, depth):
        segs = 4 if depth == 0 else 3
        pts = _branch_path(a, d, L, segs, rnd, droop=0.15 * depth, wobble=0.4)
        radii = [r * (1 - 0.5 * i / segs) for i in range(len(pts))]
        if depth == 0:
            radii[0] *= 1.6
        tube(m, pts, radii, vary(BARK_GREY if seed % 2 else BARK, rnd, 0.08), sides=8 if depth == 0 else 5, cap_end=depth >= 2)
        end, dirn = pts[-1], (pts[-1] - pts[-2]).normalized()
        if depth >= 3:
            tips.append((end, L))
            return
        if depth == 2:
            tips.append(((pts[1] + pts[2]) / 2, L * 0.8))
        n = rnd.choice((3, 3, 4)) if depth == 0 else (rnd.choice((2, 3)) if depth == 1 else 2)
        for k in range(n):
            a_ = 2 * math.pi * k / n + rnd.uniform(-0.5, 0.5)
            spread = rnd.uniform(0.42, 0.7) if depth == 0 else rnd.uniform(0.45, 0.8)
            nd = (dirn * math.cos(spread) + Vector((math.cos(a_), math.sin(a_), 0)) * math.sin(spread)).normalized()
            start = pts[-1] if depth else pts[rnd.randint(3, 4)]
            grow(start, nd, L * rnd.uniform(0.62, 0.8) * (0.8 if depth == 2 else 1), radii[-1] * 0.85, depth + 1)

    trunk = h * rnd.uniform(0.4, 0.48)
    grow((0, 0, 0), (rnd.uniform(-0.06, 0.06), rnd.uniform(-0.06, 0.06), 1), trunk, h * 0.028, 0)
    top = max(p.z for p, _ in tips) + h * 0.12
    base = col(*leaf, 0.0)
    for p, L in tips:
        tint = vary(base, rnd, 0.08)
        if autumn and rnd.random() < autumn:
            tint = vary(col(0.75, 0.5, 0.2), rnd, 0.15)
        r = max(1.3, L * rnd.uniform(1.0, 1.25))
        _cluster(lf, p + Vector((0, 0, r * 0.15)), r, int(9 * density), r * 1.15, BEECH if rnd.random() < 0.6 else SMALL, tint, rnd)
    # fill the crown's core so it never looks hollow from below
    core = Vector((0, 0, (trunk + top) * 0.56))
    _cluster(lf, core, h * 0.26, int(14 * density), h * 0.2, SMALL, vary(base, rnd, 0.05), rnd, flat=0.7)
    return m, shade_leaves(lf, top)


def spruce(seed, h=16.0, snow=False):
    """Spruce/fir: straight trunk, whorls of drooping branches carrying fir sprays; snow lies on top."""
    rnd = random.Random(seed)
    m, lf = M(), Leaves()
    tube(m, [(0, 0, 0), (0, 0, h * 0.5), (0, 0, h * 0.97)], [h * 0.024, h * 0.015, 0.04], vary(BARK, rnd), sides=7)
    green = col(0.36, 0.46, 0.34)
    whorl_gap = 0.75
    whorls = int(h * 0.88 / whorl_gap)
    for w in range(whorls):
        t = w / max(1, whorls - 1)
        z = h * 0.1 + w * whorl_gap
        L = (1 - t) ** 0.95 * h * 0.3 + 0.5
        n = 5 if t < 0.8 else 4
        off = rnd.uniform(0, 6.28)
        lf.centres.append((Vector((0, 0, z - L * 0.25)), L * 1.05))
        for k in range(n):
            a = off + 2 * math.pi * k / n + rnd.uniform(-0.25, 0.25)
            d = Vector((math.cos(a), math.sin(a), 0))
            droop = rnd.uniform(0.25, 0.45)
            tipp = Vector((0, 0, z)) + d * L + Vector((0, 0, -L * droop))
            if L > 1.5:
                tube(m, [Vector((0, 0, z)), Vector((0, 0, z)) + d * L * 0.4 + Vector((0, 0, -L * 0.02)), Vector((0, 0, z)).lerp(tipp, 0.7)], [0.07, 0.05, 0.02], BARK, sides=4, cap_end=False)
            right = d.cross(Vector((0, 0, 1)))
            up = (tipp - Vector((0, 0, z))).normalized()
            tint = vary(green, rnd, 0.1)
            # flat spray along the branch, plus a tilted one for depth
            lf.card(Vector((0, 0, z)) + d * 0.1, right, up, L * 0.9, L * 1.05, FIR, tint, anchor_bottom=True, sway=(0.0, 0.8))
            tilt = (right * 0.5 + Vector((0, 0, 1)) * 0.86).normalized()
            lf.card(Vector((0, 0, z)) + d * 0.1, tilt, up, L * 0.7, L * 0.95, FIR, vary(tint, rnd, 0.1), anchor_bottom=True, sway=(0.0, 0.8))
            if snow and rnd.random() < 0.75:
                lf.card(Vector((0, 0, z + 0.12)) + d * 0.3, right, up, L * 0.7, L * 0.75, FIR, tint, anchor_bottom=True, sway=(0.0, 0.5), snow=True)
    # leader
    for k in range(3):
        a = k * math.pi / 3
        lf.card(Vector((0, 0, h * 0.86)), Vector((math.cos(a), math.sin(a), 0)), Vector((0, 0, 1)), 1.2, h * 0.16, FIR, vary(green, rnd), anchor_bottom=True)
    return m, shade_leaves(lf, h, sun_bias=0.3)


def pine(seed, h=18.0):
    """Scots pine: tall bare trunk going orange near the top, flat umbrella crown of needle tufts."""
    rnd = random.Random(seed)
    m, lf = M(), Leaves()
    pts = _branch_path((0, 0, 0), (rnd.uniform(-0.1, 0.1), rnd.uniform(-0.1, 0.1), 1), h * 0.86, 6, rnd, wobble=0.35)
    upper = col(0.5, 0.33, 0.22)
    cols = [mix(vary(col(0.26, 0.23, 0.2), rnd), upper, (i / (len(pts) - 1)) ** 1.5) for i in range(len(pts))]
    tube(m, pts, [h * 0.028 * (1 - 0.6 * i / len(pts)) for i in range(len(pts))], BARK, sides=8, cols=cols)
    needles = col(0.4, 0.48, 0.34)
    top = pts[-1].z
    for k in range(15):
        a = rnd.uniform(0, 6.28)
        root = pts[rnd.randint(4, 6)]
        d = Vector((math.cos(a), math.sin(a), rnd.uniform(0.25, 0.7))).normalized()
        L = h * rnd.uniform(0.14, 0.24)
        bp = _branch_path(root, d, L, 3, rnd, wobble=0.5)
        tube(m, bp, [0.18, 0.13, 0.08, 0.05], mix(BARK, upper, 0.5), sides=5)
        r = L * rnd.uniform(0.6, 0.8)
        _cluster(lf, bp[-1] + Vector((0, 0, r * 0.15)), r, 11, r * 1.3, TUFT if k % 3 else FIR, vary(needles, rnd), rnd, flat=0.45)
    _cluster(lf, pts[-1] + Vector((0, 0, 0.6)), h * 0.16, 14, h * 0.15, TUFT, vary(needles, rnd), rnd, flat=0.5)
    return m, shade_leaves(lf, top + 2)


def palm(seed, h=11.0):
    """Date palm: ringed curving trunk, a crown of long arching fronds with leaflets."""
    rnd = random.Random(seed)
    m, lf = M(), Leaves()
    lean = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), 0)).normalized() * h * rnd.uniform(0.08, 0.18)
    n = 14
    pts, radii, cols = [], [], []
    trunk = col(0.44, 0.37, 0.28, 0.05)
    for i in range(n + 1):
        u = i / n
        pts.append(Vector((0, 0, h * u)) + lean * (u * u))
        radii.append(h * 0.03 * (1.2 - 0.3 * u) * (1.07 if i % 2 else 0.95))
        cols.append(vary(trunk, rnd, 0.06) if i % 2 else mix(trunk, col(0.22, 0.18, 0.13), 0.55))
    tube(m, pts, radii, trunk, sides=9, cols=cols, cap_end=False)
    top = pts[-1]
    blob(m, top, (0.6, 0.6, 0.7), col(0.38, 0.3, 0.2), rnd, lumpy=0.25)
    frondc = col(0.3, 0.4, 0.15, 0.08)
    nf = 18
    for k in range(nf):
        a = 2 * math.pi * k / nf + rnd.uniform(-0.15, 0.15)
        lift = rnd.uniform(-0.3, 0.6) if k % 3 else rnd.uniform(-0.9, -0.4)  # some old fronds hang down
        L = rnd.uniform(4.0, 5.6)
        d = Vector((math.cos(a), math.sin(a), 0))
        s = d.cross(Vector((0, 0, 1)))
        segs = 9
        rib = [top + d * L * (i / segs) + Vector((0, 0, L * (lift * (i / segs) - 0.75 * (i / segs) ** 2))) for i in range(segs + 1)]
        fc = vary(frondc if lift > -0.3 else col(0.5, 0.42, 0.22, 0.05), rnd, 0.1)
        tube(m, rib, [0.08 * (1 - 0.75 * i / segs) for i in range(segs + 1)], mix(fc, col(0.5, 0.45, 0.25), 0.4), sides=4, cap_end=False)
        # leaflets: many thin blades on both sides, each a separate narrow V
        verts, faces, cc = [], [], []
        for i in range(1, segs + 1):
            u = i / segs
            w = 1.25 * math.sin(math.pi * min(1, 0.12 + u * 0.95)) * (1 - 0.3 * u)
            for side in (-1, 1):
                for j in range(2):
                    p = rib[i - 1].lerp(rib[i], 0.25 + 0.5 * j)
                    tip = p + s * side * w + d * w * 0.35 + Vector((0, 0, -0.45 * w))
                    b = len(verts)
                    verts += [p + d * 0.12, p - d * 0.12, tip]
                    faces += [(b, b + 1, b + 2), (b, b + 2, b + 1)]
                    cc += [mix(fc, col(0.15, 0.2, 0.08), 0.3)] * 2 + [vary(fc, rnd, 0.1)]
        m.add(verts, faces, cc)
    return m, None


def dead_tree(seed, h=10.0, burnt=True):
    rnd = random.Random(seed)
    m = M()
    c0 = col(0.11, 0.1, 0.09, 0.03) if burnt else col(0.42, 0.39, 0.35, 0.04)

    def grow(a, d, L, r, depth):
        pts = _branch_path(a, d, L, 3, rnd, wobble=0.7)
        radii = [r * (1 - 0.6 * i / 3) for i in range(4)]
        tube(m, pts, radii, vary(c0, rnd, 0.15), sides=7 if depth == 0 else 4)
        if depth >= 3:
            return
        dirn = (pts[-1] - pts[-2]).normalized()
        for k in range(rnd.choice((2, 3))):
            a_ = rnd.uniform(0, 6.28)
            nd = (dirn * 0.6 + Vector((math.cos(a_), math.sin(a_), 0.25)) * 0.8).normalized()
            grow(pts[rnd.randint(1, 3)], nd, L * rnd.uniform(0.5, 0.68), radii[-1] * 0.9, depth + 1)
    grow((0, 0, 0), (0.05, 0, 1), h * 0.5, h * 0.04, 0)
    return m, None


def scrub(seed, h=5.0):
    """Dry acacia-like desert tree: forked trunk, flat sparse canopy of small olive leaves."""
    rnd = random.Random(seed)
    m, lf = M(), Leaves()
    for k in range(rnd.choice((2, 3))):
        a = rnd.uniform(0, 6.28)
        d = Vector((math.cos(a) * 0.5, math.sin(a) * 0.5, 1))
        pts = _branch_path((0, 0, 0), d, h * 0.8, 4, rnd, wobble=0.6)
        tube(m, pts, [0.18, 0.14, 0.1, 0.07, 0.05], vary(BARK, rnd), sides=5)
        for j in range(2):
            q = pts[-1] + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0, 0.3)))
            _cluster(lf, q, 1.8, 9, 1.8, SMALL, vary(col(0.62, 0.62, 0.38), rnd, 0.1), rnd, flat=0.35)
    return m, shade_leaves(lf, h)


def bush(seed, s=1.8, tint=(0.45, 0.55, 0.32)):
    rnd = random.Random(seed)
    m, lf = M(), Leaves()
    for k in range(rnd.randint(2, 3)):
        q = Vector((rnd.uniform(-s, s) * 0.5, rnd.uniform(-s, s) * 0.5, s * 0.55))
        _cluster(lf, q, s * rnd.uniform(0.7, 0.9), 9, s * 0.9, SMALL, vary(col(*tint), rnd, 0.1), rnd, flat=0.7)
    return m, shade_leaves(lf, s * 1.5)
