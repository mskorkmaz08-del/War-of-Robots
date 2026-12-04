"""
Detailed look-development renders of map 4 (cliff harbour) in Blender.
Usage: python render_coast.py out_prefix samples shots [robot.blend ...]
env: PCT (resolution %), ATLAS (foliage atlas png), TREES (max tree count), SUN_EL, SUN_AZ, EXPOSURE, LITE (skip heavy detail)
A fishing town climbing in terraces from its harbour to a church on the cliff top; stone-walled
fields and a farm on the plateau; sea cliffs, beaches and a shallow, wadeable sea (max 4.5 m)
out to a drop-off beyond the battlefield edge; old gun batteries on the headlands.
Morning sun over the sea, sea wind.
"""
import sys, os, math, random, time
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'props'))
import coast as C
import proplib as P
import trees as TR

prefix = sys.argv[1]
SAMPLES = int(sys.argv[2]) if len(sys.argv) > 2 else 24
SHOTS = sys.argv[3].split(',') if len(sys.argv) > 3 else ['aerial']
ROBOTS = sys.argv[4:]
TEX = os.path.join(HERE, '..', '..', 'Assets', 'Textures', 'Pbr')
ATLAS = os.environ.get('ATLAS', '')
MAXT = int(os.environ.get('TREES', '3000'))
LITE = bool(os.environ.get('LITE'))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
T0 = time.time()


def gh(x, z):
    return float(C.ground(np.array(x, float), np.array(z, float)))


def link(o):
    sc.collection.objects.link(o)
    return o


# =========================================================== material helpers
def node_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes['Principled BSDF']


def mixc(N, L, a, b, fac, blend='MIX'):
    m = N.new('ShaderNodeMix')
    m.data_type = 'RGBA'
    m.blend_type = blend
    if isinstance(fac, float):
        m.inputs['Factor'].default_value = fac
    else:
        L.new(fac, m.inputs['Factor'])
    for sock, v in (('A', a), ('B', b)):
        if isinstance(v, tuple):
            m.inputs[sock].default_value = (*v, 1)
        else:
            L.new(v, m.inputs[sock])
    return m.outputs['Result']


def rng_map(N, L, src, f0, f1, t0=0.0, t1=1.0):
    r = N.new('ShaderNodeMapRange')
    r.inputs['From Min'].default_value = f0
    r.inputs['From Max'].default_value = f1
    r.inputs['To Min'].default_value = t0
    r.inputs['To Max'].default_value = t1
    L.new(src, r.inputs['Value'])
    return r.outputs['Result']


def math_op(N, L, op, a, b):
    m = N.new('ShaderNodeMath')
    m.operation = op
    for i, v in enumerate((a, b)):
        if isinstance(v, float):
            m.inputs[i].default_value = v
        else:
            L.new(v, m.inputs[i])
    return m.outputs[0]


def img(name):
    return bpy.data.images.load(os.path.join(TEX, name))


# =========================================================== batching (one mesh per material)
BATCH = {}
_CUBE_V = np.array([(x, y, z) for z in (-.5, .5) for y in (-.5, .5) for x in (-.5, .5)], np.float32)
_CUBE_F = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]


def bput(mat, verts, faces):
    b = BATCH.setdefault(mat.name, {'mat': mat, 'v': [], 'f': [], 'n': 0})
    base = b['n']
    b['v'].append(np.asarray(verts, np.float32))
    b['f'].extend(tuple(base + i for i in f) for f in faces)
    b['n'] += len(verts)


def _xf(loc, rot, size):
    R = np.array(Euler(rot).to_matrix())
    return lambda v: (v * np.asarray(size, np.float32)) @ R.T + np.asarray(loc, np.float32)


def cube(loc, size, mat, rot=(0, 0, 0)):
    bput(mat, _xf(loc, rot, size)(_CUBE_V), _CUBE_F)


def cyl(mat, p, q, r, sides=8, r2=None, caps=True):
    p, q = np.asarray(p, np.float32), np.asarray(q, np.float32)
    d = q - p
    Ln = np.linalg.norm(d)
    z = d / max(Ln, 1e-6)
    up = np.array([0, 0, 1.0]) if abs(z[2]) < 0.9 else np.array([1.0, 0, 0])
    x = np.cross(z, up); x /= np.linalg.norm(x)
    y = np.cross(z, x)
    a = np.arange(sides) * 2 * np.pi / sides
    ring = np.cos(a)[:, None] * x + np.sin(a)[:, None] * y
    v = np.concatenate([p + ring * r, q + ring * (r if r2 is None else r2)])
    f = [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]
    if caps:
        f += [tuple(range(sides))[::-1], tuple(range(sides, 2 * sides))]
    bput(mat, v, f)


_ICO = {}


def blob(mat, centre, radii, seed, sub=2, amp=0.4, flat=None):
    if sub not in _ICO:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
        _ICO[sub] = (np.array([v.co[:] for v in bm.verts], np.float32), [tuple(v.index for v in f.verts) for f in bm.faces])
        bm.free()
    V, Fc = _ICO[sub]
    off = np.array([seed * 3.1, seed * 1.7, seed * 2.3])
    k = np.array([1 + amp * noise.noise(Vector(v * 1.8 + off)) + amp * 0.5 * noise.noise(Vector(v * 4.3 + off)) for v in V], np.float32)
    P_ = V * np.asarray(radii, np.float32) * k[:, None]
    if flat is not None:
        P_[:, 2] = np.maximum(P_[:, 2], -radii[2] * flat)
    bput(mat, P_ + np.asarray(centre, np.float32), Fc)


def prof_solid(mat, prof, w, T):
    """Extrude a side profile (x, z) across y; T maps local points to world."""
    V = []
    for (x, z) in prof:
        V.append((x, -w / 2, z))
        V.append((x, w / 2, z))
    n = len(prof)
    faces = [(2 * i, 2 * ((i + 1) % n), 2 * ((i + 1) % n) + 1, 2 * i + 1) for i in range(n)]
    faces.append(tuple(2 * i for i in range(n))[::-1])
    faces.append(tuple(2 * i + 1 for i in range(n)))
    bput(mat, T(np.array(V, np.float32)), faces)


def flush_batches():
    for name, b in BATCH.items():
        V = np.concatenate(b['v'])
        me = bpy.data.meshes.new('batch_' + name)
        me.vertices.add(len(V))
        me.vertices.foreach_set('co', V.ravel())
        lens = np.array([len(f) for f in b['f']], np.int32)
        me.loops.add(int(lens.sum()))
        me.loops.foreach_set('vertex_index', np.concatenate([np.array(f, np.int32) for f in b['f']]))
        me.polygons.add(len(lens))
        me.polygons.foreach_set('loop_start', np.concatenate([[0], np.cumsum(lens)[:-1]]).astype(np.int32))
        me.polygons.foreach_set('loop_total', lens)
        me.update(calc_edges=True)
        me.set_sharp_from_angle(angle=math.radians(40))     # boxes keep crisp edges (and no snow creeping down walls), cylinders stay smooth
        me.materials.append(b['mat'])
        link(bpy.data.objects.new('batch_' + name, me))
    BATCH.clear()




# =========================================================== materials
def _uv_wall(N, L):
    """Planar coordinates that run along any axis-aligned wall: u = x + y, v = z (rows stay horizontal)."""
    tc = N.new('ShaderNodeTexCoord')
    sp = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Object'], sp.inputs[0])
    cb = N.new('ShaderNodeCombineXYZ')
    L.new(math_op(N, L, 'ADD', sp.outputs['X'], sp.outputs['Y']), cb.inputs['X'])
    L.new(sp.outputs['Z'], cb.inputs['Y'])
    return tc, sp, cb.outputs['Vector']


def _weather(N, L, c, tc, sp, streak=True, lichen=0.0, damp=True, salt=0.0):
    """Shared weathering: rain streaks under edges, lichen on up-facing surfaces, damp at the foot, salt bloom."""
    geo = N.new('ShaderNodeNewGeometry')
    sepn = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Normal'], sepn.inputs[0])
    if streak:
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (1.4, 1.4, 0.07)
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        st = N.new('ShaderNodeTexNoise')
        st.inputs['Scale'].default_value = 1.0
        st.inputs['Detail'].default_value = 6
        L.new(mp.outputs['Vector'], st.inputs['Vector'])
        c = mixc(N, L, c, (0.16, 0.15, 0.13), rng_map(N, L, st.outputs['Fac'], 0.5, 0.78, 0.0, 0.55), 'MULTIPLY')
    big = N.new('ShaderNodeTexNoise')
    big.inputs['Scale'].default_value = 0.25
    big.inputs['Detail'].default_value = 5
    L.new(tc.outputs['Object'], big.inputs['Vector'])
    c = mixc(N, L, c, (0.55, 0.52, 0.48), rng_map(N, L, big.outputs['Fac'], 0.35, 0.65, 0.0, 0.35), 'MULTIPLY')
    if lichen > 0:
        ln = N.new('ShaderNodeTexNoise')
        ln.inputs['Scale'].default_value = 3.0
        ln.inputs['Detail'].default_value = 10
        ln.inputs['Roughness'].default_value = 0.7
        L.new(tc.outputs['Object'], ln.inputs['Vector'])
        up = rng_map(N, L, sepn.outputs['Z'], 0.2, 0.8, 0.25, 1.0)
        amt = math_op(N, L, 'MULTIPLY', rng_map(N, L, ln.outputs['Fac'], 0.52, 0.62), up)
        amt = math_op(N, L, 'MULTIPLY', amt, lichen)
        lc = mixc(N, L, (0.55, 0.5, 0.22), (0.62, 0.36, 0.08), rng_map(N, L, big.outputs['Fac'], 0.4, 0.6))     # yellow and orange sea lichen
        c = mixc(N, L, c, lc, amt)
    if damp:
        dn = N.new('ShaderNodeTexNoise')
        dn.inputs['Scale'].default_value = 0.8
        L.new(tc.outputs['Object'], dn.inputs['Vector'])
        foot = math_op(N, L, 'ADD', sp.outputs['Z'], rng_map(N, L, dn.outputs['Fac'], 0.3, 0.7, -0.3, 0.3))
        c = mixc(N, L, c, (0.45, 0.45, 0.42), rng_map(N, L, foot, 0.2, -0.6, 0.0, 0.0), 'MULTIPLY')
    if salt > 0:
        sn = N.new('ShaderNodeTexNoise')
        sn.inputs['Scale'].default_value = 1.6
        sn.inputs['Detail'].default_value = 8
        L.new(tc.outputs['Object'], sn.inputs['Vector'])
        c = mixc(N, L, c, (0.82, 0.8, 0.74), math_op(N, L, 'MULTIPLY', rng_map(N, L, sn.outputs['Fac'], 0.55, 0.7), salt))
    return c


def wmat(name, col, rough=0.75, metal=0.0, streak=True, lichen=0.0, salt=0.0, var=0.5, bumpst=0.25):
    """Painted / weathered surface: paint colour varied by noise, grime streaks, lichen, salt."""
    m, N, L, b = node_mat(name)
    # what the game's map exporter (export_map.py) turns this material into; mirror-like
    # glass is roughened there (a mirror of the game's sky photo reads as see-through)
    m['game'] = dict(kind='plain', col=list(col), rough=max(rough, 0.4), metal=metal, moss=lichen)
    tc, sp, _uv = _uv_wall(N, L)
    wn = N.new('ShaderNodeTexNoise')
    wn.inputs['Scale'].default_value = 1.1
    wn.inputs['Detail'].default_value = 8
    L.new(tc.outputs['Object'], wn.inputs['Vector'])
    c = mixc(N, L, col, tuple(v * (1 - 0.45 * var) for v in col), wn.outputs['Fac'])
    c = _weather(N, L, c, tc, sp, streak=streak, lichen=lichen, damp=False, salt=salt)
    L.new(c, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = bumpst
    bump.inputs['Distance'].default_value = 0.02
    L.new(wn.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def tex_box(N, L, tc, name, scale):
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1 / scale,) * 3
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    t = N.new('ShaderNodeTexImage')
    t.image = img(name)
    t.projection = 'BOX'
    t.projection_blend = 0.3
    L.new(mp.outputs['Vector'], t.inputs['Vector'])
    return t.outputs['Color']


def render_mat(name, col, lichen=0.15):
    """Lime-rendered wall (painted): the plaster texture tinted, grime streaks, damp foot."""
    m, N, L, b = node_mat(name)
    m['game'] = dict(kind='plain', col=[v * 0.78 for v in col], rough=0.88, metal=0.0, moss=lichen)
    tc, sp, uv = _uv_wall(N, L)
    t = tex_box(N, L, tc, 'wall_albedo.jpg', 3.0)
    c = mixc(N, L, t, col, 1.0, 'MULTIPLY')
    c = mixc(N, L, c, col, 0.45)
    c = _weather(N, L, c, tc, sp, streak=True, lichen=lichen, damp=True)
    L.new(c, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.88
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.2
    L.new(t, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def stone_mat(name, c1, c2, bw=0.7, bh=0.32, mortar=(0.32, 0.31, 0.28), msize=0.025, lichen=0.35, rough=0.85, salt=0.0, wet=False, sq=0.0, irregular=0.0):
    """Coursed granite / slate masonry: brick pattern with per-stone colour, rough faces, mortar joints."""
    m, N, L, b = node_mat(name)
    m['game'] = dict(kind='plain', col=[(a * 0.6 + b * 0.4) for a, b in zip(c1, c2)], rough=rough, metal=0.0, moss=lichen)
    tc, sp, uv = _uv_wall(N, L)
    br = N.new('ShaderNodeTexBrick')
    br.offset = 0.5
    br.squash = 1.0 + sq
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Brick Width'].default_value = bw
    br.inputs['Row Height'].default_value = bh
    br.inputs['Mortar Size'].default_value = msize
    br.inputs['Mortar Smooth'].default_value = 0.3
    br.inputs['Bias'].default_value = 0.0
    br.inputs['Color1'].default_value = (*c1, 1)
    br.inputs['Color2'].default_value = (*c2, 1)
    br.inputs['Mortar'].default_value = (*mortar, 1)
    if irregular:
        dn = N.new('ShaderNodeTexNoise')
        dn.inputs['Scale'].default_value = 3.0
        dn.inputs['Detail'].default_value = 3
        L.new(uv, dn.inputs['Vector'])
        dv = N.new('ShaderNodeVectorMath')
        dv.operation = 'MULTIPLY_ADD'
        L.new(dn.outputs['Color'], dv.inputs[0])
        dv.inputs[1].default_value = (irregular, irregular * 0.6, 0.0)
        L.new(uv, dv.inputs[2])
        uv = dv.outputs[0]
    L.new(uv, br.inputs['Vector'])
    rk = tex_box(N, L, tc, 'terrain_rock_albedo.jpg', 2.5)
    c = mixc(N, L, br.outputs['Color'], rk, 0.35, 'OVERLAY')
    c = _weather(N, L, c, tc, sp, streak=True, lichen=lichen, damp=True, salt=salt)
    if wet:   # tide line: dark wet stone and green weed below +1 m
        dn = N.new('ShaderNodeTexNoise')
        dn.inputs['Scale'].default_value = 1.2
        L.new(tc.outputs['Object'], dn.inputs['Vector'])
        zz = math_op(N, L, 'ADD', sp.outputs['Z'], rng_map(N, L, dn.outputs['Fac'], 0.3, 0.7, -0.4, 0.4))
        c = mixc(N, L, c, (0.3, 0.3, 0.27), rng_map(N, L, zz, 1.6, 0.9), 'MULTIPLY')
        c = mixc(N, L, c, (0.08, 0.11, 0.04), rng_map(N, L, zz, 0.7, 0.1, 0.0, 0.85))
    L.new(c, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.6
    bump.inputs['Distance'].default_value = 0.05
    L.new(br.outputs['Fac'], bump.inputs['Height'])
    bump.invert = True
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def slate_mat(name, col=(0.11, 0.12, 0.135), terracotta=False):
    """Roof: overlapping courses (rows stay level along the ridge), per-slate tone, moss and lichen."""
    m, N, L, b = node_mat(name)
    m['game'] = dict(kind='plain', col=list(col), rough=0.7, metal=0.0, moss=0.3)
    tc, sp, uv = _uv_wall(N, L)
    br = N.new('ShaderNodeTexBrick')
    br.offset = 0.5
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Brick Width'].default_value = 0.3 if terracotta else 0.35
    br.inputs['Row Height'].default_value = 0.2 if terracotta else 0.16
    br.inputs['Mortar Size'].default_value = 0.012
    br.inputs['Bias'].default_value = 0.0
    c2 = tuple(v * 0.7 for v in col)
    br.inputs['Color1'].default_value = (*col, 1)
    br.inputs['Color2'].default_value = (*c2, 1)
    br.inputs['Mortar'].default_value = (col[0] * 0.3, col[1] * 0.3, col[2] * 0.3, 1)
    L.new(uv, br.inputs['Vector'])
    c = _weather(N, L, br.outputs['Color'], tc, sp, streak=False, lichen=0.6 if not terracotta else 0.45, damp=False)
    L.new(c, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.55 if not terracotta else 0.8
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.5
    bump.invert = True
    L.new(br.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


WALLC = [(0.86, 0.84, 0.78), (0.9, 0.88, 0.82), (0.82, 0.76, 0.62), (0.62, 0.72, 0.76), (0.78, 0.66, 0.5), (0.7, 0.76, 0.66), (0.88, 0.8, 0.74), (0.84, 0.84, 0.84)]
RENDER = [render_mat('render%d' % k, c) for k, c in enumerate(WALLC)]
GRANITE = stone_mat('granite', (0.42, 0.41, 0.38), (0.3, 0.29, 0.27), lichen=0.4, irregular=0.04)
GRANITE_W = stone_mat('granite_wet', (0.44, 0.42, 0.38), (0.3, 0.29, 0.26), bw=1.1, bh=0.5, lichen=0.2, wet=True, salt=0.15)
FIELDST = stone_mat('fieldstone', (0.36, 0.34, 0.3), (0.2, 0.19, 0.17), bw=0.5, bh=0.24, msize=0.06, mortar=(0.05, 0.05, 0.04), lichen=0.7, irregular=0.12)
CHURCHST = stone_mat('churchstone', (0.5, 0.48, 0.43), (0.38, 0.36, 0.33), bw=0.8, bh=0.38, lichen=0.35)
SLATE = slate_mat('slate')
SLATE2 = slate_mat('slate2', (0.14, 0.14, 0.15))
TERRA = slate_mat('terracotta', (0.42, 0.14, 0.07), terracotta=True)
TERRA2 = slate_mat('terracotta2', (0.36, 0.17, 0.1), terracotta=True)
ROOFS = [SLATE, SLATE, SLATE2, TERRA, TERRA2]
WHITE = wmat('whitepaint', (0.82, 0.82, 0.8), 0.5, streak=True)
DARK = wmat('dark', (0.015, 0.015, 0.015), 0.5, streak=False)
GLASS = wmat('glass', (0.02, 0.025, 0.03), 0.06, streak=False, var=0.2, bumpst=0.0)
STEEL = wmat('steel', (0.16, 0.16, 0.16), 0.5, metal=0.7)
GALV = wmat('galv', (0.36, 0.36, 0.35), 0.45, metal=0.8, salt=0.2)
RUSTM = wmat('rust', (0.26, 0.11, 0.05), 0.7, metal=0.3, var=0.7)
CONC = wmat('conc', (0.3, 0.29, 0.27), 0.88, lichen=0.35, salt=0.1)
TIN = wmat('tin', (0.27, 0.27, 0.26), 0.45, metal=0.6, salt=0.15)
WOOD = wmat('wood', (0.26, 0.17, 0.1), 0.8, var=0.6)
WOODG = wmat('woodgrey', (0.32, 0.3, 0.27), 0.85, var=0.6, lichen=0.2)
TYRE = wmat('tyre', (0.025, 0.025, 0.025), 0.85, streak=False)
ROPE = wmat('rope', (0.5, 0.42, 0.28), 0.9, streak=False)
STRAW = wmat('straw', (0.55, 0.44, 0.22), 0.9, streak=False, var=0.6)
BALEW = wmat('balewrap', (0.02, 0.025, 0.02), 0.35, streak=False)
RED = wmat('red', (0.45, 0.05, 0.03), 0.45, metal=0.1, salt=0.15)
ORANGE = wmat('orange', (0.8, 0.25, 0.02), 0.5, streak=False)
YELLOW = wmat('yellow', (0.7, 0.5, 0.05), 0.5, salt=0.1)
GREENP = wmat('greenp', (0.06, 0.2, 0.12), 0.5, salt=0.15)
BLUEP = wmat('bluep', (0.04, 0.12, 0.3), 0.5, salt=0.15)
NAVY = wmat('navy', (0.02, 0.04, 0.1), 0.5, salt=0.1)
CREAM = wmat('cream', (0.8, 0.74, 0.6), 0.6, salt=0.1)
ANTIF = wmat('antifoul', (0.35, 0.06, 0.04), 0.8, streak=False)
NETM = wmat('net', (0.12, 0.25, 0.18), 0.9, streak=False, var=0.7)
NETO = wmat('netorange', (0.6, 0.22, 0.05), 0.9, streak=False, var=0.7)
DOORC = [wmat('door%d' % k, c, 0.5, streak=False) for k, c in enumerate(((0.05, 0.12, 0.25), (0.35, 0.05, 0.04), (0.08, 0.22, 0.14), (0.02, 0.02, 0.02), (0.55, 0.42, 0.1), (0.2, 0.32, 0.4)))]
BOATC = [RED, BLUEP, GREENP, NAVY, WHITE, CREAM, YELLOW]
SEAWEED = wmat('seaweed', (0.08, 0.07, 0.02), 0.4, streak=False, var=0.6)
LAMPG = bpy.data.materials.new('lamp_glow')
LAMPG.use_nodes = True
_bl = LAMPG.node_tree.nodes['Principled BSDF']
_bl.inputs['Base Color'].default_value = (1, 0.85, 0.6, 1)
_bl.inputs['Emission Color'].default_value = (1, 0.75, 0.45, 1)
_bl.inputs['Emission Strength'].default_value = 3.0


def leafy(name, col):
    return wmat(name, col, 0.7, streak=False, var=0.6)


# =========================================================== terrain
t0 = time.time()
STEP = 2.0
xs = np.arange(-C.HALF - 200, C.HALF + 200 + 0.1, STEP)
X, Z = np.meshgrid(xs, xs)
H = C.ground(X, Z)
n = len(xs)
gz, gx = np.gradient(H, STEP)
slope = np.hypot(gx, gz)
D = C.coast_x(Z) - X                       # + inland, - at sea
A = np.abs(Z)
TW = 1 - C.smooth(C.town_half(X) - 18, C.town_half(X) + 22, A)      # town footprint
TW = TW * (X > -112)
VZ = C.village_t(Z)                     # town ends at the cliff-top square


def poly_dist(P_):
    return C._poly_dist(X, Z, np.asarray(P_, float)[:, :2])


paved = np.zeros_like(H)
track = np.zeros_like(H)
RW = {'coast': 6.5, 'terrace': 9.0, 'quay': 14.0, 'ramp': 9.0, 'cliff': 7.0, 'farm': 4.0}
for name, p in C.roads():
    d = poly_dist(p)
    w = RW[name]
    if name == 'farm':
        track = np.maximum(track, 1 - C.smooth(w * 0.4, w * 0.75, d))
    else:
        paved = np.maximum(paved, 1 - C.smooth(w * 0.45, w * 0.6, d))
cobble = TW * (D > 0) * (H > 1.5) * (X < 135)
cobble = np.maximum(cobble, ((np.abs(X - C.CHURCH[0] - 15) < 10) & (A < 23)).astype(float))
# hillside village: promenade, a lane along each terrace in front of the houses, the public stair
band = lambda d0, d1: C.smooth(d0 - 0.5, d0 + 0.5, D) * (1 - C.smooth(d1 - 0.5, d1 + 0.5, D))
lanes = band(C.SEAWALL - 0.2, 23.0) + band(37.5, 42.0)
for dw_ in C.hill_levels():
    lanes = lanes + band(dw_ + 1.0, dw_ + 4.0)
lanes = np.maximum(np.clip(lanes, 0, 1), (1 - C.smooth(2.5, 3.5, np.abs(A - C.STAIRS_Z))) * band(C.SEAWALL, C.HILL_D0 + C.HILL_RUN - 4))
cobble = np.maximum(cobble, VZ * lanes)
# worn tracks: field gateways and the routes across the plateau
for P_ in ([(-70, -480), (-260, -430), (-400, -340), (-460, -220), (-440, -80), (-390, 0)], [(-15, -470), (-70, -380), (-90, -250), (-60, -150)]):
    PP = np.array(P_ + [(x, -z) for x, z in P_[::-1]][1:], float)
    track = np.maximum(track, (1 - C.smooth(1.5, 3.5, poly_dist(PP))) * (0.5 + 0.5 * C.noise(X, Z, 0.05, 2.7)))
rock = np.clip((slope - 0.7) / 0.5, 0, 1)
rock = np.maximum(rock, (D > -60) * (D < 10) * np.clip((C.noise(X, Z, 0.02, 4.4) - 0.15) / 0.2, 0, 1) * (H < 0.8))   # rock shelf at the cliff foot
sand = (1 - C.smooth(2.5, 7.0, H)) * (1 - TW * (X < 131)) * (1 - VZ * C.smooth(C.SEAWALL - 1.0, C.SEAWALL + 0.5, D))
shingle = np.clip((C.noise(X, Z, 0.03, 6.6) - 0.25) / 0.15, 0, 1) * C.smooth(12, 24, D) * sand   # pebble banks at the cliff foot
# field patchwork: one crop per walled field
XL = np.array([-560.0, -470.0, -360.0, -250.0, -120.0])
ZL = np.array([-420.0, -350.0, -250.0, -150.0, -60.0, 60.0, 150.0, 250.0, 350.0, 420.0])
cid = np.searchsorted(XL, X + 6 * C.noise(X, Z, 0.02, 1.1)) * 13 + np.searchsorted(ZL, np.abs(Z) * np.sign(Z) + 6 * C.noise(X, Z, 0.02, 2.2))
CROPS = np.array([0.0, 0.0, 0.25, 0.25, 0.5, 0.75, 1.0, 0.25])
crop = CROPS[((np.sin(cid * 12.9898) * 43758.5453) % 1.0 * len(CROPS)).astype(int)]
crop = np.where((np.abs(Z) < 60) | (X > -125), 0.25 - 0.25 * (C.noise(X, Z, 0.01, 3.9) > 0.2), crop)   # rough grazing east of the road
# cliff faces: broken into buttresses, gullies and ledges (render mesh only)
crag = rock * (D > 1.0) * (1 - TW) * (1 - VZ * (D < C.shelf_w(Z) - 2)) * (2.6 * C.noise(X, Z, 0.07, 8.8, 3) + 1.0 * C.noise(X, Z, 0.25, 9.4, 2))
co = np.stack([X.ravel(), Z.ravel(), (H - paved * 0.08 + crag).ravel()], 1).astype(np.float32)
i = np.arange(n - 1)
a = (i[None, :] + i[:, None] * n).ravel()
quads = np.stack([a, a + 1, a + n + 1, a + n], 1).astype(np.int32)
me = bpy.data.meshes.new('ground')
me.vertices.add(n * n)
me.vertices.foreach_set('co', co.ravel())
me.loops.add(quads.size)
me.loops.foreach_set('vertex_index', quads.ravel())
me.polygons.add(len(quads))
me.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype=np.int32))
me.polygons.foreach_set('loop_total', np.full(len(quads), 4, dtype=np.int32))
me.update(calc_edges=True)
me.polygons.foreach_set('use_smooth', np.ones(len(quads), dtype=bool))
at = me.color_attributes.new('Mask', 'FLOAT_COLOR', 'POINT')
at.data.foreach_set('color', np.stack([paved.ravel(), rock.ravel(), sand.ravel(), cobble.ravel()], 1).astype(np.float32).ravel())
at2 = me.color_attributes.new('Mask2', 'FLOAT_COLOR', 'POINT')
at2.data.foreach_set('color', np.stack([crop.ravel(), track.ravel(), shingle.ravel(), np.ones(n * n)], 1).astype(np.float32).ravel())
g = link(bpy.data.objects.new('ground', me))


def terrain_mat():
    m, N, L, b = node_mat('terrain')
    tc = N.new('ShaderNodeTexCoord')
    sp = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Object'], sp.inputs[0])

    def tex(name, scale):
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (1 / scale,) * 3
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        t = N.new('ShaderNodeTexImage')
        t.image = img(name)
        L.new(mp.outputs['Vector'], t.inputs['Vector'])
        return t, mp
    sandt, _ = tex('terrain_sand_albedo.jpg', 5)
    dirtt, _ = tex('terrain_dirt_albedo.jpg', 6)
    asph, _ = tex('terrain_asphalt_albedo.jpg', 6)
    rubt, _ = tex('terrain_rubble_albedo.jpg', 4)
    cliff = N.new('ShaderNodeTexImage')
    cliff.image = img('terrain_cliff_albedo.jpg')
    cliff.projection = 'BOX'
    cliff.projection_blend = 0.35
    mpc = N.new('ShaderNodeMapping')
    mpc.inputs['Scale'].default_value = (1 / 9.0, 1 / 9.0, 1 / 5.0)          # strata stretched along the cliff
    L.new(tc.outputs['Object'], mpc.inputs['Vector'])
    L.new(mpc.outputs['Vector'], cliff.inputs['Vector'])
    mk = N.new('ShaderNodeVertexColor')
    mk.layer_name = 'Mask'
    s1 = N.new('ShaderNodeSeparateColor')
    L.new(mk.outputs['Color'], s1.inputs[0])
    mk2 = N.new('ShaderNodeVertexColor')
    mk2.layer_name = 'Mask2'
    s2 = N.new('ShaderNodeSeparateColor')
    L.new(mk2.outputs['Color'], s2.inputs[0])
    nz = N.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 0.03
    nz.inputs['Detail'].default_value = 8
    L.new(tc.outputs['Object'], nz.inputs['Vector'])
    fine = N.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value = 0.8
    fine.inputs['Detail'].default_value = 8
    L.new(tc.outputs['Object'], fine.inputs['Vector'])
    # grass: crop colour per field, dirt showing through, sea-wind brown patches
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'CONSTANT'
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (0.045, 0.1, 0.018, 1)     # lush pasture
    els[1].position, els[1].color = 0.2, (0.07, 0.11, 0.025, 1)      # grazed pasture
    for pos, cc in ((0.45, (0.13, 0.13, 0.04)), (0.7, (0.3, 0.22, 0.07)), (0.95, (0.09, 0.055, 0.03))):   # hay meadow, stubble, ploughed
        e = els.new(pos)
        e.color = (*cc, 1)
    L.new(s2.outputs['Red'], ramp.inputs['Fac'])
    gcol = mixc(N, L, ramp.outputs['Color'], dirtt.outputs['Color'], rng_map(N, L, s2.outputs['Red'], 0.9, 1.0, 0.15, 0.75))
    gcol = mixc(N, L, gcol, (0.55, 0.5, 0.35), rng_map(N, L, nz.outputs['Fac'], 0.35, 0.65, 0.0, 0.35), 'OVERLAY')
    # stripes: mowing / plough lines along each field
    wv = N.new('ShaderNodeTexWave')
    wv.inputs['Scale'].default_value = 0.35
    wv.inputs['Distortion'].default_value = 0.5
    wv.bands_direction = 'Y'
    L.new(tc.outputs['Object'], wv.inputs['Vector'])
    gcol = mixc(N, L, gcol, (0.7, 0.7, 0.7), math_op(N, L, 'MULTIPLY', rng_map(N, L, wv.outputs['Fac'], 0.3, 0.7), rng_map(N, L, s2.outputs['Red'], 0.3, 0.6, 0.12, 0.3)), 'MULTIPLY')
    c = mixc(N, L, gcol, mixc(N, L, dirtt.outputs['Color'], (0.3, 0.25, 0.17), 0.3), math_op(N, L, 'MULTIPLY', s2.outputs['Green'], rng_map(N, L, fine.outputs['Fac'], 0.35, 0.6, 0.5, 1.0)))
    # sand and shingle on the beaches; wet sand darker near the waterline; sea bed greener with depth
    sc_ = mixc(N, L, sandt.outputs['Color'], (0.5, 0.42, 0.3), 0.45)
    sh = mixc(N, L, rubt.outputs['Color'], (0.45, 0.44, 0.42), 0.5)
    sc_ = mixc(N, L, sc_, sh, s2.outputs['Blue'])
    sc_ = mixc(N, L, sc_, (0.72, 0.68, 0.6), rng_map(N, L, sp.outputs['Z'], 0.8, 0.1), 'MULTIPLY')
    weed = N.new('ShaderNodeTexNoise')
    weed.inputs['Scale'].default_value = 0.09
    weed.inputs['Detail'].default_value = 6
    L.new(tc.outputs['Object'], weed.inputs['Vector'])
    sc_ = mixc(N, L, sc_, (0.08, 0.1, 0.04), math_op(N, L, 'MULTIPLY', rng_map(N, L, weed.outputs['Fac'], 0.55, 0.65), rng_map(N, L, sp.outputs['Z'], -0.5, -2.0)))
    c = mixc(N, L, c, sc_, s1.outputs['Blue'])
    # cliff rock: layered slate with lichen bands near the top, wet and weedy at the foot
    rk = mixc(N, L, cliff.outputs['Color'], (0.2, 0.19, 0.17), 0.45)
    rk = mixc(N, L, rk, (0.62, 0.55, 0.3), math_op(N, L, 'MULTIPLY', rng_map(N, L, fine.outputs['Fac'], 0.55, 0.62), rng_map(N, L, sp.outputs['Z'], 8, 25, 0.0, 0.6)))
    rk = mixc(N, L, rk, (0.35, 0.33, 0.3), rng_map(N, L, sp.outputs['Z'], 3.0, 1.0), 'MULTIPLY')
    rk = mixc(N, L, rk, (0.06, 0.08, 0.03), rng_map(N, L, sp.outputs['Z'], 0.9, 0.0, 0.0, 0.8))
    c = mixc(N, L, c, rk, rng_map(N, L, math_op(N, L, 'ADD', s1.outputs['Green'], rng_map(N, L, nz.outputs['Fac'], 0.4, 0.6, -0.2, 0.2)), 0.35, 0.65))
    # roads: asphalt lanes; the town: granite setts
    rd = mixc(N, L, asph.outputs['Color'], (0.1, 0.1, 0.1), 0.65)
    c = mixc(N, L, c, rd, rng_map(N, L, s1.outputs['Red'], 0.3, 0.8))
    br = N.new('ShaderNodeTexBrick')
    br.offset = 0.5
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Brick Width'].default_value = 0.22
    br.inputs['Row Height'].default_value = 0.13
    br.inputs['Mortar Size'].default_value = 0.012
    br.inputs['Color1'].default_value = (0.36, 0.35, 0.33, 1)
    br.inputs['Color2'].default_value = (0.24, 0.23, 0.22, 1)
    br.inputs['Mortar'].default_value = (0.1, 0.1, 0.09, 1)
    L.new(tc.outputs['Object'], br.inputs['Vector'])
    st = mixc(N, L, br.outputs['Color'], asph.outputs['Color'], 0.25, 'OVERLAY')
    c = mixc(N, L, c, st, math_op(N, L, 'MULTIPLY', mk.outputs['Alpha'], rng_map(N, L, s1.outputs['Green'], 0.6, 0.3)))
    L.new(c, b.inputs['Base Color'])
    if os.environ.get('TERRDBG'):
        L.new(mk.outputs['Color'], b.inputs['Base Color'])
    wet = rng_map(N, L, sp.outputs['Z'], 0.7, 0.1)
    L.new(rng_map(N, L, wet, 0.0, 1.0, 0.85, 0.25), b.inputs['Roughness'])
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.4
    hh = math_op(N, L, 'ADD', fine.outputs['Fac'], math_op(N, L, 'MULTIPLY', br.outputs['Fac'], math_op(N, L, 'MULTIPLY', mk.outputs['Alpha'], -0.6)))
    rip = N.new('ShaderNodeTexWave')                      # wind and wave ripples on the sand
    rip.inputs['Scale'].default_value = 1.6
    rip.inputs['Distortion'].default_value = 4.0
    rip.inputs['Detail'].default_value = 3
    rip.bands_direction = 'X'
    L.new(tc.outputs['Object'], rip.inputs['Vector'])
    hh = math_op(N, L, 'ADD', hh, math_op(N, L, 'MULTIPLY', rip.outputs['Fac'], math_op(N, L, 'MULTIPLY', s1.outputs['Blue'], 0.8)))
    L.new(hh, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


TERRM = terrain_mat()
g.data.materials.append(TERRM)

# far land and sea floor out to the horizon (scenery only, out of bounds): the plateau rolls on inland into hills
fx = np.concatenate([np.linspace(-14000, -2100, 40), np.linspace(-2000, 2000, 201), np.linspace(2100, 14000, 40)])
FX, FZ = np.meshgrid(fx, fx)
FH = C.ground(FX, FZ)
hills = C.smooth(800, 4000, -FX + 0.3 * np.abs(FZ)) * (60 + 260 * (0.5 + 0.5 * C.noise(FX, FZ, 0.0004, 3.1, 4)))
FH = np.where(FH > 1, FH + hills, np.minimum(FH, -6.0 - 30 * C.smooth(700, 3000, FX)))
FH = np.where((np.abs(FX) < C.HALF + 190) & (np.abs(FZ) < C.HALF + 190), FH - 80.0, FH)    # under the detailed ground
fn_ = len(fx)
fgz, fgx = np.gradient(FH, fx, fx)
frock = np.clip((np.hypot(fgx, fgz) - 0.6) / 0.4, 0, 1)
fD = C.coast_x(FZ) - FX
fsand = (1 - C.smooth(2.5, 7.0, FH))
fco = np.stack([FX.ravel(), FZ.ravel(), FH.ravel()], 1).astype(np.float32)
fi = np.arange(fn_ - 1)
fa = (fi[None, :] + fi[:, None] * fn_).ravel()
fq = np.stack([fa, fa + 1, fa + fn_ + 1, fa + fn_], 1).astype(np.int32)
fme = bpy.data.meshes.new('far')
fme.vertices.add(fn_ * fn_)
fme.vertices.foreach_set('co', fco.ravel())
fme.loops.add(fq.size)
fme.loops.foreach_set('vertex_index', fq.ravel())
fme.polygons.add(len(fq))
fme.polygons.foreach_set('loop_start', np.arange(0, fq.size, 4, dtype=np.int32))
fme.polygons.foreach_set('loop_total', np.full(len(fq), 4, dtype=np.int32))
fme.update(calc_edges=True)
fme.polygons.foreach_set('use_smooth', np.ones(len(fq), dtype=bool))
fat = fme.color_attributes.new('Mask', 'FLOAT_COLOR', 'POINT')
fat.data.foreach_set('color', np.stack([np.zeros(fn_ * fn_), frock.ravel(), fsand.ravel(), np.zeros(fn_ * fn_)], 1).astype(np.float32).ravel())
fcrop = ((np.floor(FX / 140) * 7 + np.floor(FZ / 120) * 3) * 12.9898 % 1.0)
fat2 = fme.color_attributes.new('Mask2', 'FLOAT_COLOR', 'POINT')
fat2.data.foreach_set('color', np.stack([(np.round(np.abs(np.sin(fcrop * 91.7)) * 4) / 4 * 0.75).ravel(), np.zeros(fn_ * fn_), np.zeros(fn_ * fn_), np.ones(fn_ * fn_)], 1).astype(np.float32).ravel())
fo = link(bpy.data.objects.new('far', fme))
fo.data.materials.append(TERRM)


# =========================================================== sea: refracting surface with a foam line, tinted water volume below
def sea_mats():
    m, N, L, b = node_mat('sea')
    tc = N.new('ShaderNodeTexCoord')
    # swell from the east (crests run north-south), wind chop on top
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (0.09, 0.025, 0.09)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    sw = N.new('ShaderNodeTexNoise')
    sw.inputs['Scale'].default_value = 1.0
    sw.inputs['Detail'].default_value = 3
    sw.inputs['Distortion'].default_value = 0.6
    L.new(mp.outputs['Vector'], sw.inputs['Vector'])
    ch = N.new('ShaderNodeTexNoise')
    ch.inputs['Scale'].default_value = 0.7
    ch.inputs['Detail'].default_value = 12
    ch.inputs['Roughness'].default_value = 0.62
    L.new(tc.outputs['Object'], ch.inputs['Vector'])
    hgt = math_op(N, L, 'ADD', math_op(N, L, 'MULTIPLY', sw.outputs['Fac'], 1.0), math_op(N, L, 'MULTIPLY', ch.outputs['Fac'], 0.35))
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = float(os.environ.get('WAVES', '0.7'))
    bump.inputs['Distance'].default_value = 0.6
    L.new(hgt, bump.inputs['Height'])
    # foam: surf where it is shallow, broken into bands rolling in, plus scattered white caps further out
    at_ = N.new('ShaderNodeVertexColor')
    at_.layer_name = 'Depth'
    sd = N.new('ShaderNodeSeparateColor')
    L.new(at_.outputs['Color'], sd.inputs[0])
    depth = sd.outputs['Red']
    fn = N.new('ShaderNodeTexNoise')
    fn.inputs['Scale'].default_value = 0.35
    fn.inputs['Detail'].default_value = 10
    fn.inputs['Roughness'].default_value = 0.65
    L.new(tc.outputs['Object'], fn.inputs['Vector'])
    band = N.new('ShaderNodeMath')
    band.operation = 'SINE'
    L.new(math_op(N, L, 'ADD', math_op(N, L, 'MULTIPLY', depth, 4.2), math_op(N, L, 'MULTIPLY', fn.outputs['Fac'], 3.0)), band.inputs[0])
    surf = math_op(N, L, 'MULTIPLY', rng_map(N, L, band.outputs[0], 0.55, 0.95), rng_map(N, L, depth, 1.6, 0.4))
    edge = rng_map(N, L, depth, 0.35, 0.05)
    foam = math_op(N, L, 'MAXIMUM', surf, edge)
    foam = math_op(N, L, 'MULTIPLY', foam, rng_map(N, L, fn.outputs['Fac'], 0.38, 0.6, 0.15, 1.0))
    cap = math_op(N, L, 'MULTIPLY', rng_map(N, L, ch.outputs['Fac'], 0.68, 0.74), rng_map(N, L, sw.outputs['Fac'], 0.55, 0.7))
    foam = math_op(N, L, 'MAXIMUM', foam, cap)
    foam = math_op(N, L, 'MINIMUM', foam, 1.0)
    b.inputs['Base Color'].default_value = (0.9, 0.95, 0.95, 1)
    b.inputs['Transmission Weight'].default_value = 1.0
    b.inputs['IOR'].default_value = 1.333
    b.inputs['Roughness'].default_value = 0.035
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    fb = N.new('ShaderNodeBsdfPrincipled')
    fb.inputs['Base Color'].default_value = (0.82, 0.85, 0.84, 1)
    fb.inputs['Roughness'].default_value = 0.85
    L.new(bump.outputs['Normal'], fb.inputs['Normal'])
    mx = N.new('ShaderNodeMixShader')
    L.new(foam, mx.inputs[0])
    L.new(b.outputs[0], mx.inputs[1])
    L.new(fb.outputs[0], mx.inputs[2])
    # shadow rays pass the surface (no caustics), so the shallow sea floor stays sunlit
    lp = N.new('ShaderNodeLightPath')
    tr = N.new('ShaderNodeBsdfTransparent')
    mx2 = N.new('ShaderNodeMixShader')
    L.new(math_op(N, L, 'MULTIPLY', lp.outputs['Is Shadow Ray'], math_op(N, L, 'SUBTRACT', 1.0, foam)), mx2.inputs[0])
    L.new(mx.outputs[0], mx2.inputs[1])
    L.new(tr.outputs[0], mx2.inputs[2])
    L.new(mx2.outputs[0], N['Material Output'].inputs['Surface'])
    # water body: green-blue absorption with a little silt
    v, NV, LV, bv = node_mat('seavol')
    NV.remove(bv)
    trv = NV.new('ShaderNodeBsdfTransparent')
    LV.new(trv.outputs[0], NV['Material Output'].inputs['Surface'])
    pv = NV.new('ShaderNodeVolumePrincipled')
    pv.inputs['Color'].default_value = (0.12, 0.3, 0.3, 1)
    pv.inputs['Density'].default_value = float(os.environ.get('WATERD', '0.2'))
    pv.inputs['Absorption Color'].default_value = (0.3, 0.72, 0.66, 1)
    LV.new(pv.outputs[0], NV['Material Output'].inputs['Volume'])
    return m, v


SEAM, SEAV = sea_mats()
sx_ = np.concatenate([np.arange(60, 760, 4.0), np.linspace(800, 14000, 30)])
sz_ = np.concatenate([np.linspace(-14000, -800, 30), np.arange(-760, 760.1, 4.0), np.linspace(800, 14000, 30)])
SX, SZ = np.meshgrid(sx_, sz_)
SH = C.ground(SX, SZ)
dep = np.clip(-SH, 0, 30)
ny_, nx_ = SX.shape
sco = np.stack([SX.ravel(), SZ.ravel(), np.zeros(SX.size)], 1).astype(np.float32)
ii, jj = np.meshgrid(np.arange(nx_ - 1), np.arange(ny_ - 1))
sa = (ii + jj * nx_).ravel()
sq_ = np.stack([sa, sa + 1, sa + nx_ + 1, sa + nx_], 1).astype(np.int32)
keep = (SH.ravel()[sa] < 0.6) | (SH.ravel()[sa + 1] < 0.6) | (SH.ravel()[sa + nx_] < 0.6) | (SH.ravel()[sa + nx_ + 1] < 0.6)
sq_ = sq_[keep]
sme = bpy.data.meshes.new('sea')
sme.vertices.add(SX.size)
sme.vertices.foreach_set('co', sco.ravel())
sme.loops.add(sq_.size)
sme.loops.foreach_set('vertex_index', sq_.ravel())
sme.polygons.add(len(sq_))
sme.polygons.foreach_set('loop_start', np.arange(0, sq_.size, 4, dtype=np.int32))
sme.polygons.foreach_set('loop_total', np.full(len(sq_), 4, dtype=np.int32))
sme.update(calc_edges=True)
sme.polygons.foreach_set('use_smooth', np.ones(len(sq_), dtype=bool))
sat = sme.color_attributes.new('Depth', 'FLOAT_COLOR', 'POINT')
sat.data.foreach_set('color', np.stack([dep.ravel(), np.zeros(SX.size), np.zeros(SX.size), np.ones(SX.size)], 1).astype(np.float32).ravel())
seao = link(bpy.data.objects.new('sea', sme))
seao.data.materials.append(SEAM)
seao.visible_shadow = False
# the water body: a closed box just under the surface (its own surface is invisible)
bpy.ops.mesh.primitive_cube_add(size=1, location=(7030, 0, -40.03))
wb = bpy.context.object
wb.scale = (13940, 28000, 80)
wb.data.materials.append(SEAV)
wb.visible_shadow = True
print('terrain+sea', round(time.time() - t0, 1), flush=True)


# =========================================================== instanced vegetation and rocks
t0 = time.time()
_tree_cache = {}


def tree_objects(key, build):
    """Build one variant (wood + leaves) as meshes once; instances share them."""
    if key in _tree_cache:
        return _tree_cache[key]
    wood, leaves = build()
    wf = P.finalize(wood, rays=6, dist=3.0)
    o1 = P.to_blender(key + '_w', wf)
    o2 = P.to_blender(key + '_l', leaves, atlas=ATLAS) if (ATLAS and leaves is not None) else None
    for o in (o1, o2):
        if o is not None:
            o.hide_render = True
            o.hide_viewport = True
    _tree_cache[key] = (o1.data, o2.data if o2 else None)
    return _tree_cache[key]


def place_tree(data, x, z, s, rotz, lean=(0, 0), sink=0.4, base=None):
    wd, ld = data
    for d in (wd, ld):
        if d is None:
            continue
        o = bpy.data.objects.new('t', d)
        o.location = (x, z, (gh(x, z) if base is None else base) - sink)
        o.rotation_mode = 'ZYX'
        o.rotation_euler = (lean[0], lean[1], rotz)
        o.scale = (s, s, s) if not isinstance(s, tuple) else s
        link(o)


# coastal trees: wind-bent oak and sycamore leaning away from the sea, Monterey pines, gorse and blackthorn
OAKS = [tree_objects('oak%d' % k, lambda k=k: TR.broadleaf(300 + k, h=9.0 + k * 0.8, leaf=(0.3, 0.4, 0.2), density=1.2)) for k in range(5)]
PINES = [tree_objects('pine%d' % k, lambda k=k: TR.pine(400 + k, h=15.0 + k * 1.5)) for k in range(3)]
GORSE = [tree_objects('gorse%d' % k, lambda k=k: TR.bush(500 + k, s=1.5 + 0.2 * k, tint=(0.36, 0.42, 0.16))) for k in range(3)]
GORSEF = [tree_objects('gorsef%d' % k, lambda k=k: TR.bush(520 + k, s=1.4 + 0.2 * k, tint=(0.75, 0.62, 0.12))) for k in range(2)]
HEDGE = [tree_objects('hedge%d' % k, lambda k=k: TR.bush(540 + k, s=2.2 + 0.3 * k, tint=(0.28, 0.38, 0.17))) for k in range(4)]
GUNM = wmat('gunmetal', (0.11, 0.07, 0.05), 0.65, metal=0.4, var=0.8, salt=0.25, lichen=0.2)
ROCKC = [tree_objects('rock%d' % k, lambda k=k: (P.rock_cluster(700 + k, size=3.0 + k * 0.7, base=(0.3, 0.29, 0.27), top=(0.5, 0.48, 0.32), top_amt=0.4, strata=0.45), None)) for k in range(6)]
ROCKW = [tree_objects('rockw%d' % k, lambda k=k: (P.rock(760 + k, size=2.2 + 0.4 * k, base=(0.28, 0.27, 0.25), top=(0.45, 0.43, 0.38), top_amt=0.3, strata=0.3), None)) for k in range(6)]
ARMOUR = [tree_objects('armour%d' % k, lambda k=k: (P.rock(800 + k, size=2.0 + 0.3 * (k % 3), base=(0.38, 0.37, 0.35), stretch=(1.1, 0.9, 0.7), cuts=18), None)) for k in range(6)]
roads_all = [np.asarray(p, float) for _, p in C.roads()]


def rock_mat():
    """Rocks: the cliff stone texture, tinted by the rock's own baked colour (strata, cracks, AO), lichen on top."""
    m, N, L, b = node_mat('rockmat')
    tc = N.new('ShaderNodeTexCoord')
    t = tex_box(N, L, tc, 'terrain_cliff_albedo.jpg', 3.5)
    vc = N.new('ShaderNodeVertexColor')
    vc.layer_name = 'Col'
    c = mixc(N, L, t, vc.outputs['Color'], 1.0, 'MULTIPLY')
    sp = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Object'], sp.inputs[0])
    c = _weather(N, L, mixc(N, L, c, t, 0.35), tc, sp, streak=False, lichen=0.5, damp=False)
    L.new(c, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.85
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.6
    L.new(t, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


ROCKM = rock_mat()
for grp in (ROCKC, ROCKW, ARMOUR):
    for wd, ld in grp:
        wd.materials[0] = ROCKM


def near_road(x, z, d):
    return any(np.min(np.hypot(p[:, 0] - x, p[:, 1] - z)) < d for p in roads_all)


def seg_d(x, z, P_):
    P_ = np.asarray(P_, float)
    best = 1e9
    for a_, b_ in zip(P_[:-1], P_[1:]):
        ab = b_[:2] - a_[:2]
        t = np.clip(((x - a_[0]) * ab[0] + (z - a_[1]) * ab[1]) / max(ab @ ab, 1e-9), 0, 1)
        best = min(best, math.hypot(x - a_[0] - t * ab[0], z - a_[1] - t * ab[1]))
    return best


# =========================================================== houses and town
def T_of(x, z, rot):
    return _xf((x, z, 0.0), (0, 0, rot), (1, 1, 1))


def box_l(T, mat, c, size, rot=(0, 0, 0)):
    """Box in a building's local frame."""
    bput(mat, T(_xf(c, rot, size)(_CUBE_V)), _CUBE_F)


def cyl_l(T, mat, p, q, r, sides=8, r2=None, caps=True):
    pq = T(np.array([p, q], np.float32))
    cyl(mat, pq[0], pq[1], r, sides, r2, caps)


def window_l(T, fx, y, zc, facing, ww, hh, rr, frame=None, shutters=None, sill=GRANITE):
    """Sash window on a wall plane x = fx (local), facing +-1: glass, painted frame and glazing bars, stone sill."""
    frame = frame or WHITE
    s = facing
    box_l(T, GLASS, (fx + s * 0.01, y, zc), (0.04, ww, hh))
    box_l(T, frame, (fx + s * 0.05, y, zc + hh / 2 + 0.04), (0.1, ww + 0.14, 0.09))
    box_l(T, frame, (fx + s * 0.05, y, zc - hh / 2 - 0.03), (0.1, ww + 0.14, 0.07))
    for e in (-1, 1):
        box_l(T, frame, (fx + s * 0.05, y + e * (ww / 2 + 0.035), zc), (0.1, 0.07, hh))
    box_l(T, frame, (fx + s * 0.04, y, zc), (0.06, ww, 0.05))
    box_l(T, frame, (fx + s * 0.04, y, zc), (0.06, 0.04, hh))
    if sill is not None:
        box_l(T, sill, (fx + s * 0.12, y, zc - hh / 2 - 0.1), (0.26, ww + 0.3, 0.09))
    if shutters is not None:
        for e in (-1, 1):
            box_l(T, shutters, (fx + s * 0.06, y + e * (ww * 0.75 + 0.1), zc), (0.05, ww * 0.5, hh + 0.05), rot=(0, 0, e * s * rr.uniform(0.0, 0.25)))


def building(x, z, W, Dl, h, seed, rot=0.0, wall=None, roof=None, pitch=None, front=1, floors=None, chimneys=True,
             shop=False, door_gable=False, big_door=False, base=None, back_windows=True, quoins=None, dormers=True):
    """Terraced town house / stone store. Local frame: x across the ridge (width W), y along the ridge (length Dl).
    Ridge roof with overhangs, chimneys with pots, sash windows, door, gutters and downpipes, granite plinth."""
    rr = random.Random(seed)
    T = T_of(x, z, rot)
    cs, sn = math.cos(rot), math.sin(rot)
    corners = [(x + cs * px - sn * py, z + sn * px + cs * py) for px in (-W / 2, W / 2) for py in (-Dl / 2, Dl / 2)]
    gc = gh(x, z) if base is None else base
    g0 = min(gh(*c) for c in corners) - 0.6
    wall = wall or rr.choice(RENDER)
    roof = roof or rr.choice(ROOFS)
    pitch = pitch if pitch is not None else rr.uniform(0.58, 0.72)
    rise = W / 2 * math.tan(pitch)
    top = gc + h
    prof_solid(wall, [(-W / 2, g0), (W / 2, g0), (W / 2, top), (0, top + rise), (-W / 2, top)], Dl, T)
    if wall in RENDER:
        box_l(T, GRANITE, (0, 0, (g0 + gc + 0.55) / 2), (W + 0.08, Dl + 0.08, gc + 0.55 - g0))       # plinth
        if quoins or (quoins is None and rr.random() < 0.45):
            for ex in (-1, 1):
                for ey in (-1, 1):
                    zq = gc + 0.55
                    k = 0
                    while zq < top - 0.3:
                        lq = 0.55 if k % 2 == 0 else 0.32
                        box_l(T, GRANITE, (ex * (W / 2 - lq / 2 + 0.02), ey * (Dl / 2 + 0.02), zq + 0.15), (lq, 0.06, 0.3))
                        box_l(T, GRANITE, (ex * (W / 2 + 0.02), ey * (Dl / 2 - (0.87 - lq) / 2 + 0.02), zq + 0.15), (0.06, 0.87 - lq, 0.3))
                        zq += 0.33
                        k += 1
    # roof planes: from the ridge out past the eaves, barge overhang at the gables
    ov = 0.35
    R = np.array([0.0, top + rise])
    for sx in (-1, 1):
        E = np.array([sx * (W / 2 + ov), top - ov * math.tan(pitch)])
        Mid = (R + E) / 2
        Ln = float(np.linalg.norm(E - R)) + 0.12
        nrm = np.array([sx * math.sin(pitch), math.cos(pitch)])
        c_ = Mid + nrm * 0.07
        box_l(T, roof, (c_[0], 0, c_[1]), (Ln, Dl + 0.5, 0.14), rot=(0, sx * pitch, 0))
        # gutter and downpipe
        cyl_l(T, GALV if rr.random() < 0.5 else DARK, (E[0], -Dl / 2 - 0.25, E[1] - 0.05), (E[0], Dl / 2 + 0.25, E[1] - 0.05), 0.07, 6)
        yp = rr.choice((-1, 1)) * (Dl / 2 - 0.3)
        cyl_l(T, DARK, (sx * (W / 2 + 0.12), yp, E[1] - 0.05), (sx * (W / 2 + 0.12), yp, g0 + 0.6), 0.05, 6)
    cyl_l(T, roof if roof in (TERRA, TERRA2) else SLATE2, (0, -Dl / 2 - 0.25, top + rise + 0.12), (0, Dl / 2 + 0.25, top + rise + 0.12), 0.13, 8)
    # chimney stacks on the ridge at the gable ends, with pots
    if chimneys:
        for ey in ((-1, 1) if rr.random() < 0.6 else (rr.choice((-1, 1)),)):
            cy = ey * (Dl / 2 - 0.45)
            ch_h = top + rise + rr.uniform(1.0, 1.8)
            cm = GRANITE if rr.random() < 0.6 else wall
            box_l(T, cm, (0, cy, (top + ch_h) / 2), (1.5, 0.75, ch_h - top))
            box_l(T, GRANITE, (0, cy, ch_h + 0.05), (1.65, 0.9, 0.12))
            for k in range(rr.randint(1, 3)):
                px = -0.45 + k * 0.45
                cyl_l(T, TERRA, (px, cy, ch_h + 0.1), (px, cy, ch_h + 0.6), 0.13, 8, r2=0.1)
            if rr.random() < 0.3:                      # old TV aerial strapped to the stack
                cyl_l(T, GALV, (0.5, cy + 0.2, ch_h), (0.5, cy + 0.2, ch_h + 2.4), 0.025, 4)
                for k in range(4):
                    cyl_l(T, GALV, (0.5 - 0.6, cy + 0.2, ch_h + 1.6 + k * 0.18), (0.5 + 0.6, cy + 0.2, ch_h + 1.6 + k * 0.18), 0.012, 3)
    # front and back facades: sash windows by floor, a door on the ground floor
    fl = floors if floors is not None else max(1, int(round((h - 1.0) / 3.0)))
    nwin = max(1, int((Dl - 1.0) / 2.6))
    ys = [(-Dl / 2 + (k + 0.5) * Dl / nwin) for k in range(nwin)]
    shut = rr.choice(DOORC) if rr.random() < 0.3 else None
    frame = WHITE if rr.random() < 0.75 else rr.choice(DOORC)
    door_i = rr.randrange(nwin)
    doorm = rr.choice(DOORC)
    for side in ((front, -front) if back_windows else (front,)):
        fx = side * W / 2
        for f in range(fl):
            zc = gc + 1.55 + f * 3.0
            if zc + 0.8 > top:
                break
            for k, y in enumerate(ys):
                if f == 0 and side == front and k == door_i and not door_gable:
                    box_l(T, doorm, (fx + side * 0.04, y, gc + 1.05), (0.08, 1.0, 2.1))
                    box_l(T, GLASS, (fx + side * 0.03, y, gc + 2.35), (0.06, 0.95, 0.35))
                    box_l(T, frame, (fx + side * 0.07, y, gc + 2.58), (0.12, 1.25, 0.1))
                    for e in (-1, 1):
                        box_l(T, frame, (fx + side * 0.07, y + e * 0.6, gc + 1.25), (0.12, 0.1, 2.5))
                    box_l(T, GRANITE, (fx + side * 0.35, y, gc + 0.08), (0.7, 1.4, 0.2))
                    cyl_l(T, GALV, (fx + side * 0.09, y + 0.33, gc + 1.05), (fx + side * 0.14, y + 0.33, gc + 1.05), 0.03, 5)
                    continue
                if f == 0 and shop and side == front:
                    box_l(T, GLASS, (fx + side * 0.02, y, gc + 1.5), (0.04, 2.0, 2.0))
                    box_l(T, frame, (fx + side * 0.06, y, gc + 2.6), (0.12, 2.3, 0.2))
                    box_l(T, frame, (fx + side * 0.06, y, gc + 0.4), (0.12, 2.3, 0.6))
                    continue
                window_l(T, fx, y, zc, side, 0.95 if f else 1.05, 1.45 if f < 2 else 1.2, rr, frame=frame, shutters=shut)
        if side == front and shop:
            box_l(T, rr.choice(DOORC), (fx + side * 0.08, 0, gc + 3.05), (0.12, Dl - 0.6, 0.55))                  # fascia board
            if rr.random() < 0.6:
                aw = rr.choice((RED, GREENP, BLUEP, NAVY))
                box_l(T, aw, (fx + side * 0.75, 0, gc + 2.75), (1.5, Dl - 0.8, 0.06), rot=(0, side * 0.35, 0))
    # side windows in the gable ends (most terraced houses have one or two looking along the street)
    if fl >= 1 and h > 5:
        T2 = lambda v: T(np.stack([-v[:, 1], v[:, 0], v[:, 2]], 1).astype(np.float32))
        for gy_ in (-1, 1):
            if rr.random() < 0.55:
                for f in range(fl):
                    zc = gc + 1.55 + f * 3.0
                    if zc + 0.8 > top:
                        break
                    if rr.random() < 0.75:
                        window_l(T2, gy_ * Dl / 2, rr.uniform(-W / 5, W / 5), zc, gy_, 0.8, 1.2, rr, frame=frame)
    # balcony with iron railing over the street
    if rr.random() < 0.18 and fl >= 2:
        fx = front * W / 2
        zb = gc + 3.0
        box_l(T, GRANITE, (fx + front * 0.55, 0, zb), (1.1, Dl * 0.5, 0.15))
        for y in np.arange(-Dl * 0.25, Dl * 0.25 + 0.01, 0.15):
            cyl_l(T, DARK, (fx + front * 1.05, y, zb), (fx + front * 1.05, y, zb + 0.95), 0.015, 4)
        cyl_l(T, DARK, (fx + front * 1.05, -Dl * 0.25, zb + 0.95), (fx + front * 1.05, Dl * 0.25, zb + 0.95), 0.03, 5)
    # dormer on the front slope
    if dormers and rr.random() < 0.3 and rise > 2.2 and Dl > 6:
        dy = rr.uniform(-Dl / 4, Dl / 4)
        dx = front * W / 4
        dz = top + rise / 2 - 0.4
        box_l(T, wall if wall in RENDER else WHITE, (dx + front * 0.2, dy, dz + 0.6), (1.4, 1.6, 1.6))
        window_l(T, dx + front * 0.9, dy, dz + 0.6, front, 0.8, 0.9, rr, frame=frame, sill=None)
        for e in (-1, 1):
            box_l(T, roof, (dx + front * 0.2, dy + e * 0.5, dz + 1.65), (1.8, 1.15, 0.1), rot=(e * 0.6, 0, 0))
    if rr.random() < 0.1:                                 # satellite dish
        cyl_l(T, WHITE, (front * (W / 2 + 0.1), Dl / 2 - 1.0, top - 0.6), (front * (W / 2 + 0.35), Dl / 2 - 1.0, top - 0.5), 0.35, 10, r2=0.05)
    return T, gc, top, rise


def house_row():
    """Every town house on its terrace, fronts to the sea (east); shops on the quay-side row."""
    out = []
    for k, (x, z, w, d, h, kind) in enumerate(C.town_buildings()):
        if kind != 'house':
            continue
        shop = x > 80 and random.Random(k).random() < 0.5
        building(x, z, w, d, h, 1000 + k, shop=shop, back_windows=x > 30)
        out.append((x, z, w, d, h))
    return out


HOUSES = house_row()


# stores on the quay: granite, slate, gable to the sea, big cart doors, loft door and hoist beam
def warehouse(x, z, w, d, h, seed):
    rr = random.Random(seed)
    T, gc, top, rise = building(x, z, d, w, h, seed, rot=math.pi / 2, wall=GRANITE, roof=SLATE, pitch=0.62, floors=2, chimneys=False,
                                door_gable=True, back_windows=True, dormers=False)
    # gable end facing the sea (local -y after the quarter turn = +x world)
    gy = -w / 2
    box_l(T, WOOD, (0, gy - 0.05, gc + 2.0), (3.6, 0.12, 4.0))
    box_l(T, GRANITE, (0, gy - 0.12, gc + 4.15), (4.2, 0.2, 0.35))
    for e in (-1, 1):
        box_l(T, GRANITE, (e * 1.95, gy - 0.1, gc + 2.0), (0.35, 0.2, 4.1))
    box_l(T, WOOD, (0, gy - 0.05, top - 0.8), (1.4, 0.1, 1.8))
    box_l(T, WOODG, (0, gy - 1.0, top + 0.6), (0.25, 2.2, 0.3))
    cyl_l(T, ROPE, (0, gy - 2.0, top + 0.5), (0, gy - 2.0, gc + 4.6), 0.03, 4)
    return T


for k, (x, z, w, d, h, kind) in enumerate(C.town_buildings()):
    if kind == 'warehouse':
        warehouse(x, z, w, d, h, 2000 + k)


def market(x, z, w, d, h, seed):
    """Fish market: open-sided hall, cast-iron columns, low tin roof with a raised lantern, stalls and fish boxes inside."""
    rr = random.Random(seed)
    g0 = gh(x, z)
    box_l(T_of(x, z, 0), CONC, (0, 0, g0 + 0.1), (w + 1, d + 1, 0.3))
    for px in np.linspace(-w / 2, w / 2, 4):
        for pz in np.linspace(-d / 2, d / 2, 6):
            cyl(DARK, (x + px, z + pz, g0), (x + px, z + pz, g0 + h - 1.2), 0.14, 8)
    pitch = 0.25
    rise = w / 2 * math.tan(pitch)
    for sx in (-1, 1):
        cube((x + sx * w / 4, z, g0 + h - 1.0 + rise / 2), (w / 2 / math.cos(pitch) + 1.0, d + 1.5, 0.12), TIN, rot=(0, sx * pitch, 0))
    cube((x, z, g0 + h - 1.0 + rise + 0.8), (2.5, d - 2, 1.4), GLASS)
    for sx in (-1, 1):
        cube((x + sx * 1.4, z, g0 + h - 1.0 + rise + 1.6), (3.2, d - 1.6, 0.1), TIN, rot=(0, sx * 0.3, 0))
    cube((x - w / 2, z, g0 + 1.2), (0.25, d, 2.4), GRANITE)                       # back wall
    for k in range(10):
        sx_, sz_ = x + rr.uniform(-w / 3, w / 3), z + rr.uniform(-d / 2.6, d / 2.6)
        cube((sx_, sz_, g0 + 0.5), (1.6, 3.2, 0.9), GALV)
        for j in range(rr.randint(2, 6)):
            cube((sx_ + rr.uniform(-0.5, 0.5), sz_ + rr.uniform(-1.2, 1.2), g0 + 1.05 + 0.25 * (j % 2)), (0.55, 0.8, 0.25), rr.choice((BLUEP, RED, ORANGE, WHITE)))


for k, (x, z, w, d, h, kind) in enumerate(C.town_buildings()):
    if kind == 'market':
        market(x, z, w, d, h, 3000 + k)


# =========================================================== church on the cliff-top square
def church():
    cxw, czw = C.CHURCH[0] - 8.0, C.CHURCH[1]
    rr = random.Random(77)
    W, Ln, h = 14.0, 26.0, 11.0
    T, gc, top, rise = building(cxw, czw, W, Ln, h, 77, rot=math.pi / 2, wall=CHURCHST, roof=SLATE, pitch=0.85, floors=-1, chimneys=False,
                                door_gable=True, back_windows=False, dormers=False)
    # buttresses and tall lancet windows along both sides
    for side in (-1, 1):
        fx = side * W / 2
        for y in np.linspace(-Ln / 2 + 2.5, Ln / 2 - 2.5, 5):
            box_l(T, CHURCHST, (fx + side * 0.45, y, gc + 3.5), (0.9, 1.0, 7.0))
            box_l(T, CHURCHST, (fx + side * 0.3, y, gc + 7.6), (0.6, 1.0, 1.3), rot=(0, side * 0.5, 0))
        for y in np.linspace(-Ln / 2 + 5.0, Ln / 2 - 5.0, 4):
            box_l(T, GLASS, (fx + side * 0.02, y, gc + 5.2), (0.05, 1.4, 4.6))
            box_l(T, GLASS, (fx + side * 0.02, y, gc + 7.6), (0.05, 1.0, 1.0), rot=(math.pi / 4, 0, 0))
            box_l(T, GRANITE, (fx + side * 0.08, y, gc + 2.8), (0.2, 1.9, 0.2))
            for e in (-1, 1):
                box_l(T, GRANITE, (fx + side * 0.08, y + e * 0.8, gc + 5.2), (0.16, 0.2, 4.8))
            box_l(T, DARK, (fx + side * 0.04, y, gc + 5.2), (0.05, 0.06, 4.6))
    # east gable (local -y): great window with tracery, porch and door, cross at the apex
    gy = -Ln / 2
    cyl_l(T, GLASS, (0, gy + 0.05, gc + 8.0), (0, gy - 0.03, gc + 8.0), 2.0, 24)
    cyl_l(T, GRANITE, (0, gy - 0.03, gc + 8.0), (0, gy - 0.12, gc + 8.0), 2.35, 24, caps=False)
    for a_ in np.linspace(0, math.pi, 4, endpoint=False):
        box_l(T, GRANITE, (0, gy - 0.08, gc + 8.0), (4.0, 0.08, 0.12), rot=(0, a_, 0))
    box_l(T, CHURCHST, (0, gy - 2.0, gc + 2.3), (4.4, 4.0, 4.6))
    prof_solid(SLATE, [(-2.6, gc + 4.5), (2.6, gc + 4.5), (0, gc + 6.6)], 4.4, lambda v: T(v + np.array([0, gy - 2.0, 0], np.float32)))
    box_l(T, WOOD, (0, gy - 4.05, gc + 1.5), (1.8, 0.1, 3.0))
    box_l(T, GRANITE, (0, gy - 4.1, gc + 3.1), (2.4, 0.2, 0.3))
    box_l(T, GRANITE, (0, gy - 0.1, top + rise + 0.9), (0.2, 0.2, 1.8))
    box_l(T, GRANITE, (0, gy - 0.1, top + rise + 1.3), (1.0, 0.2, 0.2))
    # west tower: four stages, belfry louvres, clock, battlements with corner pinnacles
    tx, tz = C.CHURCH[0] - 26.0, 0.0
    g0 = gh(tx, tz) - 0.5
    tw_, th = 7.0, 30.0
    cube((tx, tz, g0 + th / 2), (tw_, tw_, th), CHURCHST)
    for k, zz in enumerate((8.0, 16.0, 23.0)):
        cube((tx, tz, g0 + zz), (tw_ + 0.3, tw_ + 0.3, 0.35), GRANITE)
    for e in (-1, 1):
        for f in (-1, 1):
            cube((tx + e * (tw_ / 2 + 0.25), tz + f * (tw_ / 2 + 0.25), g0 + 9), (0.8, 0.8, 18), CHURCHST)
    for a_ in range(4):
        dx, dz = math.cos(a_ * math.pi / 2), math.sin(a_ * math.pi / 2)
        for k in range(2):
            off = -1.1 + k * 2.2
            ox, oz = tx + dx * (tw_ / 2 + 0.02) - dz * off, tz + dz * (tw_ / 2 + 0.02) + dx * off
            cube((ox, oz, g0 + 26.5), (0.1 + abs(dz) * 1.2, 0.1 + abs(dx) * 1.2, 3.6), DARK)
            for j in range(6):
                cube((ox + dx * 0.05, oz + dz * 0.05, g0 + 25.0 + j * 0.55), (0.12 + abs(dz) * 1.25, 0.12 + abs(dx) * 1.25, 0.08), WOODG, rot=(dz * 0.5, -dx * 0.5, 0))
    cyl(WHITE, (tx + tw_ / 2 + 0.02, tz, g0 + 19.6), (tx + tw_ / 2 + 0.12, tz, g0 + 19.6), 1.1, 24)
    cyl(DARK, (tx + tw_ / 2 + 0.11, tz, g0 + 19.6), (tx + tw_ / 2 + 0.16, tz, g0 + 19.6), 1.16, 24, caps=False)
    cube((tx + tw_ / 2 + 0.16, tz, g0 + 19.85), (0.04, 0.08, 0.6), DARK)
    cube((tx + tw_ / 2 + 0.16, tz + 0.3, g0 + 19.6), (0.04, 0.8, 0.07), DARK, rot=(0.3, 0, 0))
    for e in range(-3, 4):
        for side in range(4):
            dx, dz = math.cos(side * math.pi / 2), math.sin(side * math.pi / 2)
            if e % 2 == 0:
                cube((tx + dx * (tw_ / 2) - dz * e, tz + dz * (tw_ / 2) + dx * e, g0 + th + 0.6), (0.6 + abs(dz) * 0.4, 0.6 + abs(dx) * 0.4, 1.2), CHURCHST)
    cube((tx, tz, g0 + th + 0.15), (tw_ + 0.4, tw_ + 0.4, 0.3), GRANITE)
    for e in (-1, 1):
        for f in (-1, 1):
            px, pz = tx + e * (tw_ / 2), tz + f * (tw_ / 2)
            cube((px, pz, g0 + th + 1.0), (0.9, 0.9, 2.0), CHURCHST)
            cyl(CHURCHST, (px, pz, g0 + th + 2.0), (px, pz, g0 + th + 4.2), 0.42, 4, r2=0.02)
    cyl(DARK, (tx, tz, g0 + th), (tx, tz, g0 + th + 6.0), 0.05, 6)
    cube((tx + 0.6, tz, g0 + th + 5.4), (1.1, 0.02, 0.7), RED)
    # churchyard: lichened headstones in rows, a low granite wall
    cr = random.Random(5)
    for side in (-1, 1):
        for row in range(4):
            for k in range(9):
                gx_, gz_ = C.CHURCH[0] - 20 + k * 2.4 + cr.uniform(-0.3, 0.3), side * (10.5 + row * 2.2)
                if cr.random() < 0.15:
                    continue
                g1 = gh(gx_, gz_)
                cube((gx_, gz_, g1 + 0.35), (0.12, 0.6 + cr.uniform(-0.1, 0.2), 1.0 + cr.uniform(-0.2, 0.3)), CHURCHST if cr.random() < 0.7 else GRANITE,
                     rot=(cr.uniform(-0.1, 0.1), cr.uniform(-0.12, 0.12), cr.uniform(-0.05, 0.05)))
                if cr.random() < 0.15:
                    cube((gx_ + 0.6, gz_, g1 + 0.12), (1.8, 0.8, 0.25), GRANITE)
        cube((C.CHURCH[0] - 9, side * 20.5, gh(C.CHURCH[0] - 9, side * 20.5) + 0.4), (30, 0.6, 1.2), FIELDST)


church()


# church square: paving kerbs, a granite memorial cross, benches, lamps, planters
SQ = (C.CHURCH[0] + 15, 0.0)
gq = gh(*SQ)
for ex in (-1, 1):
    cube((SQ[0] + ex * 10, 0, gq + 0.05), (0.3, 46, 0.25), GRANITE)
cube((SQ[0], 0, gq + 0.3), (3.2, 3.2, 0.6), GRANITE)
cube((SQ[0], 0, gq + 0.8), (2.2, 2.2, 0.45), GRANITE)
cube((SQ[0], 0, gq + 2.5), (0.5, 0.5, 3.2), CHURCHST)
cube((SQ[0], 0, gq + 3.4), (0.4, 1.6, 0.4), CHURCHST)
for k, (bx, bz) in enumerate(((SQ[0] - 4, -14), (SQ[0] - 4, 14), (SQ[0] + 5, -18), (SQ[0] + 5, 18))):
    g1 = gh(bx, bz)
    for e in (-0.8, 0.8):
        cube((bx, bz + e, g1 + 0.22), (0.5, 0.12, 0.45), DARK)
    cube((bx, bz, g1 + 0.47), (0.5, 1.9, 0.06), WOOD)
    cube((bx - 0.25, bz, g1 + 0.75), (0.06, 1.9, 0.45), WOOD)


def lamp(x, z, h=4.5, arm=True, base=None):
    g1 = gh(x, z) if base is None else base
    cyl(DARK, (x, z, g1 - 0.2), (x, z, g1 + h), 0.07, 8, r2=0.05)
    cyl(DARK, (x, z, g1), (x, z, g1 + 0.6), 0.14, 8)
    cube((x, z, g1 + h + 0.25), (0.35, 0.35, 0.45), GLASS)
    cube((x, z, g1 + h + 0.52), (0.48, 0.48, 0.1), DARK)


for bz in (-20, -7, 7, 20):
    lamp(SQ[0] + 8.5, bz)
for bz in (-21, 21):
    cyl(GRANITE, (SQ[0] - 3, bz, gq), (SQ[0] - 3, bz, gq + 0.7), 0.7, 12, r2=0.8)
    place_tree(GORSE[0], SQ[0] - 3, bz, 0.5, 0.3, sink=-0.6, base=gq)


# =========================================================== retaining walls, ramp parapets, steps
def wall_run(mat, x0, z0, x1, z1, zb, zt, thick=1.2):
    Ln = math.hypot(x1 - x0, z1 - z0)
    if Ln < 0.3:
        return
    cube(((x0 + x1) / 2, (z0 + z1) / 2, (zb + zt) / 2), (Ln, thick, zt - zb), mat, rot=(0, 0, math.atan2(z1 - z0, x1 - x0)))


RAMPS_OK = lambda z: all(abs(z - zr) > 9.5 for zr in C.RAMP_Z)
for (xe, hh), (xe_prev, h_prev) in zip(C.TERR[1:], C.TERR[:-1]):
    zt = float(C.town_half(xe)) - 6.0
    zs = np.arange(-zt, zt + 0.1, 2.0)
    run = []
    for z_ in zs:
        if RAMPS_OK(z_):
            run.append(z_)
        elif run:
            wall_run(GRANITE, xe + 0.1, run[0], xe + 0.1, run[-1] + 2.0, h_prev - 0.6, hh + 0.05, 1.6) if len(run) > 1 else None
            wall_run(GRANITE, xe - 0.2, run[0], xe - 0.2, run[-1] + 2.0, hh, hh + 1.0, 0.7) if len(run) > 1 else None
            run = []
    if len(run) > 1:
        wall_run(GRANITE, xe + 0.1, run[0], xe + 0.1, run[-1] + 2.0, h_prev - 0.6, hh + 0.05, 1.6)
        wall_run(GRANITE, xe - 0.2, run[0], xe - 0.2, run[-1] + 2.0, hh, hh + 1.0, 0.7)
    # coping stones on the parapet
    for z_ in np.arange(-zt, zt, 1.1):
        if RAMPS_OK(z_):
            cube((xe - 0.2, z_ + 0.55, hh + 1.06), (0.85, 1.05, 0.14), GRANITE)
    # flights of steps up the face, against the wall, two per side
    for zf in (-zt * 0.55, -zt * 0.22, zt * 0.22, zt * 0.55):
        if not RAMPS_OK(zf) or not RAMPS_OK(zf + 14):
            continue
        rise_ = hh - h_prev
        nst = int(rise_ / 0.19)
        for k in range(nst):
            ztop = h_prev + (k + 1) * rise_ / nst
            cube((xe + 1.9, zf + k * 0.3, (h_prev - 0.3 + ztop) / 2), (2.2, 0.32, ztop - h_prev + 0.3), GRANITE)
        cube((xe + 3.05, zf + nst * 0.15, (h_prev + hh) / 2 + 0.5), (0.3, nst * 0.3, rise_ + 1.0), GRANITE)
        for k in range(0, nst, 6):
            cyl(DARK, (xe + 2.95, zf + k * 0.3, h_prev + (k + 1) * rise_ / nst), (xe + 2.95, zf + k * 0.3, h_prev + (k + 1) * rise_ / nst + 1.0), 0.03, 5)
# ramp streets: parapets where the ramp rides above or cuts below the terraces
for zr in C.RAMP_Z:
    for x_ in np.arange(-108.0, 128.0, 2.0):
        hr = float(C._ramp_h(np.array(x_ + 1.0)))
        ht = float(C._town_h(np.array([x_ + 1.0]))[0])
        for sd in (-1, 1):
            zz = zr + sd * 8.2
            lo, hi = min(hr, ht), max(hr, ht)
            wall_run(GRANITE, x_, zz, x_ + 2.0, zz, lo - 0.5, hi + 0.95, 0.6)
    for x_ in np.arange(-108.0, 128.0, 18.0):
        lamp(x_, zr - 7.2)
# quay: granite quay wall with a tide line, coping, bollards, ladders, tyre fenders
QX = 131.5
qz = np.arange(-114.0, 114.1, 2.0)
wall_run(GRANITE_W, QX, qz[0], QX, qz[-1], -4.6, 2.95, 2.0)
for z_ in np.arange(qz[0], qz[-1], 1.4):
    cube((QX + 0.55, z_ + 0.7, 3.05), (1.2, 1.35, 0.3), GRANITE)
for z_ in np.arange(qz[0] + 4, qz[-1], 11.0):
    cyl(DARK, (QX - 0.4, z_, 2.9), (QX - 0.4, z_, 3.75), 0.28, 10, r2=0.24)
    cyl(DARK, (QX - 0.4, z_, 3.75), (QX - 0.4, z_, 3.9), 0.36, 10)
for z_ in np.arange(qz[0] + 9, qz[-1], 33.0):
    for e in (-0.25, 0.25):
        cube((QX + 1.05, z_ + e, -1.0), (0.08, 0.08, 8.0), GALV)
    for k in range(18):
        cyl(GALV, (QX + 1.05, z_ - 0.25, -4.0 + k * 0.4), (QX + 1.05, z_ + 0.25, -4.0 + k * 0.4), 0.02, 4)
for z_ in np.arange(qz[0] + 6, qz[-1], 7.0):
    cyl(TYRE, (QX + 1.2, z_ - 0.45, 1.2), (QX + 1.2, z_ + 0.45, 1.2), 0.5, 12)
    cyl(ROPE, (QX + 1.2, z_, 1.7), (QX + 0.9, z_, 3.0), 0.03, 4)


# =========================================================== harbour: breakwaters, lights, boats, quay clutter
def armour_line(P_, seed):
    rr = random.Random(seed)
    P_ = np.asarray(P_, float)
    for a_, b_ in zip(P_[:-1], P_[1:]):
        ab = b_ - a_
        Ln = float(np.hypot(*ab))
        u = ab / Ln
        nv = np.array([-u[1], u[0]])
        for t in np.arange(0, Ln, 2.4):
            for sd in (-1, 1):
                for row, (off, zz) in enumerate(((4.5, 2.0), (7.5, 0.2), (10.0, -1.5))):
                    if rr.random() < 0.15:
                        continue
                    c_ = a_ + u * (t + rr.uniform(-0.8, 0.8)) + nv * sd * (off + rr.uniform(-0.7, 0.7))
                    place_tree(ARMOUR[rr.randrange(6)], c_[0], c_[1], rr.uniform(0.8, 1.2), rr.uniform(0, 6.28),
                               (rr.uniform(-0.4, 0.4), rr.uniform(-0.4, 0.4)), sink=0.0, base=zz + rr.uniform(-0.3, 0.3))
        hd = math.atan2(u[1], u[0])
        for t in np.arange(0, Ln, 3.0):
            c_ = a_ + u * (t + 1.5)
            cube((c_[0], c_[1], 4.3), (3.1, 6.0, 0.6), CONC, rot=(0, 0, hd))
            c2 = c_ + nv * (1.0 if P_[0][1] < 0 else -1.0) * 3.4
            cube((c2[0], c2[1], 5.2), (3.05, 1.0, 2.2), CONC, rot=(0, 0, hd))
    end = P_[-1]
    green = end[1] > 0
    g1 = 4.6
    cyl(CONC, (end[0], end[1], g1 - 1), (end[0], end[1], g1 + 0.4), 3.4, 20)
    cyl(WHITE, (end[0], end[1], g1), (end[0], end[1], g1 + 7.0), 1.1, 16, r2=0.85)
    for k in range(2):
        cyl(GREENP if green else RED, (end[0], end[1], g1 + 1.5 + k * 2.6), (end[0], end[1], g1 + 2.6 + k * 2.6), 1.05 - k * 0.12, 16, r2=0.96 - k * 0.12)
    cyl(DARK, (end[0], end[1], g1 + 7.0), (end[0], end[1], g1 + 7.15), 1.3, 16)
    cyl(GLASS, (end[0], end[1], g1 + 7.15), (end[0], end[1], g1 + 8.2), 0.6, 12)
    cyl(GREENP if green else RED, (end[0], end[1], g1 + 8.2), (end[0], end[1], g1 + 8.9), 0.75, 12, r2=0.1)
    for k in range(12):
        a_ = k * math.pi / 6
        cyl(DARK, (end[0] + math.cos(a_) * 1.25, end[1] + math.sin(a_) * 1.25, g1 + 7.15), (end[0] + math.cos(a_) * 1.25, end[1] + math.sin(a_) * 1.25, g1 + 8.0), 0.02, 4)


for k, p in enumerate(C.breakwaters()):
    armour_line(p, 40 + k)


def hull(x, z, rot, seed, Ln=18.0, B=5.2, D=2.1, S=2.0, paint=None, wheel=True, heel=0.0, zoff=0.0, pitch=0.0):
    """Fishing boat: a lofted hull (antifouling below the waterline), deck, bulwarks, wheelhouse, mast, gantry, nets."""
    rr = random.Random(seed)
    paint = paint or rr.choice(BOATC)
    T = _xf((x, z, zoff), (pitch, heel, rot), (1, 1, 1))
    secs = []
    for t in np.linspace(0, 1, 14):
        hb = B / 2 * (1 - (max(0, t - 0.55) / 0.45) ** 1.8) * (0.86 + 0.14 * math.sin(min(t, 0.55) / 0.55 * math.pi / 2))
        hb = max(hb, 0.05)
        sh = S + 0.9 * (t ** 3)
        kd = D * (0.75 + 0.25 * math.sin(min(1, t * 1.6) * math.pi / 2)) * (1 - 0.6 * max(0, t - 0.8) / 0.2)
        y = -Ln / 2 + t * Ln
        pts = [(0.0, -kd), (hb * 0.55, -kd * 0.88), (hb * 0.9, -kd * 0.45), (hb, 0.12), (hb * 1.02, sh * 0.5), (hb * 1.0, sh)]
        secs.append([(px, y, pz) for px, pz in pts])
    for mat, (i0, i1) in ((ANTIF, (0, 3)), (paint, (3, 5))):
        for side in (-1, 1):
            V, F = [], []
            for s_, sec in enumerate(secs):
                for (px, y, pz) in sec[i0:i1 + 1]:
                    V.append((side * px, y, pz))
            m_ = i1 - i0 + 1
            for s_ in range(len(secs) - 1):
                for j in range(m_ - 1):
                    a0 = s_ * m_ + j
                    f = (a0, a0 + 1, a0 + m_ + 1, a0 + m_)
                    F.append(f if side > 0 else f[::-1])
            bput(mat, T(np.array(V, np.float32)), F)
    sec0 = secs[0]                                                           # transom
    tv = [(-p[0], p[1], p[2]) for p in sec0[::-1]] + [p for p in sec0[1:]]
    bput(paint, T(np.array(tv, np.float32)), [tuple(range(len(tv)))])
    deck_pts = [(sec[5][0], sec[5][1], sec[5][2] - 0.8) for sec in secs]
    V = [(-p[0] * 0.96, p[1], p[2]) for p in deck_pts] + [(p[0] * 0.96, p[1], p[2]) for p in deck_pts]
    nn = len(deck_pts)
    F = [(k, k + 1, nn + k + 1, nn + k) for k in range(nn - 1)]
    bput(WOODG, T(np.array(V, np.float32)), F)
    box_l(T, WHITE, (0, -Ln / 2 + 0.02, S - 0.2), (B * 0.86, 0.06, 0.18))
    # rubbing strake
    for side in (-1, 1):
        for s_ in range(len(secs) - 1):
            p0, p1 = secs[s_][4], secs[s_ + 1][4]
            cyl_l(T, DARK, (side * p0[0] * 1.03, p0[1], p0[2]), (side * p1[0] * 1.03, p1[1], p1[2]), 0.09, 5)
    if wheel:
        wy = Ln * 0.12
        box_l(T, WHITE, (0, wy, S + 0.5), (B * 0.6, 3.4, 2.6))
        box_l(T, GLASS, (0, wy + 1.72, S + 1.2), (B * 0.55, 0.05, 0.8))
        for e in (-1, 1):
            box_l(T, GLASS, (e * B * 0.301, wy + 0.6, S + 1.2), (0.05, 1.6, 0.7))
        box_l(T, paint if paint is not WHITE else NAVY, (0, wy, S + 1.86), (B * 0.66, 3.7, 0.16))
        cyl_l(T, WHITE, (0, wy - 0.5, S + 1.9), (0, wy - 0.5, S + 7.5), 0.09, 6)
        cyl_l(T, WHITE, (-0.9, wy - 0.5, S + 6.0), (0.9, wy - 0.5, S + 6.0), 0.05, 5)
        box_l(T, WHITE, (0, wy, S + 2.3), (1.2, 0.3, 0.12))                 # radar
        cyl_l(T, ORANGE, (B * 0.32, wy - 1.2, S + 2.0), (B * 0.32, wy - 1.2, S + 2.6), 0.32, 10)    # liferaft canister
        # stern gantry and net drum
        for e in (-1, 1):
            cyl_l(T, GALV, (e * B * 0.38, -Ln / 2 + 0.6, S - 0.8), (e * B * 0.3, -Ln / 2 + 0.9, S + 3.6), 0.1, 6)
        cyl_l(T, GALV, (-B * 0.3, -Ln / 2 + 0.9, S + 3.6), (B * 0.3, -Ln / 2 + 0.9, S + 3.6), 0.12, 6)
        cyl_l(T, rr.choice((NETM, NETO)), (-B * 0.32, -Ln / 2 + 2.6, S + 0.2), (B * 0.32, -Ln / 2 + 2.6, S + 0.2), 0.85, 14)
        for k in range(rr.randint(3, 8)):
            box_l(T, rr.choice((BLUEP, RED, ORANGE, WHITE)), (rr.uniform(-1.4, 1.4), rr.uniform(-Ln / 2 + 4, wy - 2.2), S - 0.6 + 0.25 * (k % 2)), (0.55, 0.8, 0.25))
        for side in (-1, 1):                                               # fenders hung over the side
            for y in (-Ln * 0.3, 0, Ln * 0.25):
                cyl_l(T, rr.choice((BLUEP, ORANGE)), (side * B / 2 * 1.06, y, S * 0.65), (side * B / 2 * 1.06, y, S * 0.65 - 0.9), 0.2, 8)
    return T


BOATS = []
br_ = random.Random(19)
for z_ in np.arange(-110.0, 111.0, 22.0):
    if abs(z_) < 12:
        continue
    Lb = br_.uniform(14, 20)
    xb = QX + 2.0 + Lb / 2
    hull(xb, z_ + br_.uniform(-1, 1), -math.pi / 2 + br_.uniform(-0.05, 0.05), int(z_ * 7) + 50, Ln=Lb, B=Lb * 0.3)
    cyl(ROPE, (QX + 0.2, z_ - 1.5, 3.4), (xb - Lb / 2 + 0.3, z_ - 1.0, 2.2), 0.04, 4)
    cyl(ROPE, (QX + 0.2, z_ + 2.0, 3.4), (xb - Lb / 2 + 0.3, z_ + 1.2, 2.2), 0.04, 4)
    BOATS.append((xb, z_, Lb))
# punts and dinghies on moorings in the basin, and pulled up on the bay shingle
for k in range(10):
    xb, zb = br_.uniform(170, 260), br_.uniform(-90, 90)
    if any(abs(zb - b[1]) < 6 and abs(xb - b[0]) < b[2] for b in BOATS):
        continue
    hull(xb, zb, br_.uniform(0, 6.28), 900 + k, Ln=br_.uniform(5, 8), B=2.2, D=0.6, S=0.7, wheel=False)
    cyl(CONC, (xb + 4, zb, -1.0), (xb + 4, zb, 0.2), 0.3, 8)
    blob(ORANGE, (xb + 4, zb, 0.2), (0.45, 0.45, 0.45), 990 + k, sub=2, amp=0.03)
for k in range(8):
    zb = br_.choice((-1, 1)) * br_.uniform(120, 150)
    xb = float(C.coast_x(zb)) - br_.uniform(3, 10)
    hull(xb, zb, br_.uniform(0, 6.28), 950 + k, Ln=br_.uniform(4.5, 6.5), B=1.9, D=0.5, S=0.6, wheel=False, paint=br_.choice(BOATC))
# quay clutter: fish boxes, creels, nets, pallets, a hand crane, a fuel pump, buoys, a forklift and a van
qr = random.Random(23)
for k in range(46):
    zq = qr.uniform(-112, 112)
    xq = qr.uniform(118, 128)
    g1 = gh(xq, zq)
    kind = qr.random()
    if kind < 0.35:                      # stack of fish boxes
        for j in range(qr.randint(2, 7)):
            cube((xq + 0.6 * (j // 3), zq, g1 + 0.15 + 0.3 * (j % 3)), (0.55, 0.85, 0.29), qr.choice((BLUEP, RED, ORANGE, WHITE, YELLOW)))
    elif kind < 0.6:                     # lobster creels
        for j in range(qr.randint(3, 9)):
            px, pz = xq + 0.9 * (j % 3), zq + 0.7 * ((j // 3) % 2)
            pzz = g1 + 0.3 + 0.62 * (j // 6)
            cube((px, pz, pzz), (0.85, 0.6, 0.55), NETM if j % 2 else NETO)
            cube((px, pz, pzz - 0.27), (0.9, 0.65, 0.06), DARK)
    elif kind < 0.75:                    # heap of net
        blob(qr.choice((NETM, NETO)), (xq, zq, g1 + 0.1), (qr.uniform(1.0, 2.0), qr.uniform(1.0, 2.0), 0.7), k + 7, sub=2, amp=0.45)
    elif kind < 0.85:                    # pallets and a tote
        cube((xq, zq, g1 + 0.08), (1.2, 1.0, 0.16), WOOD)
        cube((xq, zq, g1 + 0.6), (1.1, 1.0, 0.9), WHITE)
    elif kind < 0.92:                    # orange buoys
        for j in range(qr.randint(2, 5)):
            blob(ORANGE, (xq + qr.uniform(-1, 1), zq + qr.uniform(-1, 1), g1 + 0.35), (0.4, 0.4, 0.4), k * 3 + j, sub=2, amp=0.03)
    else:                                # rope coil
        cyl(ROPE, (xq, zq, g1), (xq, zq, g1 + 0.25), 0.6, 14)
for k, zc_ in enumerate((-62.0, 62.0)):     # small hand crane on the quay edge
    g1 = gh(128.5, zc_)
    cube((128.5, zc_, g1 + 0.3), (1.6, 1.6, 0.6), CONC)
    cyl(YELLOW, (128.5, zc_, g1 + 0.6), (128.5, zc_, g1 + 4.5), 0.22, 10)
    cyl(YELLOW, (128.5, zc_, g1 + 4.3), (133.0, zc_, g1 + 6.0), 0.15, 8)
    cyl(ROPE, (133.0, zc_, g1 + 6.0), (133.0, zc_, g1 + 2.5), 0.02, 4)
    cube((133.0, zc_, g1 + 2.4), (0.25, 0.25, 0.3), STEEL)
g1 = gh(126, -136)
cube((126, -136, g1 + 0.9), (0.7, 0.9, 1.8), RED)
cube((126, -136, g1 + 1.95), (0.8, 1.0, 0.1), WHITE)
print('town', round(time.time() - t0, 1), flush=True)


# =========================================================== street life: parked cars, bins, planters, signs
HEDGEM = wmat('pot_plant', (0.08, 0.16, 0.04), 0.7, streak=False, var=0.7)


def car(x, z, rot, seed):
    rr = random.Random(seed)
    T = _xf((x, z, gh(x, z)), (0, 0, rot), (1, 1, 1))
    pm = rr.choice((RED, BLUEP, GREENP, NAVY, WHITE, CREAM, DARK, GALV))
    box_l(T, pm, (0, 0, 0.62), (4.1, 1.75, 0.62))
    box_l(T, pm, (0.25, 0, 0.98), (3.9, 1.72, 0.2))
    prof_solid(GLASS, [(-1.1, 1.05), (1.0, 1.05), (0.55, 1.5), (-0.85, 1.5)], 1.62, T)
    box_l(T, pm, (-0.15, 0, 1.52), (1.45, 1.6, 0.06))
    for ex in (-1.3, 1.35):
        for ey in (-1, 1):
            cyl_l(T, TYRE, (ex, ey * 0.72, 0.33), (ex, ey * 0.92, 0.33), 0.33, 12)
    box_l(T, WHITE, (2.06, 0, 0.6), (0.04, 0.5, 0.12))
    for ey in (-0.6, 0.6):
        box_l(T, GLASS, (2.05, ey, 0.75), (0.04, 0.3, 0.12))
        box_l(T, RED, (-2.06, ey, 0.78), (0.04, 0.3, 0.12))


cr2 = random.Random(31)
ncar = 0
for (xe, hh) in C.TERR[1:]:
    zt = float(C.town_half(xe)) - 12.0
    for k in range(int(zt / 9)):
        z_ = cr2.uniform(-zt, zt)
        if not RAMPS_OK(z_) or abs(z_) < 12 or cr2.random() < 0.4:
            continue
        car(xe - 2.2, z_, math.pi / 2 + cr2.choice((0, math.pi)), 600 + ncar)
        ncar += 1
for k in range(8):
    z_ = cr2.uniform(-105, 105)
    if abs(z_ - 40) < 18 or abs(z_ + 40) < 18:
        continue
    car(cr2.uniform(117, 121), z_, cr2.uniform(0, 6.28), 700 + k)
# wheelie bins and potted plants by the house doors, street name plates
for k, (x, z, w, d, h) in enumerate(HOUSES):
    rr = random.Random(5000 + k)
    fx = x + w / 2
    g1 = gh(fx + 1, z)
    if rr.random() < 0.35:
        cube((fx + 0.5, z + d / 2 - 0.6, g1 + 0.55), (0.7, 0.6, 1.1), rr.choice((GREENP, DARK, BLUEP)))
    if rr.random() < 0.35:
        cyl(TERRA, (fx + 0.4, z - d / 2 + 0.6, g1), (fx + 0.4, z - d / 2 + 0.6, g1 + 0.5), 0.3, 10, r2=0.36)
        blob(HEDGEM, (fx + 0.4, z - d / 2 + 0.6, g1 + 0.7), (0.4, 0.4, 0.35), k, sub=1, amp=0.4)


# =========================================================== shore village: cottages on the sea wall north and south of the harbour
t0 = time.time()
COTTAGE = RENDER + [GRANITE, GRANITE]
for k, (x, z, w, d, h, kind, r) in enumerate(C.shore_buildings()):
    rr = random.Random(7000 + k)
    building(x, z, w, d, h, 7000 + k, rot=r, wall=rr.choice(COTTAGE), shop=(h > 7 and rr.random() < 0.18), back_windows=rr.random() < 0.5)
# sea wall: granite face with a curved coping, gaps for the slipways, railings and lamps along the promenade
for sg in (1, -1):
    a_list = np.arange(C.VILLAGE_Z[0] - 8.0, C.VILLAGE_Z[1] - 12.0, 2.0)
    for a in a_list:
        z0, z1 = a * sg, (a + 2.0) * sg
        if any(abs(a + 1.0 - sl) < 4.0 for sl in C.SLIPS):
            continue
        x0 = float(C.coast_x(z0)) - C.SEAWALL
        x1 = float(C.coast_x(z1)) - C.SEAWALL
        vt = float(C.village_t((z0 + z1) / 2))
        if vt < 0.6:
            continue
        top_ = C.VILLAGE_H + 0.05
        wall_run(GRANITE_W, x0 + 0.6, z0, x1 + 0.6, z1, -0.5, top_, 1.4)
        wall_run(GRANITE, x0 + 0.2, z0, x1 + 0.2, z1, top_, top_ + 0.95, 0.55)
        if int(a) % 16 == 0:
            lamp(x0 - 0.8, z0, base=top_)
        if int(a) % 22 == 6:                                        # bench facing the sea
            g1 = top_
            hd = math.atan2(z1 - z0, x1 - x0)
            bx, bz = x0 - 1.6, z0
            cube((bx, bz, g1 + 0.47), (2.0, 0.5, 0.06), WOOD, rot=(0, 0, hd))
            cube((bx - 0.3 * math.cos(hd + math.pi / 2), bz - 0.3 * math.sin(hd + math.pi / 2), g1 + 0.75), (2.0, 0.06, 0.45), WOOD, rot=(0, 0, hd))
    # slipways: concrete ramps from the promenade down onto the beach, with boats hauled up
    for sl in C.SLIPS:
        zs = sl * sg
        cxs = float(C.coast_x(zs))
        for t in np.arange(0, C.SEAWALL + 6, 1.0):
            xx = cxs - C.SEAWALL + t
            hh = max(-0.6, C.VILLAGE_H - t * (C.VILLAGE_H + 0.6) / (C.SEAWALL + 5))
            cube((xx, zs, hh - 0.4), (1.05, 5.0, 0.8), CONC)
        for e in (-1, 1):
            wall_run(GRANITE, cxs - C.SEAWALL + 0.6, zs + e * 3.0, cxs - C.SEAWALL + 6, zs + e * 3.0, -0.5, C.VILLAGE_H + 0.9, 0.6)
        br3 = random.Random(int(sl))
        for j in range(2):
            zb = zs + br3.uniform(5, 14) * br3.choice((-1, 1))
            xb = float(C.coast_x(zb)) - br3.uniform(4, 10)
            hull(xb, zb, br3.uniform(0, 6.28), 1100 + int(sl) + j + (0 if sg > 0 else 50), Ln=br3.uniform(4.5, 7), B=2.0, D=0.5, S=0.6, wheel=False)
# village clutter: creels and nets by the doors, washing lines, a phone box, parked cars on the lane
vr = random.Random(77)
for k, (x, z, w, d, h, kind, r) in enumerate(C.shore_buildings()):
    cs, sn = math.cos(r), math.sin(r)
    fx, fz = x + cs * (w / 2 + 1.2), z + sn * (w / 2 + 1.2)
    g1 = gh(fx, fz)
    q = vr.random()
    if q < 0.25:
        for j in range(vr.randint(2, 6)):
            px, pz = fx - sn * (j % 3) * 0.95, fz + cs * (j % 3) * 0.95
            pzz = g1 + 0.3 + 0.62 * (j // 3)
            cube((px, pz, pzz), (0.6, 0.85, 0.55), NETM if j % 2 else NETO, rot=(0, 0, r))
    elif q < 0.35:
        blob(vr.choice((NETM, NETO)), (fx, fz, g1 + 0.1), (1.2, 1.0, 0.5), k + 3, sub=2, amp=0.45)
    elif q < 0.5:
        car(fx + cs * 1.8, fz + sn * 1.8, r + math.pi / 2, 800 + k)
    elif q < 0.6:
        cube((fx, fz, g1 + 0.55), (0.6, 0.7, 1.1), vr.choice((GREENP, DARK, BLUEP)), rot=(0, 0, r))
print('village', round(time.time() - t0, 1), flush=True)

# =========================================================== the hillside: retaining walls, stairs, lanes, gardens
t0 = time.time()
TRACK = [np.array([(p_[0], p_[1]) for p_ in rp]) for rp in C.ramps()]
WALLS_D = C.hill_levels()
WALLS_AB = []
_dd = np.linspace(C.HILL_D0, C.HILL_D0 + C.HILL_RUN, 40000)
_uu = C.hill_u(_dd)
for k_ in range(len(WALLS_D)):
    WALLS_AB.append((float(_dd[np.searchsorted(_uu, k_ + 0.86)]), float(_dd[min(np.searchsorted(_uu, k_ + 1.0), len(_dd) - 1)])))
HOUSES = C.shore_buildings()


def frame(z_):
    """Tangent slope, seaward normal angle and stretch of the x-offset contours at z."""
    tx = (float(C.coast_x(z_ + 0.5)) - float(C.coast_x(z_ - 0.5)))
    return tx, math.atan2(-tx, 1.0), math.hypot(1.0, tx)


def cpt(z_, D_):
    return float(C.coast_x(z_)) - D_, z_


def in_house(x_, z_, m=1.5):
    for (hx, hz, w, d, h, kind, r) in HOUSES:
        if abs(hx - x_) > 14 or abs(hz - z_) > 14:
            continue
        dx, dz = x_ - hx, z_ - hz
        u = dx * math.cos(r) + dz * math.sin(r)
        v = -dx * math.sin(r) + dz * math.cos(r)
        if abs(u) < w / 2 + m and abs(v) < d / 2 + m:
            return True
    return False


def near_track(x_, z_):
    return min(seg_d(x_, z_, P_) for P_ in TRACK)


def flight(x0, z0, ang, n_, lo, hi, width=2.2):
    """A straight flight of granite steps climbing along direction ang from (x0, z0) at height lo to hi, with side walls."""
    nst = max(3, int((hi - lo) / 0.18))
    ca, sa = math.cos(ang), math.sin(ang)
    for j in range(nst):
        top = lo + (j + 1) * (hi - lo) / nst
        px, pz = x0 + ca * (j + 0.5) * 0.3, z0 + sa * (j + 0.5) * 0.3
        cube((px, pz, (lo - 0.4 + top) / 2), (0.31, width, top - lo + 0.4), GRANITE, rot=(0, 0, ang))
        for e in (-1, 1):
            cube((px - sa * e * (width / 2 + 0.18), pz + ca * e * (width / 2 + 0.18), (lo - 0.4 + top + 0.85) / 2), (0.31, 0.36, top + 0.85 - lo + 0.4), GRANITE, rot=(0, 0, ang))
    return nst * 0.3


nw = 0
for sg in (1, -1):
    for k_, (da, db) in enumerate(WALLS_AB):
        dmid = (da + db) / 2
        zs = np.arange(C.VILLAGE_Z[0] - 10.0, C.VILLAGE_Z[1] - 4.0, 2.0)
        for a in zs:
            z0, z1 = a * sg, (a + 2.0) * sg
            zm = (z0 + z1) / 2
            if float(C.village_t(zm)) < 0.55:
                continue
            tx, r, kk = frame(zm)
            xm, _ = cpt(zm, dmid)
            if near_track(xm, zm) < 8.0:
                continue
            lo = gh(*cpt(zm, da - 3.0))
            hi = gh(*cpt(zm, db + 2.6))
            if hi - lo < 1.5:
                continue
            # the wall fills the terrain step from just seaward of its foot to the edge of the terrace above;
            # its top stays just under the lane surface so the lane paving runs right up to the parapet
            d0w, d1w = da - 2.1, db + 2.1          # covers the 2 m terrain-grid ramp either side
            T = (d1w - d0w) / kk
            x0, _ = cpt(z0, (d0w + d1w) / 2)
            x1, _ = cpt(z1, (d0w + d1w) / 2)
            wall_run(GRANITE, x0, z0, x1, z1, lo - 0.6, hi - 0.03, T)
            # parapet on the seaward edge of the wall top, broken where the public stair arrives
            if abs(a + 1.0 - C.STAIRS_Z) > 1.8:
                dp = d0w + 0.3 * kk
                xp0, _ = cpt(z0, dp)
                xp1, _ = cpt(z1, dp)
                wall_run(GRANITE, xp0, z0, xp1, z1, hi - 0.1, hi + 0.95, 0.5)
            nw += 1
            # lamps along the terrace lane
            if int(a) % 26 == (k_ * 7) % 26:
                lx, lz = cpt(zm, db + 1.6)
                lamp(lx, lz, h=3.6, base=hi)
        # the public stair: a flight straight up the face of every wall at STAIRS_Z
        zst = C.STAIRS_Z * sg
        tx, r, kk = frame(zst)
        lo = gh(*cpt(zst, da - 3.0))
        hi = gh(*cpt(zst, db + 2.6))
        run = (hi - lo) / 0.18 * 0.3
        fx, fz = cpt(zst, da - 2.1)
        fx, fz = fx + math.cos(r) * run, fz + math.sin(r) * run          # foot of the flight, out on the terrace below
        flight(fx, fz, r + math.pi, None, lo, hi, width=2.6)
        # side flights along the wall face, Naples-style scalette, two per wall per side
        for m_ in range(2):
            zf = (C.VILLAGE_Z[0] + 22 + ((k_ * 41 + m_ * 83) % 150)) * sg
            if abs(abs(zf) - C.STAIRS_Z) < 14 or float(C.village_t(zf)) < 0.8:
                continue
            tx, r, kk = frame(zf)
            px, pz = cpt(zf, da - 2.1)
            if near_track(px, pz) < 14:
                continue
            px, pz = px + math.cos(r) * 1.3, pz + math.sin(r) * 1.3
            lo = gh(*cpt(zf, da - 3.0))
            hi = gh(*cpt(zf, db + 2.6))
            ang = r + math.pi / 2 * (1 if (k_ + m_) % 2 else -1)
            flight(px, pz, ang, None, lo, hi, width=1.6)
print('hill walls', nw, round(time.time() - t0, 1), flush=True)

# gardens: lemon and olive trees, stone pines, bougainvillea and hedges on every terrace; palms along the promenade
CITRUS = [tree_objects('citrus%d' % k, lambda k=k: TR.broadleaf(620 + k, h=4.2 + k * 0.6, leaf=(0.16, 0.3, 0.1), density=1.5)) for k in range(3)]
OLIVE = [tree_objects('olive%d' % k, lambda k=k: TR.broadleaf(640 + k, h=5.5 + k * 0.7, leaf=(0.36, 0.42, 0.3), density=0.9)) for k in range(3)]
BOUG = [tree_objects('boug%d' % k, lambda k=k: TR.bush(660 + k, s=1.3 + 0.2 * k, tint=(0.62, 0.14, 0.38))) for k in range(2)]
PALMS = [tree_objects('palm%d' % k, lambda k=k: TR.palm(680 + k, h=9.0 + k * 1.5)) for k in range(2)]
gr = random.Random(505)
ntree = 0
lanes_ab = [(C.SEAWALL - 1, 23.5), (37.0, 42.5)] + [(db_ - 1.0, dw_ + 4.5) for (da_, db_), dw_ in zip(WALLS_AB, WALLS_D)]
for sg in (1, -1):
    for k in range(int((C.VILLAGE_Z[1] - C.VILLAGE_Z[0]) * C.HILL_RUN / 28)):
        a = gr.uniform(C.VILLAGE_Z[0] - 4, C.VILLAGE_Z[1] - 8)
        z_ = a * sg
        D_ = gr.uniform(C.HILL_D0 + 1, C.HILL_D0 + C.HILL_RUN - 2)
        if float(C.village_t(z_)) < 0.6 or abs(a - C.STAIRS_Z) < 4.5:
            continue
        if any(lo_ - 0.5 < D_ < hi_ + 0.5 for lo_, hi_ in lanes_ab) or any(da_ - 3.0 < D_ < db + 1.0 for da_, db in WALLS_AB):
            continue
        x_, _ = cpt(z_, D_)
        if near_track(x_, z_) < 10 or in_house(x_, z_, 1.8):
            continue
        q = gr.random()
        if q < 0.32:
            place_tree(gr.choice(CITRUS), x_, z_, gr.uniform(0.8, 1.1), gr.uniform(0, 6.28), sink=0.3)
        elif q < 0.5:
            place_tree(gr.choice(OLIVE), x_, z_, gr.uniform(0.7, 1.0), gr.uniform(0, 6.28), (gr.uniform(-0.12, 0.12), gr.uniform(-0.15, 0.0)), sink=0.3)
        elif q < 0.58:
            place_tree(gr.choice(PINES), x_, z_, gr.uniform(0.75, 1.0), gr.uniform(0, 6.28), (0, gr.uniform(-0.18, -0.05)), sink=0.4)
        elif q < 0.78:
            place_tree(gr.choice(HEDGE), x_, z_, gr.uniform(0.6, 1.0), gr.uniform(0, 6.28), sink=0.4)
        else:
            place_tree(gr.choice(BOUG), x_, z_, gr.uniform(0.7, 1.1), gr.uniform(0, 6.28), sink=0.3)
        ntree += 1
    # palms on the promenade behind the sea wall
    for a in np.arange(C.VILLAGE_Z[0] + 6, C.VILLAGE_Z[1] - 14, 17.0):
        z_ = (a + gr.uniform(-2, 2)) * sg
        if any(abs(a - sl) < 6 for sl in C.SLIPS) or float(C.village_t(z_)) < 0.7:
            continue
        x_, _ = cpt(z_, C.SEAWALL + 3.5)
        place_tree(gr.choice(PALMS), x_, z_, gr.uniform(0.85, 1.1), gr.uniform(0, 6.28), (gr.uniform(-0.06, 0.06), gr.uniform(-0.1, 0.0)), sink=0.3)
        cyl(GRANITE, (x_, z_, C.VILLAGE_H - 0.2), (x_, z_, C.VILLAGE_H + 0.45), 0.9, 10)
        ntree += 1
print('hill gardens', ntree, round(time.time() - t0, 1), flush=True)



# =========================================================== coast: cliff rock, boulders, sea stacks, beach detail
t0 = time.time()
cr = random.Random(61)
CLIFFPTS = []
for k in range(26000):
    x_, z_ = cr.uniform(-100, 600), cr.uniform(-600, 600)
    d_ = float(C.coast_x(z_)) - x_
    if d_ < -6 or d_ > float(C.shelf_w(z_)) + C.CLIFF + 6:
        continue
    if float(C.town_half(x_)) + 20 > abs(z_) and x_ > -100:
        continue
    if seg_d(x_, z_, np.array([(p[0], p[1]) for p in C.ramps()[0]])) < 9 or any(seg_d(x_, z_, np.array([(p_[0], p_[1]) for p_ in rp])) < 9 for rp in C.ramps()):
        continue
    CLIFFPTS.append((x_, z_, d_))
nrk = 0
for (x_, z_, d_) in CLIFFPTS:
    g1 = gh(x_, z_)
    bw = float(C.shelf_w(z_))
    if float(C.village_t(z_)) > 0.2 and C.SEAWALL - 2 < d_ < bw + C.CLIFF + 4:
        continue
    if bw - 2 < d_ < bw + C.CLIFF + 2:
        # on the cliff face: big slabs bedded into the slope, following the strata
        if cr.random() < 0.16 and g1 < C.PL - 8:
            place_tree(ROCKC[cr.randrange(6)], x_, z_, (cr.uniform(1.2, 2.2), cr.uniform(1.2, 2.2), cr.uniform(0.9, 1.6)), cr.uniform(0, 6.28),
                       (cr.uniform(-0.25, 0.25), cr.uniform(-0.25, 0.25)), sink=2.0)
            nrk += 1
    elif d_ <= bw - 2:
        if d_ > bw - 12 and cr.random() < 0.09:          # talus at the cliff foot
            place_tree(ROCKC[cr.randrange(6)], x_, z_, cr.uniform(0.6, 1.4), cr.uniform(0, 6.28), (cr.uniform(-0.3, 0.3), cr.uniform(-0.3, 0.3)), sink=0.6)
            nrk += 1
        elif cr.random() < 0.012:
            place_tree(ROCKW[cr.randrange(6)], x_, z_, cr.uniform(0.3, 0.9), cr.uniform(0, 6.28), (cr.uniform(-0.4, 0.4), cr.uniform(-0.4, 0.4)), sink=0.4)
        if d_ < 4 and cr.random() < 0.06:                # wrack line of weed and driftwood along the tide mark
            blob(SEAWEED, (x_, z_, g1 + 0.02), (cr.uniform(0.6, 2.0), cr.uniform(0.3, 0.8), 0.08), k + int(x_ * 13), sub=1, amp=0.5)
        if 3 < d_ < 12 and cr.random() < 0.01:
            a_ = cr.uniform(0, 6.28)
            L_ = cr.uniform(2, 6)
            cyl(WOODG, (x_, z_, g1 + 0.12), (x_ + math.cos(a_) * L_, z_ + math.sin(a_) * L_, gh(x_ + math.cos(a_) * L_, z_ + math.sin(a_) * L_) + 0.12), 0.14, 6)
    else:
        # cliff top: gorse in flower and thrift along the edge
        if cr.random() < 0.18:
            place_tree((GORSEF if cr.random() < 0.45 else GORSE)[cr.randrange(2)], x_, z_, cr.uniform(0.8, 1.4), cr.uniform(0, 6.28), sink=0.2)
print('cliff rocks', nrk, flush=True)
# sea stacks off the headlands, and reefs in the shallows: cover for robots wading round the point
for sz in (1, -1):
    for (sx_, sz_, s_, hz) in ((505, 352, 3.2, 3.8), (486, 418, 2.2, 2.6), (548, 395, 1.6, 1.8), (455, 300, 1.4, 1.2)):
        place_tree(ROCKC[(sx_ + sz_) % 6], sx_, sz_ * sz, (s_, s_, hz * 2.0), cr.uniform(0, 6.28), (0, 0), sink=2.0, base=gh(sx_, sz_ * sz))
    for k in range(40):
        x_, z_ = cr.uniform(330, 560), sz * cr.uniform(150, 560)
        if float(C.ground(np.array(x_), np.array(z_))) > -0.5 or float(C.noise(np.array(x_), np.array(z_), 0.012, 5.5)) < 0.25:
            continue
        place_tree(ROCKW[cr.randrange(6)], x_, z_, cr.uniform(0.6, 1.6), cr.uniform(0, 6.28), (cr.uniform(-0.3, 0.3), cr.uniform(-0.3, 0.3)), sink=0.8)
# timber groynes across the beaches north and south of the town
for sz in (1, -1):
    for zg in (205, 330, 455, 520):
        cxg = float(C.coast_x(zg * sz))
        for t in np.arange(-(C.SEAWALL - 1.5) if float(C.village_t(zg)) > 0.1 else -26, 8, 0.9):
            x_ = cxg + t
            g1 = gh(x_, zg * sz)
            if g1 > 5:
                continue
            cyl(WOODG, (x_, zg * sz, g1 - 1.0), (x_, zg * sz, max(g1, -2) + 1.6 + 0.3 * math.sin(t)), 0.16, 6)
        cube((cxg - 9, zg * sz + 0.25, gh(cxg - 9, zg * sz) + 0.6), (30, 0.12, 1.0), WOODG)
# cliff roads: granite parapet on the drop side, a rail fence above the beach
for rp in C.ramps():
    rp = np.asarray(rp, float)
    for a_, b_ in zip(rp[:-1], rp[1:]):
        ab = b_[:2] - a_[:2]
        Ln = float(np.hypot(*ab))
        u = ab / Ln
        nv = np.array([u[1], -u[0]]) * (1 if rp[0][1] < 0 else -1)
        for t in np.arange(0, Ln, 3.0):
            p0 = a_[:2] + u * t + nv * 5.2
            p1 = a_[:2] + u * min(Ln, t + 3.0) + nv * 5.2
            h0 = a_[2] + (b_[2] - a_[2]) * t / Ln
            h1 = a_[2] + (b_[2] - a_[2]) * min(Ln, t + 3.0) / Ln
            cube(((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, (h0 + h1) / 2 + 0.2), (math.hypot(*(p1 - p0)) + 0.05, 0.55, 1.4), FIELDST, rot=(0, -math.atan2(h1 - h0, 3.0), math.atan2(u[1], u[0])))


# =========================================================== plateau: dry-stone walls, gates, hedges, trees
def drystone(P_, seed):
    """Cornish-style dry-stone wall: battered faces of field stone, a row of upright coping stones, gateways."""
    rr = random.Random(seed)
    P_ = np.asarray(P_, float)
    acc = 0.0
    for a_, b_ in zip(P_[:-1], P_[1:]):
        ab = b_ - a_
        Ln = float(np.hypot(*ab))
        u = ab / Ln
        hd = math.atan2(u[1], u[0])
        gates = [rr.uniform(20, Ln - 20)] if Ln > 60 and rr.random() < 0.7 else []
        t = 0.0
        while t < Ln:
            if any(abs(t - gt) < 2.5 for gt in gates):
                t += 0.5
                continue
            c_ = a_ + u * (t + 0.75)
            if near_road(c_[0], c_[1], 5.0) or (C.coast_x(c_[1]) - c_[0]) < float(C.shelf_w(c_[1])) + C.CLIFF + 6 or (abs(c_[0] - C.FARM[0]) < 55 and abs(c_[1] - C.FARM[1]) < 75):
                t += 1.5
                continue
            g1 = gh(*c_)
            hw = 1.25 + 0.12 * math.sin(t * 0.3 + seed)
            cube((c_[0], c_[1], g1 + hw / 2 - 0.2), (1.55, 1.0, hw + 0.4), FIELDST, rot=(0, 0, hd))
            cube((c_[0], c_[1], g1 + hw - 0.05), (1.55, 0.62, 0.3), FIELDST, rot=(0, 0, hd))
            for j in range(4):
                q_ = a_ + u * (t + 0.2 + j * 0.38)
                cube((q_[0], q_[1], g1 + hw + 0.2), (0.16, 0.5, rr.uniform(0.3, 0.45)), FIELDST, rot=(rr.uniform(-0.15, 0.15), rr.uniform(-0.12, 0.12), hd + rr.uniform(-0.1, 0.1)))
            if rr.random() < 0.06:
                place_tree(HEDGE[rr.randrange(4)], c_[0] + rr.uniform(-1.5, 1.5), c_[1] + rr.uniform(-1.5, 1.5), rr.uniform(0.8, 1.3), rr.uniform(0, 6.28), sink=0.3)
            t += 1.5
        for gt in gates:                                   # granite gate posts and a galvanised five-bar gate, left open
            for e in (-2.4, 2.4):
                q_ = a_ + u * (gt + e)
                g1 = gh(*q_)
                cube((q_[0], q_[1], g1 + 0.6), (0.4, 0.4, 1.8), GRANITE, rot=(0, 0, hd))
            q_ = a_ + u * (gt - 2.2)
            g1 = gh(*q_)
            ang = hd + rr.uniform(0.6, 1.4)
            for j in range(5):
                e_ = q_ + np.array([math.cos(ang), math.sin(ang)]) * 4.0
                cyl(GALV, (q_[0], q_[1], g1 + 0.3 + j * 0.24), (e_[0], e_[1], g1 + 0.3 + j * 0.24), 0.03, 5)
            cyl(GALV, (q_[0], q_[1], g1 + 0.2), (q_[0], q_[1], g1 + 1.4), 0.04, 5)


for k, p in enumerate(C.field_walls()):
    drystone(p, 100 + k)
# wind-bent trees in copses and along the lanes, all leaning away from the sea
tr = np.random.default_rng(5)
pts = tr.uniform(-680, 300, (16000, 2))
pts[:, 1] = tr.uniform(-680, 680, len(pts))
hgt = C.ground(pts[:, 0], pts[:, 1])
cop = C.noise(pts[:, 0], pts[:, 1], 0.01, 6.6)
ok = (hgt > 40) & (cop > 0.33) & (np.abs(pts[:, 1]) > 60)
ntree = 0
rt = random.Random(9)
for (x_, z_), cv in zip(pts[ok], cop[ok]):
    if near_road(x_, z_, 9) or (float(C.coast_x(z_)) - x_) < float(C.shelf_w(z_)) + C.CLIFF + 10:
        continue
    if abs(x_ - C.FARM[0]) < 60 and abs(z_ - C.FARM[1]) < 75:
        continue
    if x_ > -120 and abs(z_) < float(C.town_half(x_)) + 20:
        continue
    if rt.random() < 0.3 + (cv - 0.33) * 2:
        lean = -rt.uniform(0.08, 0.22)
        if rt.random() < 0.8:
            place_tree(OAKS[rt.randrange(5)], x_, z_, rt.uniform(0.8, 1.25), rt.uniform(0, 6.28), (0, lean), sink=0.4)
        else:
            place_tree(PINES[rt.randrange(3)], x_, z_, rt.uniform(0.8, 1.1), rt.uniform(0, 6.28), (0, lean * 0.6), sink=0.4)
        ntree += 1
        if ntree > MAXT:
            break
print('trees', ntree, flush=True)
# telegraph poles along the coast road
zz = np.arange(-600, 601, 45.0)
prev = None
for z_ in zz:
    x_ = -150 - 30 * math.cos(z_ / 260.0) - 6.5
    g1 = gh(x_, z_)
    top_ = (x_, z_, g1 + 8.0)
    cyl(WOOD, (x_, z_, g1 - 0.5), top_, 0.14, 7, r2=0.11)
    cube((x_, z_, g1 + 7.6), (1.4, 0.12, 0.12), WOOD)
    if prev is not None:
        for e in (-0.6, 0.6):
            cyl(DARK, (prev[0] + e, prev[1], prev[2] - 0.35), (top_[0] + e, top_[1], top_[2] - 0.35), 0.012, 3)
    prev = top_


def crop_at(x, z):
    ci = int(np.searchsorted(XL, x)) * 13 + int(np.searchsorted(ZL, z))
    return CROPS[int((math.sin(ci * 12.9898) * 43758.5453) % 1.0 * len(CROPS))]


# round bales in the stubble and hay fields, some wrapped, some stacked by the gate
hb = random.Random(3)
nb = 0
for k in range(6000):
    x_, z_ = hb.uniform(-590, -130), hb.uniform(-590, 590)
    if abs(z_) < 70 or crop_at(x_, z_) not in (0.5, 0.75) or near_road(x_, z_, 8):
        continue
    if hb.random() < 0.25:
        g1 = gh(x_, z_)
        a_ = hb.uniform(0, 6.28)
        dx, dz = math.cos(a_) * 0.65, math.sin(a_) * 0.65
        cyl(BALEW if hb.random() < 0.3 else STRAW, (x_ - dx, z_ - dz, g1 + 0.7), (x_ + dx, z_ + dz, g1 + 0.7), 0.78, 14)
        nb += 1
    if nb > 160:
        break


# =========================================================== farm: farmhouse, barns, windmill, silo, yard
fr = random.Random(12)
for k, (x_, z_, w, d, h, kind) in enumerate(C.farm_buildings()):
    if kind == 'farmhouse':
        building(x_, z_, d, w, h, 4000, rot=math.pi / 2, wall=GRANITE, roof=SLATE, pitch=0.62, back_windows=True)
    elif kind == 'barn':
        T, gc, top, rise = building(x_, z_, d, w, h, 4100 + k, rot=math.pi / 2, wall=FIELDST, roof=TIN, pitch=0.35, floors=-1, chimneys=False,
                                    back_windows=False, dormers=False)
        for side in (-1, 1):
            box_l(T, WOOD, (side * (d / 2 + 0.05), 0, gc + 2.2), (0.12, 4.5, 4.4))
            box_l(T, WOOD, (side * (d / 2 + 0.06), 0, gc + 2.2), (0.12, 0.15, 4.4))
        for y in np.linspace(-w / 2 + 2, w / 2 - 2, 4):
            box_l(T, GLASS, (d / 2 + 0.02, y, gc + 4.6), (0.04, 0.5, 0.5))
    elif kind == 'windmill':
        g1 = gh(x_, z_) - 0.5
        cyl(FIELDST, (x_, z_, g1), (x_, z_, g1 + h), w / 2, 24, r2=w / 2 * 0.68)
        for k2 in range(3):
            cyl(WHITE, (x_ + w * 0.35 * 0.99, z_, g1 + 3 + k2 * 5), (x_ + w * 0.35 + 0.05, z_, g1 + 3 + k2 * 5), 0.4, 6)
        blob(SLATE, (x_, z_, g1 + h), (w * 0.38, w * 0.38, 2.2), 31, sub=2, amp=0.03, flat=0.0)
        ax_ = Vector((0.82, -0.57, 0.0))                 # cap turned into the wind off the sea (east-south-east)
        sd_ = Vector((-ax_.y, ax_.x, 0.0))
        up_ = Vector((0, 0, 1))
        hub = Vector((x_, z_, g1 + h - 0.2)) + ax_ * (w * 0.42 + 1.2)
        cyl(WOOD, hub - ax_ * 2.2, hub, 0.3, 8)
        for a_ in (0.35, 0.35 + math.pi / 2, 0.35 + math.pi, 0.35 + 3 * math.pi / 2):
            arm = sd_ * math.cos(a_) + up_ * math.sin(a_)
            crs = sd_ * -math.sin(a_) + up_ * math.cos(a_)
            cyl(WOOD, hub, hub + arm * 9.0 + ax_ * 0.1, 0.12, 5)
            for j in range(9):
                t = 1.5 + j * 0.85
                p_ = hub + arm * t + crs * 0.55 + ax_ * 0.1
                cyl(WOODG, p_ - crs * 0.5, p_ + crs * 0.55, 0.035, 4)
            for e in (0.05, 1.05):
                p0_ = hub + arm * 1.4 + crs * e + ax_ * 0.12
                cyl(WOODG, p0_, p0_ + arm * 7.6, 0.04, 4)
        box_l(T_of(x_, z_, 0), WOOD, (w * 0.46, 0, g1 + 1.1), (0.1, 1.0, 2.0))
    elif kind == 'silo':
        g1 = gh(x_, z_) - 0.3
        cyl(GALV, (x_, z_, g1), (x_, z_, g1 + h), w / 2, 24)
        blob(GALV, (x_, z_, g1 + h), (w / 2, w / 2, 1.4), 33, sub=2, amp=0.0, flat=0.0)
        for k2 in range(int(h / 1.2)):
            cyl(GALV, (x_, z_, g1 + k2 * 1.2), (x_, z_, g1 + k2 * 1.2 + 0.06), w / 2 + 0.04, 24, caps=False)
        for k2 in range(int(h / 0.4)):
            cyl(DARK, (x_ + w / 2 + 0.25, z_ - 0.25, g1 + k2 * 0.4), (x_ + w / 2 + 0.25, z_ + 0.25, g1 + k2 * 0.4), 0.02, 4)


def tractor(x, z, rot, seed):
    T = _xf((x, z, gh(x, z)), (0, 0, rot), (1, 1, 1))
    pm = random.Random(seed).choice((RED, GREENP, BLUEP))
    box_l(T, pm, (0.8, 0, 1.4), (2.6, 1.1, 1.0))
    box_l(T, pm, (-0.9, 0, 1.4), (1.2, 1.4, 0.9))
    box_l(T, GLASS, (-1.0, 0, 2.6), (1.4, 1.4, 1.5))
    box_l(T, pm, (-1.0, 0, 3.4), (1.6, 1.6, 0.12))
    cyl_l(T, DARK, (1.6, 0, 1.9), (1.6, 0, 3.1), 0.06, 6)
    for e in (-1, 1):
        cyl_l(T, TYRE, (-1.3, e * 0.8, 0.85), (-1.3, e * 1.35, 0.85), 0.85, 16)
        cyl_l(T, TYRE, (1.5, e * 0.7, 0.5), (1.5, e * 1.05, 0.5), 0.5, 14)


tractor(C.FARM[0] + 10, C.FARM[1] - 6, 0.7, 1)
for sg_ in (1, -1):
    for k in range(8):                                         # stacked bales beside the yard
        x_, z_ = C.FARM[0] - 8 + (k % 4) * 1.6, (C.FARM[1] + 47) * sg_
        g1 = gh(x_, z_)
        cyl(STRAW, (x_, z_ - 0.65, g1 + 0.78 + (k // 4) * 1.5), (x_, z_ + 0.65, g1 + 0.78 + (k // 4) * 1.5), 0.78, 14)
    blob(DARK, (C.FARM[0] + 50, 44 * sg_, gh(C.FARM[0] + 50, 44 * sg_) - 0.4), (5, 3.5, 1.6), 71, sub=2, amp=0.35)
for e in range(3):
    x_, z_ = C.FARM[0] + 46 + e * 3, C.FARM[1]
    g1 = gh(x_, z_)
    cube((x_, z_, g1 + 0.4), (2.6, 0.8, 0.7), GALV)


# =========================================================== headland batteries
def battery(bx, bz, s):
    for (dx, dz) in ((-10, -14 * s), (6, 0), (-10, 16 * s)):
        x_, z_ = bx + dx, bz + dz
        g1 = gh(x_, z_)
        for k in range(28):
            a_ = k / 28 * 2 * math.pi
            if abs(((a_ - math.pi) + math.pi) % (2 * math.pi) - math.pi) < 0.35:
                continue                                  # entrance on the landward side
            cube((x_ + math.cos(a_) * 7.2, z_ + math.sin(a_) * 7.2, g1 + 0.5), (1.4, 1.65, 1.9), CONC, rot=(0, 0, a_))
        cyl(CONC, (x_, z_, g1 - 0.5), (x_, z_, g1 + 0.12), 6.5, 28)
        cyl(CONC, (x_, z_, g1 + 0.1), (x_, z_, g1 + 0.4), 3.2, 20)
        # 6-inch coast gun: racer ring, pedestal, carriage cheeks, breech, long tapered barrel, curved shield
        cyl(GUNM, (x_, z_, g1 + 0.4), (x_, z_, g1 + 0.6), 2.4, 28)
        for kk in range(24):
            aa = kk / 24 * 2 * math.pi
            cyl(GUNM, (x_ + math.cos(aa) * 2.3, z_ + math.sin(aa) * 2.3, g1 + 0.55), (x_ + math.cos(aa) * 2.3, z_ + math.sin(aa) * 2.3, g1 + 0.7), 0.06, 6)
        cyl(GUNM, (x_, z_, g1 + 0.6), (x_, z_, g1 + 1.5), 1.0, 16, r2=0.8)
        a_ = math.radians(random.Random(int(dz)).uniform(-30, 30))
        ex, ez = math.cos(a_), math.sin(a_)
        nx_, nz_ = -ez, ex
        for e in (-0.55, 0.55):
            cube((x_ + nx_ * e, z_ + nz_ * e, g1 + 2.0), (2.2, 0.18, 1.4), GUNM, rot=(0, 0, a_))
        cyl(GUNM, (x_ - ex * 2.4, z_ - ez * 2.4, g1 + 2.3), (x_ + ex * 0.6, z_ + ez * 0.6, g1 + 2.38), 0.45, 16)
        cyl(GUNM, (x_ + ex * 0.6, z_ + ez * 0.6, g1 + 2.38), (x_ + ex * 8.0, z_ + ez * 8.0, g1 + 2.8), 0.3, 16, r2=0.2)
        cyl(GUNM, (x_ + ex * 7.6, z_ + ez * 7.6, g1 + 2.78), (x_ + ex * 8.0, z_ + ez * 8.0, g1 + 2.8), 0.26, 16)
        cyl(DARK, (x_ - ex * 2.42, z_ - ez * 2.42, g1 + 2.3), (x_ - ex * 2.5, z_ - ez * 2.5, g1 + 2.3), 0.38, 16)
        for kk in range(9):                                 # shield: segments on an arc round the breech
            aa = a_ + (kk - 4) * 0.2
            sx_, sz_ = x_ + math.cos(aa) * 1.6, z_ + math.sin(aa) * 1.6
            cube((sx_, sz_, g1 + 2.3), (0.08, 0.34, 2.4), GUNM, rot=(0, -0.12, aa))
        cube((x_ + ex * 0.8, z_ + ez * 0.8, g1 + 3.55), (2.0, 2.8, 0.08), GUNM, rot=(0, 0.05, a_))
        for kk in range(4):                                 # ready-use ammunition lockers in the pit wall
            aa = a_ + math.pi + (kk - 1.5) * 0.45
            cube((x_ + math.cos(aa) * 6.2, z_ + math.sin(aa) * 6.2, g1 + 0.7), (0.6, 1.1, 1.1), GUNM, rot=(0, 0, aa))
    x_, z_ = bx - 32, bz
    g1 = gh(x_, z_)
    cube((x_, z_, g1 + 1.2), (16, 16, 3.4), CONC)
    blob(SEAWEED, (x_, z_, g1 + 2.8), (8.5, 8.5, 1.2), 81, sub=2, amp=0.15)
    for e in (-4, 4):
        cube((x_ - 8.05, z_ + e, g1 + 1.0), (0.1, 1.6, 2.0), DARK)
    x_, z_ = bx + 30, bz - 6 * s
    g1 = gh(x_, z_)
    cube((x_, z_, g1 + 1.4), (5, 5, 2.8), CONC)
    cube((x_ + 2.52, z_, g1 + 2.1), (0.06, 3.6, 0.35), DARK)
    cube((x_, z_, g1 + 2.95), (5.6, 5.6, 0.3), CONC)


for s in (1, -1):
    battery(C.BATT[0], C.BATT[1] * s, s)
print('plateau+coast', round(time.time() - t0, 1), flush=True)


# grass and flowers near the ground-level cameras
def meadow(cx_, cz_, r, n, seed):
    rr = random.Random(seed)
    for k in range(n):
        a_ = rr.uniform(0, 6.28)
        d_ = r * math.sqrt(rr.random())
        x_, z_ = cx_ + math.cos(a_) * d_, cz_ + math.sin(a_) * d_
        g1 = gh(x_, z_)
        if g1 < 3 or near_road(x_, z_, 4) or float(C.ground(np.array(x_ + 2), np.array(z_))) - g1 > 1.0:
            continue
        for j in range(rr.randint(4, 9)):
            b_ = rr.uniform(0, 6.28)
            bx, bz = x_ + rr.uniform(-0.2, 0.2), z_ + rr.uniform(-0.2, 0.2)
            hh = rr.uniform(0.25, 0.7)
            lean = rr.uniform(0.1, 0.5)
            w_ = 0.03
            tx, tz = bx - hh * lean, bz + math.sin(b_) * hh * 0.2
            bput(GRASSM, np.array([(bx - w_ * math.sin(b_), bz + w_ * math.cos(b_), g1 - 0.05), (bx + w_ * math.sin(b_), bz - w_ * math.cos(b_), g1 - 0.05), (tx, tz, g1 + hh)], np.float32), [(0, 1, 2)])
        if rr.random() < 0.05:
            blob(rr.choice((YELLOW, WHITE, PINKF)), (x_, z_, g1 + 0.35), (0.06, 0.06, 0.05), k, sub=1, amp=0.2)


GRASSM = leafy('grass', (0.12, 0.2, 0.05))
PINKF = leafy('thrift', (0.75, 0.35, 0.5))
for (mx, mz, mr, mn) in ((-300, -95, 45, 9000), (-340, -40, 30, 3000), (0, -560, 60, 9000), (-14, -505, 30, 3000), (390, -410, 40, 7000), (360, -360, 30, 2500)):
    meadow(mx, mz, mr, mn if not LITE else mn // 6, int(mx * 7 + mz))
print('detail', round(time.time() - t0, 1), flush=True)


# =========================================================== cover across the open ground: base kit, tors, ruins, pillboxes, wrecks
t0 = time.time()
CONT = [wmat('cont%d' % k, c, 0.55, metal=0.4, salt=0.2, var=0.6) for k, c in enumerate(((0.38, 0.08, 0.04), (0.05, 0.16, 0.32), (0.1, 0.24, 0.14), (0.45, 0.3, 0.06), (0.34, 0.34, 0.32), (0.2, 0.08, 0.05)))]
HESCO = wmat('hesco', (0.15, 0.13, 0.09), 0.9, streak=False, var=0.5)
MESH = wmat('mesh', (0.3, 0.3, 0.28), 0.5, metal=0.6, streak=False)
SANDB = wmat('sandbag', (0.42, 0.37, 0.27), 0.95, streak=False, var=0.4)
OLIVEP = wmat('olivepaint', (0.12, 0.13, 0.07), 0.6, salt=0.1, var=0.5)
TARP = wmat('tarp', (0.1, 0.16, 0.1), 0.8, streak=False, var=0.4)


def loc(T, p):
    return T(np.array([p], np.float32))[0]


def drums(x, z, n, seed):
    rr = random.Random(seed)
    for k in range(n):
        a_, d_ = rr.uniform(0, 6.28), rr.uniform(0, 1.6)
        px, pz = x + math.cos(a_) * d_, z + math.sin(a_) * d_
        g1 = gh(px, pz)
        m_ = rr.choice((RUSTM, RUSTM, BLUEP, OLIVEP, RED))
        if rr.random() < 0.2:                                # one knocked over
            b_ = rr.uniform(0, 6.28)
            cyl(m_, (px, pz, g1 + 0.3), (px + math.cos(b_) * 0.88, pz + math.sin(b_) * 0.88, g1 + 0.3), 0.3, 12)
        else:
            cyl(m_, (px, pz, g1 - 0.05), (px, pz, g1 + 0.88), 0.3, 12)
            cyl(m_, (px, pz, g1 + 0.3), (px, pz, g1 + 0.34), 0.315, 12)


def crates(x, z, n, seed):
    rr = random.Random(seed)
    for k in range(n):
        px, pz = x + rr.uniform(-2, 2), z + rr.uniform(-2, 2)
        s_ = rr.uniform(0.7, 1.3)
        g1 = gh(px, pz)
        cube((px, pz, g1 + s_ / 2 - 0.05 + (s_ if k % 4 == 3 else 0)), (s_ * 1.2, s_, s_), rr.choice((WOOD, WOODG, OLIVEP)), rot=(0, 0, rr.uniform(0, 3.14)))


def container(T, c, rot, m_, open_=False):
    """ISO 40 ft container in frame T: corrugated walls, corner castings, cargo doors with locking bars."""
    L_, W_, H_ = 12.19, 2.44, 2.59
    cx, cy, cz = c
    box_l(T, m_, (cx, cy, cz + H_ / 2), (L_ - 0.1, W_ - 0.08, H_ - 0.1), (0, 0, rot))
    ca, sa = math.cos(rot), math.sin(rot)
    for t in np.arange(-L_ / 2 + 0.5, L_ / 2 - 0.4, 0.28):          # corrugations
        for e in (-1, 1):
            box_l(T, m_, (cx + ca * t - sa * e * (W_ / 2 - 0.02), cy + sa * t + ca * e * (W_ / 2 - 0.02), cz + H_ / 2), (0.14, 0.05, H_ - 0.25), (0, 0, rot))
    for ex in (-1, 1):                                               # corner posts and rails
        for ey in (-1, 1):
            box_l(T, DARK if m_ is CONT[4] else m_, (cx + ca * ex * (L_ / 2 - 0.08) - sa * ey * (W_ / 2 - 0.08), cy + sa * ex * (L_ / 2 - 0.08) + ca * ey * (W_ / 2 - 0.08), cz + H_ / 2), (0.18, 0.18, H_), (0, 0, rot))
        for ez in (0.06, H_ - 0.06):
            box_l(T, m_, (cx + ca * ex * (L_ / 2 - 0.08), cy + sa * ex * (L_ / 2 - 0.08), cz + ez), (0.16, W_, 0.14), (0, 0, rot))
    for ey in (-0.75, -0.3, 0.3, 0.75):                              # locking bars on the doors
        p_ = (cx + ca * (L_ / 2 + 0.02) - sa * ey, cy + sa * (L_ / 2 + 0.02) + ca * ey)
        cyl_l(T, GALV, (p_[0], p_[1], cz + 0.15), (p_[0], p_[1], cz + H_ - 0.15), 0.03, 6)


def containers(x, z, rot, n, seed):
    rr = random.Random(seed)
    g0 = min(gh(x + dx, z + dz) for dx in (-7, 0, 7) for dz in (-7, 0, 7)) - 0.15
    T = _xf((x, z, g0), (0, 0, math.radians(rot)), (1, 1, 1))
    slots = [(0, 0, 0), (0, 2.55, 0), (0.6, 1.2, 2.59), (0, 5.4, 0), (-0.4, 4.0, 2.59)][:n + 2]
    for k, (dx, dy, dz) in enumerate(slots):
        container(T, (dx, dy, dz), rr.uniform(-0.04, 0.04), rr.choice(CONT))
    p_ = loc(T, (8.5, 2.0, 0))
    drums(p_[0], p_[1], 5, seed)
    p_ = loc(T, (-8.0, 1.0, 0))
    crates(p_[0], p_[1], 4, seed + 1)
    # a fork-lift pallet stack and camouflage net draped off the top stack
    for k in range(4):
        box_l(T, WOODG, (7.2, -2.6, 0.08 + k * 0.15), (1.2, 1.0, 0.12))


def hesco_ring(x, z, r, seed, gap=0.6):
    rr = random.Random(seed)
    g1 = gh(x, z)
    n_ = int(2 * math.pi * r / 1.55)
    for k in range(n_):
        a_ = k / n_ * 2 * math.pi
        if abs(((a_ + math.pi / 2) + math.pi) % (2 * math.pi) - math.pi) < gap:
            continue                                              # entrance at the back
        px, pz = x + math.cos(a_) * r, z + math.sin(a_) * r
        for tier in range(2 if k % 3 else 1):
            zb = gh(px, pz) - 0.2 + tier * 2.1
            cube((px, pz, zb + 1.05), (1.5, 1.5, 2.1), HESCO, rot=(0, 0, a_))
            for e in (-0.75, 0.75):                               # wire-mesh frame
                for f_ in (-0.75, 0.75):
                    q_ = (px + math.cos(a_) * e - math.sin(a_) * f_, pz + math.sin(a_) * e + math.cos(a_) * f_)
                    cyl(MESH, (q_[0], q_[1], zb), (q_[0], q_[1], zb + 2.12), 0.025, 4)
            cube((px, pz, zb + 2.08), (1.52, 1.52, 0.04), MESH, rot=(0, 0, a_))
    # sandbag parapet stacked in front of the low bays
    for k in range(int(n_ * 1.6)):
        a_ = rr.uniform(-math.pi, math.pi)
        if abs(((a_ + math.pi / 2) + math.pi) % (2 * math.pi) - math.pi) < gap + 0.3:
            continue
        px, pz = x + math.cos(a_) * (r - 1.6), z + math.sin(a_) * (r - 1.6)
        cube((px, pz, gh(px, pz) + 0.2 + 0.3 * (k % 3)), (0.85, 0.45, 0.3), SANDB, rot=(rr.uniform(-0.1, 0.1), 0, a_ + math.pi / 2 + rr.uniform(-0.2, 0.2)))
    crates(x + 1.5, z - 1.0, 3, seed + 3)
    # a field gun under a tarp in the middle
    cube((x, z, g1 + 1.0), (4.0, 2.2, 1.6), TARP, rot=(0, 0, 0.3))
    cyl(GUNM, (x + 1.5, z + 0.5, g1 + 1.4), (x + 5.0, z + 1.6, g1 + 1.9), 0.12, 10)


def fuel_tanks(x, z, n, seed):
    g1 = min(gh(x + dx, z + dz) for dx in (-10, 10) for dz in (-10, 10))
    for k in range(n):
        zz = z + (k - (n - 1) / 2) * 5.0
        for e in (-3.5, 0, 3.5):
            cube((x + e, zz, g1 + 0.6), (0.6, 2.6, 1.4), CONC)
        cyl(GALV, (x - 6, zz, g1 + 2.6), (x + 6, zz, g1 + 2.6), 1.6, 24)
        for e in (-6.05, 6.05):
            cyl(GALV, (x + e, zz, g1 + 2.6), (x + e * 1.03, zz, g1 + 2.6), 1.5, 24)
        cyl(STEEL, (x, zz, g1 + 4.1), (x, zz, g1 + 4.6), 0.3, 8)
        cyl(STEEL, (x - 4, zz - 1.2, g1 + 1.2), (x - 4, zz - 1.2, g1 + 0.2), 0.08, 6)
    for (a_, b_, c_, d_) in ((-8.5, -n * 2.5 - 1.5, 8.5, -n * 2.5 - 1.5), (-8.5, n * 2.5 + 1.5, 8.5, n * 2.5 + 1.5), (-8.5, -n * 2.5 - 1.5, -8.5, n * 2.5 + 1.5), (8.5, -n * 2.5 - 1.5, 8.5, n * 2.5 + 1.5)):
        wall_run(CONC, x + a_, z + b_, x + c_, z + d_, g1 - 0.4, g1 + 1.2, 0.4)        # bund wall
    drums(x + 11, z, 6, seed)


def lattice_mast(x, z, h, seed):
    g1 = gh(x, z)
    b0, b1 = 3.2, 0.6
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    P_ = lambda c, t: (x + c[0] * (b0 + (b1 - b0) * t) / 2, z + c[1] * (b0 + (b1 - b0) * t) / 2, g1 + t * h)
    for c in corners:
        cyl(GALV, P_(c, -0.01), P_(c, 1.0), 0.09, 6)
    nseg = 14
    for k in range(nseg):
        t0_, t1_ = k / nseg, (k + 1) / nseg
        for i in range(4):
            a_, b_ = corners[i], corners[(i + 1) % 4]
            cyl(GALV, P_(a_, t0_), P_(b_, t1_), 0.035, 4)
            cyl(GALV, P_(b_, t0_), P_(a_, t1_), 0.035, 4)
            cyl(GALV, P_(a_, t1_), P_(b_, t1_), 0.04, 4)
    for k, (ht, ang) in enumerate(((0.8, 0.4), (0.65, 2.3), (0.72, 4.0))):      # microwave dishes and panels
        px, pz = x + math.cos(ang) * 0.9, z + math.sin(ang) * 0.9
        cyl(WHITE, (px, pz, g1 + ht * h), (px + math.cos(ang) * 0.5, pz + math.sin(ang) * 0.5, g1 + ht * h), 0.75, 16, r2=0.35)
    for ang in (0.0, 2.1, 4.2):
        cube((x + math.cos(ang) * 0.6, z + math.sin(ang) * 0.6, g1 + h * 0.93), (0.15, 0.4, 2.2), WHITE, rot=(0, 0, ang))
    cyl(RED, (x, z, g1 + h), (x, z, g1 + h + 0.5), 0.15, 8)
    # equipment cabin and fence
    cube((x + 5, z - 1, g1 + 1.3), (4.0, 2.6, 2.6), CREAM)
    cube((x + 5, z - 1, g1 + 2.66), (4.3, 2.9, 0.12), GALV)
    for k in range(24):
        a_ = k / 24 * 2 * math.pi
        px, pz = x + 1.5 + math.cos(a_) * 8, z + math.sin(a_) * 8
        cyl(GALV, (px, pz, gh(px, pz) - 0.2), (px, pz, gh(px, pz) + 2.2), 0.04, 5)


def water_tower(x, z, seed):
    g1 = gh(x, z)
    hh = 16.0
    for k in range(4):
        a_ = k * math.pi / 2 + math.pi / 4
        cyl(CONC, (x + math.cos(a_) * 4.2, z + math.sin(a_) * 4.2, g1 - 0.3), (x + math.cos(a_) * 2.6, z + math.sin(a_) * 2.6, g1 + hh), 0.45, 10)
    for t in (0.33, 0.66):
        for k in range(4):
            a_, b_ = k * math.pi / 2 + math.pi / 4, (k + 1) * math.pi / 2 + math.pi / 4
            rr_ = 4.2 + (2.6 - 4.2) * t
            cyl(CONC, (x + math.cos(a_) * rr_, z + math.sin(a_) * rr_, g1 + t * hh), (x + math.cos(b_) * rr_, z + math.sin(b_) * rr_, g1 + t * hh), 0.3, 6)
    cyl(CONC, (x, z, g1 + hh - 0.3), (x, z, g1 + hh + 0.3), 4.2, 28)
    cyl(CONC, (x, z, g1 + hh + 0.3), (x, z, g1 + hh + 6.5), 4.0, 28)
    cyl(CONC, (x, z, g1 + hh + 6.5), (x, z, g1 + hh + 7.6), 4.1, 28, r2=0.8)
    for k in range(int((hh + 6.5) / 0.35)):                          # ladder up one leg
        y_ = g1 + 0.3 + k * 0.35
        cube((x + 4.3, z, y_), (0.06, 0.5, 0.04), GALV)
    cyl(STEEL, (x + 4.33, z - 0.25, g1), (x + 4.33, z - 0.25, g1 + hh + 6.5), 0.03, 4)
    cyl(STEEL, (x + 4.33, z + 0.25, g1), (x + 4.33, z + 0.25, g1 + hh + 6.5), 0.03, 4)


def tor(x, z, rot, s, seed):
    """Granite tor: stacked weathered slabs on a bedrock dome, clitter boulders scattered downslope."""
    rr = random.Random(seed)
    g1 = gh(x, z)
    for k in range(3):                                               # the bedrock dome the stacks stand on
        a_ = math.radians(rot) + k * 2.1
        place_tree(ROCKC[(seed + k) % 6], x + math.cos(a_) * 3 * s * (k > 0), z + math.sin(a_) * 3 * s * (k > 0), (1.7 * s, 1.5 * s, 0.45 * s), rr.uniform(0, 6.28), sink=0.6)
    for stack in range(rr.randint(2, 3)):
        a_ = math.radians(rot) + stack * 2.2 + rr.uniform(-0.3, 0.3)
        sx, sz = x + math.cos(a_) * 6.0 * s * (stack > 0), z + math.sin(a_) * 6.0 * s * (stack > 0)
        zb = gh(sx, sz) - 0.3
        for lvl in range(rr.randint(3, 4) - (stack > 0)):
            w_ = s * rr.uniform(5.0, 7.0) * (1 - lvl * 0.12)
            th = s * rr.uniform(2.2, 3.0)
            place_tree(ROCKW[rr.randrange(6)], sx + rr.uniform(-0.5, 0.5), sz + rr.uniform(-0.5, 0.5), (w_ / 3.6, w_ / 4.0, th / 1.8),
                       rr.uniform(0, 6.28), (rr.uniform(-0.06, 0.06), rr.uniform(-0.06, 0.06)), sink=0.0, base=zb)
            zb += th * 1.15
    for k in range(rr.randint(14, 22)):                              # clitter
        a_, d_ = rr.uniform(0, 6.28), rr.uniform(9, 26) * s
        px, pz = x + math.cos(a_) * d_, z + math.sin(a_) * d_
        place_tree(ROCKW[rr.randrange(6)], px, pz, rr.uniform(0.35, 0.9) * s, rr.uniform(0, 6.28), (rr.uniform(-0.3, 0.3), rr.uniform(-0.3, 0.3)), sink=0.4)
    for k in range(rr.randint(5, 9)):
        a_, d_ = rr.uniform(0, 6.28), rr.uniform(6, 16) * s
        place_tree(rr.choice(GORSE + GORSEF), x + math.cos(a_) * d_, z + math.sin(a_) * d_, rr.uniform(0.9, 1.5), rr.uniform(0, 6.28), sink=0.3)


def ruined_walls(T, W_, L_, H_, seed, mat, gable=True, openings=()):
    """Roofless stone walls in frame T (W across x, L along y), broken tops, door and window gaps, gable ends."""
    rr = random.Random(seed)
    th = 0.7
    sides = [((-W_ / 2, -L_ / 2), (W_ / 2, -L_ / 2), True), ((W_ / 2, -L_ / 2), (W_ / 2, L_ / 2), False),
             ((W_ / 2, L_ / 2), (-W_ / 2, L_ / 2), True), ((-W_ / 2, L_ / 2), (-W_ / 2, -L_ / 2), False)]
    for si, (a_, b_, is_gable) in enumerate(sides):
        Ln = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
        ux, uy = (b_[0] - a_[0]) / Ln, (b_[1] - a_[1]) / Ln
        ang = math.atan2(uy, ux)
        broken = rr.uniform(0.25, 0.75)
        bw_ = rr.uniform(0.2, 0.45)
        n_ = int(Ln / 0.6)
        for k in range(n_):
            t = (k + 0.5) / n_
            top = H_
            if gable and is_gable:
                top = H_ + (W_ / 2 * 0.75) * (1 - abs(t - 0.5) * 2)
            # a broken stretch: the wall slumps down to a stump, with a ragged but continuous top
            fall = max(0.0, 1.0 - abs(t - broken) / bw_)
            top = top * (1 - 0.85 * fall ** 0.7) - rr.uniform(0, 0.3) - 0.4 * math.sin(k * 1.7 + seed) ** 2
            px, py = a_[0] + ux * t * Ln, a_[1] + uy * t * Ln
            gaps = [(o[1], o[2], o[3]) for o in openings if o[0] == si and abs(t * Ln - o[1] * Ln) < o[2] / 2]
            if gaps:
                _, w_o, (s0, s1) = gaps[0]
                if s0 > 0.05:
                    box_l(T, mat, (px, py, s0 / 2 - 0.3), (0.62, th, s0 + 0.6), (0, 0, ang))
                if top > s1 + 0.3:
                    box_l(T, mat, (px, py, (s1 + top) / 2), (0.62, th, top - s1), (0, 0, ang))
                continue
            box_l(T, mat, (px, py, (top - 0.6) / 2), (0.62, th, top + 0.6), (0, 0, ang))
        for o in openings:                                           # granite lintels over the openings
            if o[0] == si and o[3][1] < H_:
                c_ = o[1] * Ln
                box_l(T, GRANITE, (a_[0] + ux * c_, a_[1] + uy * c_, o[3][1] + 0.15), (o[2] + 0.6, th + 0.05, 0.3), (0, 0, ang))


def rubble(x, z, r, n, seed, mat=FIELDST):
    rr = random.Random(seed)
    for k in range(n):
        a_, d_ = rr.uniform(0, 6.28), r * math.sqrt(rr.random())
        px, pz = x + math.cos(a_) * d_, z + math.sin(a_) * d_
        s_ = rr.uniform(0.25, 0.6)
        cube((px, pz, gh(px, pz) + s_ * 0.3), (s_ * 1.4, s_, s_ * 0.8), mat, rot=(rr.uniform(-0.4, 0.4), rr.uniform(-0.4, 0.4), rr.uniform(0, 3.14)))


def ruin(x, z, rot, seed):
    rr = random.Random(seed)
    W_, L_ = rr.uniform(6.5, 7.5), rr.uniform(10, 13)
    g0 = min(gh(x + dx, z + dz) for dx in (-6, 6) for dz in (-6, 6))
    T = _xf((x, z, g0), (0, 0, math.radians(rot)), (1, 1, 1))
    ruined_walls(T, W_, L_, rr.uniform(4.8, 5.8), seed, FIELDST,
                 openings=((1, 0.5, 1.2, (0.0, 2.2)), (1, 0.2, 1.0, (1.0, 2.2)), (1, 0.8, 1.0, (1.0, 2.2)), (3, 0.5, 1.0, (1.0, 2.1)), (3, 0.5, 1.0, (3.4, 4.4))))
    # chimney stack on one gable, fallen roof timbers and slates inside
    box_l(T, FIELDST, (0, -L_ / 2 - 0.1, 3.5), (1.4, 0.9, 7.0 + W_ * 0.35))
    for k in range(4):
        p_ = loc(T, (rr.uniform(-2, 2), rr.uniform(-L_ / 3, L_ / 3), 0))
        a_ = rr.uniform(0, 6.28)
        cyl(WOODG, (p_[0], p_[1], g0 + 0.1), (p_[0] + math.cos(a_) * 4.5, p_[1] + math.sin(a_) * 4.5, g0 + rr.uniform(0.5, 3.0)), 0.12, 6)
    p_ = loc(T, (0, 0, 0))
    rubble(p_[0], p_[1], 4.5, 60, seed)
    for k in range(25):
        q_ = loc(T, (rr.uniform(-W_ / 2, W_ / 2), rr.uniform(-L_ / 2, L_ / 2), 0))
        cube((q_[0], q_[1], gh(q_[0], q_[1]) + 0.05), (0.5, 0.3, 0.02), SLATE, rot=(rr.uniform(-0.3, 0.3), rr.uniform(-0.3, 0.3), rr.uniform(0, 3.14)))
    # an ash tree growing in the corner, brambles over the stumps
    q_ = loc(T, (W_ / 2 - 1.5, L_ / 2 - 1.5, 0))
    place_tree(OAKS[rr.randrange(5)], q_[0], q_[1], rr.uniform(0.6, 0.85), rr.uniform(0, 6.28), (0, -0.1))
    for k in range(6):
        q_ = loc(T, (rr.uniform(-W_, W_), rr.choice((-1, 1)) * rr.uniform(L_ / 2, L_ / 2 + 2), 0))
        place_tree(HEDGE[rr.randrange(4)], q_[0], q_[1], rr.uniform(0.5, 0.9), rr.uniform(0, 6.28), sink=0.4)


def chapel(x, z, rot, seed):
    rr = random.Random(seed)
    W_, L_ = 8.5, 19.0
    g0 = min(gh(x + dx, z + dz) for dx in (-10, 10) for dz in (-10, 10))
    T = _xf((x, z, g0), (0, 0, math.radians(rot)), (1, 1, 1))
    op = [(0, 0.5, 2.2, (0.0, 3.6)), (2, 0.5, 2.4, (1.6, 6.4))]
    for f_ in (0.2, 0.42, 0.64, 0.84):
        op += [(1, f_, 1.3, (2.0, 5.2)), (3, f_, 1.3, (2.0, 5.2))]
    ruined_walls(T, W_, L_, 7.5, seed, GRANITE, openings=tuple(op))
    for e in (-1, 1):                                                # buttresses
        for f_ in (0.08, 0.32, 0.54, 0.74, 0.95):
            box_l(T, GRANITE, (e * (W_ / 2 + 0.6), -L_ / 2 + f_ * L_, 2.6), (1.2, 1.0, 6.4), (0, 0, 0))
    # bell-cote on the west gable, the bell still hanging
    box_l(T, CHURCHST, (0, -L_ / 2, 11.8), (2.2, 0.8, 2.6))
    cyl_l(T, GUNM, (0, -L_ / 2, 11.4), (0, -L_ / 2, 12.2), 0.4, 12, r2=0.2)
    p_ = loc(T, (0, 0, 0))
    rubble(p_[0], p_[1], 7.0, 140, seed, CHURCHST)
    # churchyard: leaning headstones and a low boundary wall
    for k in range(26):
        q_ = loc(T, (rr.uniform(-W_ / 2 - 9, W_ / 2 + 9), rr.uniform(-L_ / 2 - 6, L_ / 2 + 8), 0))
        if abs(q_[0] - p_[0]) < W_ / 2 + 2 and abs(q_[1] - p_[1]) < L_ / 2 + 2:
            continue
        cube((q_[0], q_[1], gh(q_[0], q_[1]) + 0.45), (0.12, 0.65, 1.1), GRANITE, rot=(rr.uniform(-0.25, 0.25), rr.uniform(-0.2, 0.2), math.radians(rot)))
    for (a_, b_) in (((-W_ / 2 - 11, -L_ / 2 - 8), (W_ / 2 + 11, -L_ / 2 - 8)), ((W_ / 2 + 11, -L_ / 2 - 8), (W_ / 2 + 11, L_ / 2 + 10)), ((-W_ / 2 - 11, -L_ / 2 - 8), (-W_ / 2 - 11, L_ / 2 + 10))):
        q0, q1 = loc(T, (a_[0], a_[1], 0)), loc(T, (b_[0], b_[1], 0))
        n_ = int(math.hypot(q1[0] - q0[0], q1[1] - q0[1]) / 1.5)
        for k in range(n_):
            if 0.42 < k / n_ < 0.5:
                continue
            q_ = q0 + (q1 - q0) * (k + 0.5) / n_
            cube((q_[0], q_[1], gh(q_[0], q_[1]) + 0.45), (1.55, 0.7, 1.3), FIELDST, rot=(0, 0, math.atan2(q1[1] - q0[1], q1[0] - q0[0])))
    for k in range(3):
        q_ = loc(T, (rr.choice((-1, 1)) * rr.uniform(W_ / 2 + 4, W_ / 2 + 9), rr.uniform(-L_ / 2, L_ / 2), 0))
        place_tree(PINES[rr.randrange(3)], q_[0], q_[1], rr.uniform(0.7, 0.9), rr.uniform(0, 6.28), (0, -0.12))


def haystack(x, z, rot, seed):
    rr = random.Random(seed)
    g0 = min(gh(x + dx, z + dz) for dx in (-5, 5) for dz in (-5, 5))
    T = _xf((x, z, g0), (0, 0, math.radians(rot)), (1, 1, 1))
    R_ = 0.78
    for lvl, n_ in enumerate((5, 4, 3)):
        for row in range(2):
            for k in range(n_):
                px = (k - (n_ - 1) / 2) * 1.6
                py = (row - 0.5) * 1.25
                pz = R_ + lvl * 1.42
                if lvl == 2 and rr.random() < 0.2:
                    continue
                m_ = BALEW if (lvl == 0 and rr.random() < 0.5) else STRAW
                cyl_l(T, m_, (px, py - 0.62, pz), (px, py + 0.62, pz), R_, 16)
    for k in range(3):                                               # one fallen bale and loose straw
        q_ = loc(T, (rr.uniform(-6, 6), rr.uniform(3, 5), 0))
        cyl(STRAW, (q_[0], q_[1], gh(q_[0], q_[1]) + R_), (q_[0] + 1.2, q_[1] + 0.3, gh(q_[0], q_[1]) + R_), R_, 16)
    q_ = loc(T, (0, 0, 0))
    blob(STRAW, (q_[0], q_[1], gh(q_[0], q_[1])), (6.0, 3.5, 0.15), seed, sub=2, amp=0.5)


def truck(x, z, rot, seed):
    """Abandoned lorry: rusting cab, flatbed, slumped on a flat tyre."""
    rr = random.Random(seed)
    g0 = gh(x, z)
    T = _xf((x, z, g0), (rr.uniform(-0.04, 0.04), rr.uniform(-0.06, 0.0), math.radians(rot)), (1, 1, 1))
    pm = rr.choice((RUSTM, GREENP, BLUEP, OLIVEP))
    box_l(T, DARK, (0, 0, 1.0), (9.0, 0.9, 0.35))
    box_l(T, pm, (3.4, 0, 2.0), (2.2, 2.45, 2.3))                   # cab
    box_l(T, GLASS, (4.52, 0, 2.5), (0.04, 2.1, 0.9))
    box_l(T, RUSTM, (4.55, 0, 1.3), (0.1, 2.2, 0.6))
    for e in (-1, 1):
        box_l(T, GLASS, (3.6, e * 1.23, 2.5), (1.0, 0.04, 0.7))
    box_l(T, RUSTM, (-1.4, 0, 1.45), (6.8, 2.5, 0.2))               # flatbed with side boards
    for e in (-1, 1):
        box_l(T, WOODG, (-1.4, e * 1.2, 1.9), (6.8, 0.08, 0.7))
    box_l(T, WOODG, (-4.8, 0, 1.9), (0.08, 2.4, 0.7))
    for ex in (3.2, -2.4, -3.8):
        for ey in (-1, 1):
            cyl_l(T, TYRE, (ex, ey * 0.9, 0.52), (ex, ey * 1.25, 0.52), 0.52, 14)
    q_ = loc(T, (-1.4, 0, 0))
    crates(q_[0], q_[1], 3, seed)
    for k in range(3):
        q_ = loc(T, (rr.uniform(-6, 6), rr.choice((-1, 1)) * rr.uniform(2, 4), 0))
        place_tree(rr.choice(GORSE + HEDGE), q_[0], q_[1], rr.uniform(0.5, 0.9), rr.uniform(0, 6.28), sink=0.3)


def pillbox(x, z, rot, seed):
    """Hexagonal wartime pillbox: thick concrete walls with embrasures, a heavy roof slab, half dug in."""
    rr = random.Random(seed)
    g0 = gh(x, z) - 0.7
    R_ = 4.6
    for k in range(6):
        a0, a1 = k / 6 * 2 * math.pi + math.radians(rot), (k + 1) / 6 * 2 * math.pi + math.radians(rot)
        p0 = (x + math.cos(a0) * R_, z + math.sin(a0) * R_)
        p1 = (x + math.cos(a1) * R_, z + math.sin(a1) * R_)
        mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        if k == 3:                                                   # doorway at the back, behind a blast wall
            wall_run(CONC, p0[0], p0[1], p0[0] + (p1[0] - p0[0]) * 0.3, p0[1] + (p1[1] - p0[1]) * 0.3, g0, g0 + 2.6, 1.0)
            wall_run(CONC, p0[0] + (p1[0] - p0[0]) * 0.7, p0[1] + (p1[1] - p0[1]) * 0.7, p1[0], p1[1], g0, g0 + 2.6, 1.0)
            ang = (a0 + a1) / 2
            q0 = (x + math.cos(ang) * (R_ + 2.4) - math.sin(ang) * 2.2, z + math.sin(ang) * (R_ + 2.4) + math.cos(ang) * 2.2)
            q1 = (x + math.cos(ang) * (R_ + 2.4) + math.sin(ang) * 2.2, z + math.sin(ang) * (R_ + 2.4) - math.cos(ang) * 2.2)
            wall_run(CONC, q0[0], q0[1], q1[0], q1[1], g0, g0 + 2.3, 0.8)
            continue
        wall_run(CONC, p0[0], p0[1], p1[0], p1[1], g0, g0 + 1.35, 1.0)                 # below the embrasure
        wall_run(CONC, p0[0], p0[1], mid[0] - (p1[0] - p0[0]) * 0.18, mid[1] - (p1[1] - p0[1]) * 0.18, g0 + 1.35, g0 + 2.6, 1.0)
        wall_run(CONC, mid[0] + (p1[0] - p0[0]) * 0.18, mid[1] + (p1[1] - p0[1]) * 0.18, p1[0], p1[1], g0 + 1.35, g0 + 2.6, 1.0)
        wall_run(CONC, p0[0], p0[1], p1[0], p1[1], g0 + 1.9, g0 + 2.6, 1.0)
    cyl(CONC, (x, z, g0 + 2.6), (x, z, g0 + 3.15), R_ + 0.9, 6)
    for k in range(5):
        a_ = rr.uniform(0, 6.28)
        place_tree(rr.choice(GORSE + GORSEF), x + math.cos(a_) * (R_ + 3), z + math.sin(a_) * (R_ + 3), rr.uniform(0.7, 1.2), rr.uniform(0, 6.28), sink=0.3)


def teeth(x, z, rot, n, seed):
    """Dragon's teeth: two staggered rows of truncated concrete pyramids across the approach."""
    rr = random.Random(seed)
    a_ = math.radians(rot)
    for k in range(n * 2):
        row = k % 2
        t = (k // 2 - n / 2) * 2.6 + row * 1.3
        px = x + math.cos(a_) * t - math.sin(a_) * (row - 0.5) * 2.4
        pz = z + math.sin(a_) * t + math.cos(a_) * (row - 0.5) * 2.4
        g1 = gh(px, pz)
        s_ = rr.uniform(0.9, 1.1)
        cyl(CONC, (px, pz, g1 - 0.3), (px, pz, g1 + 1.7 * s_), 1.15 * s_, 4, r2=0.45 * s_)
        if rr.random() < 0.3:
            place_tree(GORSE[rr.randrange(3)], px + 1.2, pz, rr.uniform(0.5, 0.8), rr.uniform(0, 6.28), sink=0.3)


def hedgehogs(x, z, n, seed):
    """Czech hedgehogs: three crossed steel angles, rusting in the shallows and on the beach."""
    rr = random.Random(seed)
    for k in range(n):
        px, pz = x + rr.uniform(-25, 25), z + rr.uniform(-30, 30)
        g1 = gh(px, pz)
        yaw = rr.uniform(0, 3.14)
        s_ = rr.uniform(1.3, 1.6)
        for ax_ in ((1, 0, 0.55), (0, 1, 0.55), (0.0, 0.0, 1.0)):
            v_ = Vector(ax_).normalized()
            v_.rotate(Euler((rr.uniform(-0.2, 0.2), rr.uniform(-0.2, 0.2), yaw)))
            c_ = Vector((px, pz, g1 + s_ * 0.55))
            cube(tuple(c_), (0.16, 0.16, s_ * 2.0), RUSTM, rot=tuple(v_.to_track_quat('Z', 'Y').to_euler()))


def landing_craft(x, z, rot, seed):
    rr = random.Random(seed)
    g0 = gh(x, z) - 0.4
    T = _xf((x, z, g0), (0.03, -0.07, math.radians(rot)), (1, 1, 1))
    L_, B_ = 16.0, 5.0
    box_l(T, RUSTM, (0, 0, 0.4), (L_, B_, 0.8))
    for e in (-1, 1):
        box_l(T, RUSTM, (0, e * (B_ / 2 - 0.15), 1.6), (L_, 0.3, 2.4))
    box_l(T, RUSTM, (-L_ / 2 + 0.15, 0, 1.8), (0.3, B_, 2.8))
    box_l(T, GREENP, (-L_ / 2 + 1.5, 0, 3.4), (2.2, 2.6, 1.6))     # wheelhouse at the stern
    # bow ramp dropped onto the sand
    box_l(T, RUSTM, (L_ / 2 + 1.8, 0, 0.5), (4.0, B_ - 0.6, 0.25), (0, 0.32, 0))
    for k in range(8):
        box_l(T, RUSTM, (L_ / 2 + 0.4 + k * 0.45, 0, 0.92 - k * 0.12), (0.08, B_ - 0.8, 0.08), (0, 0.32, 0))
    q_ = loc(T, (0, 0, 0))
    blob(SEAWEED, (q_[0], q_[1], gh(q_[0], q_[1]) + 0.05), (9, 4, 0.2), seed, sub=2, amp=0.5)


def dutch_barn(x, z, rot, seed):
    """Open-sided steel hay barn: five bays of I-section columns under a curved roof, stacked with bales."""
    rr = random.Random(seed)
    g0 = min(gh(x + dx, z + dz) for dx in (-14, 14) for dz in (-14, 14)) - 0.2
    T = _xf((x, z, g0), (0, 0, math.radians(rot)), (1, 1, 1))
    L_, W_, H_ = 27.0, 11.0, 7.5
    for i in range(6):
        y = -L_ / 2 + i * L_ / 5
        for e in (-1, 1):
            box_l(T, GALV, (e * W_ / 2, y, H_ / 2), (0.3, 0.2, H_))
        for j in range(10):                                         # curved rafter
            a0, a1 = math.pi * j / 10, math.pi * (j + 1) / 10
            p0 = (-math.cos(a0) * W_ / 2, y, H_ + math.sin(a0) * 2.4)
            p1 = (-math.cos(a1) * W_ / 2, y, H_ + math.sin(a1) * 2.4)
            cyl_l(T, GALV, p0, p1, 0.1, 4)
    for j in range(12):                                             # curved sheet roof
        a0, a1 = math.pi * j / 12, math.pi * (j + 1) / 12
        xm = -(math.cos(a0) + math.cos(a1)) / 2 * (W_ / 2 + 0.3)
        zm = H_ + (math.sin(a0) + math.sin(a1)) / 2 * 2.5 + 0.1
        wd = math.hypot((math.cos(a1) - math.cos(a0)) * (W_ / 2 + 0.3), (math.sin(a1) - math.sin(a0)) * 2.5) + 0.05
        box_l(T, TIN if j % 5 else RUSTM, (xm, 0, zm), (wd, L_ + 1.0, 0.06), (0, -math.atan2((math.sin(a1) - math.sin(a0)) * 2.5, (math.cos(a1) - math.cos(a0)) * -(W_ / 2)), 0))
    box_l(T, TIN, (0, -L_ / 2 - 0.05, H_ - 2.5), (W_, 0.06, 5.0))       # clad gable end on the weather side
    # bales stacked in four of the bays, rectangular and round
    for bay in range(5):
        if bay == 2 and rr.random() < 0.6:
            continue
        y0 = -L_ / 2 + bay * L_ / 5 + 0.6
        tiers = rr.randint(2, 4)
        for t in range(tiers):
            for cx_ in np.arange(-W_ / 2 + 0.9, W_ / 2 - 0.5, 1.25):
                for cy_ in np.arange(y0, y0 + L_ / 5 - 1.0, 2.4):
                    box_l(T, STRAW, (cx_, cy_ + 1.2, 0.45 + t * 0.9), (1.2, 2.35, 0.88), (0, 0, rr.uniform(-0.03, 0.03)))
    q_ = loc(T, (W_ / 2 + 4, 0, 0))
    tractor(q_[0], q_[1], math.radians(rot) + rr.uniform(-0.5, 0.5), seed)
    q_ = loc(T, (-W_ / 2 - 3, rr.uniform(-8, 8), 0))
    drums(q_[0], q_[1], 4, seed)


def stone_shed(x, z, rot, seed):
    """Long granite cattle byre with a slate roof and a walled yard in front."""
    rr = random.Random(seed)
    r_ = math.radians(rot)
    T, gc, top, rise = building(x, z, 7.5, 24.0, 5.0, seed, rot=r_, wall=FIELDST, roof=SLATE, pitch=0.55, floors=-1, chimneys=False,
                                back_windows=False, dormers=False)
    for y in np.linspace(-9, 9, 4):                                 # stable doors
        box_l(T, DOORC[rr.randrange(len(DOORC))], (3.78, y, gc + 1.1), (0.06, 1.4, 2.2))
    for (a_, b_) in (((3.8, -12), (14, -12)), ((14, -12), (14, 12)), ((3.8, 12), (14, 12))):
        q0, q1 = loc(T, (a_[0], a_[1], 0)), loc(T, (b_[0], b_[1], 0))
        n_ = int(math.hypot(q1[0] - q0[0], q1[1] - q0[1]) / 1.5)
        for k in range(n_):
            if a_[0] == 14 and 0.42 < k / n_ < 0.58:
                continue                                            # gateway
            q_ = q0 + (q1 - q0) * (k + 0.5) / n_
            cube((q_[0], q_[1], gh(q_[0], q_[1]) + 0.55), (1.55, 0.75, 1.5), FIELDST, rot=(0, 0, math.atan2(q1[1] - q0[1], q1[0] - q0[0])))
    q_ = loc(T, (9, rr.uniform(-6, 6), 0))
    for k in range(3):
        cube((q_[0] + k * 0.1, q_[1] + k * 2.8, gh(q_[0], q_[1]) + 0.4), (0.8, 2.6, 0.7), GALV, rot=(0, 0, r_))


def slurry_tank(x, z, seed):
    g1 = min(gh(x + dx, z + dz) for dx in (-9, 9) for dz in (-9, 9)) - 0.3
    R_ = 8.0
    cyl(CONC, (x, z, g1), (x, z, g1 + 4.6), R_, 40)
    for k in range(40):                                             # panel joints
        a_ = k / 40 * 2 * math.pi
        cube((x + math.cos(a_) * (R_ + 0.02), z + math.sin(a_) * (R_ + 0.02), g1 + 2.3), (0.06, 0.18, 4.6), CONC, rot=(0, 0, a_))
    cyl(DARK, (x, z, g1 + 4.45), (x, z, g1 + 4.5), R_ - 0.25, 40)
    for k in range(int(4.6 / 0.35)):                                # ladder and walkway
        cube((x + R_ + 0.3, z, g1 + 0.3 + k * 0.35), (0.06, 0.6, 0.04), GALV)
    cube((x + R_ - 0.6, z, g1 + 4.7), (2.0, 1.0, 0.08), GALV)
    for e in (-1, 1):
        cyl(GALV, (x + R_ + 0.3, z + e * 0.3, g1), (x + R_ + 0.3, z + e * 0.3, g1 + 5.6), 0.03, 4)


def bale_wall(x, z, rot, seed):
    """Long wall of big square bales stacked three high and sheeted, weighed down with tyres."""
    rr = random.Random(seed)
    T = _xf((x, z, gh(x, z)), (0, 0, math.radians(rot)), (1, 1, 1))
    for i in range(16):
        y = (i - 7.5) * 2.45
        g_ = gh(*loc(T, (0, y, 0))[:2]) - gh(x, z)
        for t in range(3 if i % 6 else 2):
            for e in (-0.62, 0.62):
                box_l(T, BALEW if t == 2 else STRAW, (e, y, g_ + 0.45 + t * 0.9), (1.2, 2.4, 0.9))
        if i % 6:
            for j in range(2):
                cyl_l(T, TYRE, (rr.uniform(-0.6, 0.6), y + rr.uniform(-0.6, 0.6), g_ + 2.72), (rr.uniform(-0.6, 0.6), y + rr.uniform(-0.6, 0.6), g_ + 2.95), 0.45, 12)


cnt = {}
for k, (kind, x, z, rot, s) in enumerate(C.covers()):
    sd = 9000 + k * 17
    cnt[kind] = cnt.get(kind, 0) + 1
    if kind == 'containers':
        containers(x, z, rot, s, sd)
    elif kind == 'tanks':
        fuel_tanks(x, z, s, sd)
    elif kind == 'sandbags':
        hesco_ring(x, z, 7.5, sd)
    elif kind == 'mast':
        lattice_mast(x, z, 38.0, sd)
    elif kind == 'watertower':
        water_tower(x, z, sd)
    elif kind == 'tor':
        tor(x, z, rot, s, sd)
    elif kind == 'chapel':
        chapel(x, z, rot, sd)
    elif kind == 'ruin':
        ruin(x, z, rot, sd)
    elif kind == 'haystack':
        haystack(x, z, rot, sd)
    elif kind == 'truck':
        truck(x, z, rot, sd)
    elif kind == 'pillbox':
        pillbox(x, z, rot, sd)
    elif kind == 'teeth':
        teeth(x, z, rot, s, sd)
    elif kind == 'hedgehogs':
        hedgehogs(x, z, s, sd)
    elif kind == 'wreck':
        hull(x, z, math.radians(rot), sd, Ln=40.0, B=10.0, D=4.2, S=4.6, paint=RUSTM, heel=0.95, zoff=-2.4, pitch=0.08)
    elif kind == 'wreck2':
        hull(x, z, math.radians(rot), sd, Ln=26.0, B=7.0, D=3.0, S=3.2, paint=RUSTM, heel=-0.8, zoff=-2.6, pitch=-0.18)
    elif kind == 'lcraft':
        landing_craft(x, z, rot, sd)
    elif kind == 'dutchbarn':
        dutch_barn(x, z, rot, sd)
    elif kind == 'shed':
        stone_shed(x, z, rot, sd)
    elif kind == 'slurry':
        slurry_tank(x, z, sd)
    elif kind == 'balewall':
        bale_wall(x, z, rot, sd)

# field boulders and gorse scattered over the plateau, so the open fields are never quite bare
fr = random.Random(4242)
nb = 0
for k in range(1400):
    x_, z_ = fr.uniform(-590, 260), fr.uniform(-590, 590)
    if (float(C.coast_x(z_)) - x_) < float(C.shelf_w(z_)) + C.CLIFF + 8 or float(C.town_half(x_)) + 25 > abs(z_) and x_ > -110:
        continue
    if near_road(x_, z_, 6) or any(math.hypot(x_ - b_[0], z_ - b_[1]) < 30 for b_ in C.bases()[0] + C.bases()[1]):
        continue
    if abs(x_ - C.FARM[0]) < 60 and abs(z_ - C.FARM[1]) < 80:
        continue
    if fr.random() < 0.45:
        place_tree(ROCKW[fr.randrange(6)], x_, z_, fr.uniform(0.3, 1.0), fr.uniform(0, 6.28), (fr.uniform(-0.3, 0.3), fr.uniform(-0.3, 0.3)), sink=0.35)
    else:
        for j in range(fr.randint(1, 4)):
            place_tree(fr.choice(GORSE + GORSEF), x_ + fr.uniform(-3, 3), z_ + fr.uniform(-3, 3), fr.uniform(0.7, 1.3), fr.uniform(0, 6.28), sink=0.3)
    nb += 1
print('covers', cnt, 'scatter', nb, round(time.time() - t0, 1), flush=True)

flush_batches()
print("props", round(time.time() - T0, 1), flush=True)


# =========================================================== robots
robot_roots = []
FOAM = wmat('foam', (0.85, 0.88, 0.88), 0.8, streak=False, var=0.3)


def add_robot(path, x, z, yaw, base=None, scale=1.4):
    with bpy.data.libraries.load(path) as (src, dst):
        dst.objects = list(src.objects)
    root = link(bpy.data.objects.new('robot_root', None))
    for o in dst.objects:
        if o is None or o.type not in ('MESH', 'EMPTY'):
            continue
        link(o)
        if o.parent is None:
            o.parent = root
    g0 = gh(x, z)
    root.location = (x, z, g0 - 0.3 if base is None else base)
    root.rotation_euler = (0, 0, math.radians(yaw))
    root.scale = (scale,) * 3
    robot_roots.append(root)
    if g0 < -0.3:
        wade_foam(root)


def wade_foam(root):
    """Where the legs cut the water: a churned white ring of foam and a trailing wake."""
    bpy.context.view_layer.update()
    pts = []
    for o in root.children_recursive:
        if o.type != 'MESH':
            continue
        mw = o.matrix_world
        W_ = [mw @ v.co for v in o.data.vertices]
        for e in o.data.edges:
            a_, b_ = W_[e.vertices[0]], W_[e.vertices[1]]
            if (a_.z > 0) != (b_.z > 0):
                t = a_.z / (a_.z - b_.z)
                p = a_.lerp(b_, t)
                pts.append((round(p.x / 0.5), round(p.y / 0.5)))
    cells = sorted(set(pts))
    rr_ = random.Random(len(robot_roots))
    for (cx_, cy_) in cells:
        px, py = cx_ * 0.5, cy_ * 0.5
        for j in range(2):
            blob(FOAM, (px + rr_.uniform(-0.6, 0.6), py + rr_.uniform(-0.6, 0.6), 0.03), (rr_.uniform(0.4, 1.0), rr_.uniform(0.4, 1.0), 0.07), cx_ * 31 + cy_ + j, sub=1, amp=0.5)
        for j in range(3):                                   # ripples and a spreading foam trail
            a_ = rr_.uniform(0, 6.28)
            r_ = rr_.uniform(1.2, 3.5)
            blob(FOAM, (px + math.cos(a_) * r_, py + math.sin(a_) * r_, 0.02), (rr_.uniform(0.2, 0.6), rr_.uniform(0.2, 0.6), 0.04), cx_ * 17 + cy_ * 3 + j, sub=1, amp=0.6)
    flush_batches()


# =========================================================== sky, sun, haze
world = bpy.data.worlds.new('w')
sc.world = world
world.use_nodes = True
wn = world.node_tree
sky = wn.nodes.new('ShaderNodeTexSky')
try:
    sky.sky_type = 'MULTIPLE_SCATTERING'
except Exception:
    sky.sky_type = 'NISHITA'
SUN_EL, SUN_AZ = float(os.environ.get('SUN_EL', '30')), float(os.environ.get('SUN_AZ', '120'))   # morning sun from the east-south-east, over the sea
sky.sun_elevation = math.radians(SUN_EL)
sky.sun_rotation = math.radians(SUN_AZ)
sky.altitude = 0
sky.air_density = 1.0
sky.aerosol_density = float(os.environ.get('AERO', '1.0'))
bg = wn.nodes['Background']
wn.links.new(sky.outputs['Color'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = 0.3
sun = bpy.data.lights.new('sun', 'SUN')
sun.energy = float(os.environ.get('SUN_E', '3.2'))
sun.color = (1.0, 0.86, 0.7)
sun.angle = math.radians(0.6)
so = link(bpy.data.objects.new('sun', sun))
sv = Vector((math.sin(math.radians(SUN_AZ)) * math.cos(math.radians(SUN_EL)), math.cos(math.radians(SUN_AZ)) * math.cos(math.radians(SUN_EL)), math.sin(math.radians(SUN_EL))))
so.rotation_euler = (-sv).to_track_quat('-Z', 'Y').to_euler()
# sea haze: salt air over the water and the coast
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 700))
hz2 = bpy.context.object
hz2.scale = (30000, 30000, 1500)
m2, N2, L2, b2 = node_mat('haze')
N2.remove(b2)
vs2 = N2.new('ShaderNodeVolumePrincipled')
vs2.inputs['Color'].default_value = (0.82, 0.86, 0.92, 1)
tc2 = N2.new('ShaderNodeTexCoord')
sp2 = N2.new('ShaderNodeSeparateXYZ')
L2.new(tc2.outputs['Object'], sp2.inputs[0])
L2.new(rng_map(N2, L2, sp2.outputs['Z'], -0.5, -0.3, float(os.environ.get('HAZE', '0.00006')), 0.00005), vs2.inputs['Density'])
L2.new(vs2.outputs[0], N2['Material Output'].inputs['Volume'])
hz2.data.materials.append(m2)

sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.volume_step_rate = 4.0
sc.cycles.max_bounces = 8
sc.cycles.transmission_bounces = 6
sc.cycles.transparent_max_bounces = 24
sc.cycles.volume_bounces = 0
sc.cycles.caustics_reflective = False
sc.cycles.caustics_refractive = False
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = int(os.environ.get('PCT', '100'))
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = os.environ.get('LOOK', 'AgX - Punchy')
sc.view_settings.exposure = float(os.environ.get('EXPOSURE', '-0.6'))
cd = bpy.data.cameras.new('c')
cam = link(bpy.data.objects.new('c', cd))
sc.camera = cam
cd.clip_end = 30000


def shoot(name, loc, tgt, lens, robots=()):
    for r in robot_roots:
        r.hide_render = True
        for ch in r.children_recursive:
            ch.hide_render = True
    for o in sc.objects:                       # foam rings belong to the robots of earlier shots
        if o.name.startswith('batch_foam'):
            o.hide_render = True
    for rb in robots:
        add_robot(*rb)
    if isinstance(loc[2], str):
        loc = (loc[0], loc[1], max(gh(loc[0], loc[1]), 0.0) + float(loc[2]))
    if isinstance(tgt[2], str):
        tgt = (tgt[0], tgt[1], max(gh(tgt[0], tgt[1]), 0.0) + float(tgt[2]))
    cam.location = loc
    dg = bpy.context.evaluated_depsgraph_get()
    near, nob = 1e9, ''
    for d in [Vector(v) for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))] + [(Vector(tgt) - Vector(loc)).normalized()]:
        hit, p, _n, _i, ob, _m = sc.ray_cast(dg, Vector(loc), d, distance=50)
        if hit and (p - Vector(loc)).length < near:
            near, nob = (p - Vector(loc)).length, ob.name
    print('cam', name, [round(v, 1) for v in loc], 'nearest', round(near, 2), nob if near < 50 else '', flush=True)
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    cd.lens = lens
    sc.render.filepath = f'{prefix}{name}.png'
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print('shot', name, round(time.time() - t, 1), 's', flush=True)


R0 = ROBOTS[0] if ROBOTS else None
R1 = ROBOTS[1] if len(ROBOTS) > 1 else R0
print('scene ready', round(time.time() - T0, 1), flush=True)
CAMS = {
    'aerial': ((470, -500, 210), (20, -10, 8), 26, []),
    'harbour': ((318, -52, 7.5), (60, 6, 16), 28, [(R1, 205, -42, 255)]),
    'square': ((-6, 34, 49), (-62, -4, 44), 24, [(R0, -40, -10, 40)]),
    'ramp': ((-118, -78, '3.5'), (140, -78, '-4'), 26, [(R0, 8, -82, 90)]),
    'shallows': ((306, -286, '2.5'), (350, -150, '6'), 26, [(R1, 350, -190, 200)]),
    'battery': ((336, -414, '2.8'), (392, -356, 44), 22, [(R0, 318, -352, 150)]),
    'village': ((float(C.coast_x(-312)) - 17, -312, '1.9'), (float(C.coast_x(-190)) - 22, -190, '5'), 24, [(R1, float(C.coast_x(-245)) + 16, -245, 160)]),
    'shallows2': ((float(C.coast_x(-286)) - 5, -286, '2.4'), (350, -150, '7'), 26, [(R1, 350, -190, 200)]),
    'naples': ((405, -150, '4.5'), (262, -272, '20'), 24, [(R1, 366, -212, 215)]),
    'plateau': ((-236, -380, '12'), (-290, -305, '5'), 24, [(R0, -232, -335, 330)]),
    'basekit': ((-58, -548, '12'), (-112, -488, '3'), 26, [(R1, -95, -520, 230)]),
    'wreck': ((412, -228, '5'), (442, -262, '3'), 28, [(R1, 448, -236, 150)]),
    'pillbox': ((92, -252, '12'), (-40, -200, '2'), 24, []),
    'c_tor': ((-250, -360, 75), (-300, -300, 48), 30, []),
    'c_chapel': ((-150, -375, 70), (-195, -330, 44), 30, []),
    'c_base': ((-55, -430, 75), (-110, -495, 47), 30, []),
    'c_ruin': ((-270, -440, 65), (-305, -402, 48), 30, []),
    'c_wreck': ((395, -215, 30), (440, -262, 0), 30, []),
    'c_hay': ((-295, -150, 60), (-330, -115, 48), 30, []),
    'c_farm': ((-250, -150, 90), (-390, -60, 48), 30, []),
    'c_dbarn': ((-300, -110, 30), (-322, -72, 50), 30, []),
    'lane': ((184.2, -200, 24.6), (215, -270, 16), 22, []),
    'hillair': ((480, -150, 85), (250, -245, 18), 26, []),
    'farm': ((-478, -150, '9'), (-385, -12, '8'), 24, [(R1, -430, -92, 215)]),
    'farmhills': ((-250, -330, 72), (-430, -150, 46), 26, [(R0, -335, -262, 300)]),
    'base': ((-40, -568, 64), (210, -420, 28), 26, [(R0, 40, -492, 280), (R1, 95, -486, 285)]),
}
if os.environ.get('CAM'):
    v_ = [float(t) for t in os.environ['CAM'].split(',')]
    CAMS['dbg'] = ((v_[0], v_[1], v_[2]), (v_[3], v_[4], v_[5]), v_[6], [])
for k in SHOTS:
    if k not in CAMS:          # 'none': build the scene only (export_map.py)
        continue
    loc, tgt, lens, rb = CAMS[k]
    shoot(k, loc, tgt, lens, [r for r in rb if r[0]])
