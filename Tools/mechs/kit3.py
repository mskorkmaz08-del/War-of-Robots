"""
Third-generation modelling kit (December 2026), used by the redesigned robots.

The second-generation kit built every armour piece as a convex hull with a framed
panel on each big face. That keeps reading as "detailed boxes". This kit shapes
pieces the way a hard-surface modeller would:

  shell()    non-convex, shaped pieces lofted through polygon rings (hard chines,
             tapers, steps, undercuts), with chamfered edges
  cuts       real panel breaks: thin slots cut across a whole piece, following its
             shape over every face they cross (dark slot walls and bottom)
  recess()   boxes sunk into a piece for vents, hatches, lamp wells, hand holds
  plate()    a flat plate cut to any 2D outline, concave outlines included
  text()     stencilled unit markings as real geometry
  small parts: bolts, rungs, rails, lifting eyes, louvres, cable runs

Coordinates as everywhere else: metres, Z up, front = +Y; helpers take a 4x4 M.
"""
import bpy, bmesh, math
from mathutils import Vector, Matrix
import mechlib as ml
from mechlib import V, lathe, tube
from hardsurf import Mx, I4, cyl, piston, hose, count, transform_new, boxpts, armour

SMOOTH = math.radians(50)


def _finish(name, bm, mats, part):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(bpy.data.materials[m])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=SMOOTH)
    if part is not None:
        ml.PARTS.setdefault(part, []).append(ob)
    return ob


def _bevel(bm, width, segs=1, min_angle=7.0):
    if width <= 0:
        return
    bm.normal_update()
    ca = math.cos(math.radians(min_angle))
    edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < ca]
    if edges:
        bmesh.ops.bevel(bm, geom=edges, offset=width, segments=segs, profile=0.5, affect='EDGES', clamp_overlap=True)


def _loft_bm(rings, M=I4, caps=True, closed=False):
    bm = bmesh.new()
    vr = [[bm.verts.new(M @ V(p)) for p in r] for r in rings]
    n = len(rings[0])
    pairs = list(zip(vr, vr[1:])) + ([(vr[-1], vr[0])] if closed else [])
    for a, b in pairs:
        for i in range(n):
            j = (i + 1) % n
            try:
                bm.faces.new((a[i], a[j], b[j], b[i]))
            except ValueError:
                pass
    if caps and not closed:
        for r in (vr[0], vr[-1]):
            try:
                bm.faces.new(r)
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-4)
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    # Flat neighbours become one face, so chamfers only land on real edges
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1.0), use_dissolve_boundaries=False, verts=list(bm.verts), edges=list(bm.edges))
    return bm


# ---------------------------------------------------------------------------
# Cross-section helpers
# ---------------------------------------------------------------------------

def sym(half):
    """Mirror a half outline [(x>=0, v), ...] (listed from the +v centre line round to the -v centre line) into a full ring."""
    left = [(-x, v) for x, v in reversed(half) if x > 1e-6]
    return list(half) + left


def zring(z, pts, cx=0.0, cy=0.0, k=1.0, ky=None):
    """Ring at height z from 2D points (x, y)."""
    ky = k if ky is None else ky
    return [(cx + x * k, cy + y * ky, z) for x, y in pts]


def yring(y, pts, cx=0.0, cz=0.0, k=1.0, kz=None):
    """Ring at depth y from 2D points (x, z)."""
    kz = k if kz is None else kz
    return [(cx + x * k, y, cz + z * kz) for x, z in pts]


def xring(x, pts, cy=0.0, cz=0.0, k=1.0, kz=None):
    """Ring at side position x from 2D points (y, z)."""
    kz = k if kz is None else kz
    return [(x, cy + y * k, cz + z * kz) for y, z in pts]


def oct(w, d, ch):
    """Chamfered rectangle half-widths w, d (corner cut ch) as 2D points, anticlockwise from +x."""
    return [(w, -d + ch), (w, d - ch), (w - ch, d), (-w + ch, d), (-w, d - ch), (-w, -d + ch), (-w + ch, -d), (w - ch, -d)]


# ---------------------------------------------------------------------------
# Shells with panel breaks and recesses
# ---------------------------------------------------------------------------

def slot(p, n, w=0.035, size=30.0):
    """A panel break: the plane through p with normal n."""
    return ('slot', V(p), V(n).normalized(), w, size)


def box(M, size):
    """A recess: a box (full sizes) placed by M; whatever it overlaps is cut away."""
    return ('box', M, size)


def _cutter(cuts):
    bm = bmesh.new()
    for c in cuts:
        if c[0] == 'slot':
            _, p, n, w, size = c
            q = Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4()
            Mc = Matrix.Translation(p) @ q @ Matrix.Diagonal((size, size, w, 1))
        else:
            _, Mb, sz = c
            Mc = Mb @ Matrix.Diagonal((sz[0], sz[1], sz[2], 1))
        r = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.transform(bm, matrix=Mc, verts=r['verts'])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return _finish('Cutter', bm, ['Black'], None)


def _bool(ob, other, op):
    m = ob.modifiers.new('b', 'BOOLEAN')
    m.operation = op
    m.object = other
    m.solver = 'EXACT'
    m.use_self = True
    try:
        m.material_mode = 'TRANSFER'
    except Exception:
        pass
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = me
    bpy.data.meshes.remove(old)
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=SMOOTH)


def _apply_cuts(ob, core_bm, cuts, depth):
    """Cut slots/recesses `depth` deep into ob: (ob - cutters) + shrunken dark core."""
    slots = [c for c in cuts if c[0] == 'slot']
    boxes = [c for c in cuts if c[0] == 'box']
    if slots:
        cutter = _cutter(slots)
        core = _finish('Core', core_bm, ['Black'], None)
        _bool(ob, cutter, 'DIFFERENCE')
        _bool(ob, core, 'UNION')
        for o in (cutter, core):
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
    else:
        core_bm.free()
    if boxes:
        cutter = _cutter(boxes)
        _bool(ob, cutter, 'DIFFERENCE')
        me = cutter.data
        bpy.data.objects.remove(cutter)
        bpy.data.meshes.remove(me)


def _shrunk(bm, depth):
    """A copy of the piece with every face moved `depth` inwards (each corner solved from its planes, least squares)."""
    c = bm.copy()
    c.normal_update()
    moves = []
    for v in c.verts:
        ns = []
        for f in v.link_faces:
            if f.calc_area() > 1e-6 and all(f.normal.dot(n) < 0.98 for n in ns):
                ns.append(f.normal.copy())
        A = Matrix(((0.04, 0, 0), (0, 0.04, 0), (0, 0, 0.04)))
        b = Vector()
        for n in ns:
            for i in range(3):
                for j in range(3):
                    A[i][j] += n[i] * n[j]
            b -= n * depth
        off = A.inverted() @ b if ns else Vector()
        if off.length > depth * 3:
            off = off.normalized() * depth * 3
        moves.append((v, off))
    for v, off in moves:
        v.co += off
    return c


def shell(part, mat, rings, M=I4, bevel=0.045, segs=1, cuts=(), depth=0.045, caps=True, closed=False, paint=None, name='Shell'):
    """
    A shaped piece through polygon rings (each ring the same number of 3D points).
      cuts:  slot(...) panel breaks and box(...) recesses, in the same space as the rings (before M)
      paint: [(axis, min_dot, material)] repaints faces that face along an axis (stripes, bare tops)
    """
    bm = _loft_bm(rings, I4, caps, closed)
    core = _shrunk(bm, depth) if any(c[0] == 'slot' for c in cuts) else None
    mats = [mat]
    if paint:
        bm.normal_update()
        for ax, md, pm in paint:
            a = V(ax).normalized()
            if pm not in mats:
                mats.append(pm)
            for f in bm.faces:
                if f.normal.dot(a) > md:
                    f.material_index = mats.index(pm)
    _bevel(bm, bevel, segs)
    ob = _finish(name, bm, mats, part)
    if cuts:
        _apply_cuts(ob, core if core is not None else bmesh.new(), list(cuts), depth)
    ob.data.transform(M)
    if M.determinant() < 0:
        ob.data.flip_normals()
    return ob


def plate(part, mat, outline, thick, M=I4, bevel=0.03, segs=1, cuts=(), holes=(), name='Plate'):
    """Flat plate cut to a 2D outline [(x, z)] (may be concave), thickness along local Y, centred on Y = 0."""
    bm = bmesh.new()
    vs = [bm.verts.new((x, -thick / 2, z)) for x, z in outline]
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    bmesh.ops.translate(bm, vec=(0, thick, 0), verts=[g for g in r['geom'] if isinstance(g, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    _bevel(bm, bevel, segs)
    ob = _finish(name, bm, [mat], part)
    cs = list(cuts) + [box(Mx((hx, 0, hz)), (hw, thick * 3, hh)) for hx, hz, hw, hh in holes]
    if cs:
        _apply_cuts(ob, bmesh.new(), cs, 0)
    ob.data.transform(M)
    if M.determinant() < 0:
        ob.data.flip_normals()
    return ob


def blockc(part, mat, size, M=I4, ch=0.0, bevel=0.03, taper=(1.0, 1.0), shift=(0.0, 0.0), cuts=(), name='Block', segs=1):
    """Chamfered box (full sizes), top face tapered/shifted, optional cuts."""
    w, d, h = size[0] / 2, size[1] / 2, size[2] / 2
    c = min(ch, w * 0.9, d * 0.9)
    r0 = zring(-h, oct(w, d, c) if c > 0 else [(w, -d), (w, d), (-w, d), (-w, -d)])
    wt, dt = w * taper[0], d * taper[1]
    ct = min(c, wt * 0.9, dt * 0.9)
    r1 = zring(h, oct(wt, dt, ct) if c > 0 else [(wt, -dt), (wt, dt), (-wt, dt), (-wt, -dt)], shift[0], shift[1])
    return shell(part, mat, [r0, r1], M, bevel=bevel, segs=segs, cuts=cuts, name=name)


# ---------------------------------------------------------------------------
# Small parts
# ---------------------------------------------------------------------------

# Fasteners at the right scale: on a ~20 m, several-hundred-tonne machine the plates are held by
# many small bolts (M30-M36 class, ~5 cm heads at battle scale), painted with the plate they hold.
# They should be barely visible up close and vanish at a distance, never read as studs or domes.
BOLT_R = 0.017      # head radius in model metres (x1.4 in battle = ~5 cm head)
BOLT_PITCH = 0.11   # spacing along a bolted edge


def bolt(part, p, n, r=BOLT_R, mat='Dark'):
    """A low hex bolt head, in the paint of the surface it sits on."""
    lathe(part, mat, p, V(n).normalized(), [(r, -0.008), (r, r * 0.45), (r * 0.75, r * 0.6), (0, r * 0.6)], segs=6, name='Bolt')


def bolts(part, a, b, n=None, normal=(0, 0, 1), r=BOLT_R, mat='Dark', pitch=BOLT_PITCH):
    """A row of bolts from a to b. n=None spaces them every `pitch` metres."""
    A, B = V(a), V(b)
    if n is None or n < (A - B).length / pitch * 0.5:
        n = max(2, int(round((A - B).length / pitch)) + 1)
    for k in range(n):
        bolt(part, A.lerp(B, k / max(1, n - 1)), normal, r, mat)


def bolt_ring(part, c, axis, rad, n=None, r=BOLT_R, mat='Dark', phase=0.0, pitch=BOLT_PITCH):
    """A bolt circle. n=None spaces them every `pitch` metres round the circle."""
    c = V(c); ax = V(axis).normalized()
    if n is None or n < 2 * math.pi * rad / pitch * 0.5:
        n = max(6, int(round(2 * math.pi * rad / pitch)))
    a = ax.orthogonal().normalized(); b = ax.cross(a)
    for k in range(n):
        t = 2 * math.pi * (k + phase) / n
        bolt(part, c + (a * math.cos(t) + b * math.sin(t)) * rad, ax, r, mat)


def drum3(part, centre, axis, r, width, body='Dark', face='Secondary'):
    """
    A heavy rotary joint housing: machined drum, stepped side covers, a low flat
    centre boss (no dome) and a fine bolt circle in the cover's own paint.
    """
    c = V(centre); ax = V(axis).normalized()
    w = width / 2
    lathe(part, body, c, ax, [(0, -w), (r * 0.94, -w), (r, -w + 0.05), (r, w - 0.05), (r * 0.94, w), (0, w)], segs=36, name='Drum')
    for s in (-1, 1):
        o = c + ax * s * w
        lathe(part, face, o, ax * s, [(r * 0.97, -0.02), (r * 0.97, 0.03), (r * 0.9, 0.07), (r * 0.62, 0.07), (r * 0.6, 0.04),
                                       (r * 0.5, 0.04), (r * 0.48, 0.1), (r * 0.36, 0.11), (0, 0.11)], segs=36, name='DrumCover')
        lathe(part, body, o + ax * s * 0.1, ax * s, [(0, 0), (r * 0.26, 0), (r * 0.26, 0.03), (r * 0.22, 0.05), (0, 0.05)], segs=20, name='Boss')
        bolt_ring(part, o + ax * s * 0.07, ax * s, r * 0.76, mat=face)
        bolt_ring(part, o + ax * s * 0.11, ax * s, r * 0.42, mat=face, pitch=0.09)


def rung(part, p, along, out, w=0.3, d=0.1, r=0.016, mat='Metal'):
    """A grab rung / ladder step: a U of bar standing `d` off the surface at p."""
    p = V(p); a = V(along).normalized(); o = V(out).normalized()
    pts = [p - a * w / 2, p - a * w / 2 + o * d, p + a * w / 2 + o * d, p + a * w / 2]
    bm = bmesh.new()
    side = a.cross(o).normalized()
    prev = None
    for q0, q1 in zip(pts, pts[1:]):
        dirv = (q1 - q0).normalized()
        u = side; v = dirv.cross(u).normalized()
        ring0 = [bm.verts.new(q0 + (u * math.cos(t) + v * math.sin(t)) * r) for t in (0, math.pi / 2, math.pi, 3 * math.pi / 2)]
        ring1 = [bm.verts.new(q1 + (u * math.cos(t) + v * math.sin(t)) * r) for t in (0, math.pi / 2, math.pi, 3 * math.pi / 2)]
        for i in range(4):
            bm.faces.new((ring0[i], ring0[(i + 1) % 4], ring1[(i + 1) % 4], ring1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return _finish('Rung', bm, [mat], part)


def ladder(part, a, b, n, along, out, **kw):
    A, B = V(a), V(b)
    for k in range(n):
        rung(part, A.lerp(B, k / max(1, n - 1)), along, out, **kw)


def rail(part, pts, out, d=0.12, r=0.018, mat='Metal', posts=True):
    """A hand rail standing off a surface along pts."""
    o = V(out).normalized() * d
    P = [V(p) + o for p in pts]
    tube(part, mat, P, r, segs=6, name='Rail')
    if posts:
        for p in pts:
            tube(part, mat, [V(p), V(p) + o], r, segs=6, name='Post')


def lifting_eye(part, p, n, k=1.0, mat='Metal'):
    """A welded lifting lug with a hole (ring on a foot)."""
    p = V(p); n = V(n).normalized()
    side = n.orthogonal().normalized()
    lathe(part, mat, p + n * 0.16 * k, side, [(0.07 * k, -0.035 * k), (0.15 * k, -0.035 * k), (0.15 * k, 0.035 * k), (0.07 * k, 0.035 * k)], segs=12, name='Eye')
    armour(part, mat, boxpts((0.3 * k, 0.07 * k, 0.08 * k)), Matrix.Translation(p + n * 0.03 * k) @ Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4() @
           Matrix.Rotation(0, 4, 'Z'), bevel=0, seams=False, groove=None, name='EyeFoot')


def louvres(part, M, w, h, n=6, depth=0.1, mat='Black', frame='Dark', tilt=38.0):
    """Cooling louvres facing local +Y: a dark well with angled slats (sits in a recess or on a face)."""
    armour(part, mat, boxpts((w, 0.02, h)), M @ Mx((0, -depth, 0)), bevel=0, seams=False, groove=None, name='Well')
    for k in range(n):
        z = -h / 2 + h * (k + 0.5) / n
        armour(part, frame, boxpts((w, depth * 1.2, 0.025)), M @ Mx((0, -depth * 0.45, z), (tilt, 0, 0)), bevel=0, seams=False, groove=None, name='Slat')


def light(part, M, w, h, mat='Glow', depth=0.05):
    """A flush light strip facing local +Y."""
    armour(part, 'Black', boxpts((w + 0.05, depth, h + 0.05)), M @ Mx((0, -depth / 2 + 0.005, 0)), bevel=0, seams=False, groove=None, name='LightBezel')
    armour(part, mat, boxpts((w, depth, h)), M @ Mx((0, -depth / 2 + 0.02, 0)), bevel=0, seams=False, groove=None, name='Light')


def band(part, M, w, h, mat='Accent', t=0.012):
    """A painted band lying on a surface (local +Y out of it)."""
    armour(part, mat, boxpts((w, t * 2, h)), M, bevel=0, seams=False, groove=None, name='Band')


def chevrons(part, M, w, h, n=5, t=0.012):
    """Hazard chevrons (Accent on Black) on a surface, local +Y out."""
    armour(part, 'Black', boxpts((w, t * 2, h)), M, bevel=0, seams=False, groove=None, name='HazBand')
    bw = w / (n * 2)
    for k in range(n):
        x = -w / 2 + bw * (2 * k + 0.5)
        sk = h * 0.5
        pts = [(x + dx + (sk if z > 0 else -sk) * 0.5, y, z) for dx in (0, bw) for z in (-h / 2, h / 2) for y in (t * 1.5, 0)]
        pts = [(max(-w / 2, min(w / 2, px)), py, pz) for px, py, pz in pts]
        armour(part, 'Accent', pts, M, bevel=0, seams=False, groove=None, name='Haz')


def text(part, s, M, size=0.4, mat='Accent', t=0.012):
    """Stencilled marking as geometry, lying on a surface: reads left to right along local X, up = local Z, faces local +Y."""
    cu = bpy.data.curves.new('T', 'FONT')
    cu.body = s
    cu.size = size
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.extrude = t
    cu.resolution_u = 3
    tmp = bpy.data.objects.new('T', cu)
    bpy.context.scene.collection.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    # font lies in XY facing +Z: stand it up to face +Y
    me.transform(M @ Matrix.Rotation(math.radians(180), 4, 'Z') @ Matrix.Rotation(math.radians(90), 4, 'X'))
    me.materials.append(bpy.data.materials[mat])
    ob = bpy.data.objects.new('Text', me)
    bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = False
    ml.PARTS.setdefault(part, []).append(ob)
    return ob


def cable(part, pts, r=0.04, mat='Black', clips=True):
    tube(part, mat, pts, r, segs=7, name='Cable')
    if clips:
        for p in pts[1:-1]:
            armour(part, 'Metal', boxpts((r * 3.2, r * 3.2, r * 1.2)), Matrix.Translation(V(p)), bevel=0, seams=False, groove=None, name='Clip')


def face_matrix(p, n, up=(0, 0, 1)):
    """Matrix whose local +Y is n (out of a surface) and local Z as close to `up` as possible, at p."""
    y = V(n).normalized()
    z = V(up) - y * V(up).dot(y)
    if z.length < 1e-4:
        z = Vector((0, 1, 0)) - y * y.y
    z.normalize()
    x = y.cross(z)
    M = Matrix.Identity(4)
    for r in range(3):
        M[r][0], M[r][1], M[r][2] = x[r], y[r], z[r]
    M.translation = V(p)
    return M
