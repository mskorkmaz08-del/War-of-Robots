"""
Detailed look-development renders of map 6 (volcanic geothermal plant) in Blender.
Usage: python render_geo.py out_prefix samples shots [robot.blend ...]
env: PCT (resolution %), ATLAS (foliage atlas png), SUN_EL, SUN_AZ, EXPOSURE, LITE (skip heavy detail), NOSTEAM
The floor of an old caldera: a geothermal power plant with steam pipelines out to the well pads, a
drilling rig on a young lava plateau, a steaming crater lake, black lava ridges under grey moss.
"""
import sys, os, math, random, time
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'props'))
import geo as R
import coast as C
import proplib as P
import trees as TR

prefix = sys.argv[1]
SAMPLES = int(sys.argv[2]) if len(sys.argv) > 2 else 24
SHOTS = sys.argv[3].split(',') if len(sys.argv) > 3 else ['aerial']
ROBOTS = sys.argv[4:]
TEX = os.path.join(HERE, '..', '..', 'Assets', 'Textures', 'Pbr')
ATLAS = os.environ.get('ATLAS', '')
MAXT = int(os.environ.get('TREES', '8000'))
LITE = bool(os.environ.get('LITE'))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
T0 = time.time()


def gh(x, z):
    return float(R.ground(np.array(x, float), np.array(z, float)))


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





# =========================================================== terrain: caldera floor
t0 = time.time()
STEP = 2.0
xs = np.arange(-R.HALF - 200, R.HALF + 200 + 0.1, STEP)
X, Z = np.meshgrid(xs, xs)
H = R.ground(X, Z)
n = len(xs)
gz, gx = np.gradient(H, STEP)
slope = np.hypot(gx, gz)
A = np.abs(Z)


def poly_dist(P_):
    return C._poly_dist(X, Z, np.asarray(P_, float)[:, :2])


paved = np.zeros_like(H)
dirt = np.zeros_like(H)
for name, p in R.roads():
    d = poly_dist(p)
    if name in ('plant', 'main'):
        paved = np.maximum(paved, 1 - C.smooth(3.6, 4.6, d))
    dirt = np.maximum(dirt, 1 - C.smooth(4.5 if name != 'track' else 3.0, 7.0 if name != 'track' else 5.0, d))
dirt = dirt * (1 - paved)
FN = C.noise(X, Z, 0.02, 4.2)
# ash and gravel: the plant compound, the base flats, the well pads
ash = 1 - C.smooth(110.0, 135.0, np.hypot(X, Z * 0.75) + 12 * FN)
ash = np.maximum(ash, 1 - C.smooth(70.0, 100.0, np.hypot(X, A - R.BASE_Z) + 12 * FN))
for x_, z_, k_ in R.wellpads():
    ash = np.maximum(ash, 1 - C.smooth(34.0, 46.0, np.hypot(X - x_, Z - z_) + 6 * FN))
ash = ash * (1 - paved)
# young lava: the plateau west of the flow front, and the fissure ramparts
fx_ = R.flow_front(Z)
young = C.smooth(fx_ + 2.0, fx_ - 6.0, X)
for p in R.FISSURES:
    for sg in (1, -1):
        young = np.maximum(young, 1 - C.smooth(10.0, 22.0, C._poly_dist(X, Z, np.array([(x, sg * z) for x, z in p]))))
young = young * (1 - ash) * (1 - dirt)
# scoria on the cones
scoria = np.zeros_like(H)
for cx, cz, cr, ch in R.CONES:
    scoria = np.maximum(scoria, 1 - C.smooth(cr * 0.85, cr * 1.05, np.hypot(X - cx, Z - cz) + 8 * FN))
# silica sinter terraces round the lake (also the lake bed, stained green underwater)
DL = np.hypot(X - R.LAKE[0], Z - R.LAKE[1]) / R.LAKE[2] + 0.06 * C.noise(X, Z, 0.02, 7.1)
sinter = (1 - C.smooth(1.12, 1.32, DL + 0.1 * FN))
# moss on the old lava, thinning on ridges and steep ground
moss = C.smooth(-0.2, 0.2, C.noise(X, Z, 0.008, 2.6)) * (1 - C.smooth(0.5, 1.0, slope)) * (1 - ash) * (1 - young) * (1 - sinter) * (1 - dirt)
rock = np.clip((slope - 0.75) / 0.45, 0, 1)
crag = rock * (1.8 * C.noise(X, Z, 0.07, 8.8, 3) + 0.7 * C.noise(X, Z, 0.25, 9.4, 2))
# blocky young lava: rough broken surface
crag = crag + young * (0.5 * np.abs(C.noise(X, Z, 0.18, 3.1, 2)) + 0.25 * C.noise(X, Z, 0.6, 5.2, 1))
co = np.stack([X.ravel(), Z.ravel(), (H - paved * 0.06 + crag).ravel()], 1).astype(np.float32)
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
at.data.foreach_set('color', np.stack([paved.ravel(), rock.ravel(), ash.ravel(), young.ravel()], 1).astype(np.float32).ravel())
at2 = me.color_attributes.new('Mask2', 'FLOAT_COLOR', 'POINT')
at2.data.foreach_set('color', np.stack([moss.ravel(), dirt.ravel(), sinter.ravel(), scoria.ravel()], 1).astype(np.float32).ravel())
g = link(bpy.data.objects.new('ground', me))


def terrain_mat(name='terrain', far=False):
    m, N, L, b = node_mat(name)
    tc = N.new('ShaderNodeTexCoord')
    sp = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Object'], sp.inputs[0])

    def tex(nm, scale):
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (1 / scale,) * 3
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        t = N.new('ShaderNodeTexImage')
        t.image = img(nm)
        L.new(mp.outputs['Vector'], t.inputs['Vector'])
        return t
    gravt = tex('terrain_gravel_albedo.jpg', 4)
    rockt = tex('terrain_rock_albedo.jpg', 7)
    asph = tex('terrain_asphalt_albedo.jpg', 6)
    rubt = tex('terrain_rubble_albedo.jpg', 3)
    cliff = N.new('ShaderNodeTexImage')
    cliff.image = img('terrain_cliff_albedo.jpg')
    cliff.projection = 'BOX'
    cliff.projection_blend = 0.35
    mpc = N.new('ShaderNodeMapping')
    mpc.inputs['Scale'].default_value = (1 / 12.0, 1 / 12.0, 1 / 7.0)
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
    nz.inputs['Scale'].default_value = 0.025
    nz.inputs['Detail'].default_value = 8
    L.new(tc.outputs['Object'], nz.inputs['Vector'])
    fine = N.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value = 0.8
    fine.inputs['Detail'].default_value = 8
    L.new(tc.outputs['Object'], fine.inputs['Vector'])
    # old weathered lava: dark grey-brown basalt rubble
    bas = mixc(N, L, rubt.outputs['Color'], (0.026, 0.024, 0.022), 0.86)
    bas = mixc(N, L, bas, (0.06, 0.045, 0.035), rng_map(N, L, nz.outputs['Fac'], 0.4, 0.7, 0.0, 0.5))
    c = bas
    # woolly grey-green moss carpet
    ms = mixc(N, L, (0.06, 0.075, 0.04), (0.12, 0.135, 0.08), rng_map(N, L, fine.outputs['Fac'], 0.4, 0.65))
    ms = mixc(N, L, ms, (0.06, 0.075, 0.04), rng_map(N, L, nz.outputs['Fac'], 0.55, 0.7, 0.0, 0.6))
    c = mixc(N, L, c, ms, math_op(N, L, 'MULTIPLY', s2.outputs['Red'], rng_map(N, L, fine.outputs['Fac'], 0.3, 0.45, 0.4, 1.0)))
    # young lava: near-black glassy clinker
    yl = mixc(N, L, rockt.outputs['Color'], (0.012, 0.011, 0.011), 0.9)
    c = mixc(N, L, c, yl, mk.outputs['Alpha'])
    # red-brown scoria on the cones
    sc = mixc(N, L, gravt.outputs['Color'], (0.13, 0.04, 0.02), 0.9)
    sc = mixc(N, L, sc, (0.08, 0.05, 0.04), rng_map(N, L, nz.outputs['Fac'], 0.45, 0.65, 0.0, 0.7))
    c = mixc(N, L, c, sc, mk2.outputs['Alpha'])
    # ash and gravel flats: pale grey tephra, darker tyre ruts
    ac = mixc(N, L, gravt.outputs['Color'], (0.085, 0.08, 0.076), 0.8)
    ac = mixc(N, L, ac, (0.05, 0.047, 0.045), rng_map(N, L, fine.outputs['Fac'], 0.58, 0.7, 0.0, 0.5))
    c = mixc(N, L, c, ac, s1.outputs['Blue'])
    c = mixc(N, L, c, mixc(N, L, gravt.outputs['Color'], (0.1, 0.085, 0.07), 0.75), s2.outputs['Green'])
    # silica sinter: white crust with orange and green microbial mats, dark wet lake bed
    sn = mixc(N, L, (0.25, 0.24, 0.22), (0.24, 0.13, 0.05), rng_map(N, L, nz.outputs['Fac'], 0.5, 0.6))
    sn = mixc(N, L, sn, (0.13, 0.17, 0.07), math_op(N, L, 'MULTIPLY', rng_map(N, L, fine.outputs['Fac'], 0.6, 0.7), 0.6))
    sn = mixc(N, L, sn, (0.16, 0.21, 0.18), rng_map(N, L, sp.outputs['Z'], -0.7, -1.4))
    c = mixc(N, L, c, sn, s2.outputs['Blue'])
    # crags
    rk = mixc(N, L, cliff.outputs['Color'], (0.03, 0.028, 0.026), 0.82)
    c = mixc(N, L, c, rk, rng_map(N, L, math_op(N, L, 'ADD', s1.outputs['Green'], rng_map(N, L, nz.outputs['Fac'], 0.4, 0.6, -0.2, 0.2)), 0.35, 0.65))
    rd = mixc(N, L, asph.outputs['Color'], (0.08, 0.08, 0.08), 0.6)
    c = mixc(N, L, c, rd, rng_map(N, L, s1.outputs['Red'], 0.3, 0.8))
    if far:
        hz = sp.outputs['Z']
        c = mixc(N, L, c, (0.03, 0.028, 0.026), rng_map(N, L, hz, 150, 300))
        c = mixc(N, L, c, mixc(N, L, (0.09, 0.05, 0.035), (0.05, 0.045, 0.042), rng_map(N, L, nz.outputs['Fac'], 0.45, 0.6)), rng_map(N, L, hz, 900, 1300))
        snow = rng_map(N, L, math_op(N, L, 'ADD', hz, math_op(N, L, 'MULTIPLY', nz.outputs['Fac'], 400.0)), 2100, 2300)
        c = mixc(N, L, c, (0.8, 0.82, 0.85), snow)
    L.new(c, b.inputs['Base Color'])
    if os.environ.get('TERRDBG') == '1':
        L.new(mk.outputs['Color'], b.inputs['Base Color'])
    if os.environ.get('TERRDBG') == '2':
        L.new(mk2.outputs['Color'], b.inputs['Base Color'])
    if os.environ.get('TERRDBG') == '3':
        L.new(bas, b.inputs['Base Color'])
    if os.environ.get('TERRDBG') == '4':
        for l_ in list(b.inputs['Base Color'].links):
            L.remove(l_)
        b.inputs['Base Color'].default_value = (0.026, 0.024, 0.022, 1)
    L.new(rng_map(N, L, mk.outputs['Alpha'], 0.0, 1.0, 0.96, 0.6), b.inputs['Roughness'])
    b.inputs['Specular IOR Level'].default_value = 0.12
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.5
    L.new(fine.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


TERRM = terrain_mat()
g.data.materials.append(TERRM)

# far land: the caldera wall and beyond it a broad volcanic upland with a big active volcano to the north-east
fx = np.concatenate([np.linspace(-16000, -2100, 46), np.linspace(-2000, 2000, 201), np.linspace(2100, 16000, 46)])
FX, FZ = np.meshgrid(fx, fx)
FH = R.ground(np.clip(FX, -1000, 1000), np.clip(FZ, -1000, 1000))
rd_ = R.rim_d(FX, FZ)
ridged = 1 - np.abs(C.noise(FX, FZ, 0.0004, 3.1, 5))
FH = FH + C.smooth(1000, 4000, rd_) * (150 + 900 * ridged ** 2.0) * (0.6 + 0.4 * C.noise(FX, FZ, 0.00025, 4.4, 2))
VOLC = (3600.0, 5200.0)
dv = np.hypot(FX - VOLC[0], FZ - VOLC[1])
FH = np.maximum(FH, 2300.0 * np.clip(1 - dv / 3200.0, 0, 1) ** 1.5 - 260.0 * C.smooth(380.0, 0.0, dv))
FH = np.where((np.abs(FX) < R.HALF + 190) & (np.abs(FZ) < R.HALF + 190), FH - 80.0, FH)
fn_ = len(fx)
fgz, fgx = np.gradient(FH, fx, fx)
frock = np.clip((np.hypot(fgx, fgz) - 0.6) / 0.4, 0, 1)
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
z0_ = np.zeros(fn_ * fn_)
fmoss = (C.smooth(-0.3, 0.2, C.noise(FX, FZ, 0.002, 2.6)) * (1 - frock) * C.smooth(900, 400, FH)).ravel()
fat = fme.color_attributes.new('Mask', 'FLOAT_COLOR', 'POINT')
fat.data.foreach_set('color', np.stack([z0_, frock.ravel(), z0_, z0_], 1).astype(np.float32).ravel())
fat2 = fme.color_attributes.new('Mask2', 'FLOAT_COLOR', 'POINT')
fat2.data.foreach_set('color', np.stack([fmoss, z0_, z0_, (C.smooth(1500, 1000, dv)).ravel()], 1).astype(np.float32).ravel())
fo = link(bpy.data.objects.new('far', fme))
fo.data.materials.append(terrain_mat('terrain_far', far=True))
FARH = (fx, FH)

# =========================================================== crater lake: warm milky-blue water over sinter
WL = R.WL
SEAM, SEAV = sea_mats()
SEAM.name = 'lake'
for nd in SEAV.node_tree.nodes:
    if nd.type == 'PRINCIPLED_VOLUME':
        nd.inputs['Color'].default_value = (0.32, 0.62, 0.64, 1)
        nd.inputs['Density'].default_value = 0.4
        nd.inputs['Absorption Color'].default_value = (0.35, 0.8, 0.85, 1)
lx_ = np.arange(R.LAKE[0] - R.LAKE[2] * 1.2, R.LAKE[0] + R.LAKE[2] * 1.2 + 0.1, 2.0)
LX, LZ = np.meshgrid(lx_, lx_ - R.LAKE[0])
LH = R.ground(LX, LZ)
dep = np.clip(WL - LH, 0, 10)
ny_, nx_ = LX.shape
sco = np.stack([LX.ravel(), LZ.ravel(), np.full(LX.size, WL)], 1).astype(np.float32)
ii, jj = np.meshgrid(np.arange(nx_ - 1), np.arange(ny_ - 1))
sa = (ii + jj * nx_).ravel()
sq_ = np.stack([sa, sa + 1, sa + nx_ + 1, sa + nx_], 1).astype(np.int32)
hv = LH.ravel()
keep = (hv[sa] < WL + 0.3) | (hv[sa + 1] < WL + 0.3) | (hv[sa + nx_] < WL + 0.3) | (hv[sa + nx_ + 1] < WL + 0.3)
sq_ = sq_[keep]
sme = bpy.data.meshes.new('lake')
sme.vertices.add(LX.size)
sme.vertices.foreach_set('co', sco.ravel())
sme.loops.add(sq_.size)
sme.loops.foreach_set('vertex_index', sq_.ravel())
sme.polygons.add(len(sq_))
sme.polygons.foreach_set('loop_start', np.arange(0, sq_.size, 4, dtype=np.int32))
sme.polygons.foreach_set('loop_total', np.full(len(sq_), 4, dtype=np.int32))
sme.update(calc_edges=True)
sme.polygons.foreach_set('use_smooth', np.ones(len(sq_), dtype=bool))
sat = sme.color_attributes.new('Depth', 'FLOAT_COLOR', 'POINT')
sat.data.foreach_set('color', np.stack([dep.ravel() + 2.0, np.zeros(LX.size), np.zeros(LX.size), np.ones(LX.size)], 1).astype(np.float32).ravel())
lk = link(bpy.data.objects.new('lake', sme))
lk.data.materials.append(SEAM)
lk.visible_shadow = False
bpy.ops.mesh.primitive_cylinder_add(radius=R.LAKE[2] * 1.05, depth=abs(WL - 0.03 + 6.0), location=(R.LAKE[0], R.LAKE[1], (WL - 0.03 - 6.0) / 2), vertices=64)
wb = bpy.context.object
wb.data.materials.append(SEAV)
print('terrain+lake', round(time.time() - t0, 1), flush=True)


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
ROCKC = [tree_objects('rock%d' % k, lambda k=k: (P.rock_cluster(700 + k, size=3.0 + k * 0.7, base=(0.09, 0.085, 0.08), top=(0.3, 0.32, 0.22), top_amt=0.4, strata=0.45), None)) for k in range(6)]
ROCKW = [tree_objects('rockw%d' % k, lambda k=k: (P.rock(760 + k, size=2.2 + 0.4 * k, base=(0.08, 0.075, 0.07), top=(0.2, 0.2, 0.18), top_amt=0.3, strata=0.3), None)) for k in range(6)]
ARMOUR = [tree_objects('armour%d' % k, lambda k=k: (P.rock(800 + k, size=2.0 + 0.3 * (k % 3), base=(0.38, 0.37, 0.35), stretch=(1.1, 0.9, 0.7), cuts=18), None)) for k in range(6)]
roads_all = [np.asarray(p, float) for _, p in R.roads()]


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
    c = _weather(N, L, mixc(N, L, c, t, 0.12), tc, sp, streak=False, lichen=0.08, damp=False)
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


def lamp(x, z, h=4.5, arm=True, base=None):
    g1 = gh(x, z) if base is None else base
    cyl(DARK, (x, z, g1 - 0.2), (x, z, g1 + h), 0.07, 8, r2=0.05)
    cyl(DARK, (x, z, g1), (x, z, g1 + 0.6), 0.14, 8)
    cube((x, z, g1 + h + 0.25), (0.35, 0.35, 0.45), GLASS)
    cube((x, z, g1 + h + 0.52), (0.48, 0.48, 0.1), DARK)


def wall_run(mat, x0, z0, x1, z1, zb, zt, thick=1.2):
    Ln = math.hypot(x1 - x0, z1 - z0)
    if Ln < 0.3:
        return
    cube(((x0 + x1) / 2, (z0 + z1) / 2, (zb + zt) / 2), (Ln, thick, zt - zb), mat, rot=(0, 0, math.atan2(z1 - z0, x1 - x0)))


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



# =========================================================== shared kit from the rail yard
BRICK = stone_mat('brick', (0.4, 0.17, 0.1), (0.28, 0.11, 0.07), bw=0.25, bh=0.075, mortar=(0.46, 0.44, 0.4), msize=0.012, lichen=0.12)
BRICKD = stone_mat('brickdark', (0.27, 0.12, 0.08), (0.18, 0.08, 0.05), bw=0.25, bh=0.075, mortar=(0.36, 0.34, 0.3), msize=0.012, lichen=0.1)
WALLST = stone_mat('wallstone', (0.4, 0.39, 0.36), (0.27, 0.26, 0.24), bw=0.9, bh=0.45, mortar=(0.3, 0.29, 0.27), msize=0.03, lichen=0.45, irregular=0.08)
SLEEPW = wmat('sleeper', (0.09, 0.07, 0.05), 0.9, var=0.7, streak=False)
RAILM = wmat('rail', (0.2, 0.12, 0.08), 0.45, metal=0.75, var=0.6, streak=False)
RAILTOP = wmat('railtop', (0.55, 0.55, 0.56), 0.22, metal=1.0, streak=False, var=0.2)
BALLM = wmat('ballast', (0.2, 0.19, 0.18), 0.95, var=0.9, streak=False, bumpst=0.8)
GRAVM = wmat('gravel', (0.36, 0.34, 0.31), 0.95, var=0.8, streak=False, bumpst=0.8)
TIMBER = wmat('timber', (0.42, 0.3, 0.18), 0.85, var=0.6, streak=False)
BARKM = wmat('bark', (0.2, 0.15, 0.11), 0.95, var=0.6, streak=False)
CAB = wmat('cabinet', (0.42, 0.43, 0.41), 0.55, metal=0.4, var=0.4)
REDB = wmat('redbrick2', (0.3, 0.12, 0.08), 0.85, var=0.6)
LITE = LITE


def vboxes(mat, Cn, Sz, yaw):
    """Many boxes at once: centres (n,3), sizes (n,3) or (3,), yaw (n,) about z."""
    Cn = np.asarray(Cn, np.float32)
    n = len(Cn)
    if n == 0:
        return
    Sz = np.broadcast_to(np.asarray(Sz, np.float32), (n, 3))
    c, s = np.cos(yaw).astype(np.float32), np.sin(yaw).astype(np.float32)
    V = _CUBE_V[None] * Sz[:, None, :]
    X_ = V[..., 0] * c[:, None] - V[..., 1] * s[:, None]
    Y_ = V[..., 0] * s[:, None] + V[..., 1] * c[:, None]
    V = np.stack([X_, Y_, V[..., 2]], -1) + Cn[:, None, :]
    F = (np.arange(n)[:, None, None] * 8 + np.array(_CUBE_F)[None]).reshape(-1, 4)
    bput(mat, V.reshape(-1, 3), [tuple(f) for f in F])


def resample(P, step):
    """Points every `step` metres along a polyline (x, z[, h]) with their heading and interpolated grade."""
    P = np.asarray(P, float)
    seg = np.hypot(np.diff(P[:, 0]), np.diff(P[:, 1]))
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.arange(0, s[-1] + 1e-6, step)
    xs = np.interp(t, s, P[:, 0])
    zs = np.interp(t, s, P[:, 1])
    hs = np.interp(t, s, P[:, 2]) if P.shape[1] > 2 else None
    k = np.clip(np.searchsorted(s, t, side='right') - 1, 0, len(seg) - 1)
    yaw = np.arctan2(np.diff(P[:, 1]), np.diff(P[:, 0]))[k]
    return xs, zs, hs, yaw


def bez(p0, p1, p2, n=24):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * np.asarray(p0) + 2 * (1 - t) * t * np.asarray(p1) + t ** 2 * np.asarray(p2)


def ring_pt(cx, cz, r, a):
    return cx + r * math.cos(a), cz + r * math.sin(a)


def slab4(mat, P4, th=0.25):
    """A thick quad: four top corners (x, z, h), extruded down by th."""
    P4 = np.asarray(P4, np.float32)
    V = np.concatenate([P4, P4 - np.array([0, 0, th], np.float32)])
    F = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    bput(mat, V, F)


def gable_roof(T, W, Dl, eave, rise, mat, gable=None, ov=0.5, x0=0.0):
    """Pitched roof over a span of width W centred at local x0, ridge along local y; gable ends filled with `gable`."""
    pitch = math.atan2(rise, W / 2)
    Rr = np.array([x0, eave + rise])
    for sx in (-1, 1):
        E = np.array([x0 + sx * (W / 2 + ov), eave - ov * math.tan(pitch)])
        Mid = (Rr + E) / 2
        Ln = float(np.linalg.norm(E - Rr)) + 0.1
        nrm = np.array([sx * math.sin(pitch), math.cos(pitch)])
        c_ = Mid + nrm * 0.08
        box_l(T, mat, (c_[0], 0, c_[1]), (Ln, Dl + 2 * ov, 0.16), rot=(0, sx * pitch, 0))
    if gable is not None:
        prof_solid(gable, [(x0 - W / 2, eave), (x0 + W / 2, eave), (x0, eave + rise)], Dl, T)


def shed(x, z, W, Dl, eave, rise, wall, roof, seed, spans=1, rot=0.0, doors=(), windows=True, base=None):
    """Plain industrial shed: walls, pitched roof in one or more spans, doors on the gable ends."""
    rr = random.Random(seed)
    T = T_of(x, z, rot)
    g = gh(x, z) if base is None else base
    box_l(T, wall, (0, 0, g + eave / 2 - 0.5), (W, Dl, eave + 1.0))
    sw = W / spans
    for k in range(spans):
        gable_roof(T, sw, Dl, g + eave, rise, roof, wall, ov=0.4, x0=-W / 2 + sw * (k + 0.5))
    for (ey, dx, dw, dh) in doors:
        box_l(T, DARK, (dx, ey * (Dl / 2 + 0.02), g + dh / 2), (dw, 0.1, dh))
        box_l(T, rr.choice((GREENP, RUSTM, WOODG)), (dx + dw * 0.25, ey * (Dl / 2 + 0.08), g + dh / 2), (dw * 0.5, 0.08, dh - 0.1))
    if windows and not LITE:
        for sx in (-1, 1):
            for t in np.arange(-Dl / 2 + 3, Dl / 2 - 2, 4.0):
                box_l(T, GLASS, (sx * (W / 2 + 0.02), t, g + eave * 0.62), (0.05, 1.8, eave * 0.4))
                box_l(T, GRANITE if wall in (BRICK, BRICKD) else DARK, (sx * (W / 2 + 0.07), t, g + eave * 0.62 - eave * 0.2 - 0.06), (0.14, 2.0, 0.12))
    return T, g


def conveyor(p, q, w=1.6, support=12.0):
    """Covered belt gallery from p to q (x, z, h) on trestles down to the ground."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = q - p
    Ln = float(np.linalg.norm(d))
    yaw = math.atan2(d[1], d[0])
    pit = math.atan2(d[2], math.hypot(d[0], d[1]))
    c = (p + q) / 2
    cube(tuple(c), (Ln, w, 0.35), DARK, rot=(0, -pit, yaw))
    cube((c[0], c[1], c[2] + 1.15), (Ln, w + 0.3, 0.12), TIN, rot=(0, -pit, yaw))
    for e in (-1, 1):
        off = np.array([-math.sin(yaw) * e * (w / 2 + 0.1), math.cos(yaw) * e * (w / 2 + 0.1), 0])
        cyl(GALV, p + off + [0, 0, 0.3], q + off + [0, 0, 0.3], 0.06, 4)
        cyl(GALV, p + off + [0, 0, 1.1], q + off + [0, 0, 1.1], 0.06, 4)
    n = max(1, int(Ln / support))
    for k in range(1, n + 1):
        s_ = p + d * (k / (n + 1))
        g_ = gh(s_[0], s_[1])
        if s_[2] - g_ < 1.0:
            continue
        for e in (-1, 1):
            o_ = (-math.sin(yaw) * e * 1.2, math.cos(yaw) * e * 1.2)
            cyl(GALV, (s_[0] + o_[0], s_[1] + o_[1], g_ - 0.3), (s_[0] + o_[0] * 0.6, s_[1] + o_[1] * 0.6, s_[2] - 0.2), 0.14, 6)
        cube((s_[0], s_[1], s_[2] - 0.2), (0.4, 2.6, 0.3), GALV, rot=(0, 0, yaw))


def cone(x, z, r, h, seed, mat=None):
    g_ = min(gh(x + r * 0.7 * math.cos(a), z + r * 0.7 * math.sin(a)) for a in np.linspace(0, 6.28, 6))
    cyl(mat or GRAVM, (x, z, g_ - 0.5), (x, z, g_ + h), r, 28, r2=0.6)
    blob(mat or GRAVM, (x, z, g_ + h - 0.3), (1.2, 1.2, 0.6), seed, sub=1, amp=0.3)


def haul_truck(x, z, rot, seed):
    rr = random.Random(seed)
    T = _xf((x, z, gh(x, z)), (0, 0, rot), (1, 1, 1))
    box_l(T, DARK, (0, 0, 1.9), (9.0, 2.2, 0.8))
    for ex in (-3.2, 2.6):
        for e in (-1, 1):
            cyl_l(T, TYRE, (ex, e * 1.6, 1.35), (ex, e * 2.6, 1.35), 1.35, 18)
            cyl_l(T, YELLOW, (ex, e * 1.58, 1.35), (ex, e * 2.62, 1.35), 0.55, 10)
    prof_solid(YELLOW, [(-4.8, 2.4), (2.0, 2.4), (2.6, 4.6), (-4.8, 5.4), (-5.4, 4.0)], 5.2, T)
    box_l(T, YELLOW, (3.6, 0.9, 3.4), (2.0, 2.2, 2.0))
    box_l(T, GLASS, (4.62, 0.9, 3.6), (0.05, 1.8, 1.0))
    box_l(T, YELLOW, (3.9, -1.1, 2.6), (2.4, 1.6, 1.4))
    if rr.random() < 0.6:
        blob(GRAVM, loc(T, (-1.4, 0, 4.9)), (3.0, 2.2, 0.9), seed, sub=2, amp=0.25, flat=0.0)


def wire(p, q, sag, r=0.03, n=8, mat=None):
    p, q = np.asarray(p, float), np.asarray(q, float)
    prev = p
    for k in range(1, n + 1):
        t = k / n
        cur = p + (q - p) * t
        cur = cur - np.array([0, 0, 4 * sag * t * (1 - t)])
        cyl(mat or DARK, prev, cur, r, 4, caps=False)
        prev = cur


def hut(x, z, rot, seed):
    rr = random.Random(seed)
    g_ = gh(x, z)
    T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
    box_l(T, REDB, (0, 0, 1.4), (6.0, 3.8, 3.2))
    box_l(T, CONC, (0, 0, 3.1), (6.6, 4.4, 0.25))
    box_l(T, DARK, (0, 0, 3.27), (6.4, 4.2, 0.1))
    box_l(T, DOORC[rr.randrange(len(DOORC))], (1.6, -1.92, 1.05), (0.95, 0.06, 2.1))
    for t in (-1.2, 0.2):
        box_l(T, GLASS, (t, -1.92, 1.7), (1.0, 0.05, 0.8))
        box_l(T, WHITE, (t, -1.94, 1.25), (1.1, 0.05, 0.08))
    cyl_l(T, DARK, (-2.4, 1.2, 3.2), (-2.4, 1.2, 4.4), 0.1, 6)
    box_l(T, CAB, (3.25, 0.8, 1.0), (0.5, 1.0, 1.6))
    q_ = loc(T, (0, -3.6, 0))
    drums(q_[0], q_[1], 3, seed)


def van(x, z, rot, seed):
    rr = random.Random(seed)
    T = _xf((x, z, gh(x, z)), (0, 0, rot), (1, 1, 1))
    pm = rr.choice((WHITE, YELLOW, ORANGE, WHITE))
    box_l(T, pm, (-0.5, 0, 1.45), (4.4, 2.0, 2.1))
    box_l(T, pm, (2.25, 0, 1.0), (1.2, 2.0, 1.2))
    prof_solid(GLASS, [(1.65, 1.6), (2.4, 1.6), (1.85, 2.3), (1.65, 2.3)], 1.9, T)
    box_l(T, ORANGE, (0.3, 0, 2.6), (0.4, 1.2, 0.12))
    for ex in (-1.8, 1.9):
        for e in (-1, 1):
            cyl_l(T, TYRE, (ex, e * 0.82, 0.38), (ex, e * 1.02, 0.38), 0.38, 12)


def offices(x, z, rot, seed):
    rr = random.Random(seed)
    g_ = gh(x, z)
    T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
    for lev in range(2):
        for j in range(3 - lev):
            yy = -3.2 + j * 3.2 + lev * 1.6
            hz = 0.2 + lev * 2.85
            box_l(T, rr.choice((CREAM, WHITE, GREENP)), (0, yy, hz + 1.35), (9.8, 3.0, 2.7))
            box_l(T, DARK, (0, yy, hz + 2.72), (9.9, 3.05, 0.06))
            for t in (-3.0, -0.5, 2.5):
                box_l(T, GLASS, (t, yy - 1.52, hz + 1.6), (1.3, 0.05, 0.9))
    for k in range(14):
        box_l(T, GALV, (5.6, -4.6 + k * 0.28, 0.2 + k * 0.2), (1.0, 0.28, 0.06))
    box_l(T, GALV, (5.6, -0.5, 3.0), (1.2, 1.6, 0.1))
    for k in range(3):
        car(*loc(T, (-2.0 + k * 3.0, -7.5, 0))[:2], math.radians(rot) + math.pi / 2, seed + k)


# =========================================================== geothermal plant, pipelines, well pads, lake, fumaroles
t0 = time.time()
ALUM = wmat('alum', (0.6, 0.61, 0.6), 0.32, metal=0.85, streak=True, var=0.3)
CLAD = wmat('clad', (0.56, 0.6, 0.6), 0.55, metal=0.3, var=0.4)
CLADB = wmat('cladblue', (0.08, 0.2, 0.3), 0.5, metal=0.3, var=0.4)
SULF = wmat('sulphur', (0.75, 0.6, 0.08), 0.85, streak=False, var=0.6)
OCHRE = wmat('ochre', (0.5, 0.25, 0.08), 0.9, streak=False, var=0.6)
BASALT = wmat('basalt', (0.06, 0.055, 0.05), 0.9, streak=False, var=0.5, bumpst=0.6)
GREENT = wmat('transformer', (0.12, 0.2, 0.14), 0.5, metal=0.3, var=0.4)
STEAMS = []


def foot_min(x, z, r):
    """Lowest ground under a rock's footprint, so nothing overhangs a slope in mid-air."""
    a_ = np.linspace(0, 2 * np.pi, 9)[:-1]
    return float(min(gh(x, z), np.min(R.ground(x + r * np.cos(a_), z + r * np.sin(a_)))))




def steam_mat(name, dens):
    m, N, L, b = node_mat(name)
    N.remove(b)
    tc = N.new('ShaderNodeTexCoord')
    vp = N.new('ShaderNodeVolumePrincipled')
    vp.inputs['Color'].default_value = (0.92, 0.93, 0.95, 1)
    ln = N.new('ShaderNodeVectorMath')
    ln.operation = 'LENGTH'
    L.new(tc.outputs['Object'], ln.inputs[0])
    nz_ = N.new('ShaderNodeTexNoise')
    nz_.inputs['Scale'].default_value = 1.6
    nz_.inputs['Detail'].default_value = 5
    nz_.inputs['Roughness'].default_value = 0.6
    L.new(tc.outputs['Object'], nz_.inputs['Vector'])
    fall = rng_map(N, L, ln.outputs['Value'], 0.35, 1.0, 1.0, 0.0)
    puff = rng_map(N, L, nz_.outputs['Fac'], 0.42, 0.68, 0.0, 1.0)
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Object'], sep.inputs[0])
    thin = rng_map(N, L, sep.outputs['Z'], -0.6, 1.0, 1.0, 0.25)            # thinner as it rises
    dn = math_op(N, L, 'MULTIPLY', math_op(N, L, 'MULTIPLY', fall, puff), math_op(N, L, 'MULTIPLY', thin, dens))
    if os.environ.get('STEAMH'):
        vp.inputs['Density'].default_value = dens * 0.3
    else:
        L.new(dn, vp.inputs['Density'])
    L.new(vp.outputs[0], N['Material Output'].inputs['Volume'])
    return m


STEAMV = steam_mat('steam', 0.35)
STEAMT = steam_mat('steamthin', 0.08)
STEAMF = steam_mat('steamfar', 0.004)


_SHELL_MATS = {}
_LUMPS = []


def _shell_mat(dens):
    """Constant-density steam (Cycles pre-scans textured volumes, which cost minutes per view)."""
    key = round(dens, 6)
    if key not in _SHELL_MATS:
        m, N, L, b = node_mat('steamh%g' % key)
        N.remove(b)
        vp = N.new('ShaderNodeVolumePrincipled')
        vp.inputs['Color'].default_value = (0.92, 0.93, 0.95, 1)
        vp.inputs['Density'].default_value = dens
        L.new(vp.outputs[0], N['Material Output'].inputs['Volume'])
        _SHELL_MATS[key] = m
    return _SHELL_MATS[key]


def _lump(k):
    """Lumpy unit ball: an ico sphere pushed in and out by a few smooth waves (a billow outline)."""
    while len(_LUMPS) <= k:
        rr = random.Random(4100 + len(_LUMPS))
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.0)
        o = bpy.context.object
        me = o.data
        waves = [(Vector((rr.gauss(0, 1), rr.gauss(0, 1), rr.gauss(0, 1))).normalized() * rr.uniform(2.0, 4.5), rr.uniform(0, 6.28), rr.uniform(0.05, 0.11)) for _ in range(6)]
        for v in me.vertices:
            p = v.co.normalized()
            v.co = p * (1.0 + sum(a * math.sin(w.dot(p) + ph) for w, ph, a in waves))
        bpy.data.objects.remove(o)
        me.materials.append(_shell_mat(0.01))   # a slot; each object links its own density over it
        _LUMPS.append(me)
    return _LUMPS[k]


def steam(x, z, h0, r, rise, seed, thin=False, lean=(0.0, 0.0), mat=None):
    """A billowing plume: stacked, drifting blobs, each three nested shells of thin constant density
    so the edges fade instead of ending hard; thinner as it rises."""
    if os.environ.get('NOSTEAM'):
        return
    base = 0.0012 if mat is STEAMF else (0.03 if thin else 0.16)
    rr = random.Random(seed)
    n = max(1, int(rise / (r * 2.0)))
    for k in range(n):
        t = (k + 0.5) / n
        rad = r * (1.0 + 1.6 * t) * rr.uniform(0.85, 1.15)
        loc = (x + lean[0] * t * rise + rr.uniform(-r, r) * 0.3, z + lean[1] * t * rise + rr.uniform(-r, r) * 0.3, h0 + t * rise)
        rot = (rr.uniform(0, 6.28), rr.uniform(0, 6.28), rr.uniform(0, 6.28))
        sq = rr.uniform(0.8, 1.1)
        fade = round(1.0 - 0.65 * t, 1)
        lump = rr.randrange(4)
        for sh, part in ((1.0, 0.22), (0.78, 0.3), (0.55, 0.48)):
            o = link(bpy.data.objects.new('steam', _lump(lump)))
            o.location = loc
            o.rotation_euler = rot
            o.scale = (rad * sh, rad * sh, rad * sh * sq)
            o.visible_shadow = False
            o['far'] = mat is STEAMF
            o['mat'] = _shell_mat(base * fade * part).name
            STEAMS.append(o)


def _apply_steam_mats():
    for o in STEAMS:
        if not o.material_slots:
            continue
        o.material_slots[0].link = 'OBJECT'
        o.material_slots[0].material = bpy.data.materials[o['mat']]


def smooth1(v, k=4):
    out = np.copy(v)
    for i in range(len(v)):
        out[i] = np.mean(v[max(0, i - k):i + k + 1])
    return out


GATES = R.pipe_gates()


def pipeline(P, d):
    """Insulated steam line on concrete stands; lifts to 16 m on portals where it crosses a road."""
    xs_, zs_, _, yaw = resample(P, 4.0)
    if len(xs_) < 2:
        return
    gl = R.ground(xs_, zs_)
    r = d / 2
    hp = smooth1(gl, 3) + 2.0 + r
    hp = np.maximum(hp, gl + 1.4 + r)
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(xs_), np.diff(zs_)))])
    for gx_, gz_ in GATES:
        dg = np.hypot(xs_ - gx_, zs_ - gz_)
        if dg.min() > 3.0:
            continue
        sg_ = s[np.argmin(dg)]
        lift = np.clip((20.0 - np.abs(s - sg_)) / 6.0, 0, 1)
        hp = np.maximum(hp, gl + (16.0 + r) * lift + (hp - gl) * (1 - lift))
        for e in (-1, 1):                                        # portal frames either side of the road
            ss = sg_ + e * 13.0
            k = int(np.argmin(np.abs(s - ss)))
            nx_, nz_ = -math.sin(yaw[k]), math.cos(yaw[k])
            for w in (-1, 1):
                cyl(STEEL, (xs_[k] + nx_ * w * 2.2, zs_[k] + nz_ * w * 2.2, gl[k] - 0.3), (xs_[k] + nx_ * w * 2.2, zs_[k] + nz_ * w * 2.2, hp[k] - r - 0.2), 0.3, 6)
            cube((xs_[k], zs_[k], hp[k] - r - 0.35), (0.6, 5.2, 0.5), STEEL, rot=(0, 0, yaw[k]))
            cube((xs_[k], zs_[k], gl[k] - 0.1), (1.6, 6.0, 0.6), CONC, rot=(0, 0, yaw[k]))
    for k in range(len(xs_) - 1):
        p_ = (xs_[k], zs_[k], hp[k])
        q_ = (xs_[k + 1], zs_[k + 1], hp[k + 1])
        cyl(ALUM, p_, q_, r, 14, caps=False)
        if not LITE:
            cyl(ALUM, p_, (p_[0] + (q_[0] - p_[0]) * 0.03, p_[1] + (q_[1] - p_[1]) * 0.03, p_[2] + (q_[2] - p_[2]) * 0.03), r + 0.03, 14)
        if k % 2 == 0 and hp[k] - gl[k] < 6.0:
            cube((xs_[k], zs_[k], (gl[k] - 0.3 + hp[k] - r - 0.15) / 2), (0.55, 0.9, hp[k] - r - gl[k] + 0.15), CONC, rot=(0, 0, yaw[k]))
            cube((xs_[k], zs_[k], hp[k] - r - 0.1), (0.4, d + 0.4, 0.2), STEEL, rot=(0, 0, yaw[k]))
    for kk in (0, len(xs_) - 1):
        cyl(ALUM, (xs_[kk], zs_[kk], hp[kk] - r), (xs_[kk], zs_[kk], hp[kk] + r * 0.2), r * 1.02, 14)


npipe = 0
for P_, d_ in R.pipelines():
    pipeline(P_, d_)
    npipe += 1


# ---- the power plant
def ribbed(T, cx, cy, cz, sx, sy, sz, mat, pitch=0.9):
    box_l(T, mat, (cx, cy, cz), (sx, sy, sz))
    if LITE:
        return
    for t in np.arange(-sy / 2 + 0.4, sy / 2 - 0.2, pitch):
        for e in (-1, 1):
            box_l(T, mat, (cx + e * (sx / 2 + 0.04), cy + t, cz), (0.08, 0.14, sz - 0.1))
    for t in np.arange(-sx / 2 + 0.4, sx / 2 - 0.2, pitch):
        for e in (-1, 1):
            box_l(T, mat, (cx + t, cy + e * (sy / 2 + 0.04), cz), (0.14, 0.08, sz - 0.1))


g0 = gh(0.0, 0.0)
T = T_of(0.0, 0.0, 0.0)
ribbed(T, 0, 0, g0 + 11.0, 34.0, 72.0, 22.0, CLAD)
box_l(T, CLADB, (0, 0, g0 + 3.0), (34.3, 72.3, 6.0))
for e in (-1, 1):
    box_l(T, GLASS, (e * 17.15, 0, g0 + 18.5), (0.06, 66.0, 2.2))
    for t in np.arange(-30.0, 31.0, 10.0):
        box_l(T, DARK, (e * 17.2, t, g0 + 2.9), (0.08, 6.0, 5.6))       # roller doors
gable_roof(T, 34.0, 72.0, g0 + 22.0, 3.0, GALV, CLAD, ov=0.4)
for t in (-20.0, 0.0, 20.0):
    cyl_l(T, GALV, (8.0, t, g0 + 24.0), (8.0, t, g0 + 30.0), 1.3, 12)
    steam(8.0, t, g0 + 31.0, 2.0, 18.0, int(t) + 90, thin=True, lean=(0.4, 0.3))
# control building and its link bridge
building(-42.0, 0.0, 22.0, 18.0, 10.0, 501, wall=CREAM, roof=GALV, pitch=0.12, floors=3, chimneys=False, quoins=False, dormers=False)
# cooling cells: six fan cells on a louvred box, each with its plume
gc_ = gh(62.0, 0.0)
T = T_of(62.0, 0.0, 0.0)
box_l(T, CONC, (0, 0, gc_ + 1.0), (18.4, 96.4, 2.0))
box_l(T, CLAD, (0, 0, gc_ + 9.0), (18.0, 96.0, 14.0))
for j in range(6):
    cyj = -40.0 + j * 16.0
    if not LITE:
        for hh_ in np.arange(gc_ + 2.6, gc_ + 9.5, 0.55):
            for e in (-1, 1):
                box_l(T, DARK, (e * 9.08, cyj, hh_), (0.12, 14.6, 0.32), rot=(e * 0.0, e * 0.5, 0))
    cyl_l(T, GALV, (0, cyj, gc_ + 16.0), (0, cyj, gc_ + 20.5), 5.2, 24, r2=6.0, caps=False)
    cyl_l(T, DARK, (0, cyj, gc_ + 17.0), (0, cyj, gc_ + 17.2), 5.0, 24)
    box_l(T, CLAD, (0, cyj + 7.95, gc_ + 9.0), (18.0, 0.1, 14.0))
    steam(62.0, cyj, gc_ + 23.0, 5.5, 46.0, 200 + j, lean=(0.5, 0.25))
for k in range(28):
    box_l(T, GALV, (9.6 + 0.3, -47.0 + k * 0.3, gc_ + 0.2 + k * 0.56), (1.0, 0.3, 0.06))
# switchyard, transformers, separators, tanks, workshop
for sg in (1, -1):
    x, z = 0.0, sg * 62.0
    g_ = gh(x, z)
    for i in range(3):
        tx = x - 12.0 + i * 12.0
        cube((tx, z - sg * 6.0, g_ + 2.4), (6.0, 4.0, 4.6), GREENT)
        if not LITE:
            for t in np.arange(-2.6, 2.7, 0.5):
                cube((tx + t, z - sg * 8.3, g_ + 2.4), (0.12, 0.6, 3.6), GREENT)
        for b_ in (-1.6, 0.0, 1.6):
            cyl(CREAM, (tx + b_, z - sg * 6.0, g_ + 4.7), (tx + b_, z - sg * 6.0, g_ + 7.0), 0.22, 8, r2=0.12)
    for i in range(4):
        px_ = x - 18.0 + i * 12.0
        for zz_ in (z + sg * 2.0, z + sg * 10.0):
            cyl(GALV, (px_, zz_, g_ - 0.2), (px_, zz_, g_ + 12.0), 0.25, 6)
    for zz_ in (z + sg * 2.0, z + sg * 10.0):
        cube((x, zz_, g_ + 12.0), (38.0, 0.6, 0.8), GALV)
        for i in range(10):
            cyl(CREAM, (x - 17 + i * 3.8, zz_, g_ + 11.6), (x - 17 + i * 3.8, zz_, g_ + 9.8), 0.15, 6)
    for e in range(28):
        a_ = e / 28.0
        wx_ = x - 21.0 + 42.0 * a_
        for zz_ in (z - sg * 12.0, z + sg * 14.0):
            cyl(GALV, (wx_, zz_, g_ - 0.2), (wx_, zz_, g_ + 2.4), 0.04, 4)
            cube((wx_ + 0.75, zz_, g_ + 1.2), (1.5, 0.02, 2.2), MESH)
    # tall separators and their silencers
    for (sx_, sz_, hh_) in ((-60.0, 60.0, 26.0), (-160.0, 160.0, 24.0), (60.0, 160.0, 24.0)):
        z_ = sg * sz_
        g_ = gh(sx_, z_)
        cyl(CONC, (sx_, z_, g_ - 0.3), (sx_, z_, g_ + 3.0), 4.6, 20)
        cyl(ALUM, (sx_, z_, g_ + 3.0), (sx_, z_, g_ + hh_ - 3.0), 3.8, 24)
        cyl(ALUM, (sx_, z_, g_ + hh_ - 3.0), (sx_, z_, g_ + hh_), 3.8, 24, r2=1.2)
        cyl(ALUM, (sx_, z_, g_ + 3.0), (sx_, z_, g_ + 1.0), 3.8, 24, r2=1.5)
        for t in np.arange(g_ + 3.6, g_ + hh_ - 3.0, 3.0):
            cyl(DARK, (sx_, z_, t), (sx_, z_, t + 0.12), 3.86, 24)
        cyl(DARK, (sx_, z_, g_ + hh_ - 4.0), (sx_, z_, g_ + hh_ - 3.8), 5.0, 24)        # top platform
        for k in range(int(hh_ / 0.35)):
            cube((sx_ + 4.0, z_, g_ + 0.3 + k * 0.35), (0.06, 0.55, 0.04), GALV)
        cyl(GALV, (sx_ + 4.0, z_ - 0.3, g_), (sx_ + 4.0, z_ - 0.3, g_ + hh_ - 3.8), 0.04, 4)
        cyl(GALV, (sx_ + 4.0, z_ + 0.3, g_), (sx_ + 4.0, z_ + 0.3, g_ + hh_ - 3.8), 0.04, 4)
    # condensate tank and the workshop
    x, z = 90.0, sg * 70.0
    g_ = gh(x, z)
    cyl(WHITE, (x, z, g_ - 0.2), (x, z, g_ + 12.0), 7.0, 32)
    cyl(WHITE, (x, z, g_ + 12.0), (x, z, g_ + 13.2), 7.05, 32, r2=1.0)
    for k in range(40):
        a_ = k * 0.16
        cube((x + math.cos(a_) * 7.4, z + math.sin(a_) * 7.4, g_ + 0.3 + k * 0.3), (0.9, 0.35, 0.06), GALV, rot=(0, 0, a_ + math.pi / 2))
    shed(-90.0, sg * 45.0, 26.0, 14.0, 7.0, 2.0, CLAD, GALV, 77 + (sg > 0), doors=((-sg, -5.0, 5.0, 5.0), (-sg, 5.0, 5.0, 5.0)))
    # plant roads: lamps and parked vehicles
    for t in np.arange(-110.0, 111.0, 27.5):
        lamp(t, sg * 95.0, 7.0)
    for k in range(3):
        car(-72.0 + k * 3.2, sg * 18.0, math.pi / 2, 600 + k + (sg > 0) * 5)
    van(110.0, sg * 30.0, math.pi / 2, 620 + (sg > 0))
    haul_truck(-118.0, sg * 70.0, math.pi / 2 * sg, 630 + (sg > 0))
print('plant', npipe, round(time.time() - t0, 1), flush=True)

# ---- well pads, silencers and the drilling rig
t0 = time.time()


def silencer(x, z, seed, vent=True):
    g_ = gh(x, z)
    for dx in (-4.0, 4.0):
        cyl(RUSTM, (x + dx, z, g_ - 0.3), (x + dx, z, g_ + 13.0), 3.2, 20, caps=False)
        cyl(DARK, (x + dx, z, g_ + 12.6), (x + dx, z, g_ + 12.8), 3.0, 20)
        for t in (3.0, 7.0, 11.0):
            cyl(DARK, (x + dx, z, g_ + t), (x + dx, z, g_ + t + 0.2), 3.26, 20)
        if vent:
            steam(x + dx, z, g_ + 16.0, 2.6, 22.0, seed + int(dx), thin=True, lean=(0.5, 0.2))
    cyl(RUSTM, (x - 4.0, z, g_ + 4.0), (x + 4.0, z, g_ + 4.0), 1.0, 12)
    cube((x, z, g_ + 0.3), (16.0, 8.0, 0.8), CONC)


def wellhead(x, z, seed):
    g_ = gh(x, z)
    cube((x, z, g_ + 0.05), (3.4, 3.4, 0.3), CONC)
    cyl(STEEL, (x, z, g_ + 0.2), (x, z, g_ + 1.4), 0.55, 12)
    for k, hh_ in enumerate((1.4, 2.2, 3.0)):
        cyl(RED if k == 1 else STEEL, (x, z, g_ + hh_), (x, z, g_ + hh_ + 0.6), 0.42, 12)
        cyl(DARK, (x, z - 0.5, g_ + hh_ + 0.3), (x, z - 0.65, g_ + hh_ + 0.3), 0.32, 12)
    cyl(ALUM, (x, z, g_ + 2.0), (x + 6.0, z, g_ + 2.0), 0.35, 10)
    cyl(ALUM, (x + 6.0, z, g_ + 2.0), (x + 6.0, z + 6.0, g_ + 2.0), 0.35, 10)


def derrick(x, z, g_):
    """Land drilling rig: substructure, drill floor, a 45 m mast, doghouse, pipe rack, mud tanks."""
    for ex in (-1, 1):
        for ez in (-1, 1):
            cube((x + ex * 5.0, z + ez * 5.0, g_ + 4.0), (1.0, 1.0, 8.0), RED)
        cyl(RED, (x + ex * 5.0, z - 5.0, g_ + 0.5), (x + ex * 5.0, z + 5.0, g_ + 7.5), 0.18, 4)
    cube((x, z, g_ + 8.3), (13.0, 13.0, 0.6), RED)
    b0, b1, H_ = 9.0, 2.6, 45.0
    Pp = lambda c, t: (x + c[0] * (b0 + (b1 - b0) * t) / 2, z + c[1] * (b0 + (b1 - b0) * t) / 2, g_ + 8.6 + t * H_)
    cs_ = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for c in cs_:
        cyl(RED, Pp(c, 0.0), Pp(c, 1.0), 0.22, 6)
    for kk in range(12):
        ta, tb = kk / 12, (kk + 1) / 12
        for i in range(4):
            a_, b_ = cs_[i], cs_[(i + 1) % 4]
            if i == 0 and kk < 2:
                continue                                         # V-door opening
            cyl(RED, Pp(a_, ta), Pp(b_, tb), 0.08, 4)
            cyl(RED, Pp(a_, tb), Pp(b_, tb), 0.09, 4)
    cube((x, z, g_ + 8.6 + H_ + 1.2), (3.6, 3.6, 2.4), YELLOW)
    cube((x, z, g_ + 8.6 + H_ * 0.55), (2.0, 1.6, 3.4), YELLOW)       # travelling block
    cyl(STEEL, (x, z, g_ + 8.6 + H_ * 0.55 - 1.7), (x, z, g_ + 8.6), 0.15, 6)
    cube((x + 8.5, z + 3.0, g_ + 10.2), (4.0, 7.0, 3.2), WHITE)       # doghouse
    cube((x + 6.5, z + 3.0, g_ + 10.6), (0.05, 2.0, 1.0), GLASS)
    prof_solid(GALV, [(-6.5, 0.0), (-24.0, 0.0), (-24.0, 1.2), (-6.5, 8.6)], 2.4, lambda v: np.asarray(v, np.float32) + np.array([x, z - 4.0, g_], np.float32))   # catwalk
    for k in range(5):
        for j in range(8):
            cyl(STEEL, (x - 32.0, z - 6.0 + j * 0.42, g_ + 0.6 + k * 0.42), (x - 22.0 - 2.0, z - 6.0 + j * 0.42, g_ + 0.6 + k * 0.42), 0.18, 8)
    for e in (-1, 1):
        cube((x - 28.0, z - 4.5 + e * 3.0, g_ + 0.35), (12.0, 0.4, 0.7), WOODG)
    T = _xf((x, z, g_), (0, 0, 0.0), (1, 1, 1))
    containers(x - 6.0, z - 26.0, 0, 1, 811)


nwell = 0
for (x, z, kind) in R.wellpads():
    if kind == 'rig':
        g_ = gh(x, z)
        derrick(x, z, g_)
        steam(x + 18.0, z - 18.0, g_ + 2.0, 3.0, 14.0, 77, thin=True)
        continue
    rr = random.Random(int(abs(x) + abs(z) * 3))
    for j in range(3):
        wellhead(x - 10.0 + j * 10.0, z, rr.randrange(999))
        nwell += 1
    silencer(x + 2.0, z + (16.0 if z > 0 else -16.0), int(abs(x) + abs(z)))
    cube((x - 18.0, z - 10.0, gh(x - 18.0, z - 10.0) + 1.3), (5.0, 3.0, 2.6), CREAM)
    for k in range(30):
        a_ = k / 30.0 * 2 * math.pi
        px_, pz_ = x + math.cos(a_) * 32.0, z + math.sin(a_) * 32.0
        if abs(math.sin(a_)) < 0.3 and math.cos(a_) > 0:
            continue
        cyl(GALV, (px_, pz_, gh(px_, pz_) - 0.2), (px_, pz_, gh(px_, pz_) + 2.0), 0.05, 4)
for k, (x, z, w, d, h, kind) in enumerate(R.buildings()):
    if kind == 'rigcamp':
        offices(x, z, 0, 900 + k)
    elif kind == 'mudtanks':
        g_ = gh(x, z)
        for j in range(3):
            cube((x, z - 10.0 + j * 10.0, g_ + 1.6), (8.0, 9.0, 3.2), GREENP if j % 2 else DARK)
            cube((x, z - 10.0 + j * 10.0, g_ + 3.3), (8.2, 9.2, 0.15), GALV)
        cube((x - 10.0, z, g_ - 0.15), (8.0, 26.0, 0.4), OCHRE)
    elif kind == 'hut':
        hut(x, z, 90, 950 + k)
    elif kind == 'bathhouse':
        building(x, z, w, d, h, 951, rot=0.0, wall=FIELDST, roof=SLATE2, pitch=0.55, floors=2, quoins=True)
        steam(x + 2.0, z + 6.0, gh(x, z) + h + 4.0, 1.4, 8.0, 952, thin=True)
        # boardwalk out over the sinter to the water
        for t in np.arange(x + w / 2, x + w / 2 + 52.0, 2.0):
            gg = max(gh(t, z), R.WL)
            cube((t + 1.0, z, gg + 0.9), (2.05, 3.0, 0.12), WOODG)
            for e in (-1, 1):
                cyl(WOODG, (t, z + e * 1.4, gg - 0.6), (t, z + e * 1.4, gg + 1.9), 0.08, 5)
            cyl(WOODG, (t, z + 1.4, gg + 1.85), (t + 2.0, z + 1.4, gg + 1.85), 0.04, 4)
            cyl(WOODG, (t, z - 1.4, gg + 1.85), (t + 2.0, z - 1.4, gg + 1.85), 0.04, 4)
print('wells', nwell, round(time.time() - t0, 1), flush=True)

# ---- fumaroles, mud pots and steam over the lake
t0 = time.time()
for k, (x, z, s) in enumerate(R.fumaroles()):
    g_ = gh(x, z)
    rr = random.Random(k + 400)
    for j in range(5):
        blob(rr.choice((SULF, SULF, OCHRE, WHITE)), (x + rr.uniform(-3, 3) * s, z + rr.uniform(-3, 3) * s, g_ - 0.2), (rr.uniform(1.0, 2.6) * s, rr.uniform(1.0, 2.6) * s, rr.uniform(0.3, 0.9) * s), k * 11 + j, sub=1, amp=0.4, flat=0.0)
    if k % 2 == 0:
        steam(x, z, g_ + 2.5 * s, 1.6 * s, 14.0 * s, 500 + k, thin=(k % 4 != 0), lean=(0.5, 0.2))
LX0, LZ0, LR = R.LAKE
for k in range(9):
    a_ = k / 9 * 2 * math.pi
    rad = LR * (0.3 + 0.4 * (k % 3) / 2)
    steam(LX0 + math.cos(a_) * rad, LZ0 + math.sin(a_) * rad, R.WL + 4.0, 9.0, 12.0, 700 + k, thin=True, lean=(0.6, 0.2))
print('steam', len(STEAMS), round(time.time() - t0, 1), flush=True)

# ---- high-voltage line from the switchyard out over the caldera wall, both ways
t0 = time.time()
for sg in (1, -1):
    pyl = [(-30.0, sg * 110.0), (-90.0, sg * 220.0), (-160.0, sg * 350.0), (-230.0, sg * 480.0), (-300.0, sg * 610.0), (-370.0, sg * 740.0)]
    for (x_, z_) in pyl:
        g_ = gh(x_, z_)
        b0, b1, H_ = 8.0, 1.8, 34.0
        Pp = lambda c, t: (x_ + c[0] * (b0 + (b1 - b0) * t) / 2, z_ + c[1] * (b0 + (b1 - b0) * t) / 2, g_ + t * H_)
        cs_ = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        for c in cs_:
            cyl(GALV, Pp(c, -0.02), Pp(c, 1.0), 0.16, 5)
        for kk in range(8):
            ta, tb = kk / 8, (kk + 1) / 8
            for i in range(4):
                a_, b_ = cs_[i], cs_[(i + 1) % 4]
                cyl(GALV, Pp(a_, ta), Pp(b_, tb), 0.06, 4)
                cyl(GALV, Pp(b_, ta), Pp(a_, tb), 0.06, 4)
        cube((x_, z_, g_ + 0.8 * H_), (14.0, 0.6, 0.6), GALV)
        cube((x_, z_, g_ + 0.95 * H_), (10.0, 0.6, 0.6), GALV)
    for (a_, b_) in zip(pyl[:-1], pyl[1:]):
        for e, hh_ in ((-6.5, 0.8), (6.5, 0.8), (-4.6, 0.95), (4.6, 0.95)):
            wire((a_[0] + e, a_[1], gh(*a_) + hh_ * 34 - 2.4), (b_[0] + e, b_[1], gh(*b_) + hh_ * 34 - 2.4), 5.0, 0.035, 10)
print('pylons', round(time.time() - t0, 1), flush=True)

# ---- cover and base kit
t0 = time.time()


def pipe_stack(x, z, rot, seed):
    g_ = gh(x, z)
    T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
    for lay in range(3):
        for i in range(4 - lay):
            y_ = -2.1 + i * 1.4 + lay * 0.7
            cyl_l(T, ALUM if (i + lay) % 2 else RUSTM, (-6.0, y_, 0.7 + lay * 1.2), (6.0, y_, 0.7 + lay * 1.2), 0.65, 12)
    for t in (-4.0, 0.0, 4.0):
        box_l(T, WOODG, (t, 0, 0.1), (0.3, 6.0, 0.25))


def block_wall(x, z, rot, seed):
    rr = random.Random(seed)
    g_ = gh(x, z)
    T = _xf((x, z, g_ - 0.1), (0, 0, math.radians(rot)), (1, 1, 1))
    for row in range(7):
        off = 0.8 if row % 2 else 0.0
        for i in range(12):
            t = -9.6 + off + i * 1.6
            if t > 9.6:
                continue
            box_l(T, CONC, (t, 0, 0.4 + row * 0.8), (1.58, 0.8, 0.78), rot=(0, 0, rr.uniform(-0.01, 0.01)))
    for e in (-1, 1):
        for row in range(5):
            box_l(T, CONC, (e * 10.0, 1.6, 0.4 + row * 0.8), (0.8, 2.4, 0.78))


for k, (kind, x, z, rot, s) in enumerate(R.covers()):
    sd = 9000 + k * 17
    rr = random.Random(sd)
    if kind == 'wreck':
        truck(x, z, rot, sd)
        blob(DARK, (x, z, gh(x, z) - 0.3), (6.0, 3.0, 0.15), sd, sub=1, amp=0.3)
    elif kind == 'pipes':
        pipe_stack(x, z, rot, sd)
    elif kind == 'silencer':
        silencer(x, z, sd, vent=(k % 2 == 0))
    elif kind == 'blocks':
        block_wall(x, z, rot, sd)
    elif kind == 'container':
        containers(x, z, rot, 2, sd)
    elif kind == 'boulders':
        for j in range(5):
            bx_, bz_, bs_ = x + rr.uniform(-9, 9), z + rr.uniform(-9, 9), rr.uniform(1.4, 2.2)
            place_tree(ROCKC[rr.randrange(6)], bx_, bz_, bs_, rr.uniform(0, 6.28), (rr.uniform(-0.1, 0.1), rr.uniform(-0.1, 0.1)), sink=0.8 * bs_, base=foot_min(bx_, bz_, 2.2 * bs_))
ally, enemy, ra, re = R.bases()
for sg, pts in ((-1, ally), (1, enemy)):
    containers(-52.0, sg * 548.0, 90 if sg < 0 else -90, 2, 41 + (sg > 0))
    containers(56.0, sg * 552.0, 90 if sg < 0 else -90, 2, 43 + (sg > 0))
    fuel_tanks(95.0, sg * 540.0, 3, 45 + (sg > 0))
    lattice_mast(-92.0, sg * 556.0, 34.0, 47)
    for (bx, bz) in pts[1:]:
        hesco_ring(bx, bz + sg * 14.0, 6.0, int(bx * 3 + bz))
print('covers', round(time.time() - t0, 1), flush=True)

# ---- lava field: basalt boulders on the ridges, moss hummocks, a few dwarf birches and grass by the warm ground
t0 = time.time()
MOSSB = [tree_objects('mossb%d' % k, lambda k=k: TR.bush(860 + k, s=1.2 + 0.2 * k, tint=(0.36, 0.4, 0.26))) for k in range(3)]
BIRCH = [tree_objects('birch%d' % k, lambda k=k: TR.bush(880 + k, s=2.0 + 0.3 * k, tint=(0.3, 0.38, 0.16))) for k in range(3)]
lr = np.random.default_rng(17)


pts = lr.uniform(-640, 640, (26000 if not LITE else 6000, 2))
px, pz = pts[:, 0], pts[:, 1]
hh = R.ground(px, pz)
e = 1.5
sl_ = np.hypot(R.ground(px + e, pz) - R.ground(px - e, pz), R.ground(px, pz + e) - R.ground(px, pz - e)) / (2 * e)
inplant = np.hypot(px, pz * 0.75) < 125
inbase = np.hypot(px, np.abs(pz) - R.BASE_Z) < 85
inlake = np.hypot(px - R.LAKE[0], pz - R.LAKE[1]) < R.LAKE[2] * 1.15
nb_, nm_ = 0, 0
for i in range(len(px)):
    if inplant[i] or inbase[i] or inlake[i]:
        continue
    x, z = float(px[i]), float(pz[i])
    if near_road(x, z, 6):
        continue
    u = lr.random()
    if 0.5 < sl_[i] < 1.1 and u < 0.2:
        sc_ = float(lr.uniform(0.45, 1.05))
        place_tree(ROCKC[int(lr.integers(6))], x, z, sc_, float(lr.uniform(0, 6.28)), (float(lr.uniform(-0.15, 0.15)), float(lr.uniform(-0.15, 0.15))), sink=0.9 * sc_, base=foot_min(x, z, 2.2 * sc_))
        nb_ += 1
    elif u < 0.05:
        sc_ = float(lr.uniform(0.35, 0.9))
        place_tree(ROCKW[int(lr.integers(6))], x, z, sc_, float(lr.uniform(0, 6.28)), (float(lr.uniform(-0.15, 0.15)), 0.0), sink=0.4 * sc_, base=foot_min(x, z, 1.2 * sc_))
        nb_ += 1
    elif u < 0.16 and x > R.flow_front(z) + 5:
        place_tree(MOSSB[int(lr.integers(3))], x, z, float(lr.uniform(0.5, 1.0)), float(lr.uniform(0, 6.28)), sink=0.35)
        nm_ += 1
    elif u < 0.175 and x > R.flow_front(z) + 5:
        place_tree(BIRCH[int(lr.integers(3))], x, z, float(lr.uniform(0.6, 1.1)), float(lr.uniform(0, 6.28)), sink=0.3)
        nm_ += 1
print('lava field', nb_, nm_, round(time.time() - t0, 1), flush=True)
# the volcano beyond the rim keeps smoking
steam(VOLC[0], VOLC[1], 2100.0, 160.0, 1400.0, 999, lean=(0.7, 0.1), mat=STEAMF)
_apply_steam_mats()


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
    if g0 < WL - 0.3:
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
            if (a_.z > WL) != (b_.z > WL):
                t = (a_.z - WL) / (a_.z - b_.z)
                p = a_.lerp(b_, t)
                pts.append((round(p.x / 0.5), round(p.y / 0.5)))
    cells = sorted(set(pts))
    rr_ = random.Random(len(robot_roots))
    for (cx_, cy_) in cells:
        px, py = cx_ * 0.5, cy_ * 0.5
        for j in range(2):
            blob(FOAM, (px + rr_.uniform(-0.6, 0.6), py + rr_.uniform(-0.6, 0.6), WL + 0.03), (rr_.uniform(0.4, 1.0), rr_.uniform(0.4, 1.0), 0.07), cx_ * 31 + cy_ + j, sub=1, amp=0.5)
        for j in range(3):                                   # ripples and a spreading foam trail
            a_ = rr_.uniform(0, 6.28)
            r_ = rr_.uniform(1.2, 3.5)
            blob(FOAM, (px + math.cos(a_) * r_, py + math.sin(a_) * r_, WL + 0.02), (rr_.uniform(0.2, 0.6), rr_.uniform(0.2, 0.6), 0.04), cx_ * 17 + cy_ * 3 + j, sub=1, amp=0.6)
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
SUN_EL, SUN_AZ = float(os.environ.get('SUN_EL', '30')), float(os.environ.get('SUN_AZ', '205'))   # afternoon sun from the south-west, down the valley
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
# mountain haze: thin blue air that lifts the far ridges off the valley
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 700))
hz2 = bpy.context.object
hz2.scale = (30000, 30000, 1500)
m2, N2, L2, b2 = node_mat('haze')
N2.remove(b2)
vs2 = N2.new('ShaderNodeVolumePrincipled')
vs2.inputs['Color'].default_value = (0.86, 0.85, 0.84, 1)
tc2 = N2.new('ShaderNodeTexCoord')
sp2 = N2.new('ShaderNodeSeparateXYZ')
L2.new(tc2.outputs['Object'], sp2.inputs[0])
L2.new(rng_map(N2, L2, sp2.outputs['Z'], -0.5, -0.3, float(os.environ.get('HAZE', '0.00007')), 0.00005), vs2.inputs['Density'])
L2.new(vs2.outputs[0], N2['Material Output'].inputs['Volume'])
hz2.data.materials.append(m2)

sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.volume_step_rate = 4.0
sc.cycles.volume_max_steps = 48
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
sc.view_settings.exposure = float(os.environ.get('EXPOSURE', '-1.8'))
cd = bpy.data.cameras.new('c')
cam = link(bpy.data.objects.new('c', cd))
sc.camera = cam
cd.clip_end = 30000


def shoot(name, loc, tgt, lens, robots=()):
    for o_ in STEAMS:   # volumes cost a lot: only plumes near the camera render (plus the volcano's)
        o_.hide_render = not (o_['far'] or math.hypot(o_.location.x - loc[0], o_.location.y - loc[1]) < (1100.0 if name.startswith("aerial") else 520.0))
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
    'aerial': ((560, -760, 330), (-20, -40, 0), 26, []),
    'aerial2': ((-560, 700, 380), (40, 20, 0), 24, []),
    'plant': ((-78, -150, '6'), (16, 6, '14'), 24, [(R0, -40, -112, 20)]),
    'cooling': ((128, -86, '4'), (60, 0, '14'), 24, [(R1, 116, -24, 230)]),
    'pipes': ((-150, -330, '4'), (-130, -240, '10'), 24, [(R0, -150, -265, 40)]),
    'drill': ((-262, -82, '9'), (-300, 0, '24'), 24, [(R1, -322, -44, 150)]),
    'cones': ((-300, -560, '6'), (-380, -390, '30'), 24, [(R0, -318, -505, 160)]),
    'lake': ((222, -58, '4'), (345, 20, '2'), 24, [(R0, 318, -36, 210)]),
    'bathhouse': ((196, -42, '4'), (250, 6, '6'), 24, [(R1, 270, 30, 250)]),
    'fissure': ((118, -196, '4'), (226, -250, '6'), 24, [(R1, 205, -238, 120)]),
    'lavafield': ((-120, -430, '3'), (60, -250, '4'), 24, [(R0, -40, -340, 30), (R1, 30, -300, 10)]),
    'base': ((-40, -605, '10'), (0, -300, '4'), 26, [(R0, -10, -520, 0), (R1, 34, -526, 0)]),
}
if os.environ.get('CAM'):
    v_ = [float(t) for t in os.environ['CAM'].split(',')]
    CAMS['dbg'] = ((v_[0], v_[1], v_[2]), (v_[3], v_[4], v_[5]), v_[6], [])
for k in SHOTS:
    loc, tgt, lens, rb = CAMS[k]
    shoot(k, loc, tgt, lens, [r for r in rb if r[0]])
