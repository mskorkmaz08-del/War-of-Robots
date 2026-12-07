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
import os as _os
# GAME_EXPORT=1: the in-game model. Bolt heads (a few cm across, invisible at game camera distance)
# are left out and joint drums use fewer sides, which cuts about a third of the triangles.
GAME = _os.environ.get('GAME_EXPORT') == '1'
DRUM_SEGS = 24 if GAME else 36
BOLT_R = 0.017      # head radius in model metres (x1.4 in battle = ~5 cm head)
BOLT_PITCH = 0.11   # spacing along a bolted edge


def bolt(part, p, n, r=BOLT_R, mat='Dark'):
    """A low hex bolt head, in the paint of the surface it sits on."""
    if GAME:
        return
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
    # machined drum: raised bearing bands at each end, a grooved seal belt in the middle
    b = min(0.16, width * 0.14); g = 0.025
    prof = [(0, -w), (r * 0.94, -w), (r, -w + 0.04), (r, -w + b), (r - g, -w + b + 0.02)]
    mids = [-0.12, -0.06, 0.0, 0.06, 0.12] if width > 0.8 else [-0.05, 0.05]
    for z in mids:
        prof += [(r - g, z - 0.018), (r - g * 0.3, z - 0.008), (r - g * 0.3, z + 0.008), (r - g, z + 0.018)]
    prof += [(r - g, w - b - 0.02), (r, w - b), (r, w - 0.04), (r * 0.94, w), (0, w)]
    lathe(part, body, c, ax, prof, segs=DRUM_SEGS, name='Drum')
    for s in (-1, 1):
        o = c + ax * s * w
        lathe(part, face, o, ax * s, [(r * 0.97, -0.02), (r * 0.97, 0.03), (r * 0.9, 0.07), (r * 0.62, 0.07), (r * 0.6, 0.04),
                                       (r * 0.5, 0.04), (r * 0.48, 0.1), (r * 0.36, 0.11), (0, 0.11)], segs=DRUM_SEGS, name='DrumCover')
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


# ---------------------------------------------------------------------------
# Detail pass ("dressing"): what stops a big machine reading as a toy.
# Real armour is never one smooth plate: it is a base hull with bolted appliqué
# plates, split panels, access hatches, latches and small vents on top of it.
# dress() walks the big faces of finished pieces and builds that layer.
# ---------------------------------------------------------------------------
import random


def _face_axes(f):
    n = f.normal.copy()
    # longest edge as the face's main direction
    best = max(f.edges, key=lambda e: e.calc_length())
    u = (best.verts[1].co - best.verts[0].co)
    u = (u - n * u.dot(n)).normalized()
    v = n.cross(u)
    return n, u, v


def _slab_from_face(bm_src_face, margin, height, bevel=0.012):
    """New bmesh: the face shrunk by margin and extruded `height` along its normal (an appliqué plate)."""
    bm = bmesh.new()
    vs = [bm.verts.new(v.co.copy()) for v in bm_src_face.verts]
    try:
        f = bm.faces.new(vs)
    except ValueError:
        bm.free(); return None
    f.normal_update()
    if f.normal.dot(bm_src_face.normal) < 0:
        f.normal_flip()
    r = bmesh.ops.inset_individual(bm, faces=[f], thickness=margin, depth=0.0, use_even_offset=True)
    # keep only the inner face
    junk = [g for g in bm.faces if g is not f]
    bmesh.ops.delete(bm, geom=junk, context='FACES_ONLY')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bm.faces.ensure_lookup_table()
    if len(bm.faces) != 1 or bm.faces[0].calc_area() < 0.02:
        bm.free(); return None
    f = bm.faces[0]
    n = f.normal.copy()
    ex = bmesh.ops.extrude_face_region(bm, geom=[f])
    top = [g for g in ex['geom'] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=n * height, verts=top)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if bevel > 0:
        _bevel(bm, bevel, 1, 20.0)
    return bm


def _cut_half(bm, p, n):
    """Keep the part of bm on the -n side of the plane through p and cap the cut."""
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    r = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=p, plane_no=n, clear_outer=True)
    edges = [e for e in r['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
    if edges:
        try:
            bmesh.ops.holes_fill(bm, edges=edges, sides=0)
        except Exception:
            pass
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))


def dress(ob, part, seed=0, min_area=0.35, mats=('Primary', 'Secondary'), height=(0.035, 0.06), split_area=1.4, greeble=0.45, max_area=1e9, half=False, tile=None):
    """Add appliqué plates, split panels, latches and small vents on the big faces of ob (world space)."""
    rng = random.Random(seed)
    me = ob.data
    bm = bmesh.new(); bm.from_mesh(me)
    bm.transform(ob.matrix_world)
    bm.normal_update()
    out = []
    names = [m.name for m in me.materials]
    for f in list(bm.faces):
        if f.material_index >= len(names) or names[f.material_index] not in mats:
            continue
        a = f.calc_area()
        if a < min_area or a >= max_area or len(f.verts) > 24:
            continue
        mat = names[f.material_index]
        n, u, v = _face_axes(f)
        c = f.calc_center_median()
        if n.z < -0.6 or c.z < 0.25:
            continue  # never on undersides or ground contact faces
        mid = False
        if half:
            # symmetric parts: dress the -x half only (mirrored later); faces on the centre line stay plain-symmetric
            if c.x > 0.05:
                continue
            mid = abs(c.x) <= 0.05
        span = math.sqrt(a)
        margin = max(0.06, min(0.16, span * 0.09))
        h = rng.uniform(*height)
        sb = _slab_from_face(f, margin, h)
        if sb is None:
            continue
        if max((x.co - c).length for x in sb.verts) > 1.2 * max((x.co - c).length for x in f.verts) + h + 0.05:
            sb.free(); continue  # inset overshot on a thin or concave face: no plate rather than a spike
        pieces = [sb]
        if tile and a > tile * tile * 1.5:
            # very large faces (giant machines): a grid of armour plates about `tile` metres across
            pu = [(x.co - c).dot(u) for x in f.verts]; pv = [(x.co - c).dot(v) for x in f.verts]
            nu = max(1, min(10, round((max(pu) - min(pu)) / tile))); nv = max(1, min(10, round((max(pv) - min(pv)) / tile)))
            du = (max(pu) - min(pu)) / nu; dv = (max(pv) - min(pv)) / nv
            gap = 0.04
            pieces = []
            for i in range(nu):
                for j in range(nv):
                    cc = c + u * (min(pu) + (i + 0.5) * du) + v * (min(pv) + (j + 0.5) * dv)
                    cb = sb.copy()
                    if half and mid:
                        # centre-line face: keep only the -x part of every cell; the +x side is its mirror
                        _cut_half(cb, Vector((-0.02, 0, 0)), Vector((1, 0, 0)))
                        if len(cb.faces) < 4:
                            cb.free(); continue
                    if i > 0: _cut_half(cb, c + u * (min(pu) + i * du + gap), -u)
                    if i < nu - 1: _cut_half(cb, c + u * (min(pu) + (i + 1) * du - gap), u)
                    if j > 0: _cut_half(cb, c + v * (min(pv) + j * dv + gap), -v)
                    if j < nv - 1: _cut_half(cb, c + v * (min(pv) + (j + 1) * dv - gap), v)
                    if len(cb.faces) >= 4:
                        pieces.append(cb)
                    else:
                        cb.free()
            sb.free()
        elif a > split_area and not mid:
            # split into two plates with a gap, across the face's main direction
            gap = 0.035
            off = rng.uniform(-0.18, 0.18) * span
            b2 = sb.copy()
            _cut_half(sb, c + u * (off - gap), u)
            _cut_half(b2, c + u * (off + gap), -u)
            pieces = [sb, b2]
        for i, pb in enumerate(pieces):
            pm = mat if rng.random() > 0.22 else ('Secondary' if mat == 'Primary' else 'Primary')
            o = _finish('Applique', pb, [pm], part)
            out.append(o)
        top = c + n * h
        # greeble: a latch pair, a small vent, or a hatch with a grab handle
        if rng.random() < greeble and span > 0.7 and not mid:
            kind = rng.random()
            p0 = top + u * rng.uniform(-0.25, 0.25) * span + v * rng.uniform(-0.2, 0.2) * span
            Mf = face_matrix(p0, n, u)
            if kind < 0.4:
                for d in (-0.16, 0.16):
                    armour(part, 'Dark', boxpts((0.1, 0.05, 0.2), ch=0.02), Mf @ Mx((d, 0.02, 0)), bevel=0.008, seams=False, groove=None, name='Latch')
            elif kind < 0.75:
                armour(part, 'Dark', boxpts((0.46, 0.04, 0.3), ch=0.03), Mf @ Mx((0, 0.015, 0)), bevel=0.008, seams=False, groove=None, name='VentFrame')
                for k in range(5):
                    armour(part, 'Black', boxpts((0.4, 0.03, 0.025)), Mf @ Mx((0, 0.03, -0.11 + k * 0.055), (30, 0, 0)), bevel=0, seams=False, groove=None, name='VentSlat')
            else:
                armour(part, mat, boxpts((0.5, 0.03, 0.4), ch=0.04), Mf @ Mx((0, 0.012, 0)), bevel=0.01, seams=False, groove=None, name='Hatch')
                rung(part, Mf @ Vector((0, 0.03, 0.12)), Mf.to_3x3() @ Vector((1, 0, 0)), n, w=0.2, d=0.06, r=0.012)
    bm.free()
    return out


def dress_part(part, names, seed=1, **kw):
    """Dress every object of `part` whose name starts with one of `names`."""
    obs = [o for o in ml.PARTS.get(part, []) if any(o.name.startswith(n) for n in names)]
    for i, o in enumerate(obs):
        dress(o, part, seed=seed * 1000 + i, **kw)


def dress_mech(ob, part, seed=0, min_area=0.25, max_items=6, half=False, lines=True):
    """Fill big dark (structural) faces with visible mechanics: frame ribs and steel hydraulic lines."""
    rng = random.Random(seed)
    me = ob.data
    names = [m.name for m in me.materials]
    bm = bmesh.new(); bm.from_mesh(me); bm.transform(ob.matrix_world); bm.normal_update()
    faces = [f for f in bm.faces if f.material_index < len(names) and names[f.material_index] in ('Dark',)
             and f.calc_area() >= min_area and len(f.verts) <= 24]
    faces.sort(key=lambda f: -f.calc_area())
    for f in faces[:max_items]:
        n, u, v = _face_axes(f)
        c = f.calc_center_median()
        if n.z < -0.6 or c.z < 0.25:
            continue  # never on undersides or ground contact faces
        if half and c.x > -0.05:
            continue
        pu = [(x.co - c).dot(u) for x in f.verts]; pv = [(x.co - c).dot(v) for x in f.verts]
        u0, u1, v0, v1 = min(pu), max(pu), min(pv), max(pv)
        lu, lv = u1 - u0, v1 - v0
        if lu < 0.4 or lv < 0.3 or f.calc_area() < 0.72 * lu * lv:
            continue
        cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
        base = c + u * cu + v * cv
        # frame ribs across the face
        nr = max(2, min(6, int(lu / 0.45)))
        hgt = rng.uniform(0.06, 0.1)
        for k in range(nr):
            t = (k + 0.5) / nr - 0.5
            Mf = face_matrix(base + u * t * lu * 0.85, n, v)
            armour(part, 'Dark', boxpts((0.07, hgt * 2, lv * 0.8), ch=0.015), Mf, bevel=0.006, seams=False, groove=None, name='Rib')
        # steel hydraulic lines along the face, sitting on the ribs
        nl = rng.choice((1, 2, 2, 3)) if (lines and lu >= 1.2) else 0
        for j in range(nl):
            off = (j - (nl - 1) / 2) * 0.11 + rng.uniform(-0.15, 0.15) * lv
            p0 = base + v * off + n * (hgt + 0.04) - u * lu * 0.42
            p1 = base + v * off + n * (hgt + 0.04) + u * lu * 0.42
            tube(part, 'Metal', [p0, p1], 0.03, segs=7, name='Line')
            # plumbed in: a flange block at each end so no line ends in the air
            for q in (p0, p1):
                armour(part, 'Dark', boxpts((0.12, 0.12, 0.1), ch=0.015), face_matrix(q - n * 0.02, n, v), bevel=0.005, seams=False, groove=None, name='Junction')
        if rng.random() < 0.5 and lv > 0.5:
            Mf = face_matrix(base + u * rng.uniform(-0.3, 0.3) * lu + v * rng.uniform(-0.2, 0.2) * lv, n, v)
            armour(part, 'Secondary', boxpts((0.34, 0.36, 0.26), ch=0.03), Mf, bevel=0.01, seams=False, groove=None, name='Junction')
    bm.free()


def dress_mech_part(part, seed=1, **kw):
    obs = [o for o in ml.PARTS.get(part, []) if o.type == 'MESH' and o.name.split('.')[0] not in ('Rib', 'Line', 'Junction', 'Bolt', 'Applique')]
    for i, o in enumerate(obs):
        dress_mech(o, part, seed=seed * 977 + i, **kw)


DETAIL_NAMES = ('Applique', 'Latch', 'VentFrame', 'VentSlat', 'Hatch', 'Rung', 'Rib', 'Line', 'Junction', 'Bolt')


def _mirror_into(ob, part):
    """Copy ob mirrored across x = 0 (baked into the mesh, normals fixed) into `part`."""
    me = ob.data.copy()
    me.transform(Matrix.Scale(-1, 4, (1, 0, 0)) @ ob.matrix_world)
    me.flip_normals()
    o2 = bpy.data.objects.new(ob.name + '_M', me)
    bpy.context.scene.collection.objects.link(o2)
    ml.PARTS.setdefault(part, []).append(o2)
    return o2


def dress_symmetric(names, seed=3, armour_kw=None, extra=None, mech=True):
    """
    Detail pass that keeps the robot mirror-symmetric: left-side parts are dressed and
    their details are mirrored onto the matching right-side part; centre parts dress
    their -x half and mirror it onto +x. extra = [(names, kw)] for more dress passes.
    """
    armour_kw = armour_kw or {}
    passes = [(names, armour_kw)] + list(extra or [])
    for k, part in enumerate(list(ml.PARTS.keys())):
        if part.startswith('Ram'):
            continue
        sided = part[-1] in 'LR' and (part[:-1] + ('R' if part[-1] == 'L' else 'L')) in ml.PARTS
        if sided and part[-1] == 'R':
            continue
        before = len(ml.PARTS[part])
        for j, (nm, kw) in enumerate(passes):
            dress_part(part, nm, seed=seed + k + 37 * j, half=not sided, **kw)
        if mech:
            for i, o in enumerate(list(ml.PARTS[part][:before])):
                if o.type == 'MESH' and o.name.split('.')[0] not in DETAIL_NAMES:
                    dress_mech(o, part, seed=(seed + k) * 977 + i, half=not sided, lines=not part.startswith(('Foot', 'Knee')))
        new = ml.PARTS[part][before:]
        target = part[:-1] + 'R' if sided else part
        for o in new:
            if not sided:
                xs = [(o.matrix_world @ v.co).x for v in o.data.vertices]
                if xs and max(xs) > 0.02:
                    continue  # sits on the centre line: already symmetric
            _mirror_into(o, target)


def mirror_pairs(keep_own=('Text',)):
    """Make every left part an exact mirror of its right part (objects named in keep_own, e.g. lettering, stay)."""
    for part in list(ml.PARTS):
        if part[-1] != 'L' or (part[:-1] + 'R') not in ml.PARTS:
            continue
        own = []
        for o in ml.PARTS[part]:
            if o.name.split('.')[0] in keep_own:
                own.append(o)
            else:
                bpy.data.objects.remove(o, do_unlink=True)
        ml.PARTS[part] = own
        for o in list(ml.PARTS[part[:-1] + 'R']):
            if o.name.split('.')[0] in keep_own:
                continue
            _mirror_into(o, part)


def symmetrize(names, part=None):
    """Rebuild centre-line pieces (by name) from their -x half so both sides match exactly."""
    parts = [part] if part else list(ml.PARTS)
    for p in parts:
        for o in ml.PARTS[p]:
            if o.type != 'MESH' or o.name.split('.')[0] not in names:
                continue
            me = o.data
            me.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
            bm = bmesh.new(); bm.from_mesh(me)
            bmesh.ops.symmetrize(bm, input=bm.verts[:] + bm.edges[:] + bm.faces[:], direction='-X', dist=1e-4)
            bm.to_mesh(me); bm.free()
            me.set_sharp_from_angle(angle=SMOOTH)
