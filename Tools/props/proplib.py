"""
Detailed world props for the War of Robots maps (2026-12-02): trees, rocks and
buildings modelled in Blender at real size, with ambient occlusion baked into the
vertex colours, so the merged town/countryside meshes (RobotArena/Props shader:
colour from the vertex colour, smoothness from its alpha) get real shading depth
without any extra textures or draw calls.

Every prop is a single mesh in Blender world space (metres, Z up, front = -Y, origin
on the ground at the base). Export writes Assets/Resources/Props/<Set>.bytes:

  'PRP1' int32 count, then per prop:
    string name (int32 length + utf8), float height, float radius,
    int32 nv, int32 ni, nv * (float3 pos, float3 normal, rgba8 colour), ni * uint16

Positions/normals are already in Unity space (x, z, y) and triangles are wound for
Unity's left-handed frame, so the game copies them straight into a PropMesh.

Usage: python proplib.py [--render out_dir] [--only name,name] [--no-export]
"""
import sys, os, math, random, struct
import bpy, bmesh
from mathutils import Vector, Matrix, noise
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', '..', 'Assets', 'Resources', 'Props')

# ---------------------------------------------------------------------------
# Mesh builder: plain lists, one colour per vertex (alpha = smoothness)
# ---------------------------------------------------------------------------


class M:
    """Collects vertices, colours and triangles; smooth=True shares vertices inside a call."""

    def __init__(self):
        self.v, self.c, self.f, self.flat, self.n = [], [], [], [], []

    def add(self, verts, faces, col, flat=False):
        base = len(self.v)
        cols = col if isinstance(col, list) else [col] * len(verts)
        self.v.extend(Vector(p) for p in verts)
        self.c.extend(tuple(x) for x in cols)
        for f in faces:
            self.f.append(tuple(base + i for i in f))
            self.flat.append(flat)
        return base

    def merge(self, o, mat=None):
        base = len(self.v)
        for p in o.v:
            self.v.append(mat @ p if mat else p.copy())
        self.c.extend(o.c)
        for f, fl in zip(o.f, o.flat):
            self.f.append(tuple(base + i for i in f))
            self.flat.append(fl)

    def transform(self, mat, start=0):
        for i in range(start, len(self.v)):
            self.v[i] = mat @ self.v[i]


def col(r, g, b, gloss=0.08):
    return (r, g, b, gloss)


def vary(c, rnd, k=0.08):
    s = 1 + (rnd.random() * 2 - 1) * k
    return (min(1, c[0] * s), min(1, c[1] * s), min(1, c[2] * s), c[3])


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(4))


# --------------------------------------------------------------------- shapes

def box(m, centre, size, c, rot=None, flat=True, bottom=False):
    cx, cy, cz = centre
    sx, sy, sz = (s / 2 for s in size)
    R = rot or Matrix.Identity(3)
    pts = [Vector((cx, cy, cz)) + R @ Vector((x * sx, y * sy, z * sz)) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)]
    faces = [(4, 5, 7, 6), (0, 2, 3, 1), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    if not bottom:
        faces = faces[:1] + faces[2:]
    m.add(pts, faces, c, flat)


def beam(m, a, b, w, c, h=None, flat=True):
    h = w if h is None else h
    a, b = Vector(a), Vector(b)
    ax = b - a
    L = ax.length
    z = ax.normalized()
    up = Vector((0, 0, 1)) if abs(z.z) < 0.95 else Vector((1, 0, 0))
    x = z.cross(up).normalized()
    y = x.cross(z).normalized()
    R = Matrix((x, y, z)).transposed()
    box(m, (a + b) / 2, (w, h, L), c, R, flat, True)


def tube(m, pts, radii, c, sides=6, cap_end=True, cols=None, twist=0.0):
    """A smooth tube along a polyline with a radius per point."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    ring = []
    prev_x = None
    verts, faces, vc = [], [], []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        if prev_x is None:
            up = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
            x = d.cross(up).normalized()
        else:
            x = (prev_x - d * prev_x.dot(d)).normalized()
        y = d.cross(x).normalized()
        prev_x = x
        for k in range(sides):
            a = 2 * math.pi * k / sides + twist * i
            verts.append(p + (x * math.cos(a) + y * math.sin(a)) * radii[i])
            vc.append(cols[i] if cols else c)
    for i in range(n - 1):
        for k in range(sides):
            a0 = i * sides + k
            a1 = i * sides + (k + 1) % sides
            faces.append((a0, a1, a1 + sides, a0 + sides))
    if cap_end:
        tip = len(verts)
        verts.append(pts[-1] + (pts[-1] - pts[-2]).normalized() * radii[-1] * 0.5)
        vc.append(cols[-1] if cols else c)
        for k in range(sides):
            a0 = (n - 1) * sides + k
            a1 = (n - 1) * sides + (k + 1) % sides
            faces.append((a0, a1, tip))
    m.add(verts, faces, vc)


def cyl(m, base, r0, r1, h, c, sides=12, cap=True, flat=False, axis=None):
    base = Vector(base)
    z = Vector(axis).normalized() if axis else Vector((0, 0, 1))
    up = Vector((1, 0, 0)) if abs(z.z) > 0.9 else Vector((0, 0, 1))
    x = z.cross(up).normalized()
    y = z.cross(x)
    verts = []
    for r, hh in ((r0, 0), (r1, h)):
        for k in range(sides):
            a = 2 * math.pi * k / sides
            verts.append(base + z * hh + (x * math.cos(a) + y * math.sin(a)) * r)
    faces = [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]
    if cap and r1 > 0.001:
        faces.append(tuple(sides + k for k in range(sides)))
    m.add(verts, faces, c, flat)


def icosphere(sub=1):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    verts = [v.co.copy() for v in bm.verts]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return verts, faces


ICO = {s: icosphere(s) for s in (1, 2, 3, 4)}


def blob(m, centre, radii, c, rnd, lumpy=0.25, sub=1, flatten_bottom=0.0, seed_off=None, cols_fn=None):
    verts, faces = ICO[sub]
    off = Vector((rnd.random() * 50, rnd.random() * 50, rnd.random() * 50)) if seed_off is None else seed_off
    out = []
    centre = Vector(centre)
    for v in verts:
        k = 1 + lumpy * noise.noise(v * 1.7 + off) + lumpy * 0.5 * noise.noise(v * 3.9 + off)
        p = Vector((v.x * radii[0], v.y * radii[1], v.z * radii[2])) * k
        if flatten_bottom and p.z < -radii[2] * flatten_bottom:
            p.z = -radii[2] * flatten_bottom + (p.z + radii[2] * flatten_bottom) * 0.25
        out.append(centre + p)
    cols = [cols_fn(p, v) for p, v in zip(out, verts)] if cols_fn else c
    m.add(out, faces, cols)


# ---------------------------------------------------------------------------
# Ambient occlusion and finishing
# ---------------------------------------------------------------------------

def _hemi(n_rays, rnd):
    dirs = []
    for i in range(n_rays):
        u, v = (i + 0.5) / n_rays, rnd.random()
        r = math.sqrt(u)
        a = 2 * math.pi * (v + i * 0.618)
        dirs.append(Vector((r * math.cos(a), r * math.sin(a), math.sqrt(max(0, 1 - u)))))
    return dirs


def finalize(m, ao=0.75, rays=24, dist=6.0, ground=True, sky=0.12, seed=3):
    """Computes vertex normals and darkens every vertex by its ambient occlusion."""
    rnd = random.Random(seed)
    verts = m.v
    tris = []
    for f in m.f:
        for k in range(1, len(f) - 1):
            tris.append((f[0], f[k], f[k + 1]))
    # normals (area weighted, smooth across each call's shared vertices)
    nrm = [Vector((0, 0, 0)) for _ in verts]
    fn = []
    for t in tris:
        a, b, c = (verts[i] for i in t)
        n = (b - a).cross(c - a)
        fn.append(n)
        for i in t:
            nrm[i] += n
    nrm = [n.normalized() if n.length > 1e-9 else Vector((0, 0, 1)) for n in nrm]
    # flat faces get their own vertices so their normal is the face normal
    out = M()
    bvh_tris = [tuple(verts[i] for i in t) for t in tris]
    allv = [p for t in bvh_tris for p in t]
    if ground:
        g = 400
        allv += [Vector((-g, -g, -0.02)), Vector((g, -g, -0.02)), Vector((g, g, -0.02)), Vector((-g, -g, -0.02)), Vector((g, g, -0.02)), Vector((-g, g, -0.02))]
    bvh = BVHTree.FromPolygons(allv, [(i * 3, i * 3 + 1, i * 3 + 2) for i in range(len(allv) // 3)])
    dirs = _hemi(rays, rnd)

    def occl(p, n):
        z = n
        up = Vector((0, 0, 1)) if abs(z.z) < 0.9 else Vector((1, 0, 0))
        x = z.cross(up).normalized()
        y = z.cross(x)
        o = p + n * 0.03
        hit = 0.0
        for d in dirs:
            w = x * d.x + y * d.y + z * d.z
            loc, _, _, dd = bvh.ray_cast(o, w, dist)
            if loc is not None:
                hit += 1 - dd / dist * 0.6
        return hit / len(dirs)

    def shade(c, p, n):
        o = occl(p, n)
        k = (1 - ao * o) * (1 + sky * n.z)  # open, upward faces catch more sky
        return (min(1, c[0] * k), min(1, c[1] * k), min(1, c[2] * k), c[3])

    smooth_ids = {}
    cache = {}
    for f, fl in zip(m.f, m.flat):
        idx = []
        if fl:
            a, b, c = verts[f[0]], verts[f[1]], verts[f[2]]
            n = (b - a).cross(c - a)
            if len(f) > 3:
                n += (c - a).cross(verts[f[3]] - a)
            n = n.normalized() if n.length > 1e-12 else Vector((0, 0, 1))
            for i in f:
                key = (i, round(n.x, 3), round(n.y, 3), round(n.z, 3))
                if key not in cache:
                    cache[key] = len(out.v)
                    out.v.append(verts[i])
                    out.c.append(shade(m.c[i], verts[i], n))
                    out.n.append(n)
                idx.append(cache[key])
        else:
            for i in f:
                if i not in smooth_ids:
                    smooth_ids[i] = len(out.v)
                    out.v.append(verts[i])
                    out.c.append(shade(m.c[i], verts[i], nrm[i]))
                    out.n.append(nrm[i])
                idx.append(smooth_ids[i])
        out.f.append(tuple(idx))
        out.flat.append(False)
    return out


def height_radius(m):
    h = max(p.z for p in m.v)
    r = max(math.hypot(p.x, p.y) for p in m.v)
    return h, r


# ---------------------------------------------------------------------------
# Trees
# ---------------------------------------------------------------------------

BARK = col(0.27, 0.21, 0.16, 0.05)
BARK_GREY = col(0.36, 0.34, 0.31, 0.05)


def _branch_path(a, d, L, segs, rnd, droop=0.0, wobble=0.25):
    pts = [Vector(a)]
    p = Vector(a)
    d = Vector(d).normalized()
    for i in range(segs):
        d = (d + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.5, 1))) * wobble / segs + Vector((0, 0, -droop / segs))).normalized()
        p = p + d * (L / segs)
        pts.append(p.copy())
    return pts


# ---------------------------------------------------------------------------
# Rocks: faceted boulders cut by planes, strata bands, dust/snow/moss on top
# ---------------------------------------------------------------------------

def rock(seed, size=3.0, base=(0.47, 0.45, 0.42), top=None, top_amt=0.0, stretch=(1, 0.8, 0.75), cuts=14, strata=0.0):
    """A fractured boulder: noisy sphere sliced by many planes (sharp breaks, flat faces), strata, dust/snow/moss on top."""
    rnd = random.Random(seed)
    m = M()
    verts, faces = ICO[4 if size > 1.5 else 2]
    off = Vector((rnd.random() * 40, rnd.random() * 40, rnd.random() * 40))
    planes = []
    for k in range(cuts):
        n = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.3, 1.2))).normalized()
        planes.append((n, rnd.uniform(0.5, 0.8)))
    out = []
    for v in verts:
        ridge = 1 - abs(noise.noise(v * 2.6 + off))       # sharp ridges and cracks
        p = v * (1 + 0.3 * noise.noise(v * 1.1 + off) + 0.1 * noise.noise(v * 3.7 + off) + 0.05 * ridge + 0.025 * noise.noise(v * 9.0 + off))
        for n, d in planes:
            e = p.dot(n) - d
            if e > 0:
                p = p - n * e * 0.97
        p = Vector((p.x * stretch[0], p.y * stretch[1], p.z * stretch[2])) * size
        # a crack line: pinch a thin groove across the rock
        out.append(p)
    zmin = min(p.z for p in out)
    out = [p - Vector((0, 0, zmin + size * stretch[2] * 0.12)) for p in out]  # bedded into the ground
    cols = []
    for p, v in zip(out, verts):
        c = vary(col(*base, 0.1), rnd, 0.04)
        if strata:
            band = 0.5 + 0.5 * math.sin(p.z * 3.1 / max(0.3, size * 0.22) + noise.noise(p * 0.4 + off) * 1.5)
            c = mix(c, (c[0] * 0.74, c[1] * 0.7, c[2] * 0.68, c[3]), band * strata)
        g = 0.5 + 0.5 * noise.noise(p * 1.3 + off)
        fine = 0.5 + 0.5 * noise.noise(p * 4.0 + off)
        crack = max(0.0, 1 - abs(noise.noise(v * 2.6 + off)) * 6)    # dark lines along the ridges
        k = (0.8 + 0.3 * g) * (0.9 + 0.18 * fine) * (1 - 0.35 * crack)
        c = (c[0] * k, c[1] * k, c[2] * k, c[3])
        if top and top_amt:
            up = max(0.0, min(1.0, (v.z - 0.4) * 2.5))
            t = up * top_amt * (0.55 + 0.45 * g)
            c = mix(c, col(*top, 0.2), t)
        cols.append(c)
    m.add(out, faces, cols, flat=size < 1.5)   # big rocks smooth-shaded (the ridges carry the detail), pebbles faceted
    return m


def rock_cluster(seed, size=4.0, **kw):
    """A main boulder with broken-off pieces leaning on it and a scatter of stones."""
    rnd = random.Random(seed)
    m = M()
    m.merge(rock(seed, size, **kw))
    for k in range(rnd.randint(1, 2)):
        s = size * rnd.uniform(0.45, 0.65)
        a = rnd.uniform(0, 6.28)
        r = rock(seed * 7 + k, s, **kw)
        tilt = Matrix.Rotation(rnd.uniform(0.15, 0.4), 4, Vector((math.sin(a), -math.cos(a), 0)))
        r.transform(Matrix.Translation((math.cos(a) * size * 0.75, math.sin(a) * size * 0.6, 0)) @ tilt @ Matrix.Rotation(rnd.uniform(0, 6.28), 4, 'Z'))
        m.merge(r)
    for k in range(rnd.randint(3, 6)):
        s = size * rnd.uniform(0.08, 0.18)
        a = rnd.uniform(0, 6.28)
        d = size * rnd.uniform(1.0, 1.6)
        r = rock(seed * 13 + k, s, **kw)
        r.transform(Matrix.Translation((math.cos(a) * d, math.sin(a) * d, 0)))
        m.merge(r)
    return m


# ---------------------------------------------------------------------------
# Buildings
# ---------------------------------------------------------------------------

GLASS = col(0.08, 0.1, 0.12, 0.92)
GLASS_LIT = col(0.62, 0.5, 0.32, 0.6)
FRAME_W = col(0.88, 0.87, 0.84, 0.25)
CONC = col(0.6, 0.59, 0.57, 0.08)
CONC_D = col(0.4, 0.39, 0.38, 0.06)
STEEL = col(0.5, 0.51, 0.52, 0.4)
STEEL_D = col(0.22, 0.23, 0.24, 0.3)
WOOD = col(0.36, 0.24, 0.15, 0.08)
WOOD_D = col(0.24, 0.16, 0.1, 0.06)


def window(m, c, facing, w, h, depth=0.18, frame=FRAME_W, rnd=None, shutters=None, sill=True, lit=0.06, mullion=True, wall=None):
    """A recessed window on a wall: reveal, frame, glass with mullions, sill, optional shutters.
    facing = outward normal (unit, horizontal); c = centre on the wall surface."""
    f = Vector(facing)
    r = Vector((0, 0, 1)).cross(f).normalized()
    c = Vector(c)
    z = Vector((0, 0, 1))
    R = Matrix((r, f, z)).transposed()
    rnd = rnd or random.Random(1)
    g = GLASS_LIT if rnd.random() < lit else GLASS
    # The wall is a solid box, so the window is built proud of it: a dark reveal band,
    # the glass, then the frame standing out in front, reading as a set-in window.
    box(m, c + f * 0.015, (w + 0.16, 0.03, h + 0.16), col(0.1, 0.1, 0.1, 0.05), R)
    box(m, c + f * 0.035, (w - 0.04, 0.02, h - 0.04), g, R)
    t = 0.09
    fd = max(0.08, depth * 0.6)
    for sx in (-1, 1):
        box(m, c + r * sx * (w / 2 - t / 2) + f * fd / 2, (t, fd, h), frame, R)
    for sz in (-1, 1):
        box(m, c + z * sz * (h / 2 - t / 2) + f * fd / 2, (w, fd, t), frame, R)
    if mullion:
        box(m, c + f * 0.06, (0.06, 0.05, h), frame, R)
        box(m, c + z * h * 0.18 + f * 0.06, (w, 0.05, 0.06), frame, R)
    if sill:
        box(m, c - z * (h / 2 + 0.05) + f * 0.12, (w + 0.3, 0.26, 0.08), CONC, R)
    if shutters:
        for sx in (-1, 1):
            sc = c + r * sx * (w / 2 + w * 0.27) + f * 0.05
            box(m, sc, (w * 0.5, 0.05, h), shutters, R)
            for k in range(4):
                box(m, sc + z * (k - 1.5) * h * 0.22 + f * 0.03, (w * 0.46, 0.03, 0.05), mix(shutters, (0, 0, 0, 0.1), 0.25), R)


def wall_windows(m, x0, x1, y, facing, zrow, w, h, spacing, rnd, **kw):
    """A row of windows along a wall running along the x or y axis."""
    f = Vector(facing)
    along = Vector((0, 0, 1)).cross(f).normalized()
    L = x1 - x0
    n = max(1, int((L - 1.2) / spacing))
    for i in range(n):
        u = (i + 0.5) / n
        p = along * (x0 + L * u) + f * y + Vector((0, 0, zrow))
        window(m, p, f, w, h, rnd=rnd, **kw)


def gable_roof(m, w, d, z, rise, over, roof_c, gable_c, rnd, tiles=True, snow=None):
    """A gable roof along X with thick eaves, tile courses, ridge cap, barge boards and gutters."""
    hw, hd = w / 2 + over, d / 2 + over
    th = 0.22
    for s in (-1, 1):
        # slab from eave (y = s*hd, z) to ridge (y = 0, z + rise)
        a = Vector((0, s * hd, z - over * rise / (d / 2)))
        b = Vector((0, 0, z + rise))
        dirn = (b - a)
        L = dirn.length
        dn = dirn.normalized()
        nrm = Vector((1, 0, 0)).cross(dn) * (-s)
        if nrm.z < 0:
            nrm = -nrm
        R = Matrix((Vector((1, 0, 0)), dn, nrm)).transposed()
        box(m, (a + b) / 2, (2 * hw, L, th), roof_c, R, bottom=True)
        if tiles:
            courses = int(L / 0.42)
            for k in range(courses):
                p = a + dn * (L * (k + 0.5) / courses) + nrm * (th / 2 + 0.03)
                cc = vary(roof_c, rnd, 0.07)
                if snow and k > 0:
                    cc = snow
                box(m, p, (2 * hw, 0.08, 0.07), cc, R)
        elif snow:
            box(m, (a + b) / 2 + nrm * (th / 2 + 0.12), (2 * hw - 0.2, L - 0.1, 0.24), snow, R)
        # gutter
        cyl(m, (-hw, s * (hd + 0.05), a.z - 0.08), 0.1, 0.1, 2 * hw, STEEL_D, sides=6, axis=(1, 0, 0))
    # ridge cap
    beam(m, (-hw, 0, z + rise + 0.12), (hw, 0, z + rise + 0.12), 0.3, mix(roof_c, (0, 0, 0, 0.1), 0.3), 0.18)
    # gable ends (triangles) and barge boards
    for sx in (-1, 1):
        x = sx * w / 2
        tri = [Vector((x, -d / 2, z)), Vector((x, d / 2, z)), Vector((x, 0, z + rise))]
        m.add(tri, [(0, 1, 2) if sx > 0 else (0, 2, 1)], gable_c, flat=True)
        for s in (-1, 1):
            a = Vector((sx * hw, s * hd, z - over * rise / (d / 2)))
            b = Vector((sx * hw, 0, z + rise))
            beam(m, a + Vector((0, 0, 0.1)), b + Vector((0, 0, 0.1)), 0.06, WOOD_D, 0.3)


def house_euro(seed, snow=False):
    """A two-storey European family house, about 10 x 8 m."""
    rnd = random.Random(seed)
    m = M()
    walls = [col(0.86, 0.82, 0.72), col(0.9, 0.89, 0.86), col(0.76, 0.5, 0.38), col(0.86, 0.78, 0.56), col(0.68, 0.72, 0.62)]
    roofs = [col(0.5, 0.22, 0.16, 0.15), col(0.24, 0.25, 0.27, 0.2), col(0.36, 0.24, 0.18, 0.12)]
    wall = vary(rnd.choice(walls), rnd, 0.04)
    roof = rnd.choice(roofs)
    shut = rnd.choice([None, col(0.2, 0.32, 0.22, 0.2), col(0.36, 0.22, 0.14, 0.15), col(0.3, 0.35, 0.42, 0.2)])
    w, d, fh = rnd.uniform(9, 11.5), rnd.uniform(7.5, 9), 3.0
    floors = 2
    h = 0.6 + floors * fh
    box(m, (0, 0, 0.3), (w + 0.3, d + 0.3, 0.6), CONC_D)                      # plinth
    box(m, (0, 0, 0.6 + floors * fh / 2), (w, d, floors * fh), wall)          # walls
    box(m, (0, 0, 0.6 + fh), (w + 0.1, d + 0.1, 0.18), mix(wall, CONC, 0.5))  # floor band
    for c in ((-1, -1), (1, -1), (-1, 1), (1, 1)):                            # quoins
        for k in range(int(floors * fh / 0.6)):
            if k % 2:
                continue
            box(m, (c[0] * (w / 2 - 0.2), c[1] * (d / 2 - 0.2), 0.9 + k * 0.6), (0.5 + (k // 2 % 2) * 0.3, 0.5 + (1 - k // 2 % 2) * 0.3, 0.55), mix(wall, CONC, 0.6))
    for f in range(floors):
        zc = 0.6 + f * fh + 1.6
        wall_windows(m, -w / 2, w / 2, d / 2, (0, -1, 0), zc, 1.2, 1.4, 2.7, rnd, shutters=shut, wall=wall)
        wall_windows(m, -w / 2, w / 2, d / 2, (0, 1, 0), zc, 1.2, 1.4, 2.7, rnd, shutters=shut, wall=wall)
        wall_windows(m, -d / 2, d / 2, w / 2, (1, 0, 0), zc, 1.0, 1.3, 3.2, rnd, wall=wall)
        wall_windows(m, -d / 2, d / 2, w / 2, (-1, 0, 0), zc, 1.0, 1.3, 3.2, rnd, wall=wall)
    # door, porch, steps
    dx = rnd.uniform(-w * 0.2, w * 0.2)
    box(m, (dx, -d / 2 - 0.02, 0.6 + 1.1), (1.1, 0.06, 2.2), WOOD)
    box(m, (dx, -d / 2 - 0.05, 0.6 + 1.1), (1.35, 0.06, 2.4), FRAME_W)
    box(m, (dx, -d / 2 - 0.85, 3.0), (2.4, 1.6, 0.14), roof)
    for sx in (-1, 1):
        box(m, (dx + sx * 1.05, -d / 2 - 1.5, 1.8), (0.14, 0.14, 2.4), FRAME_W)
    for k in range(3):
        box(m, (dx, -d / 2 - 0.7 - k * 0.3, 0.1 + k * 0.17 - 0.17 * 2 + 0.34), (1.8 - 0.0, 0.6 + 0.0, 0.17 * (3 - k)), CONC)
    # downpipes
    for sx in (-1, 1):
        cyl(m, (sx * (w / 2 + 0.12), -d / 2 - 0.12, 0.6), 0.06, 0.06, h - 0.6, STEEL_D, sides=6)
    rise = rnd.uniform(2.6, 3.6)
    snowc = col(0.9, 0.92, 0.95, 0.3) if snow else None
    gable_roof(m, w, d, h, rise, 0.55, roof, wall, rnd, snow=snowc)
    # chimney
    cx = w * rnd.uniform(0.15, 0.32)
    box(m, (cx, d * 0.18, h + rise * 0.55), (0.8, 0.8, rise * 1.3), col(0.5, 0.32, 0.25))
    box(m, (cx, d * 0.18, h + rise * 1.22), (1.0, 1.0, 0.14), CONC)
    # satellite dish / aerial
    if rnd.random() < 0.6:
        beam(m, (-cx, 0, h + rise), (-cx, 0, h + rise + 1.6), 0.05, STEEL_D)
        beam(m, (-cx - 0.6, 0, h + rise + 1.4), (-cx + 0.6, 0, h + rise + 1.4), 0.04, STEEL_D)
    # little garden fence in front
    return m


def adobe_house(seed):
    """Flat-roofed desert house: thick rounded walls, parapet, protruding roof beams, small deep windows."""
    rnd = random.Random(seed)
    m = M()
    wall = vary(rnd.choice([col(0.8, 0.64, 0.46), col(0.74, 0.58, 0.43), col(0.86, 0.76, 0.6)]), rnd, 0.04)
    w, d = rnd.uniform(8, 11), rnd.uniform(7, 9)
    h = rnd.choice((3.6, 3.6, 6.8))
    # rounded mass: a box with chamfered vertical edges
    ch = 0.45
    pts = []
    for z in (0, h):
        for x, y in ((w / 2 - ch, d / 2), (w / 2, d / 2 - ch), (w / 2, -d / 2 + ch), (w / 2 - ch, -d / 2), (-w / 2 + ch, -d / 2), (-w / 2, -d / 2 + ch), (-w / 2, d / 2 - ch), (-w / 2 + ch, d / 2)):
            pts.append(Vector((x, y, z)))
    faces = [(k, (k + 1) % 8, 8 + (k + 1) % 8, 8 + k)[::-1] for k in range(8)]
    faces = [(k, 8 + k, 8 + (k + 1) % 8, (k + 1) % 8) for k in range(8)]
    faces.append(tuple(range(8, 16)))
    m.add(pts, faces, wall, flat=True)
    # parapet with a darker cap and scuppers
    for (cx, cy, sx, sy) in ((0, d / 2 - 0.15, w - 0.2, 0.3), (0, -d / 2 + 0.15, w - 0.2, 0.3), (w / 2 - 0.15, 0, 0.3, d - 0.2), (-w / 2 + 0.15, 0, 0.3, d - 0.2)):
        box(m, (cx, cy, h + 0.45), (sx, sy, 0.9), vary(wall, rnd, 0.03))
    for k in range(4):
        x = -w / 2 + w * (k + 0.5) / 4
        beam(m, (x, -d / 2 + 0.2, h - 0.35), (x, -d / 2 - 0.55, h - 0.38), 0.22, WOOD_D)
        cyl(m, (x + 0.6, -d / 2, h + 0.3), 0.09, 0.09, 0.5, col(0.55, 0.5, 0.44), sides=6, axis=(0, -1, 0))
    floors = int(h / 3.2)
    for f in range(floors):
        zc = 1.7 + f * 3.2
        for fac, along, off in (((0, -1, 0), w, d / 2), ((0, 1, 0), w, d / 2), ((1, 0, 0), d, w / 2), ((-1, 0, 0), d, w / 2)):
            wall_windows(m, -along / 2 + 0.8, along / 2 - 0.8, off, fac, zc, 0.8, 1.0, 3.0, rnd, depth=0.4, frame=col(0.3, 0.42, 0.5, 0.2) if rnd.random() < 0.4 else WOOD_D, mullion=False, sill=False, lit=0.03)
    # door with a cloth awning on poles
    dx = rnd.uniform(-w * 0.25, w * 0.25)
    box(m, (dx, -d / 2 - 0.02, 1.1), (1.1, 0.08, 2.2), WOOD_D)
    cloth = rnd.choice([col(0.62, 0.2, 0.14, 0.05), col(0.82, 0.74, 0.58, 0.05), col(0.2, 0.36, 0.48, 0.05)])
    awn = [Vector((dx - 1.5, -d / 2, 2.7)), Vector((dx + 1.5, -d / 2, 2.7)), Vector((dx + 1.5, -d / 2 - 2.0, 2.3)), Vector((dx - 1.5, -d / 2 - 2.0, 2.3))]
    m.add(awn, [(0, 1, 2, 3), (0, 3, 2, 1)], cloth, flat=True)
    for sx in (-1, 1):
        beam(m, (dx + sx * 1.45, -d / 2 - 1.95, 0), (dx + sx * 1.45, -d / 2 - 1.95, 2.3), 0.08, WOOD_D)
    # roof clutter: water tank on legs, solar heater, washing line
    tx, ty = rnd.uniform(-w * 0.25, w * 0.25), rnd.uniform(-d * 0.2, d * 0.2)
    for sx in (-1, 1):
        for sy in (-1, 1):
            beam(m, (tx + sx * 0.5, ty + sy * 0.5, h), (tx + sx * 0.5, ty + sy * 0.5, h + 1.0), 0.07, STEEL_D)
    cyl(m, (tx, ty, h + 1.0), 0.75, 0.75, 1.3, col(0.14, 0.14, 0.15, 0.3), sides=10)
    if rnd.random() < 0.7:
        R = Matrix.Rotation(math.radians(35), 3, 'X')
        box(m, (-tx, -ty, h + 0.8), (2.0, 1.2, 0.08), col(0.1, 0.14, 0.2, 0.8), R)
    # outside stair to the roof
    if rnd.random() < 0.6:
        sx = w / 2 + 0.6
        steps = int(h / 0.3)
        for k in range(steps):
            box(m, (sx, -d / 2 + 0.6 + k * 0.28, k * 0.3 + 0.15), (1.0, 0.3, 0.3 + 0.0), vary(wall, rnd, 0.05))
        box(m, (sx + 0.0, -d / 2 + 0.6 + steps * 0.14, h * 0.25), (1.0, steps * 0.28, h * 0.5), wall)
    return m


def chalet(seed):
    """Alpine house: stone ground floor, timber upper floor with balcony, deep snowy roof."""
    rnd = random.Random(seed)
    m = M()
    stone = col(0.5, 0.48, 0.45)
    timber = vary(rnd.choice([col(0.42, 0.27, 0.16), col(0.34, 0.22, 0.14), col(0.5, 0.34, 0.2)]), rnd, 0.05)
    w, d = rnd.uniform(10, 12), rnd.uniform(8, 9.5)
    box(m, (0, 0, 1.6), (w, d, 3.2), stone)
    # stones: random blocks slightly proud of the wall
    for k in range(60):
        side = rnd.randint(0, 3)
        z = rnd.uniform(0.3, 3.0)
        if side < 2:
            x, y, s = rnd.uniform(-w / 2 + 0.4, w / 2 - 0.4), (d / 2 + 0.03) * (1 if side else -1), (rnd.uniform(0.4, 0.9), 0.1, rnd.uniform(0.25, 0.45))
        else:
            x, y, s = (w / 2 + 0.03) * (1 if side == 3 else -1), rnd.uniform(-d / 2 + 0.4, d / 2 - 0.4), (0.1, rnd.uniform(0.4, 0.9), rnd.uniform(0.25, 0.45))
        box(m, (x, y, z), s, vary(stone, rnd, 0.15))
    # timber storey with plank lines
    box(m, (0, 0, 4.7), (w, d, 3.0), timber)
    for k in range(10):
        z = 3.35 + k * 0.29
        for y in (-d / 2 - 0.02, d / 2 + 0.02):
            box(m, (0, y, z), (w, 0.04, 0.05), mix(timber, (0, 0, 0, 0.1), 0.35))
    for f, zc in ((0, 1.7), (1, 4.8)):
        for fac, along, off in (((0, -1, 0), w, d / 2), ((0, 1, 0), w, d / 2)):
            wall_windows(m, -along / 2, along / 2, off, fac, zc, 1.0, 1.3, 2.6, rnd, shutters=col(0.25, 0.32, 0.22, 0.15) if f == 0 else col(0.55, 0.2, 0.14, 0.15), frame=WOOD_D if f else FRAME_W, lit=0.15)
    # balcony on the front
    box(m, (0, -d / 2 - 0.8, 3.4), (w - 1.0, 1.6, 0.2), WOOD_D)
    for k in range(int(w - 1)):
        x = -w / 2 + 0.6 + k
        box(m, (x, -d / 2 - 1.55, 3.95), (0.1, 0.06, 1.0), WOOD_D)
    box(m, (0, -d / 2 - 1.55, 4.45), (w - 1.0, 0.1, 0.1), WOOD_D)
    for sx in (-1, 1):
        beam(m, (sx * (w / 2 - 0.8), -d / 2, 2.6), (sx * (w / 2 - 0.8), -d / 2 - 1.5, 3.3), 0.16, WOOD_D)
    # deep roof along Y (gable to the front), heavy snow
    snowc = col(0.9, 0.92, 0.95, 0.3)
    m2 = M()
    gable_roof(m2, d, w, 6.2, 2.8, 1.3, col(0.25, 0.2, 0.16, 0.1), timber, rnd, tiles=False, snow=snowc)
    m2.transform(Matrix.Rotation(math.radians(90), 4, 'Z'))
    m.merge(m2)
    box(m, (w * 0.25, 0, 8.5), (0.9, 0.9, 2.2), stone)
    box(m, (w * 0.25, 0, 9.7), (1.1, 1.1, 0.25), snowc)
    # log pile
    for k in range(8):
        cyl(m, (-w / 2 - 0.5, -d / 2 + 1 + (k % 4) * 0.42, 0.22 + (k // 4) * 0.4), 0.2, 0.2, 1.8, col(0.5, 0.38, 0.24), sides=6, axis=(0, 0, 1))
    return m


def to_unity(p):
    return (p.x, p.z, p.y)


def _tris(m):
    out = []
    for f in m.f:
        for k in range(1, len(f) - 1):
            out.append((f[0], f[k + 1], f[k]))  # flipped winding for Unity's frame
    return out


def export_sets(items, out_dir=None):
    """items: (set, name, wood, leaves or None). Format PRP2: per prop the wood mesh, then the leaf cards (with UVs)."""
    out_dir = out_dir or OUT
    os.makedirs(out_dir, exist_ok=True)
    sets = {}
    for s, name, m, lf in items:
        sets.setdefault(s, []).append((name, m, lf))
    for s, lst in sets.items():
        buf = bytearray(b'PRP2')
        buf += struct.pack('<i', len(lst))
        for name, m, lf in lst:
            nb = name.encode()
            allv = m.v + (lf.v if lf else [])
            h = max(p.z for p in allv)
            r = max(math.hypot(p.x, p.y) for p in allv)
            buf += struct.pack('<i', len(nb)) + nb + struct.pack('<ff', h, r)
            for mesh, uv in ((m, None), (lf, lf.uv if lf else None)):
                if mesh is None or not mesh.v:
                    buf += struct.pack('<ii', 0, 0)
                    continue
                tris = _tris(mesh)
                assert len(mesh.v) < 65536, name
                buf += struct.pack('<ii', len(mesh.v), len(tris) * 3)
                for i, (p, n, c) in enumerate(zip(mesh.v, mesh.n, mesh.c)):
                    buf += struct.pack('<6f', *to_unity(p), *to_unity(n))
                    buf += bytes(int(max(0, min(1, x)) * 255 + 0.5) for x in c)
                    if uv is not None:
                        buf += struct.pack('<2f', *uv[i])
                for t in tris:
                    buf += struct.pack('<3H', *t)
        path = os.path.join(out_dir, s + '.bytes')
        with open(path, 'wb') as fh:
            fh.write(buf)
        print('wrote', path, len(buf) // 1024, 'KB')


# ---------------------------------------------------------------------------
# Preview render (vertex colours only, the way the game shades them)
# ---------------------------------------------------------------------------

def to_blender(name, m, loc=(0, 0, 0), atlas=None):
    me = bpy.data.meshes.new(name)
    tris = []
    for f in m.f:
        for k in range(1, len(f) - 1):
            tris.append((f[0], f[k], f[k + 1]))
    me.from_pydata([tuple(p) for p in m.v], [], tris)
    attr = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
    for i, c in enumerate(m.c):
        # vertex colours are sRGB-ish in the game; convert to linear for Cycles
        attr.data[i].color = (c[0] ** 2.2, c[1] ** 2.2, c[2] ** 2.2, c[3])
    if atlas:
        uvl = me.uv_layers.new(name='UV')
        for poly in me.polygons:
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                uvl.data[li].uv = m.uv[vi]
    me.normals_split_custom_set_from_vertices([tuple(n) for n in m.n])
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(leaf_material(atlas) if atlas else vc_material())
    return ob


_LEAF = {}


def leaf_material(atlas):
    """Same maths as the game's Foliage shader: atlas x tint x 2, cut out at alpha 0.5, snow where u > 1."""
    if atlas in _LEAF:
        return _LEAF[atlas]
    mat = bpy.data.materials.new('Leaf')
    mat.use_nodes = True
    nt = mat.node_tree
    L = nt.links
    bsdf = nt.nodes.get('Principled BSDF')
    bsdf.inputs['Roughness'].default_value = 0.8
    uv = nt.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UV'
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); L.new(uv.outputs['UV'], sep.inputs[0])
    snow = nt.nodes.new('ShaderNodeMath'); snow.operation = 'GREATER_THAN'; snow.inputs[1].default_value = 1.0
    L.new(sep.outputs['X'], snow.inputs[0])
    fr = nt.nodes.new('ShaderNodeVectorMath'); fr.operation = 'FRACTION'; L.new(uv.outputs['UV'], fr.inputs[0])
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(atlas); tex.interpolation = 'Closest'
    L.new(fr.outputs[0], tex.inputs['Vector'])
    vc = nt.nodes.new('ShaderNodeVertexColor'); vc.layer_name = 'Col'
    mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs['Factor'].default_value = 1.0
    L.new(tex.outputs['Color'], mul.inputs['A']); L.new(vc.outputs['Color'], mul.inputs['B'])
    two = nt.nodes.new('ShaderNodeVectorMath'); two.operation = 'SCALE'; two.inputs['Scale'].default_value = 2.0 ** 2.2
    L.new(mul.outputs['Result'], two.inputs[0])
    white = nt.nodes.new('ShaderNodeMix'); white.data_type = 'RGBA'
    white.inputs['B'].default_value = (0.8, 0.83, 0.87, 1)
    L.new(snow.outputs[0], white.inputs['Factor']); L.new(two.outputs[0], white.inputs['A'])
    L.new(white.outputs['Result'], bsdf.inputs['Base Color'])
    cut = nt.nodes.new('ShaderNodeMath'); cut.operation = 'GREATER_THAN'; cut.inputs[1].default_value = 0.5
    L.new(tex.outputs['Alpha'], cut.inputs[0]); L.new(cut.outputs[0], bsdf.inputs['Alpha'])
    _LEAF[atlas] = mat
    return mat


_VC = None


def vc_material():
    global _VC
    if _VC:
        return _VC
    mat = bpy.data.materials.new('VC')
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    a = nt.nodes.new('ShaderNodeVertexColor'); a.layer_name = 'Col'
    nt.links.new(a.outputs['Color'], bsdf.inputs['Base Color'])
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
    nt.links.new(a.outputs['Alpha'], inv.inputs[1])
    nt.links.new(inv.outputs[0], bsdf.inputs['Roughness'])
    _VC = mat
    return mat


def scene(hdri, ground=(0.25, 0.27, 0.18), sun=(55, -40), strength=0.8, sun_e=3.5, sun_c=(1, 0.95, 0.88)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global _VC
    _VC = None
    _LEAF.clear()
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 24
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes.get('Background')
    env = nt.nodes.new('ShaderNodeTexEnvironment'); env.image = bpy.data.images.load(hdri)
    nt.links.new(env.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = strength
    bpy.ops.mesh.primitive_plane_add(size=2000)
    g = bpy.context.object
    gm = bpy.data.materials.new('G'); gm.use_nodes = True
    b = gm.node_tree.nodes.get('Principled BSDF'); b.inputs['Base Color'].default_value = (*[x ** 2.2 for x in ground], 1); b.inputs['Roughness'].default_value = 0.95
    g.data.materials.append(gm)
    s = bpy.data.lights.new('Sun', 'SUN'); s.energy = sun_e; s.angle = 0.03; s.color = sun_c
    so = bpy.data.objects.new('Sun', s); sc.collection.objects.link(so)
    so.rotation_euler = (math.radians(90 - sun[0]), 0, math.radians(sun[1]))


def shoot(path, target, dist, yaw, pitch, lens=40, res=(1600, 900)):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = res
    cam = bpy.data.cameras.new('Cam'); cam.lens = lens
    co = bpy.data.objects.new('Cam', cam); sc.collection.objects.link(co); sc.camera = co
    t = Vector(target)
    d = Vector((math.sin(math.radians(yaw)) * math.cos(math.radians(pitch)), -math.cos(math.radians(yaw)) * math.cos(math.radians(pitch)), math.sin(math.radians(pitch))))
    co.location = t + d * dist
    co.rotation_euler = (t - co.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)




# ---------------------------------------------------------------------------
# Base defences: the kit each map's spawn bases are dressed with
# ---------------------------------------------------------------------------

def t_wall(seed, h=6.0, w=1.6):
    """Concrete T-wall section (blast wall): tapered slab on a T footing, lifting loops, seams, stencil band."""
    rnd = random.Random(seed)
    m = M()
    cc = vary(col(0.66, 0.64, 0.6, 0.06), rnd, 0.05)
    box(m, (0, 0, 0.35), (w, 2.6, 0.7), mix(cc, CONC_D, 0.3))                     # footing
    pts = []
    for z, t in ((0.7, 0.45), (h, 0.25)):
        for x, y in ((-w / 2, -t), (w / 2, -t), (w / 2, t), (-w / 2, t)):
            pts.append(Vector((x, y, z)))
    m.add(pts, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], cc, flat=True)
    for sx in (-1, 1):                                                              # lifting loops
        tube(m, [(sx * 0.3, 0, h - 0.02), (sx * 0.3, 0, h + 0.2), (sx * 0.1, 0, h + 0.28), (-sx * 0.0, 0, h + 0.2)], [0.03] * 4, STEEL_D, sides=4)
    for s in (-1, 1):                                                               # stencil band and grime
        box(m, (0, s * 0.37, 1.6), (w * 0.9, 0.02, 0.35), col(0.82, 0.62, 0.12, 0.1) if seed % 3 == 0 else col(0.75, 0.74, 0.7, 0.1))
        box(m, (0, s * 0.45, 0.85), (w, 0.02, 0.3), mix(cc, col(0.3, 0.26, 0.2), 0.5))
    return m


def hesco(seed, n=4, h=2.2, s=1.1):
    """A row of HESCO-style gabions: wire-mesh cages lined with fabric and filled with sand."""
    rnd = random.Random(seed)
    m = M()
    sand = col(0.8, 0.68, 0.5, 0.03)
    fabric = col(0.78, 0.72, 0.58, 0.05)
    wire = col(0.5, 0.5, 0.47, 0.4)
    for i in range(n):
        x = (i - (n - 1) / 2) * s
        box(m, (x, 0, h / 2), (s - 0.04, s - 0.04, h), vary(fabric, rnd, 0.06))
        blob(m, (x, 0, h - 0.05), (s * 0.45, s * 0.45, 0.18), vary(sand, rnd, 0.08), rnd, lumpy=0.3, flatten_bottom=0.2)
        for k in range(5):                                                          # mesh lines
            z = h * (k + 0.5) / 5
            box(m, (x, 0, z), (s + 0.02, s + 0.02, 0.03), wire)
        for sx in (-1, 1):
            for sy in (-1, 1):
                box(m, (x + sx * s / 2, sy * s / 2, h / 2), (0.05, 0.05, h + 0.04), wire)
    return m


def sandbags(seed, length=6.0, rows=6):
    """A sandbag wall: staggered courses of plump bags."""
    rnd = random.Random(seed)
    m = M()
    bag = col(0.62, 0.56, 0.4, 0.03)
    bl, bh, bw = 0.66, 0.2, 0.4
    for r in range(rows):
        n = int(length / bl)
        off = (r % 2) * bl / 2
        for i in range(n):
            x = -length / 2 + off + i * bl + bl / 2
            if x > length / 2 - bl / 3:
                continue
            for dy in (-bw / 2, bw / 2):
                blob(m, (x, dy, bh * 0.5 + r * bh * 0.9), (bl * 0.5, bw * 0.48, bh * 0.62), vary(bag, rnd, 0.1), rnd, lumpy=0.08, flatten_bottom=0.5)
    return m


def watchtower(seed, h=9.0):
    """Steel-legged watch tower: braced legs, ladder, a sandbagged cabin with a tin roof and floodlight."""
    rnd = random.Random(seed)
    m = M()
    steel = col(0.36, 0.38, 0.34, 0.3)
    s = 1.6
    for sx in (-1, 1):
        for sy in (-1, 1):
            beam(m, (sx * s * 1.25, sy * s * 1.25, 0), (sx * s, sy * s, h), 0.18, steel)
    for k in range(3):
        z0, z1 = h * k / 3, h * (k + 1) / 3
        for (ax, ay), (bx, by) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
            f0 = s * (1.25 - 0.25 * z0 / h); f1 = s * (1.25 - 0.25 * z1 / h)
            beam(m, (ax * f0, ay * f0, z0), (bx * f1, by * f1, z1), 0.08, steel)
            beam(m, (bx * f0, by * f0, z0), (ax * f1, ay * f1, z1), 0.08, steel)
    # ladder
    for sx in (-1, 1):
        beam(m, (sx * 0.3, -s * 1.3, 0), (sx * 0.3, -s - 0.1, h), 0.06, steel)
    for k in range(int(h / 0.35)):
        t = k * 0.35 / h
        y = -s * 1.3 + (s * 0.3 - 0.1) * t
        beam(m, (-0.3, y, k * 0.35), (0.3, y, k * 0.35), 0.04, steel)
    # cabin floor, sandbag skirt, posts, roof
    box(m, (0, 0, h + 0.1), (s * 2.6, s * 2.6, 0.2), WOOD_D, bottom=True)
    sb = sandbags(seed + 1, s * 2.4, 5)
    for k in range(4):
        sb2 = M(); sb2.merge(sb)
        sb2.transform(Matrix.Translation((0, 0, h + 0.2)) @ Matrix.Rotation(math.pi / 2 * k, 4, 'Z') @ Matrix.Translation((0, s * 1.15, 0)))
        m.merge(sb2)
    for sx in (-1, 1):
        for sy in (-1, 1):
            beam(m, (sx * s * 1.2, sy * s * 1.2, h + 0.2), (sx * s * 1.2, sy * s * 1.2, h + 2.6), 0.1, WOOD_D)
    roof = col(0.4, 0.42, 0.4, 0.35)
    box(m, (0, 0, h + 2.75), (s * 3.0, s * 3.0, 0.1), roof, rot=Matrix.Rotation(math.radians(6), 3, 'X'), bottom=True)
    for k in range(9):
        box(m, (-s * 1.5 + k * s * 3 / 8, 0, h + 2.82), (0.05, s * 3.0, 0.05), mix(roof, (0, 0, 0, 0.3), 0.25), rot=Matrix.Rotation(math.radians(6), 3, 'X'))
    cyl(m, (s * 1.2, -s * 1.2, h + 2.4), 0.22, 0.28, 0.35, col(0.15, 0.15, 0.15, 0.4), sides=8, axis=(0.3, -1, -0.3))
    return m


def tent(seed, l=8.0, w=5.0, h=3.2):
    """Military frame tent with guy ropes and a camouflage net draped over it."""
    rnd = random.Random(seed)
    m = M()
    canvas = vary(rnd.choice([col(0.36, 0.38, 0.27, 0.04), col(0.62, 0.56, 0.42, 0.04), col(0.82, 0.84, 0.82, 0.05)]), rnd, 0.04)
    wall = 1.8
    # walls and ridged roof as one profile extruded along X, both faces outward
    prof = [(-w / 2, 0), (-w / 2, wall), (0, h), (w / 2, wall), (w / 2, 0)]
    verts = []
    segs = 4
    for i in range(segs + 1):
        x = -l / 2 + l * i / segs
        sag = 0.0 if i in (0, segs) else -0.08
        for (y, z) in prof:
            verts.append(Vector((x, y, z + (sag if z > wall else 0))))
    faces = []
    P_ = len(prof)
    for i in range(segs):
        for k in range(P_ - 1):
            a = i * P_ + k
            faces.append((a, a + 1, a + P_ + 1, a + P_))
    m.add(verts, faces, canvas)
    for end in (0, segs):  # gable ends
        b = end * P_
        idx = [b + k for k in range(P_)]
        m.add([verts[i] for i in idx], [tuple(range(P_)) if end else tuple(reversed(range(P_)))], canvas, flat=True)
    # door flap and ropes
    box(m, (l / 2 + 0.02, 0, 1.0), (0.04, 1.3, 2.0), mix(canvas, (0, 0, 0, 0.1), 0.35))
    for i in range(segs + 1):
        x = -l / 2 + l * i / segs
        for sy in (-1, 1):
            beam(m, (x, sy * w / 2, wall), (x, sy * (w / 2 + 1.6), 0), 0.03, col(0.2, 0.2, 0.18))
            box(m, (x, sy * (w / 2 + 1.6), 0.1), (0.08, 0.08, 0.3), STEEL_D)
    # camo net: a lumpy sheet a little above the tent, ragged at the edges
    net = col(0.28, 0.32, 0.2, 0.02) if canvas[0] < 0.5 else col(0.6, 0.52, 0.38, 0.02)
    nx, ny = 12, 8
    nv = []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x = -l / 2 - 1 + (l + 2) * i / nx
            y = -w / 2 - 1.2 + (w + 2.4) * j / ny
            zt = h - abs(y) / (w / 2) * (h - wall) if abs(y) < w / 2 else wall * (1 - (abs(y) - w / 2) / 1.4)
            nv.append(Vector((x, y, max(0.2, zt + 0.25 + 0.15 * noise.noise(Vector((x, y, seed)) * 0.6)))))
    nf = []
    for j in range(ny):
        for i in range(nx):
            if (i in (0, nx - 1) or j in (0, ny - 1)) and rnd.random() < 0.35:
                continue
            a = j * (nx + 1) + i
            nf.append((a, a + 1, a + nx + 2, a + nx + 1))
    ncol = []
    for p in nv:
        g = noise.noise(p * 0.45 + Vector((seed, 0, 0)))
        ncol.append(mix(net, col(net[0] * 1.5, net[1] * 1.4, net[2] * 1.3, 0.02), 0.5 + 0.5 * math.copysign(min(1, abs(g) * 3), g)))
    m.add(nv, nf, ncol)
    under = [p - Vector((0, 0, 0.04)) for p in nv]  # underside, a little lower so it never fights the top
    m.add(under, [tuple(reversed(f)) for f in nf], [mix(c, (0, 0, 0, 0), 0.3) for c in ncol])
    return m


def jersey(seed, l=3.0):
    """A concrete jersey barrier with drain slots and scuffs."""
    rnd = random.Random(seed)
    m = M()
    cc = vary(col(0.7, 0.69, 0.66, 0.06), rnd, 0.05)
    prof = [(-0.3, 0), (-0.3, 0.08), (-0.25, 0.3), (-0.08, 0.81), (0.08, 0.81), (0.25, 0.3), (0.3, 0.08), (0.3, 0)]
    verts = [Vector((x, y, z)) for x in (-l / 2, l / 2) for (y, z) in prof]
    P_ = len(prof)
    faces = [(k, k + 1, P_ + k + 1, P_ + k)[::-1] for k in range(P_ - 1)]
    faces += [tuple(range(P_)), tuple(P_ + k for k in reversed(range(P_)))]
    m.add(verts, faces, cc, flat=True)
    for sy in (-1, 1):
        box(m, (0, sy * 0.29, 0.05), (0.5, 0.04, 0.1), col(0.15, 0.15, 0.15))
        box(m, (rnd.uniform(-1, 1), sy * 0.27, 0.5), (0.6, 0.02, 0.15), col(0.85, 0.15, 0.1, 0.1) if seed % 2 else col(0.9, 0.9, 0.88, 0.1))
    return m
