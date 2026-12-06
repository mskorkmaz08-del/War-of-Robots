"""
Detailed look-development renders of map 5 (mountain rail yard) in Blender.
Usage: python render_rail.py out_prefix samples shots [robot.blend ...]
env: PCT (resolution %), ATLAS (foliage atlas png), TREES (max tree count), SUN_EL, SUN_AZ, EXPOSURE, LITE (skip heavy detail)
A big freight yard on an alpine valley floor: main lines between two tunnels, fans of sidings full of
parked wagons, a roundhouse and turntable, container stacks; a station village on a bench above a
retaining wall; a wadeable mountain river and a gravel works cut into benches on the east slope.
Pine and spruce forest up both sides, afternoon sun from down the valley.
"""
import sys, os, math, random, time
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'props'))
import rail as R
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




# =========================================================== terrain
t0 = time.time()
STEP = 2.0
xs = np.arange(-R.HALF - 200, R.HALF + 200 + 0.1, STEP)
X, Z = np.meshgrid(xs, xs)
H = R.ground(X, Z)
n = len(xs)
gz, gx = np.gradient(H, STEP)
slope = np.hypot(gx, gz)
A = np.abs(Z)
RX = R.river_x(Z)
DR = np.abs(X - RX)


def poly_dist(P_):
    return C._poly_dist(X, Z, np.asarray(P_, float)[:, :2])


paved = np.zeros_like(H)
dirt = np.zeros_like(H)
RW = {'yard': 8.0, 'hairpin': 7.0, 'village': 6.5, 'works': 8.0}
for name, p in R.roads():
    d = poly_dist(p)
    w = RW[name]
    if name == 'works':
        dirt = np.maximum(dirt, 1 - C.smooth(w * 0.4, w * 0.75, d))
    else:
        paved = np.maximum(paved, 1 - C.smooth(w * 0.45, w * 0.6, d))
# ballast: the whole graded yard floor, and a strip under the main lines out to the tunnels
YARDF = (1 - C.smooth(168.0, 178.0, np.abs(X - 2.0))) * (1 - C.smooth(560.0, 600.0, A)) * (1 - C.smooth(0.6, 1.5, H)) * C.smooth(-0.6, -0.2, H)
MAINS = (1 - C.smooth(6.0, 9.0, np.abs(X + 125.5)))
ballast = np.maximum(YARDF * (1 - DR.__lt__(R.RIVER_W * 1.1)), MAINS * (H < 3.0))
ballast = ballast * (1 - paved)
# village bench: cobbled lanes and the little square in front of the church
cobble = ((X < R.WALL_X - 8) & (X > -395) & (A < 215) & (H > 25)).astype(float) * np.maximum(1 - C.smooth(3.0, 4.5, np.abs(X + 250.0)), 1 - C.smooth(3.0, 4.5, np.abs(Z)) * (X > -385))
cobble = np.maximum(cobble, ((np.abs(X - R.VILLAGE[0] - 25) < 14) & (A < 18) & (H > 25)).astype(float))
rock = np.clip((slope - 0.7) / 0.45, 0, 1)
# works benches: crushed stone and quarry faces
quarry = ((X > 266) & (X < 446) & (A < 300)).astype(float) * C.smooth(8.0, 14.0, H) * (1 - C.smooth(48.0, 56.0, H))
quarry = np.maximum(quarry, (DR < R.RIVER_W * 0.85).astype(float))        # river bed: pebbles
forest = C.smooth(31.0, 36.0, H) * (1 - quarry) * np.clip((C.noise(X, Z, 0.012, 7.7) + 0.35) / 0.2, 0, 1)
forest = np.maximum(forest, C.smooth(445.0, 470.0, X) * (1 - quarry))
forest = forest * (1 - ((X > -392) & (X < -228) & (A < 225) & (H > 25)))      # village bench is meadow
crag = rock * (2.2 * C.noise(X, Z, 0.07, 8.8, 3) + 0.8 * C.noise(X, Z, 0.25, 9.4, 2)) * (1 - C.smooth(R.WALL_X - 6, R.WALL_X + 2, X) * C.smooth(R.WALL_X - 14, R.WALL_X - 8, X))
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
at.data.foreach_set('color', np.stack([paved.ravel(), rock.ravel(), ballast.ravel(), cobble.ravel()], 1).astype(np.float32).ravel())
at2 = me.color_attributes.new('Mask2', 'FLOAT_COLOR', 'POINT')
at2.data.foreach_set('color', np.stack([forest.ravel(), dirt.ravel(), quarry.ravel(), np.ones(n * n)], 1).astype(np.float32).ravel())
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
    sandt = tex('terrain_sand_albedo.jpg', 5)
    dirtt = tex('terrain_dirt_albedo.jpg', 6)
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
    # alpine meadow, late summer: green in the hollows, drying to straw on the knolls, flowers
    gcol = mixc(N, L, (0.05, 0.1, 0.02), (0.16, 0.15, 0.05), rng_map(N, L, nz.outputs['Fac'], 0.4, 0.65))
    gcol = mixc(N, L, gcol, dirtt.outputs['Color'], rng_map(N, L, fine.outputs['Fac'], 0.6, 0.75, 0.0, 0.25))
    # forest floor: needles, moss and shade
    ff = mixc(N, L, dirtt.outputs['Color'], (0.05, 0.035, 0.02), 0.6)
    ff = mixc(N, L, ff, (0.03, 0.06, 0.02), rng_map(N, L, fine.outputs['Fac'], 0.45, 0.6, 0.0, 0.6))
    c = mixc(N, L, gcol, ff, s2.outputs['Red'])
    # dirt haul roads and worn paths
    c = mixc(N, L, c, mixc(N, L, dirtt.outputs['Color'], (0.3, 0.26, 0.2), 0.35), math_op(N, L, 'MULTIPLY', s2.outputs['Green'], rng_map(N, L, fine.outputs['Fac'], 0.3, 0.55, 0.6, 1.0)))
    # crushed stone on the works benches; river pebbles darker and wet below the water line
    qc = mixc(N, L, rubt.outputs['Color'], (0.3, 0.29, 0.27), 0.6)
    qc = mixc(N, L, qc, (0.4, 0.38, 0.34), rng_map(N, L, sp.outputs['Z'], -0.5, -1.5), 'MULTIPLY')
    qc = mixc(N, L, qc, (0.08, 0.1, 0.05), math_op(N, L, 'MULTIPLY', rng_map(N, L, sp.outputs['Z'], -1.2, -2.5), 0.6))
    c = mixc(N, L, c, qc, s2.outputs['Blue'])
    # rock outcrops and the retaining wall's cut
    rk = mixc(N, L, cliff.outputs['Color'], (0.28, 0.27, 0.26), 0.4)
    rk = mixc(N, L, rk, (0.5, 0.52, 0.32), math_op(N, L, 'MULTIPLY', rng_map(N, L, fine.outputs['Fac'], 0.55, 0.62), 0.5))
    c = mixc(N, L, c, rk, rng_map(N, L, math_op(N, L, 'ADD', s1.outputs['Green'], rng_map(N, L, nz.outputs['Fac'], 0.4, 0.6, -0.2, 0.2)), 0.35, 0.65))
    # track ballast: grey-brown granite chippings, rust-stained and oily along the tracks
    bal = mixc(N, L, rubt.outputs['Color'], (0.1, 0.098, 0.095), 0.8)
    bal = mixc(N, L, bal, (0.2, 0.19, 0.17), math_op(N, L, 'MULTIPLY', rng_map(N, L, nz.outputs['Fac'], 0.35, 0.7), 0.5))
    oil = N.new('ShaderNodeTexWave')
    oil.inputs['Scale'].default_value = 0.2
    oil.inputs['Distortion'].default_value = 1.5
    oil.bands_direction = 'X'
    L.new(tc.outputs['Object'], oil.inputs['Vector'])
    bal = mixc(N, L, bal, (0.12, 0.07, 0.04), math_op(N, L, 'MULTIPLY', rng_map(N, L, nz.outputs['Fac'], 0.45, 0.65), 0.6))
    bal = mixc(N, L, bal, (0.12, 0.14, 0.05), math_op(N, L, 'MULTIPLY', rng_map(N, L, fine.outputs['Fac'], 0.62, 0.7), 0.7))     # weeds in the ballast
    c = mixc(N, L, c, bal, s1.outputs['Blue'])
    # roads: asphalt; village lanes: granite setts
    rd = mixc(N, L, asph.outputs['Color'], (0.1, 0.1, 0.1), 0.6)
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
    c = mixc(N, L, c, mixc(N, L, br.outputs['Color'], asph.outputs['Color'], 0.25, 'OVERLAY'), mk.outputs['Alpha'])
    if far:
        # far mountains: forest to the tree line, then alpine pasture, scree and rock, snow on the peaks
        hz = sp.outputs['Z']
        c = mixc(N, L, c, (0.03, 0.06, 0.03), math_op(N, L, 'MULTIPLY', rng_map(N, L, hz, 120, 200), rng_map(N, L, hz, 1150, 1000)))
        c = mixc(N, L, c, mixc(N, L, (0.14, 0.15, 0.06), (0.3, 0.29, 0.27), rng_map(N, L, nz.outputs['Fac'], 0.45, 0.6)), rng_map(N, L, hz, 1000, 1250))
        snow = rng_map(N, L, math_op(N, L, 'ADD', hz, math_op(N, L, 'MULTIPLY', nz.outputs['Fac'], 500.0)), 1950, 2150)
        c = mixc(N, L, c, (0.85, 0.87, 0.9), snow)
    L.new(c, b.inputs['Base Color'])
    if os.environ.get('TERRDBG'):
        L.new(mk.outputs['Color'], b.inputs['Base Color'])
    L.new(rng_map(N, L, sp.outputs['Z'], -1.1, -1.4, 0.85, 0.25), b.inputs['Roughness'])
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.45
    hh = math_op(N, L, 'ADD', fine.outputs['Fac'], math_op(N, L, 'MULTIPLY', br.outputs['Fac'], math_op(N, L, 'MULTIPLY', mk.outputs['Alpha'], -0.6)))
    L.new(hh, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


TERRM = terrain_mat()
g.data.materials.append(TERRM)

# far land: the valley carries on north and south between ever higher mountains, snow on the peaks
fx = np.concatenate([np.linspace(-16000, -2100, 46), np.linspace(-2000, 2000, 201), np.linspace(2100, 16000, 46)])
FX, FZ = np.meshgrid(fx, fx)
cz = np.clip(FZ, -R.HALF - 20, R.HALF + 20)
FH = R.ground(FX, cz)
ax_ = np.abs(FX - 30.0)
ridged = 1 - np.abs(C.noise(FX, FZ, 0.00035, 3.1, 5))
mount = C.smooth(560, 3200, ax_ + 0.25 * np.maximum(np.abs(FZ) - 900, 0)) * (250 + 2200 * ridged ** 2.0) * (0.6 + 0.4 * C.noise(FX, FZ, 0.00025, 4.4, 2))
valley = 0.05 * np.maximum(np.abs(FZ) - 640, 0) + 0.35 * np.maximum(np.abs(FZ) - 2500, 0)
FH = FH + mount + valley * C.smooth(0, 300, 260 - ax_ + 300)
FH = np.where((np.abs(FX) < R.HALF + 190) & (np.abs(FZ) < R.HALF + 190), FH - 80.0, FH)
fn_ = len(fx)
fgz, fgx = np.gradient(FH, fx, fx)
frock = np.clip((np.hypot(fgx, fgz) - 0.7) / 0.4, 0, 1)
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
fat = fme.color_attributes.new('Mask', 'FLOAT_COLOR', 'POINT')
fat.data.foreach_set('color', np.stack([z0_, frock.ravel(), z0_, z0_], 1).astype(np.float32).ravel())
ff_ = (C.smooth(40, 90, FH) * np.clip((C.noise(FX, FZ, 0.003, 7.7) + 0.5) / 0.3, 0, 1)).ravel()
fat2 = fme.color_attributes.new('Mask2', 'FLOAT_COLOR', 'POINT')
fat2.data.foreach_set('color', np.stack([ff_, z0_, z0_, np.ones(fn_ * fn_)], 1).astype(np.float32).ravel())
fo = link(bpy.data.objects.new('far', fme))
fo.data.materials.append(terrain_mat('terrain_far', far=True))
FARH = (fx, FH)


# =========================================================== river: clear mountain water over pebbles
WL = -1.2
SEAM, SEAV = sea_mats()
rz_ = np.arange(-1200, 1200.1, 3.0)
rxo = np.arange(-30.0, 30.1, 2.0)
RZ_, RO_ = np.meshgrid(rz_, rxo)
RXX = R.river_x(RZ_) + RO_
RH = R.ground(RXX, RZ_)
dep = np.clip(WL - RH, 0, 10)
ny_, nx_ = RXX.shape
sco = np.stack([RXX.ravel(), RZ_.ravel(), np.full(RXX.size, WL)], 1).astype(np.float32)
ii, jj = np.meshgrid(np.arange(nx_ - 1), np.arange(ny_ - 1))
sa = (ii + jj * nx_).ravel()
sq_ = np.stack([sa, sa + 1, sa + nx_ + 1, sa + nx_], 1).astype(np.int32)
hv = RH.ravel()
keep = (hv[sa] < WL + 0.3) | (hv[sa + 1] < WL + 0.3) | (hv[sa + nx_] < WL + 0.3) | (hv[sa + nx_ + 1] < WL + 0.3)
sq_ = sq_[keep]
sme = bpy.data.meshes.new('river')
sme.vertices.add(RXX.size)
sme.vertices.foreach_set('co', sco.ravel())
sme.loops.add(sq_.size)
sme.loops.foreach_set('vertex_index', sq_.ravel())
sme.polygons.add(len(sq_))
sme.polygons.foreach_set('loop_start', np.arange(0, sq_.size, 4, dtype=np.int32))
sme.polygons.foreach_set('loop_total', np.full(len(sq_), 4, dtype=np.int32))
sme.update(calc_edges=True)
sme.polygons.foreach_set('use_smooth', np.ones(len(sq_), dtype=bool))
sat = sme.color_attributes.new('Depth', 'FLOAT_COLOR', 'POINT')
sat.data.foreach_set('color', np.stack([dep.ravel(), np.zeros(RXX.size), np.zeros(RXX.size), np.ones(RXX.size)], 1).astype(np.float32).ravel())
riv = link(bpy.data.objects.new('river', sme))
riv.data.materials.append(SEAM)
riv.visible_shadow = False
bpy.ops.mesh.primitive_cube_add(size=1, location=(R.RIVER_X, 0, (WL - 0.03 - 6.0) / 2))
wb = bpy.context.object
wb.scale = (90, 2400, abs(WL - 0.03 + 6.0))
wb.data.materials.append(SEAV)
print('terrain+river', round(time.time() - t0, 1), flush=True)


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


# =========================================================== rail yard: track, ballast, sleepers
t0 = time.time()
BRICK = stone_mat('brick', (0.4, 0.17, 0.1), (0.28, 0.11, 0.07), bw=0.25, bh=0.075, mortar=(0.46, 0.44, 0.4), msize=0.012, lichen=0.12)
BRICKD = stone_mat('brickdark', (0.27, 0.12, 0.08), (0.18, 0.08, 0.05), bw=0.25, bh=0.075, mortar=(0.36, 0.34, 0.3), msize=0.012, lichen=0.1)
WALLST = stone_mat('wallstone', (0.4, 0.39, 0.36), (0.27, 0.26, 0.24), bw=0.9, bh=0.45, mortar=(0.3, 0.29, 0.27), msize=0.03, lichen=0.45, irregular=0.08)
SLEEPW = wmat('sleeper', (0.09, 0.07, 0.05), 0.9, var=0.7, streak=False)
SLEEPC = wmat('sleeperc', (0.42, 0.41, 0.38), 0.85, var=0.4, streak=False)
RAILM = wmat('rail', (0.2, 0.12, 0.08), 0.45, metal=0.75, var=0.6, streak=False)
RAILTOP = wmat('railtop', (0.55, 0.55, 0.56), 0.22, metal=1.0, streak=False, var=0.2)
BALLM = wmat('ballast', (0.2, 0.19, 0.18), 0.95, var=0.9, streak=False, bumpst=0.8)
GRAVM = wmat('gravel', (0.36, 0.34, 0.31), 0.95, var=0.8, streak=False, bumpst=0.8)
WAGBR = wmat('wagonbrown', (0.2, 0.08, 0.045), 0.7, metal=0.2, var=0.7)
WAGGR = wmat('wagongrey', (0.25, 0.25, 0.24), 0.65, metal=0.3, var=0.6)
WAGGN = wmat('wagongreen', (0.07, 0.13, 0.09), 0.65, metal=0.2, var=0.6)
WAGBL = wmat('wagonblue', (0.05, 0.1, 0.2), 0.6, metal=0.2, var=0.6)
TANKB = wmat('tankblack', (0.02, 0.02, 0.02), 0.45, metal=0.3, var=0.5)
TANKW = wmat('tankwhite', (0.62, 0.62, 0.6), 0.5, metal=0.3, var=0.5)
WAGC = [WAGBR, WAGBR, WAGGR, WAGGN, WAGBL, RUSTM]
TIMBER = wmat('timber', (0.42, 0.3, 0.18), 0.85, var=0.6, streak=False)
BARKM = wmat('bark', (0.2, 0.15, 0.11), 0.95, var=0.6, streak=False)
GAUGE = 1.435
RAIL_TOP = 0.62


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


def bez3(p0, p1, p2, p3, n=28):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 3 * np.asarray(p0) + 3 * (1 - t) ** 2 * t * np.asarray(p1) + 3 * (1 - t) * t ** 2 * np.asarray(p2) + t ** 3 * np.asarray(p3)


def track(P, conc=False, ballast=True, h=None, rust=0.0):
    """Ballast shoulder, sleepers every 0.65 m and two rails along a polyline. h: fixed grade (deck) or None for the ground."""
    xs, zs, hs, yaw = resample(P, 0.65)
    if len(xs) < 2:
        return
    g = R.ground(xs, zs) if hs is None else hs
    if h is not None:
        g = np.full_like(xs, h)
    bal = 0.3 if ballast else 0.0
    # ballast: trapezoid strip, resampled coarser
    if ballast:
        k = np.arange(0, len(xs), 6)
        if k[-1] != len(xs) - 1:
            k = np.append(k, len(xs) - 1)
        nx_, nz_ = -np.sin(yaw[k]), np.cos(yaw[k])
        prof = ((-2.1, -0.15), (-1.45, bal), (1.45, bal), (2.1, -0.15))
        V = []
        for (o, dz) in prof:
            V.append(np.stack([xs[k] + nx_ * o, zs[k] + nz_ * o, g[k] + dz], 1))
        V = np.stack(V, 1).reshape(-1, 3)
        m = len(k)
        F = [(i * 4 + j, (i + 1) * 4 + j, (i + 1) * 4 + j + 1, i * 4 + j + 1) for i in range(m - 1) for j in range(3)]
        bput(BALLM, V, [f[::-1] for f in F])
    jit = np.random.default_rng(len(xs) + int(abs(xs[0]) * 7)).uniform(-0.04, 0.04, len(xs))
    vboxes(SLEEPC if conc else SLEEPW, np.stack([xs, zs, g + bal + 0.08], 1), (0.26, 2.6, 0.16), yaw + jit * (0 if conc else 1))
    # rails: one box per 0.65 m piece would be wasteful: join every 6 sleepers
    k = np.arange(0, len(xs), 6)
    if k[-1] != len(xs) - 1:
        k = np.append(k, len(xs) - 1)
    for e in (-1, 1):
        o = e * (GAUGE / 2 + 0.035)
        px = xs[k] - np.sin(yaw[k]) * o
        pz = zs[k] + np.cos(yaw[k]) * o
        ph = g[k] + bal + 0.16
        mx, mz, mh = (px[1:] + px[:-1]) / 2, (pz[1:] + pz[:-1]) / 2, (ph[1:] + ph[:-1]) / 2
        L_ = np.hypot(np.diff(px), np.diff(pz)) + 0.02
        yw = np.arctan2(np.diff(pz), np.diff(px))
        vboxes(RAILM, np.stack([mx, mz, mh + 0.075], 1), np.stack([L_, np.full_like(L_, 0.07), np.full_like(L_, 0.15)], 1), yw)
        vboxes(RAILTOP, np.stack([mx, mz, mh + 0.152], 1), np.stack([L_, np.full_like(L_, 0.065), np.full_like(L_, 0.012)], 1), yw)


def buffer_stop(x, z, sg):
    g1 = gh(x, z) + 0.3
    for e in (-1, 1):
        cyl(RUSTM, (x + e * 0.75, z, g1), (x + e * 0.75, z - sg * 2.2, g1 + 1.1), 0.09, 6)
        cyl(RUSTM, (x + e * 0.75, z, g1), (x + e * 0.75, z, g1 + 1.2), 0.1, 6)
    cube((x, z, g1 + 1.1), (3.0, 0.35, 0.5), RED)
    for e in (-1, 1):
        cyl(DARK, (x + e * 0.85, z, g1 + 1.1), (x + e * 0.85, z + sg * 0.5, g1 + 1.1), 0.18, 10)
    cube((x, z + sg * 0.25, g1 + 0.3), (3.2, 1.2, 0.6), BALLM)


# main lines from portal to portal (concrete sleepers), with the sidings and their ladders
TUN = R.TUNNEL_Z - 18.0
for mx in R.MAIN_X:
    track([(mx, -(R.TUNNEL_Z - 22.4)), (mx, R.TUNNEL_Z - 22.4)], conc=True)
LAD_X = R.MAIN_X[1] + 6.0
for sg in (1, -1):
    track([(LAD_X, sg * 398.0), (LAD_X, sg * 492.0)])                       # ladder lead, then crossovers into the main lines
    track(bez3((LAD_X, sg * 492.0), (LAD_X, sg * 508.0), (R.MAIN_X[1], sg * 522.0), (R.MAIN_X[1], sg * 540.0), 16))
    track(bez3((R.MAIN_X[1], sg * 380.0), (R.MAIN_X[1], sg * 396.0), (R.MAIN_X[0], sg * 410.0), (R.MAIN_X[0], sg * 426.0), 16))
n_sid = 0
for x, z0, z1 in R.sidings():
    track([(x, z0), (x, z1)], conc=False)
    n_sid += 1
    for zz, sg in ((z0, -1), (z1, 1)):
        if abs(zz) < 200:                    # stub end against the roundhouse yard
            buffer_stop(x, zz - sg * 1.0, -sg)
for L_ in R.ladders():
    (x, ze), (xt, zt) = L_
    sg = 1 if zt > 0 else -1
    d_ = abs(zt - ze)
    track(bez3((x, ze), (x, ze + sg * d_ * 0.5), (xt, zt - sg * d_ * 0.5), (xt, zt), 30))
# works siding over the river to the loading hoppers
GR = R.rail_grades()
for k, P_ in enumerate(R.works_siding()):
    G_ = np.asarray(GR[k], float)
    pts = []
    for (x, z) in P_:
        dd, hh = C._poly_dist_h(np.array([x]), np.array([z]), G_)
        pts.append((x, z, float(hh[0]) if dd[0] < 1.0 else gh(x, z)))
    xs_, zs_, hs_, _ = resample(pts, 1.0)
    dd, hh = C._poly_dist_h(xs_, zs_, G_)
    hs_ = np.where(dd < 2.0, hh, R.ground(xs_, zs_))
    track(np.stack([xs_, zs_, hs_], 1)[::4] if len(xs_) > 8 else pts)
    buffer_stop(P_[-1][0], P_[-1][1] + (1 if P_[-1][1] > 0 else -1) * 1.5, 1 if P_[-1][1] > 0 else -1)
print('tracks', n_sid, round(time.time() - t0, 1), flush=True)
# =========================================================== rolling stock and the container terminal
t0 = time.time()


def bogie(T, x0, axles=2):
    sp = 1.9 if axles == 2 else 1.6
    xs_ = [x0 + (k - (axles - 1) / 2) * sp for k in range(axles)]
    for e in (-1, 1):
        box_l(T, DARK, (x0, e * 0.92, 0.55), (sp * (axles - 1) + 1.3, 0.14, 0.42))
        box_l(T, RUSTM, (x0, e * 0.92, 0.42), (0.9, 0.2, 0.3))          # spring pack
    for xa in xs_:
        for e in (-1, 1):
            cyl_l(T, STEEL, (xa, e * 0.66, 0.46), (xa, e * 0.78, 0.46), 0.46, 12)
        if not LITE:
            cyl_l(T, DARK, (xa, -0.95, 0.46), (xa, 0.95, 0.46), 0.08, 6)
    box_l(T, DARK, (x0, 0, 0.82), (0.7, 1.9, 0.25))


def underframe(T, L, rr, h=1.1):
    box_l(T, DARK, (0, 0, h), (L - 0.5, 2.7, 0.32))
    for ex in (-1, 1):
        box_l(T, RUSTM, (ex * (L / 2 - 0.3), 0, h), (0.25, 2.8, 0.42))
        for e in (-1, 1):
            cyl_l(T, DARK, (ex * (L / 2 - 0.2), e * 0.88, h), (ex * (L / 2 + 0.3), e * 0.88, h), 0.17, 10)
            cyl_l(T, STEEL, (ex * (L / 2 + 0.3), e * 0.88, h), (ex * (L / 2 + 0.36), e * 0.88, h), 0.24, 12)
        box_l(T, DARK, (ex * (L / 2 + 0.25), 0, h - 0.05), (0.5, 0.3, 0.22))   # coupler
    for ex in (-1, 1):
        bogie(T, ex * (L / 2 - 2.6))


def ribs(T, L, H0, H1, W, mat, pitch=1.3):
    if LITE:
        return
    for t in np.arange(-L / 2 + 0.6, L / 2 - 0.4, pitch):
        for e in (-1, 1):
            box_l(T, mat, (t, e * (W / 2 + 0.04), (H0 + H1) / 2), (0.1, 0.08, H1 - H0))


def wagon(x, z, L, kind, seed, base=None, yaw=math.pi / 2):
    rr = random.Random(seed)
    g = (gh(x, z) + RAIL_TOP if base is None else base)
    T = _xf((x, z, g), (0, 0, yaw), (1, 1, 1))
    underframe(T, L, rr)
    pm = rr.choice(WAGC)
    if kind == 'box':
        H0, H1 = 1.28, 4.1
        box_l(T, pm, (0, 0, (H0 + H1) / 2), (L - 0.6, 2.9, H1 - H0))
        prof_solid(pm, [(-1.45, H1 - 0.02), (1.45, H1 - 0.02), (1.2, H1 + 0.22), (0, H1 + 0.36), (-1.2, H1 + 0.22)], L - 0.5, lambda v: T(v[:, [1, 0, 2]]))
        ribs(T, L - 0.6, H0, H1, 2.9, pm)
        for e in (-1, 1):
            box_l(T, pm, (rr.uniform(-1, 1), e * 1.53, 2.6), (3.6, 0.1, 2.6))          # sliding door
            box_l(T, DARK, (0, e * 1.5, H1 - 0.12), (7.6, 0.12, 0.12))                # door rail
    elif kind == 'tank':
        tm = rr.choice((TANKB, TANKB, TANKW, WAGGR, YELLOW))
        cyl_l(T, tm, (-L / 2 + 0.6, 0, 2.75), (L / 2 - 0.6, 0, 2.75), 1.45, 18)
        for ex in (-1, 1):
            cyl_l(T, tm, (ex * (L / 2 - 0.6), 0, 2.75), (ex * (L / 2 - 0.25), 0, 2.75), 1.45, 18, r2=0.9)
        cyl_l(T, tm, (0, 0, 4.0), (0, 0, 4.55), 0.55, 12)
        box_l(T, DARK, (0, 0, 4.25), (2.6, 1.2, 0.06))                                 # walkway
        for e in (-1, 1):
            box_l(T, DARK, (0, e * 0.62, 4.75), (2.6, 0.04, 0.04))
            box_l(T, DARK, (rr.uniform(-L / 3, L / 3), e * 1.0, 1.55), (0.3, 0.3, 0.6))
        for ex in (-L / 2 + 2.5, L / 2 - 2.5):
            box_l(T, DARK, (ex, 0, 1.6), (0.4, 2.6, 0.45))                              # saddles
    elif kind == 'hopper':
        hm = rr.choice((WAGGR, RUSTM, WAGBR))
        prof_solid(hm, [(-L / 2 + 0.4, 4.2), (-L / 2 + 0.4, 2.4), (-2.6, 1.25), (2.6, 1.25), (L / 2 - 0.4, 2.4), (L / 2 - 0.4, 4.2)], 3.0, T)
        ribs(T, L - 1.0, 2.2, 4.2, 3.0, hm, 1.6)
        for ex in (-1.4, 1.4):
            box_l(T, DARK, (ex, 0, 1.05), (1.2, 2.2, 0.4))                              # discharge doors
        if rr.random() < 0.7:
            blob(GRAVM, loc(T, (0, 0, 4.05)), (L / 2 - 0.9, 1.35, 0.55), seed, sub=2, amp=0.25, flat=0.0)
    elif kind == 'gondola':
        gm = rr.choice((RUSTM, RUSTM, WAGBR, WAGGR))
        box_l(T, gm, (0, 0, 1.38), (L - 0.6, 2.9, 0.2))
        for e in (-1, 1):
            box_l(T, gm, (0, e * 1.4, 2.4), (L - 0.6, 0.1, 2.0))
            box_l(T, gm, (e * (L / 2 - 0.35), 0, 2.4), (0.1, 2.9, 2.0))
        ribs(T, L - 0.6, 1.4, 3.4, 2.8, gm, 1.5)
        if rr.random() < 0.8:                                                           # scrap and rails heaped inside
            for k in range(7):
                blob(rr.choice((RUSTM, RUSTM, DARK, STEEL)), loc(T, (rr.uniform(-L / 2 + 2, L / 2 - 2), rr.uniform(-0.7, 0.7), 3.0)), (rr.uniform(0.8, 2.0), rr.uniform(0.5, 1.0), rr.uniform(0.3, 0.6)), seed + k, sub=1, amp=0.6)
    elif kind == 'container':
        box_l(T, DARK, (0, 0, 1.3), (L - 0.4, 2.5, 0.12))
        if rr.random() < 0.85:
            if rr.random() < 0.5:
                container(T, (0, 0, 1.36), 0.0, rr.choice(CONT))
            else:
                for ex in (-3.1, 3.1):                                                  # two 20 ft boxes
                    box_l(T, rr.choice(CONT), (ex, 0, 1.36 + 1.3), (6.0, 2.44, 2.59))
    else:                                                                               # flat: timber, steel or a tarped load
        box_l(T, WOODG, (0, 0, 1.36), (L - 0.3, 2.75, 0.14))
        for t in np.arange(-L / 2 + 1, L / 2 - 0.5, 2.4):
            for e in (-1, 1):
                box_l(T, DARK, (t, e * 1.35, 1.9), (0.1, 0.1, 1.0 if rr.random() < 0.8 else 0.1))
        r_ = rr.random()
        if r_ < 0.45:
            for k in range(14):
                lay, i = divmod(k, 5)
                yy = -1.0 + i * 0.5 + lay * 0.25
                if yy > 1.1:
                    continue
                zz = 1.7 + lay * 0.43
                cyl_l(T, BARKM, (-L / 2 + 0.7, yy, zz), (L / 2 - 0.7, yy, zz), 0.24, 7)
        elif r_ < 0.75:
            for k in range(6):
                box_l(T, RUSTM, (0, -0.9 + (k % 3) * 0.9, 1.6 + (k // 3) * 0.4), (L - 1.2, 0.5, 0.35))
        elif r_ < 0.95:
            blob(TARP, loc(T, (0, 0, 2.0)), (L / 2 - 2.0, 1.4, 1.3), seed, sub=2, amp=0.2, flat=0.05)


def loco(x, z, seed, base=None, yaw=math.pi / 2, L=19.0):
    """Diesel freight loco: long hood, cab at one end, three-axle bogies, fuel tank, handrails."""
    rr = random.Random(seed)
    g = (gh(x, z) + RAIL_TOP if base is None else base)
    T = _xf((x, z, g), (0, 0, yaw), (1, 1, 1))
    pm = rr.choice((RED, YELLOW, BLUEP, ORANGE, GREENP))
    box_l(T, DARK, (0, 0, 1.4), (L - 0.4, 3.0, 0.4))
    for ex in (-1, 1):
        bogie(T, ex * (L / 2 - 3.6), 3)
        box_l(T, pm, (ex * (L / 2 - 0.15), 0, 1.5), (0.3, 3.0, 0.7))
        for e in (-1, 1):
            cyl_l(T, DARK, (ex * (L / 2 - 0.1), e * 0.9, 1.5), (ex * (L / 2 + 0.4), e * 0.9, 1.5), 0.18, 10)
    box_l(T, DARK, (0, 0, 1.0), (5.0, 2.4, 0.9))                                        # fuel tank
    box_l(T, pm, (-1.4, 0, 2.95), (L - 6.4, 2.5, 2.7))                                 # long hood
    box_l(T, pm, (-1.4, 0, 4.36), (L - 6.6, 2.3, 0.12))
    box_l(T, WHITE, (-1.4, 0, 2.2), (L - 6.4, 2.54, 0.25))                             # stripe
    for k in range(5):
        box_l(T, DARK, (-L / 2 + 4 + k * 2.4, 0, 4.47), (1.4, 1.6, 0.1))               # radiator fans and exhaust
    cyl_l(T, DARK, (-L / 2 + 6, 0, 4.4), (-L / 2 + 6, 0, 4.9), 0.22, 8)
    box_l(T, pm, (L / 2 - 2.6, 0, 3.2), (3.4, 3.0, 3.2))                               # cab
    box_l(T, pm, (L / 2 - 2.6, 0, 4.86), (3.6, 3.1, 0.14))
    box_l(T, GLASS, (L / 2 - 0.88, 0, 3.95), (0.05, 2.5, 1.0))
    for e in (-1, 1):
        box_l(T, GLASS, (L / 2 - 2.6, e * 1.51, 3.9), (2.2, 0.04, 0.9))
        box_l(T, DARK, (0, e * 1.35, 2.3), (L - 4, 0.05, 0.05))                         # handrails
    box_l(T, pm, (L / 2 - 0.35, 0, 2.2), (0.9, 2.6, 1.0))                              # short nose
    for e in (-1, 1):
        box_l(T, WHITE, (L / 2 + 0.12, e * 0.9, 2.4), (0.05, 0.3, 0.2))


def coach(x, z, seed, base=None, yaw=math.pi / 2, L=24.0, pm=None):
    rr = random.Random(seed)
    g = (gh(x, z) + RAIL_TOP if base is None else base)
    T = _xf((x, z, g), (0, 0, yaw), (1, 1, 1))
    pm = pm or rr.choice((CREAM, RED))
    underframe(T, L, rr, 1.15)
    box_l(T, pm, (0, 0, 2.75), (L - 0.4, 2.85, 2.9))
    prof_solid(GALV, [(-1.43, 4.18), (1.43, 4.18), (1.1, 4.45), (0, 4.55), (-1.1, 4.45)], L - 0.4, lambda v: T(v[:, [1, 0, 2]]))
    for e in (-1, 1):
        box_l(T, GLASS, (0, e * 1.44, 3.15), (L - 4.0, 0.04, 0.85))
        box_l(T, NAVY if pm is CREAM else CREAM, (0, e * 1.44, 2.0), (L - 0.6, 0.03, 0.3))
        for ex in (-1, 1):
            box_l(T, DARK, (ex * (L / 2 - 1.1), e * 1.44, 2.6), (0.9, 0.05, 2.2))
        for t in np.arange(-L / 2 + 3, L / 2 - 2.5, 1.6):
            box_l(T, pm, (t, e * 1.45, 3.15), (0.12, 0.05, 0.9))


# parked rakes on the sidings
nw = 0
for k, (x, z, L, kind) in enumerate(R.wagons()):
    if LITE and k % 3:
        continue
    wagon(x, z, L, kind, 1000 + k)
    nw += 1
# a passenger train at the station platform and freight trains on the main line
coach_z = [-58.0 + k * 25.0 for k in range(5)]
loco(R.MAIN_X[0], coach_z[-1] + 22.0, 3)
for k, cz_ in enumerate(coach_z):
    coach(R.MAIN_X[0], cz_, 40 + k)
for k in range(12):
    wagon(R.MAIN_X[1], -150.0 - k * 16.2, 15.0, ('tank', 'tank', 'box', 'hopper')[k % 4], 77 + k)
loco(R.MAIN_X[1], -150.0 + 17.0, 8, yaw=-math.pi / 2)
loco(R.MAIN_X[1], 230.0, 9, yaw=-math.pi / 2)
loco(R.MAIN_X[1], 251.0, 10, yaw=math.pi / 2)
print('wagons', nw, round(time.time() - t0, 1), flush=True)

# container terminal: blocks of three boxes side by side, two or three high, and a gantry crane over them
t0 = time.time()
ncont = 0
for k, (x, z, tiers) in enumerate(R.container_stacks()):
    rr = random.Random(2000 + k)
    g0 = gh(x, z) - 0.1
    for j, dx in enumerate((-2.55, 0.0, 2.55)):
        t_ = max(1, min(3, tiers + rr.choice((0, 0, 0, -1, 1))))
        T = _xf((x + dx, z, g0), (0, 0, math.pi / 2), (1, 1, 1))
        for tz in range(t_):
            if LITE:
                box_l(T, rr.choice(CONT), (0, 0, tz * 2.6 + 1.3), (12.19, 2.44, 2.59))
            else:
                container(T, (rr.uniform(-0.15, 0.15), rr.uniform(-0.04, 0.04), tz * 2.6), rr.uniform(-0.01, 0.01), rr.choice(CONT))
            ncont += 1


def gantry_crane(x, z, span, h, seed):
    """Rail-mounted container gantry: two A-frame legs on bogies, box girder, trolley with spreader."""
    g1 = gh(x, z)
    for ex in (-1, 1):
        lx = x + ex * span / 2
        for e in (-1, 1):
            cyl(YELLOW, (lx, z + e * 6.0, g1 + 1.2), (lx, z + e * 1.5, g1 + h), 0.45, 8)
            cube((lx, z + e * 6.0, g1 + 0.7), (1.6, 3.2, 1.2), YELLOW)
            for w in (-1, 1):
                cyl(DARK, (lx - 0.6, z + e * 6.0 + w * 1.0, g1 + 0.4), (lx + 0.6, z + e * 6.0 + w * 1.0, g1 + 0.4), 0.38, 10)
        cube((lx, z, g1 + h * 0.45), (0.6, 9.0, 0.6), YELLOW)
        cube((lx, z, g1 + 5.0), (0.8, 13.0, 0.8), YELLOW)
        track([(lx, z - 60.0), (lx, z + 60.0)], ballast=False)
    for e in (-1, 1):
        cube((x, z + e * 1.4, g1 + h + 0.9), (span + 8.0, 1.0, 1.8), YELLOW)
    cube((x + 6, z, g1 + h + 2.3), (5.0, 4.0, 1.6), YELLOW)                       # trolley
    cube((x + 9.5, z, g1 + h - 1.2), (2.4, 2.2, 2.4), WHITE)                        # cab
    cube((x + 9.5, z, g1 + h - 1.0), (2.45, 2.25, 1.0), GLASS)
    for e in (-1, 1):
        cyl(DARK, (x + 6 + e * 1.5, z, g1 + h + 1.5), (x + 6 + e * 1.5, z, g1 + 9.5), 0.03, 4)
    cube((x + 6, z, g1 + 9.3), (12.4, 2.5, 0.5), YELLOW)                            # spreader
    T = _xf((x + 6, z, g1 + 6.6), (0, 0, 0), (1, 1, 1))
    container(T, (0, 0, 0), 0.0, CONT[1])


for sg in (1, -1):
    gantry_crane(141.0, sg * 165.0, 50.0, 22.0, 5)
print('containers', ncont, round(time.time() - t0, 1), flush=True)
# =========================================================== yard buildings: roundhouse, sheds, towers, station, footbridges
t0 = time.time()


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


# ---- roundhouse and turntable
RX, RZ, ROUT = R.ROUNDHOUSE
RIN = 27.0
ROUT_W = ROUT - 2.0
NST = 15
piers = [math.radians(-125.0 + j * 250.0 / NST) for j in range(NST + 1)]
for j in range(NST):
    a0, a1 = piers[j], piers[j + 1]
    am = (a0 + a1) / 2
    # back wall with a window, front lintel band, roof slab, smoke jack
    for (ra, hh, th) in ((ROUT_W, 7.6, 0.8),):
        p0, p1 = ring_pt(RX, RZ, ra, a0), ring_pt(RX, RZ, ra, a1)
        wall_run(BRICK, p0[0], p0[1], p1[0], p1[1], -0.5, hh, th)
        pw = ring_pt(RX, RZ, ra + 0.42, am)
        cube((pw[0], pw[1], 4.2), (0.06, 3.2, 3.0), GLASS, rot=(0, 0, am))
        cube((pw[0], pw[1], 2.6), (0.2, 3.5, 0.16), GRANITE, rot=(0, 0, am))
    f0, f1 = ring_pt(RX, RZ, RIN, a0), ring_pt(RX, RZ, RIN, a1)
    wall_run(BRICK, f0[0], f0[1], f1[0], f1[1], 7.0, 9.2, 0.8)
    wall_run(GRANITE, f0[0], f0[1], f1[0], f1[1], 9.2, 9.45, 1.0)
    P4 = [(*ring_pt(RX, RZ, RIN - 0.8, a0), 9.6), (*ring_pt(RX, RZ, RIN - 0.8, a1), 9.6), (*ring_pt(RX, RZ, ROUT + 0.6, a1), 8.0), (*ring_pt(RX, RZ, ROUT + 0.6, a0), 8.0)]
    slab4(SLATE2 if j % 5 else TIN, P4, 0.3)
    sj = ring_pt(RX, RZ, RIN + 6.0, am)
    cyl(DARK, (sj[0], sj[1], 8.5), (sj[0], sj[1], 11.2), 0.55, 8, r2=0.4)
    cube((sj[0], sj[1], 11.3), (1.6, 1.6, 0.12), DARK)
    # floor and radial track into the stall
    q0, q1 = ring_pt(RX, RZ, R.TURNTABLE_R + 0.6, am), ring_pt(RX, RZ, ROUT_W - 2.0, am)
    track([q0, q1], ballast=False)
    if j in (1, 4, 7, 10, 13):
        lp = ring_pt(RX, RZ, RIN + 9.0, am)
        loco(lp[0], lp[1], 300 + j, base=gh(*lp) + 0.31, yaw=am + (math.pi if j % 2 else 0))
for j, a in enumerate(piers):
    p_ = ring_pt(RX, RZ, RIN, a)
    cube((p_[0], p_[1], 4.6), (1.1, 1.3, 9.2), BRICK, rot=(0, 0, a))
    if j in (0, NST):                                    # solid end walls
        q_ = ring_pt(RX, RZ, ROUT_W, a)
        wall_run(BRICK, p_[0], p_[1], q_[0], q_[1], -0.5, 8.6, 0.8)
    else:
        q_ = ring_pt(RX, RZ, ROUT_W, a)
        wall_run(BRICK, p_[0], p_[1], q_[0], q_[1], 4.5, 7.6, 0.4) if j % 4 == 0 else None
# turntable: pit wall, pit floor, circular rail and the bridge with its cabin
NSEG = 48
for k in range(NSEG):
    a0, a1 = 2 * math.pi * k / NSEG, 2 * math.pi * (k + 1) / NSEG
    p0, p1 = ring_pt(RX, RZ, R.TURNTABLE_R + 0.3, a0), ring_pt(RX, RZ, R.TURNTABLE_R + 0.3, a1)
    wall_run(CONC, p0[0], p0[1], p1[0], p1[1], -0.3, 0.55, 0.6)
    p0, p1 = ring_pt(RX, RZ, R.TURNTABLE_R - 0.6, a0), ring_pt(RX, RZ, R.TURNTABLE_R - 0.6, a1)
    wall_run(RAILM, p0[0], p0[1], p1[0], p1[1], 0.0, 0.18, 0.1)
cyl(BALLM, (RX, RZ, -0.2), (RX, RZ, 0.04), R.TURNTABLE_R, 48)
ta = (piers[6] + piers[7]) / 2
TB = _xf((RX, RZ, 0.0), (0, 0, ta), (1, 1, 1))
box_l(TB, DARK, (0, 0, 0.55), (2 * R.TURNTABLE_R - 0.4, 3.0, 0.7))
for e in (-1, 1):
    box_l(TB, RUSTM, (0, e * 1.6, 0.75), (2 * R.TURNTABLE_R - 0.4, 0.2, 1.1))
    box_l(TB, YELLOW, (0, e * 1.9, 1.5), (2 * R.TURNTABLE_R - 0.6, 0.05, 0.05))
pb = loc(TB, (-R.TURNTABLE_R + 0.4, 0, 0)), loc(TB, (R.TURNTABLE_R - 0.4, 0, 0))
track([(pb[0][0], pb[0][1]), (pb[1][0], pb[1][1])], ballast=False, h=0.75)
box_l(TB, CREAM, (R.TURNTABLE_R - 1.5, 2.6, 1.9), (2.0, 1.6, 2.2))
box_l(TB, GLASS, (R.TURNTABLE_R - 1.5, 2.6, 2.3), (2.05, 1.65, 0.8))
box_l(TB, DARK, (R.TURNTABLE_R - 1.5, 2.6, 3.05), (2.4, 2.0, 0.1))
loco(RX, RZ, 500, base=0.75 + 0.15, yaw=ta)
# lead tracks from the turntable to the west bundle
for sg in (1, -1):
    track(bez3((RX - R.TURNTABLE_R - 0.6, 0.0), (-24.0, 0.0), (-44.0, sg * 6.0), (-44.0, sg * 40.0), 24))

# ---- engine shed over the middle bundle
for sg in (1, -1):
    ex0, ex1, ez0, ez1 = -12.5, 32.5, sg * 122.0, sg * 178.0
    T = T_of(10.0, sg * 150.0, 0.0)
    for sx in (-1, 1):
        box_l(T, BRICK, (sx * 22.5, 0, 4.25), (0.9, 56.0, 9.5))
        for t in np.arange(-25.5, 26, 4.0):
            box_l(T, GLASS, (sx * 22.97, t, 4.8), (0.05, 1.9, 3.6))
            box_l(T, GRANITE, (sx * 23.0, t, 2.9), (0.16, 2.2, 0.14))
            box_l(T, BRICKD, (sx * 23.0, t, 6.75), (0.12, 2.3, 0.35))
    for ey in (-1, 1):
        for j in range(10):
            box_l(T, BRICK, (-22.5 + j * 5.0, ey * 28.0, 4.6), (1.0, 0.9, 9.2))
        box_l(T, BRICK, (0, ey * 28.0, 7.9), (45.0, 0.9, 2.6))
        box_l(T, GRANITE, (0, ey * 28.0, 6.65), (45.2, 1.0, 0.25))
    for k in range(3):
        x0_ = -15.0 + k * 15.0
        gable_roof(T, 15.0, 56.0, 9.2, 3.6, SLATE2, BRICK, ov=0.35, x0=x0_)
        box_l(T, GLASS, (x0_, 0, 13.2), (2.4, 48.0, 0.8))              # smoke-vent clerestory
        box_l(T, SLATE2, (x0_, 0, 13.75), (3.4, 49.0, 0.16))
    for k in range(4):
        lp = (-10.0 + k * 10.0, sg * (140.0 + 10 * k))
        loco(lp[0], lp[1], 600 + k + (sg > 0) * 10)

# ---- water tower and water cranes, coaling tower, goods shed, signal boxes, workshops
for sg in (1, -1):
    x, z = -34.5, sg * 112.0
    cyl(BRICK, (x, z, -0.3), (x, z, 9.0), 3.6, 24)
    cyl(GRANITE, (x, z, 9.0), (x, z, 9.4), 3.9, 24)
    cyl(RUSTM, (x, z, 9.4), (x, z, 14.6), 4.3, 24)
    cyl(DARK, (x, z, 14.6), (x, z, 15.8), 4.5, 24, r2=0.6)
    for t in np.arange(9.8, 14.4, 1.0):
        cyl(DARK, (x, z, t), (x, z, t + 0.08), 4.36, 24)
    box_l(T_of(x, z, 0), DARK, (3.7, 0, 1.1), (0.1, 1.2, 2.2))
    for wx in (-29.8, -39.0):                                         # water cranes between the tracks
        cyl(DARK, (wx, z + sg * 8, 0), (wx, z + sg * 8, 4.6), 0.25, 10)
        cyl(DARK, (wx, z + sg * 8, 4.4), (wx + 2.5, z + sg * 8, 4.4), 0.18, 8)
        cyl(DARK, (wx + 2.5, z + sg * 8, 4.4), (wx + 2.6, z + sg * 8, 2.8), 0.15, 8)
    # coaling tower: concrete bunker on four legs with chutes and an elevator shaft
    x, z = 62.0, sg * 112.0
    for ex in (-1, 1):
        for ez in (-1, 1):
            cube((x + ex * 4.8, z + ez * 4.8, 4.5), (1.6, 1.6, 9.0), CONC)
    cube((x, z, 15.5), (12.0, 12.0, 13.0), CONC)
    for t in (11.0, 16.0, 21.0):
        cube((x, z, t), (12.3, 12.3, 0.3), CONC)
    cube((x, z, 24.0), (8.0, 6.0, 4.0), CONC)
    cube((x, z, 26.1), (8.6, 6.6, 0.25), DARK)
    for k in range(3):
        cube((x - 3.6 + k * 3.6, z + 6.3, 22.6), (1.4, 0.05, 1.0), GLASS)
    cube((x + 7.6, z, 13.0), (3.2, 3.2, 26.0), CONC)
    for ex in (-3.0, 3.0):
        cyl(RUSTM, (x + ex, z, 9.1), (x + ex * 1.2, z, 6.2), 0.55, 6, r2=0.4)
    # goods shed with a loading canopy
    T, g = shed(-147.0, sg * 262.0, 16.0, 60.0, 7.0, 4.0, BRICK, SLATE, 51, doors=((-1, 0, 5.0, 5.0), (1, 0, 5.0, 5.0)))
    for t in np.arange(-24, 25, 12.0):
        box_l(T, WOODG, (8.06, t, 2.4), (0.1, 4.0, 4.0))
    box_l(T, SLATE2, (10.5, 0, 5.6), (5.4, 60.0, 0.15), rot=(0, 0.12, 0))
    box_l(T, CONC, (10.5, 0, 0.6), (5.0, 60.0, 1.2))
    # signal box at each throat: brick base, glazed timber cabin, external stair
    x, z = -114.0, sg * 345.0
    T = T_of(x, z, 0.0)
    box_l(T, BRICK, (0, 0, 2.2), (6.0, 9.0, 5.0))
    box_l(T, GLASS, (0, 0, 5.9), (6.1, 9.1, 2.0))
    for t in np.arange(-4.4, 4.5, 1.1):
        for ex in (-1, 1):
            box_l(T, CREAM, (ex * 3.06, t, 5.9), (0.08, 0.12, 2.0))
    box_l(T, CREAM, (0, 0, 4.85), (6.2, 9.2, 0.25))
    box_l(T, CREAM, (0, 0, 7.15), (6.2, 9.2, 0.5))
    gable_roof(T, 6.4, 9.2, 7.4, 1.8, SLATE, CREAM, ov=0.6)
    for k in range(14):
        box_l(T, WOODG, (-3.6 - 0.5, -4.5 + k * 0.32 * 1.8, 0.3 + k * 0.33), (1.0, 0.6, 0.12))
    box_l(T, WOODG, (-4.0, 4.2, 4.7), (1.6, 1.6, 0.15))
    # signal gantry across the main lines and the ladder lead
    for sx in (-134.0, -112.0):
        cyl(DARK, (sx, z + sg * 30, -0.3), (sx, z + sg * 30, 8.0), 0.22, 8)
    cube((-123.0, z + sg * 30, 7.8), (23.0, 0.5, 0.7), DARK)
    for sx in (-128.0, -123.0, -117.0):
        cube((sx, z + sg * 30 - sg * 0.3, 7.0), (0.6, 0.2, 1.6), DARK)
        for t in (6.6, 7.0, 7.4):
            cyl(RED if t > 7.2 else (YELLOW if t > 6.8 else GREENP), (sx, z + sg * 30 - sg * 0.4, t), (sx, z + sg * 30 - sg * 0.45, t), 0.12, 8)
    # workshop with a two-span roof
    shed(142.0, sg * 335.0, 22.0, 30.0, 8.0, 2.5, TIN, GALV, 61, spans=2, doors=((-1, -5.0, 6.0, 6.5), (-1, 5.0, 6.0, 6.5)))

# ---- station, wings, platform, canopy
building(-146.0, 0.0, 14.0, 46.0, 12.0, 811, wall=CHURCHST, roof=SLATE, pitch=0.6, floors=3, quoins=True, front=1)
for sg in (1, -1):
    building(-146.0, sg * 45.0, 12.0, 22.0, 9.0, 812 + (sg > 0), wall=CHURCHST, roof=SLATE, pitch=0.6, floors=2, quoins=True, front=1)
box_l(T_of(-134.7, 0.0, 0), CONC, (0, 0, 0.45), (9.1, 230.0, 1.0))
box_l(T_of(-130.4, 0.0, 0), GRANITE, (0, 0, 0.9), (0.6, 230.0, 0.16))
box_l(T_of(-131.2, 0.0, 0), YELLOW, (0, 0, 0.98), (0.12, 230.0, 0.02))
for t in np.arange(-66.0, 67.0, 7.5):
    cyl(GREENP, (-132.0, t, 0.95), (-132.0, t, 5.2), 0.14, 8)
    cyl(GREENP, (-132.0, t, 4.7), (-136.0, t, 5.4), 0.08, 6)
    if abs(t) > 20 and int(t) % 2 == 0:
        cube((-136.0, t + 2.0, 1.4), (0.5, 1.8, 0.08), WOOD)                          # bench
box_l(T_of(-135.5, 0.0, 0), SLATE2, (0, 0, 5.45), (8.6, 136.0, 0.18), rot=(0, -0.08, 0))
box_l(T_of(-131.2, 0.0, 0), CREAM, (0, 0, 4.85), (0.08, 136.0, 0.7))
for t in np.arange(-110.0, 111.0, 22.0):
    lamp(-133.0, t, 4.0, base=0.95)
# ---- footbridges over the whole yard, high enough for the robots to pass under
FB_H = 15.0
for (x0, z0, x1, z1) in R.footbridges():
    for t in np.linspace(x0, x1, 2):
        pass
    legs = [x0, -74.0, -34.5, 62.0, 110.0, x1]
    for e in (-1, 1):
        cyl(DARK, (x0, z0 + e * 1.4, FB_H - 2.6), (x1, z1 + e * 1.4, FB_H - 2.6), 0.16, 6)     # bottom chord
        cyl(DARK, (x0, z0 + e * 1.4, FB_H + 0.3), (x1, z1 + e * 1.4, FB_H + 0.3), 0.14, 6)     # top chord
        xs_ = np.arange(x0, x1 + 0.1, 3.0)
        for a_, b_ in zip(xs_[:-1], xs_[1:]):
            cyl(DARK, (a_, z0 + e * 1.4, FB_H - 2.6), (b_, z0 + e * 1.4, FB_H + 0.3), 0.06, 4)
            cyl(DARK, (b_, z0 + e * 1.4, FB_H - 2.6), (b_, z0 + e * 1.4, FB_H + 0.3), 0.05, 4)
    cube(((x0 + x1) / 2, z0, FB_H - 2.5), (x1 - x0, 3.0, 0.18), GALV)
    box_l(T_of((x0 + x1) / 2, z0, 0), TIN, (0, 0, FB_H + 0.55), (x1 - x0, 3.3, 0.1), rot=(0.05, 0, 0))
    for lx in legs:
        for e in (-1, 1):
            cyl(DARK, (lx, z0 + e * 1.5, -0.3), (lx, z0 + e * 1.5, FB_H - 2.5), 0.28, 8)
        for t in np.arange(1.5, FB_H - 3, 3.2):
            cyl(DARK, (lx, z0 - 1.5, t), (lx, z0 + 1.5, t + 2.6), 0.07, 4)
    for lx, sx in ((x0, -1), (x1, 1)):                          # stair towers at both ends
        for k in range(int((FB_H - 2.5) / 0.19)):
            fl, st = divmod(k, 16)
            dirn = 1 if fl % 2 == 0 else -1
            sz = z0 - dirn * (3.2 - st * 0.4) - 4.0 * (1 if z0 > 0 else -1) * 0 + (5.0 if z0 > 0 else -5.0)
            cube((lx + sx * 1.0, sz, 0.1 + k * 0.19), (2.0, 0.42, 0.12), GALV)
        for ex in (-1, 1):
            for ez in (-1, 1):
                cyl(DARK, (lx + sx * 1.0 + ex * 1.2, z0 + (5.0 if z0 > 0 else -5.0) + ez * 3.6, -0.3), (lx + sx * 1.0 + ex * 1.2, z0 + (5.0 if z0 > 0 else -5.0) + ez * 3.6, FB_H), 0.12, 6)
# ---- floodlight masts along the service roads
for (fx_, fz_) in ((-74.0, 95.0), (-34.5, 260.0), (62.0, 250.0), (110.0, 60.0), (-74.0, 300.0), (62.0, 40.0)):
    for sg in (1, -1):
        z_ = fz_ * sg
        cyl(GALV, (fx_, z_, -0.3), (fx_, z_, 30.0), 0.55, 10, r2=0.28)
        cube((fx_, z_, 30.2), (4.4, 1.4, 0.2), GALV)
        for k in range(6):
            cube((fx_ - 1.8 + (k % 3) * 1.8, z_ + 0.2, 30.8 + (k // 3) * 0.9), (1.2, 0.3, 0.75), GALV)
            cube((fx_ - 1.8 + (k % 3) * 1.8, z_ + 0.36, 30.8 + (k // 3) * 0.9), (1.0, 0.04, 0.6), GLASS)
print('yard buildings', round(time.time() - t0, 1), flush=True)
# =========================================================== retaining wall, tunnel portals, bridges
t0 = time.time()
WX = R.WALL_X
for z in np.arange(-478.0, 478.0, 3.0):
    gb, gt = gh(WX + 5.5, z + 1.5), gh(WX - 4.5, z + 1.5)
    if gt - gb < 6.0:
        continue
    T = _xf((0.0, z + 1.5, 0.0), (0, 0, 0), (1, 1, 1))
    prof_solid(WALLST, [(WX + 5.4, gb - 1.5), (WX + 1.6, gt + 0.3), (WX - 4.6, gt + 0.3), (WX - 4.6, gb - 1.5)], 3.02, lambda v: T(v[:, [0, 1, 2]]))
    box_l(T, GRANITE, (WX + 1.1, 0, gt + 0.85), (0.8, 3.02, 1.1))                          # parapet with coping
    box_l(T, GRANITE, (WX + 1.1, 0, gt + 1.45), (1.0, 3.04, 0.12))
    if int(z) % 21 == 0:                                                                    # buttress
        prof_solid(WALLST, [(WX + 7.2, gb - 1.0), (WX + 2.6, gt - 2.0), (WX + 1.6, gt - 2.0), (WX + 1.6, gb - 1.0)], 2.4, T)
    if int(z) % 9 == 0 and not LITE:                                                        # weep holes with rust stains
        for hh in np.arange(gb + 2.0, gt - 2.0, 6.0):
            fx = WX + 5.4 - (hh - gb + 1.5) * 3.8 / (gt - gb + 1.8)
            cyl(DARK, (fx + 0.05, z + 1.5, hh), (fx + 0.25, z + 1.5, hh), 0.12, 6)
# the hairpin embankment's yard side is a masonry wall too
for P_ in [p for p in R.ramps() if p[0][0] < -150]:
    xs_, zs_, hs_, yw_ = resample(P_, 3.0)
    for x, z, h, a in zip(xs_, zs_, hs_, yw_):
        if h < 1.5 or abs(z) > 296:
            continue
        nx_, nz_ = math.sin(a), -math.cos(a)            # right-hand side of travel = towards the yard
        if nx_ < 0:
            nx_, nz_ = -nx_, -nz_
        wx_, wz_ = x + nx_ * 5.6, z + nz_ * 5.6
        cube((wx_, wz_, (h - 2.0) / 2 + 0.6), (3.05, 1.0, h + 2.4), WALLST, rot=(0, 0, a))
        cube((wx_, wz_, h + 0.75), (3.05, 0.7, 0.9), GRANITE, rot=(0, 0, a))
# tunnel portals: masonry face, arch ring, dark mouth
PZ = R.TUNNEL_Z - 22.0
PX = 0.5 * (R.MAIN_X[0] + R.MAIN_X[1])
for sg in (1, -1):
    T = _xf((PX, sg * (PZ + 1.5), 0.0), (0, 0, 0 if sg > 0 else math.pi), (1, 1, 1))
    box_l(T, WALLST, (-12.75, 0, 8.5), (13.5, 3.0, 19.0))
    box_l(T, WALLST, (12.75, 0, 8.5), (13.5, 3.0, 19.0))
    box_l(T, WALLST, (0, 0, 14.8), (12.2, 3.0, 6.4))
    for k in range(16):
        xc = -6.0 + (k + 0.5) * 0.75
        ya = 5.0 + math.sqrt(max(36.0 - xc * xc, 0.0))
        box_l(T, WALLST, (xc, 0, (ya + 11.7) / 2), (0.76, 3.0, 11.7 - ya))
    for k in range(13):
        a_ = math.pi * k / 12
        box_l(T, GRANITE, (math.cos(a_) * 6.4, -1.6, 5.0 + math.sin(a_) * 6.4), (0.7, 0.3, 1.4), rot=(0, -a_ + math.pi / 2, 0))
    box_l(T, DARK, (0, -0.9, 5.4), (12.2, 0.2, 11.0))
    box_l(T, GRANITE, (0, -1.6, 18.2), (39.0, 0.5, 0.8))
    box_l(T, GRANITE, (0, -1.62, 13.8), (2.2, 0.4, 1.0))                                   # date stone
    for e in (-1, 1):                                                                      # wing walls along the cutting
        prof_solid(WALLST, [(0.0, -1.0), (-14.0, -1.0), (-14.0, 2.0), (0.0, 17.5)], 1.6, lambda v, e=e: T(np.stack([e * 19.3 + v[:, 1], v[:, 0] - 1.5, v[:, 2]], 1).astype(np.float32)))


def bridge(x0, z0, x1, z1, kind, h):
    a = math.atan2(z1 - z0, x1 - x0)
    Ln = math.hypot(x1 - x0, z1 - z0)
    T = _xf(((x0 + x1) / 2, (z0 + z1) / 2, 0.0), (0, 0, a), (1, 1, 1))
    wid = 9.0 if kind == 'road' else 5.0
    box_l(T, CONC, (0, 0, h - 0.5), (Ln, wid, 1.0))
    for t in (-Ln / 2, -Ln * 0.17, Ln * 0.17, Ln / 2):                                     # piers and abutments
        g_ = gh(*loc(T, (t, 0, 0))[:2])
        box_l(T, GRANITE if abs(t) < Ln / 2 else CONC, (t, 0, (h - 1.0 + g_ - 2.0) / 2), (2.4 if abs(t) < Ln / 2 else 3.0, wid + 1.0, h - 1.0 - g_ + 2.0))
    if kind == 'road':
        for e in (-1, 1):
            box_l(T, CONC, (0, e * (wid / 2 - 0.3), h + 0.5), (Ln, 0.5, 1.0))
            for t in np.arange(-Ln / 2 + 2, Ln / 2, 6.0):
                lamp(*loc(T, (t, e * (wid / 2 - 0.3), 0))[:2], 4.5, base=h + 1.0) if (int(t) // 6) % 3 == 0 else None
        box_l(T, DARK, (0, 0, h + 0.02), (Ln, wid - 1.4, 0.04))
    else:
        th = 6.5
        for e in (-1, 1):
            y_ = e * (wid / 2 + 0.2)
            box_l(T, GREENP, (0, y_, h + 0.2), (Ln, 0.5, 0.8))
            box_l(T, GREENP, (0, y_, h + th), (Ln - 8.0, 0.6, 0.7))
            xs_ = np.linspace(-Ln / 2, Ln / 2, 11)
            for k in range(10):
                a_, b_ = xs_[k], xs_[k + 1]
                top_a = h + th if 0 < k else h + 0.3
                pa = loc(T, (a_ if k % 2 == 0 else b_, y_, 0))
                pb_ = loc(T, (b_ if k % 2 == 0 else a_, y_, 0))
                ha, hb = (h + 0.4, h + th) if k % 2 == 0 else (h + 0.4, h + th)
                if k == 0:
                    ha, hb = h + 0.4, h + th
                cyl(GREENP, (pa[0], pa[1], ha), (pb_[0], pb_[1], hb), 0.28, 4)
                pv = loc(T, (b_, y_, 0))
                cyl(GREENP, (pv[0], pv[1], h + 0.4), (pv[0], pv[1], h + th), 0.18, 4)
            for k in range(1, 10):
                pv = loc(T, (xs_[k], 0, 0))
                cube((pv[0], pv[1], h + th + 0.1), (0.3, wid + 0.4, 0.4), GREENP, rot=(0, 0, a))


for (x0, z0, x1, z1, kind) in R.bridges():
    if kind == 'road':
        bridge(x0 + 4.0, z0 + (z1 - z0) * 4.0 / (x1 - x0), x1 - 4.0, z1 - (z1 - z0) * 4.0 / (x1 - x0), 'road', 2.5)
    else:
        bridge(198.0, z0, 254.0, z0, 'truss', 2.65)
print('walls bridges', round(time.time() - t0, 1), flush=True)

# =========================================================== station village on the bench
t0 = time.time()
WOODD = wmat('wooddark', (0.12, 0.07, 0.04), 0.85, var=0.6)
FLOWER = wmat('geranium', (0.6, 0.04, 0.05), 0.6, streak=False, var=0.5)


def balcony(T, ey, w, z_, depth=1.5):
    box_l(T, WOOD, (0, ey * (depth / 2 + 0.02), z_), (w, depth, 0.2))
    box_l(T, WOOD, (0, ey * (depth + 0.02), z_ + 0.55), (w, 0.06, 0.9))
    for t in np.arange(-w / 2 + 0.2, w / 2, 0.3):
        box_l(T, WOOD, (t, ey * (depth - 0.02), z_ + 0.5), (0.12, 0.05, 0.8))
    if not LITE:
        for t in np.arange(-w / 2 + 0.6, w / 2 - 0.4, 1.2):
            blob(FLOWER, loc(T, (t, ey * (depth + 0.25), z_ + 1.05)), (0.55, 0.25, 0.22), int(t * 10 + z_), sub=1, amp=0.5)


def chalet(x, z, w, d, h, seed, rot=0.0, floors=None):
    rr = random.Random(seed)
    wall = rr.choice((WHITE, RENDER[0], RENDER[1], RENDER[2], RENDER[6]))
    roof = rr.choice((SLATE2, SLATE2, WOODG))
    T, gc, top, rise = building(x, z, w, d, h, seed, rot=rot, wall=wall, roof=roof, pitch=0.42, floors=floors, quoins=False, dormers=False)
    gable_roof(T, w, d, top + 0.07, w / 2 * math.tan(0.42), roof, None, ov=1.4)                # deep alpine eaves
    prof_solid(WOOD, [(-w / 2 + 0.05, top - 3.1), (w / 2 - 0.05, top - 3.1), (w / 2 - 0.05, top), (0, top + rise - 0.1), (-w / 2 + 0.05, top)], d + 0.12, lambda v: T(v))
    for ey in (-1, 1):
        Tb = lambda v, ey=ey: T(v + np.array([0, ey * (d / 2 + 0.06), 0], np.float32))
        balcony(Tb, ey, w * 0.8, top - 2.9)
        for k in (-1, 1):
            box_l(T, GLASS, (k * w * 0.2, ey * (d / 2 + 0.08), top - 1.6), (1.1, 0.05, 1.5))
            box_l(T, WOOD, (k * w * 0.2, ey * (d / 2 + 0.1), top - 1.6), (1.3, 0.04, 0.12))
        box_l(T, GLASS, (0, ey * (d / 2 + 0.08), top + rise * 0.4), (0.9, 0.05, 1.0))
    if rr.random() < 0.7:                                                                  # firewood stacked under the eaves
        for k in range(3):
            box_l(T, BARKM, (w / 2 + 0.45, -d / 4 + k * 0.1, gc + 0.6 + k * 0.4), (0.7, d * 0.45, 0.4))
    return T, gc, top


for (x, z, w, d, h, kind) in R.buildings():
    sd = int(abs(x) * 13 + abs(z) * 7 + (z > 0))
    if kind == 'chalet':
        chalet(x, z, w, d, h, sd)
    elif kind == 'hotel':
        T, gc, top = chalet(x, z, w, d, h, sd, floors=4)
        for f in range(1, 4):
            for sx in (-1, 1):
                Tb = lambda v, sx=sx: T(v[:, [1, 0, 2]] * np.array([1, 1, 1], np.float32) + np.array([sx * (w / 2 + 0.05), 0, 0], np.float32))
                balcony(Tb, sx, d * 0.85, gc + f * 3.1)
        box_l(T, CREAM, (w / 2 + 0.06, 0, top - 0.7), (0.06, d * 0.6, 0.9))               # hotel sign board
    elif kind == 'church':
        rr = random.Random(5)
        T, gc, top, rise = building(x + 2.0, z, 13.0, 20.0, 11.0, 901, rot=math.pi / 2, wall=WHITE, roof=SLATE, pitch=0.95, floors=1, chimneys=False, quoins=True, dormers=False)
        tx = x - 12.0
        g1 = gh(tx, z)
        cube((tx, z, g1 + 13.0), (7.0, 7.0, 27.0), WHITE)
        for e in range(4):
            a_ = e * math.pi / 2
            cube((tx + math.cos(a_) * 3.52, z + math.sin(a_) * 3.52, g1 + 22.5), (1.6 if e % 2 == 0 else 0.06, 0.06 if e % 2 == 0 else 1.6, 3.0), DARK)
            cyl(CREAM, (tx + math.cos(a_) * 3.5, z + math.sin(a_) * 3.5, g1 + 18.0), (tx + math.cos(a_) * 3.62, z + math.sin(a_) * 3.62, g1 + 18.0), 1.2, 16)
        cube((tx, z, g1 + 26.6), (7.6, 7.6, 0.4), GRANITE)
        cyl(TERRA2, (tx, z, g1 + 26.8), (tx, z, g1 + 31.0), 4.0, 16, r2=3.2)              # onion dome in copper-red shingle
        cyl(TERRA2, (tx, z, g1 + 31.0), (tx, z, g1 + 33.0), 3.2, 16, r2=0.9)
        cyl(TERRA2, (tx, z, g1 + 33.0), (tx, z, g1 + 38.5), 0.9, 8, r2=0.05)
        cyl(YELLOW, (tx, z, g1 + 38.5), (tx, z, g1 + 40.5), 0.06, 4)
        cube((tx, z, g1 + 39.9), (0.06, 1.0, 0.06), YELLOW)
        cube((tx - 3.55, z, g1 + 2.0), (0.1, 2.0, 3.6), DOORC[1])
        for k in range(-2, 3):                                                             # graves and the churchyard wall
            for j in (-1, 1):
                gx, gz = x + k * 3.0, z + j * 15.0
                cube((gx, gz, gh(gx, gz) + 0.45), (0.12, 0.6, 0.9), GRANITE)
        for j in (-1, 1):
            wall_run(FIELDST, x - 18, z + j * 19.0, x + 14, z + j * 19.0, gh(x, z + j * 19) - 0.5, gh(x, z + j * 19) + 1.2, 0.6)
    elif kind == 'stadel':
        rr = random.Random(sd)
        T = T_of(x, z, rr.uniform(-0.2, 0.2) + (math.pi / 2 if rr.random() < 0.5 else 0))
        g = gh(x, z)
        g0 = min(gh(x + a_, z + b_) for a_ in (-4, 4) for b_ in (-4, 4)) - 0.4
        box_l(T, FIELDST, (0, 0, (g0 + g + 1.0) / 2), (w + 0.3, d + 0.3, g + 1.0 - g0))
        box_l(T, WOODD, (0, 0, g + 1.0 + (h - 1.0) / 2), (w, d, h - 1.0))
        if not LITE:
            for t in np.arange(g + 1.3, g + h, 0.32):
                box_l(T, WOODD, (0, 0, t), (w + 0.06, d + 0.06, 0.05))
        gable_roof(T, w, d, g + h, 2.2, rr.choice((SLATE2, WOODG, TIN)), WOODD, ov=0.6)
        box_l(T, WOODG, (0, d / 2 + 0.05, g + 2.6), (1.8, 0.08, 2.4))
    elif kind == 'sawmill':
        rr = random.Random(sd)
        g = gh(x, z)
        T = T_of(x, z, 0.0)
        for t in np.arange(-w / 2, w / 2 + 0.1, 4.0):
            for ey in (-1, 1):
                box_l(T, WOODG, (t, ey * d / 2, g + 3.2), (0.4, 0.4, 7.0))
        T2 = T_of(x, z, math.pi / 2)
        gable_roof(T2, d, w, g + 6.4, 2.6, TIN, WOODG, ov=0.6)
        box_l(T, WOODG, (0, -d / 2 + 0.2, g + 2.0), (w, 0.2, 4.0))
        box_l(T, DARK, (0, 0, g + 0.8), (w * 0.8, 1.2, 1.0))                               # saw bench
        cyl(STEEL, (0.0, -0.2, g + 1.4), (0.0, 0.2, g + 1.4), 1.0, 20)
        for k in range(3):                                                                 # log decks beside the mill
            lx = x + rr.uniform(-8, 8)
            lz = z + (1 if z > 0 else -1) * (d / 2 + 6 + k * 6.5)
            for i in range(14):
                lay, c_ = divmod(i, 6)
                if c_ >= 6 - lay:
                    continue
                py = g + 0.45 + lay * 0.78
                pz_ = lz - 2.2 + c_ * 0.85 + lay * 0.42
                cyl(BARKM, (lx - 7.0, pz_, py), (lx + 7.0, pz_, py), 0.42, 9)
                cyl(TIMBER, (lx + 7.0, pz_, py), (lx + 7.05, pz_, py), 0.4, 9)
        for k in range(4):                                                                 # stacked planks under tarps
            px = x + w / 2 + 3.0
            pz_ = z - d / 2 + 2 + k * 3.0
            cube((px, pz_, g + 0.9), (4.5, 2.0, 1.8), TIMBER)
            cube((px, pz_, g + 1.9), (4.8, 2.3, 0.25), TARP if k % 2 else TIMBER)
        blob(STRAW, (x - w / 2 - 4, z, g), (4.0, 3.0, 1.6), sd, sub=2, amp=0.2, flat=0.0)   # sawdust heap
# village lanes: lamps, a fountain, parked cars, fences
for k, t in enumerate(np.arange(-260.0, 261.0, 26.0)):
    if abs(t) < 12:
        continue
    lamp(-255.5, t, 4.2)
for k, (cx_, cz_, rr_) in enumerate(((-247.0, -120.0, 1.5), (-247.0, 120.0, 4.6), (-253.5, 205.0, 1.2), (-253.5, -205.0, 4.4), (-330.0, -5.5, 0.0), (-338.0, 5.5, 3.1))):
    car(cx_, cz_, rr_, 70 + k)
fg = gh(-275.0, 0.0)
cyl(GRANITE, (-275.0, 0.0, fg - 0.2), (-275.0, 0.0, fg + 0.7), 3.0, 20)
cyl(SEAM, (-275.0, 0.0, fg + 0.5), (-275.0, 0.0, fg + 0.62), 2.7, 20)
cyl(GRANITE, (-275.0, 0.0, fg + 0.6), (-275.0, 0.0, fg + 2.6), 0.4, 10)
for sg in (1, -1):                                                                          # timber fences round the meadows
    for x0_ in np.arange(-385.0, -270.0, 2.6):
        z_ = sg * 220.0
        g_ = gh(x0_, z_)
        cyl(WOODG, (x0_, z_, g_ - 0.2), (x0_, z_, g_ + 1.3), 0.07, 5)
        cyl(WOODG, (x0_, z_, g_ + 0.6), (x0_ + 2.6, z_, gh(x0_ + 2.6, z_) + 0.6), 0.05, 4)
        cyl(WOODG, (x0_, z_, g_ + 1.1), (x0_ + 2.6, z_, gh(x0_ + 2.6, z_) + 1.1), 0.05, 4)
print('village', round(time.time() - t0, 1), flush=True)
# =========================================================== gravel works on the east benches
t0 = time.time()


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


for sg in (1, -1):
    # primary crusher: concrete plinth, clad steel building, head house, tipping hopper on the uphill side
    x, z = 300.0, sg * 40.0
    g = gh(x, z)
    cube((x, z, g + 1.5), (26.0, 20.0, 4.0), CONC)
    cube((x, z, g + 9.5), (22.0, 16.0, 12.0), TIN)
    cube((x - 2, z, g + 18.5), (12.0, 10.0, 6.0), TIN)
    gable_roof(T_of(x - 2, z, 0), 12.0, 10.0, g + 21.5, 1.2, GALV, TIN, ov=0.3)
    cube((x, z, g + 15.6), (22.4, 16.4, 0.3), GALV)
    for t in np.arange(-9.0, 9.1, 3.0):
        cube((x + t, z + 8.02, g + 12.0), (1.6, 0.05, 1.2), GLASS)
    cyl(RUSTM, (x + 13, z, g + 12), (x + 17, z, g + 15.5), 4.0, 4, r2=6.0)
    for ex in (-1, 1):
        cyl(RUSTM, (x + 15, z + ex * 3, g), (x + 15, z + ex * 3, g + 13), 0.35, 6)
    conveyor((x - 11, z, g + 15.0), (334.0, sg * 76.0, g + 11.0))
    cone(338.0, sg * 78.0, 13.0, 10.5, 31)
    conveyor((x - 11, z - sg * 4, g + 13.0), (333.0, sg * 14.0, g + 9.5))
    cone(336.0, sg * 13.0, 10.0, 8.5, 32)
    # screening plant feeding the loading hoppers and its own stockpile
    x, z = 305.0, sg * 150.0
    g = gh(x, z)
    for ex in (-1, 1):
        for ez in (-1, 1):
            cyl(GREENP, (x + ex * 8, z + ez * 6, g - 0.3), (x + ex * 8, z + ez * 6, g + 14.0), 0.35, 8)
    for t in (5.0, 9.5, 14.0):
        cube((x, z, g + t), (17.0, 13.0, 0.3), GALV)
    for t in (6.5, 11.0):
        cube((x, z, g + t), (14.0, 9.0, 2.4), GREENP, rot=(0.0, 0.12, 0.0))
    cube((x, z, g + 16.0), (10.0, 8.0, 3.6), TIN)
    conveyor((x - 8, z, g + 13.0), (276.0, sg * 172.0, 18.0))
    conveyor((x + 8, z, g + 9.0), (330.0, sg * 185.0, g + 7.5))
    cone(333.0, sg * 188.0, 9.0, 7.5, 33)
    # loading hoppers over the works siding at the foot of the bench
    x, z = 266.0, sg * 172.0
    g = gh(x, z)
    for k in range(4):
        hz = z + (k - 1.5) * 9.0
        for ex in (-1, 1):
            for ez in (-1, 1):
                cube((x + ex * 3.8, hz + ez * 3.4, g + 3.7), (0.9, 0.9, 7.4), CONC)
        cube((x, hz, g + 11.2), (8.8, 8.0, 7.6), RUSTM)
        cyl(RUSTM, (x, hz, g + 7.4), (x, hz, g + 5.6), 4.4, 4, r2=0.9)
        cyl(DARK, (x, hz, g + 5.6), (x, hz, g + 4.6), 0.6, 6)
        for t in (8.6, 11.0, 13.4):
            cube((x, hz, g + t), (8.9, 8.1, 0.12), DARK)
    cube((x, z, g + 15.2), (10.0, 38.0, 0.3), GALV)
    cube((x + 7.0, z, g + 12.3), (5.0, 3.0, 0.3), GALV)                                     # gangway to the bench
    for k in range(4):
        wagon(265.0, z + (k - 1.5) * 13.6, 13.0, 'hopper', 80 + k + (sg > 0) * 10, base=gh(265.0, z) + RAIL_TOP)
    # sheds and cement silos on the benches
    shed(395.0, sg * 75.0, 30.0, 16.0, 8.0, 2.0, TIN, GALV, 71, rot=0.0, doors=((sg, -6.0, 7.0, 6.0), (sg, 6.0, 7.0, 6.0)))
    shed(302.0, sg * 218.0, 20.0, 14.0, 6.0, 1.6, TIN, RUSTM, 72, doors=((-sg, 0.0, 6.0, 5.0),))
    x, z = 400.0, sg * 170.0
    g = gh(x, z)
    for dx in (-3.6, 3.6):
        cyl(GALV, (x + dx, z, g + 7.0), (x + dx, z, g + 22.0), 3.4, 20)
        cyl(GALV, (x + dx, z, g + 7.0), (x + dx, z, g + 3.0), 3.4, 20, r2=0.5)
        cyl(GALV, (x + dx, z, g + 22.0), (x + dx, z, g + 23.2), 3.45, 20, r2=1.0)
        for ex in (-1, 1):
            for ez in (-1, 1):
                cyl(DARK, (x + dx + ex * 2.4, z + ez * 2.4, g - 0.2), (x + dx + ex * 2.4, z + ez * 2.4, g + 8.0), 0.22, 6)
    cube((x, z, g + 23.6), (14.0, 2.0, 0.2), GALV)
    for k in range(3):                                                                     # haul trucks and loaders on the benches
        haul_truck(330.0 + k * 22.0, sg * (115.0 + k * 9.0), 0.4 * sg + k, 90 + k + (sg > 0) * 7)
    haul_truck(420.0, sg * 120.0, 1.7, 99 + (sg > 0))
    for (cx_, cz_, r_, h_) in ((402.0, 112.0, 12.0, 9.0), (415.0, 245.0, 11.0, 8.0), (300.0, 262.0, 8.0, 6.0)):
        cone(cx_, sg * cz_, r_, h_, int(cx_ + cz_))
print('works', round(time.time() - t0, 1), flush=True)

# =========================================================== extra cover, base kit
t0 = time.time()
cnt = {}
for k, (kind, x, z, rot, s) in enumerate(R.covers()):
    sd = 9000 + k * 17
    rr = random.Random(sd)
    cnt[kind] = cnt.get(kind, 0) + 1
    if kind in ('rocks', 'boulders'):
        for j in range(5 if kind == 'rocks' else 3):
            px, pz = x + rr.uniform(-9, 9), z + rr.uniform(-9, 9)
            place_tree(ROCKC[rr.randrange(6)] if kind == 'rocks' else ROCKW[rr.randrange(6)], px, pz, rr.uniform(1.4, 2.4) if kind == 'rocks' else rr.uniform(1.8, 2.8), rr.uniform(0, 6.28), (rr.uniform(-0.2, 0.2), rr.uniform(-0.2, 0.2)), sink=0.6)
    elif kind == 'timber':
        g_ = gh(x, z)
        T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
        for i in range(36):
            lay, c_ = divmod(i, 9)
            if c_ >= 9 - lay:
                continue
            cyl_l(T, BARKM, (-8.0, -3.6 + c_ * 0.9 + lay * 0.45, 0.45 + lay * 0.8), (8.0, -3.6 + c_ * 0.9 + lay * 0.45, 0.45 + lay * 0.8), 0.45, 9)
            cyl_l(T, TIMBER, (8.0, -3.6 + c_ * 0.9 + lay * 0.45, 0.45 + lay * 0.8), (8.05, -3.6 + c_ * 0.9 + lay * 0.45, 0.45 + lay * 0.8), 0.43, 9)
        for e in (-1, 1):
            cyl_l(T, DARK, (e * 4, -4.4, 0), (e * 4, -4.4, 3.4), 0.12, 6)
            cyl_l(T, DARK, (e * 4, 4.4, 0), (e * 4, 4.4, 3.4), 0.12, 6)
    elif kind == 'gravel':
        cone(x, z, 11.0, 8.0, sd)
    elif kind == 'sleepers':
        g_ = gh(x, z)
        for st in range(3):
            ox, oz = x + (st - 1) * 6.0, z + rr.uniform(-1, 1)
            for lay in range(10):
                a_ = (lay % 2) * math.pi / 2
                for i in range(5):
                    o_ = -1.2 + i * 0.6
                    cube((ox + (o_ if lay % 2 else 0), oz + (0 if lay % 2 else o_), g_ + 0.1 + lay * 0.22), (2.6, 0.26, 0.2), SLEEPW, rot=(0, 0, a_ + math.pi / 2 * (lay % 2 == 0)))
ally, enemy, ra, re = R.bases()
for sg, pts in ((-1, ally), (1, enemy)):
    containers(-52.0, sg * 548.0, 90 if sg < 0 else -90, 2, 41 + (sg > 0))
    containers(56.0, sg * 552.0, 90 if sg < 0 else -90, 2, 43 + (sg > 0))
    fuel_tanks(95.0, sg * 540.0, 3, 45 + (sg > 0))
    lattice_mast(-92.0, sg * 556.0, 34.0, 47)
    for (bx, bz) in pts[1:]:
        hesco_ring(bx, bz + sg * 14.0, 6.0, int(bx * 3 + bz))
print('covers', cnt, round(time.time() - t0, 1), flush=True)

# =========================================================== forest, river alders, rocks
t0 = time.time()
SPRUCE = [tree_objects('spruce%d' % k, lambda k=k: TR.spruce(600 + k, h=18.0 + k * 2.5)) for k in range(4)]
ALDER = [tree_objects('alder%d' % k, lambda k=k: TR.broadleaf(640 + k, h=10.0 + k * 1.2, leaf=(0.3, 0.42, 0.2), density=1.1)) for k in range(3)]
tr = np.random.default_rng(11)
pts = tr.uniform(-R.HALF - 160, R.HALF + 160, (60000, 2))
px, pz = pts[:, 0], pts[:, 1]
hh = R.ground(px, pz)
dens = C.noise(px, pz, 0.011, 3.3)
slope_ok = np.ones_like(hh, bool)
bench = (px > -392) & (px < -228) & (np.abs(pz) < 225) & (hh > 25)
works = (px > 262) & (px < 446) & (np.abs(pz) < 310)
cut = (np.abs(px - PX) < 45) & (np.abs(pz) > 470)
forest = ((hh > 33) | (px > 445) | ((np.abs(pz) > 480) & (hh > 6))) & ~bench & ~works & ~cut & (dens > -0.25)
idx = np.nonzero(forest)[0][:MAXT]
for i in idx:
    x, z = float(px[i]), float(pz[i])
    s_ = tr.uniform(0.75, 1.25)
    if tr.random() < 0.78:
        place_tree(SPRUCE[int(tr.integers(4))], x, z, s_, float(tr.uniform(0, 6.28)), sink=0.5)
    else:
        place_tree(PINES[int(tr.integers(3))], x, z, s_, float(tr.uniform(0, 6.28)), sink=0.5)
nalder = 0
for k in range(900):
    z = float(tr.uniform(-640, 640))
    side = 1 if tr.random() < 0.5 else -1
    x = float(R.river_x(z)) + side * float(tr.uniform(13, 24))
    if abs(abs(z) - 120) < 12 or abs(z) < 14 or abs(abs(z) - 233) < 14 or near_road(x, z, 7):
        continue
    g_ = gh(x, z)
    if g_ < -0.5 or g_ > 6:
        continue
    place_tree(ALDER[int(tr.integers(3))], x, z, float(tr.uniform(0.8, 1.2)), float(tr.uniform(0, 6.28)), sink=0.4)
    nalder += 1
    if nalder > 160:
        break
for (vx, vz) in ((-280.0, 100.0), (-360.0, 60.0), (-320.0, 140.0), (-275.0, 25.0), (-372.0, 30.0), (-240.0, 150.0)):
    for sg in (1, -1):
        place_tree(ALDER[int(tr.integers(3))], vx, sg * vz, 1.1, float(tr.uniform(0, 6.28)), sink=0.4)
# rock on the steep ground and the cutting walls, boulders in the river bed
nr = 0
for k in range(3000):
    x, z = float(tr.uniform(-640, 640)), float(tr.uniform(-640, 640))
    e = 1.5
    sl = abs(gh(x + e, z) - gh(x - e, z)) / (2 * e) + abs(gh(x, z + e) - gh(x, z - e)) / (2 * e)
    if sl < 0.9 or (abs(x - WX) < 9 and abs(z) < 480) or abs(x - PX) < 13:
        continue
    place_tree(ROCKC[int(tr.integers(6))], x, z, float(tr.uniform(0.8, 2.2)), float(tr.uniform(0, 6.28)), (float(tr.uniform(-0.4, 0.4)), float(tr.uniform(-0.4, 0.4))), sink=0.8)
    nr += 1
for k in range(260):
    z = float(tr.uniform(-640, 640))
    x = float(R.river_x(z)) + float(tr.uniform(-11, 11))
    if abs(abs(z) - 120) < 10 or abs(z) < 10 or abs(abs(z) - 233) < 10:
        continue
    place_tree(ROCKW[int(tr.integers(6))], x, z, float(tr.uniform(0.4, 1.3)), float(tr.uniform(0, 6.28)), (float(tr.uniform(-0.4, 0.4)), 0.0), sink=0.3)
print('trees', len(idx), 'alders', nalder, 'rocks', nr, round(time.time() - t0, 1), flush=True)

# =========================================================== detail round 2: overhead lines, yard clutter, works plant, village life, slopes
t0 = time.time()
FOAM2 = wmat('foam2', (0.8, 0.83, 0.84), 0.8, streak=False, var=0.3)
VEG = leafy('veg', (0.09, 0.2, 0.05))
VEG2 = leafy('veg2', (0.16, 0.24, 0.06))
CAB = wmat('cabinet', (0.42, 0.43, 0.41), 0.55, metal=0.4, var=0.4)
REDB = wmat('redbrick2', (0.3, 0.12, 0.08), 0.85, var=0.6)


def wire(p, q, sag, r=0.03, n=8, mat=None):
    p, q = np.asarray(p, float), np.asarray(q, float)
    prev = p
    for k in range(1, n + 1):
        t = k / n
        cur = p + (q - p) * t
        cur = cur - np.array([0, 0, 4 * sag * t * (1 - t)])
        cyl(mat or DARK, prev, cur, r, 4, caps=False)
        prev = cur


# ---- overhead line (catenary) along both main lines, portal to portal
CZ = np.arange(-536.0, 537.0, 48.0)
heads = []
for z in CZ:
    if abs(z) < 380:
        # portal: two masts and a cross beam over both tracks
        for mx_ in (-134.2, -116.6):
            cyl(GALV, (mx_, z, -0.4), (mx_, z, 9.2), 0.2, 8, r2=0.15)
            cube((mx_, z, 0.0), (0.9, 0.9, 0.5), CONC)
        cube((-125.4, z, 8.9), (18.4, 0.35, 0.5), GALV)
        cube((-125.4, z, 8.4), (18.0, 0.2, 0.18), GALV)
    else:
        # single mast on the west side with a long cantilever
        cyl(GALV, (-134.2, z, -0.4), (-134.2, z, 9.2), 0.22, 8, r2=0.16)
        cube((-134.2, z, 0.0), (1.0, 1.0, 0.5), CONC)
        cyl(GALV, (-134.2, z, 8.8), (-120.5, z, 8.8), 0.1, 6)
        cyl(GALV, (-134.2, z, 6.6), (-120.5, z, 8.6), 0.08, 6)
    for mx_ in R.MAIN_X:
        cyl(DARK, (mx_, z, 8.6), (mx_, z, 7.4), 0.05, 4)
        cyl(WHITE, (mx_, z, 7.4), (mx_, z, 6.9), 0.09, 6)              # insulator
        cyl(GALV, (mx_ - 0.3, z, 6.9), (mx_ + 0.3, z, 6.3), 0.04, 4)   # registration arm
        heads.append((mx_, z))
for mx_ in R.MAIN_X:
    for a_, b_ in zip(CZ[:-1], CZ[1:]):
        wire((mx_, a_, 7.35), (mx_, b_, 7.35), 0.9, 0.035)              # messenger
        wire((mx_, a_, 6.3), (mx_, b_, 6.3), 0.05, 0.03, 4)            # contact wire, nearly level
        if not LITE:
            for t in np.linspace(0.12, 0.88, 6):
                zz = a_ + (b_ - a_) * t
                cyl(DARK, (mx_, zz, 6.3), (mx_, zz, 7.35 - 3.6 * t * (1 - t)), 0.012, 3, caps=False)   # droppers
# cable trough and relay cabinets beside the main lines
for z0 in np.arange(-536.0, 536.0, 24.0):
    if abs(z0) < 120:
        continue
    cube((-137.0, z0 + 12, 0.15), (0.55, 24.0, 0.3), CONC)
for z in np.arange(-500.0, 501.0, 46.0):
    if abs(z) < 125:
        continue
    cube((-137.4, z + 6, 0.8), (0.7, 1.3, 1.6), CAB)
    cube((-137.4, z + 6, 1.65), (0.85, 1.45, 0.08), CAB)
print('catenary', round(time.time() - t0, 1), flush=True)

# ---- yard clutter: rail stacks, staff huts, vehicles, lamps, dwarf signals, weeds
t0 = time.time()


def railstack(x, z, rot, seed):
    rr = random.Random(seed)
    g_ = gh(x, z)
    T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
    for lay in range(7):
        yb = g_ * 0 + 0.25 + lay * 0.42
        for t in (-7.0, -2.5, 2.5, 7.0):
            box_l(T, WOODG if lay % 2 == 0 else TIMBER, (t, 0, yb), (0.3, 4.6, 0.22))
        for i in range(14 - lay):
            box_l(T, RUSTM, (rr.uniform(-0.3, 0.3), -2.1 + i * 0.3 + lay * 0.15, yb + 0.22), (18.0, 0.15, 0.17))
    for k in range(2):                                                      # a bundle of sleepers beside it
        q_ = loc(T, (rr.uniform(-6, 6), 4.2, 0))
        for lay in range(6):
            cube((q_[0], q_[1], gh(q_[0], q_[1]) + 0.12 + lay * 0.22), (2.6, 2.0, 0.2), SLEEPW, rot=(0, 0, math.radians(rot) + math.pi / 2))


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


def dwarf_signal(x, z, sg):
    g_ = gh(x, z) + 0.3
    cube((x, z, g_ + 0.35), (0.35, 0.3, 0.7), DARK)
    cyl(WHITE, (x, z - sg * 0.16, g_ + 0.5), (x, z - sg * 0.2, g_ + 0.5), 0.12, 8)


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


for k, (kind, x, z, rot, s) in enumerate(R.covers()):
    sd = 12000 + k * 13
    if kind == 'railstack':
        railstack(x, z, rot, sd)
    elif kind == 'hut':
        hut(x, z, rot, sd)
# vehicles and lamps on the service roads between the bundles
vr = random.Random(808)
for rx_ in (-74.0, -34.5, 62.0):
    for z in np.arange(-300.0, 301.0, 50.0):
        if abs(abs(z) - 200) < 8 or abs(z) < 20:
            continue
        lamp(rx_ + 2.6, z + 25, 7.0)
        if vr.random() < 0.45:
            (van if vr.random() < 0.6 else car)(rx_ + vr.uniform(-1.2, 1.2), z + vr.uniform(-10, 10), math.pi / 2 + vr.choice((0, math.pi)), vr.randrange(999))
        if vr.random() < 0.5:
            drums(rx_ + vr.choice((-2.5, 2.5)), z + vr.uniform(-15, 15), vr.randint(2, 5), vr.randrange(999))
        if vr.random() < 0.35:
            crates(rx_ + vr.choice((-2.2, 2.2)), z + vr.uniform(-15, 15), vr.randint(2, 4), vr.randrange(999))
for sg in (1, -1):
    truck(170.0, sg * 60.0, 90, 31 + (sg > 0))
    truck(167.0, sg * 245.0, 270, 33 + (sg > 0))
    for x, z0, z1 in R.sidings():
        dwarf_signal(x + 1.6, z1 - 6 if sg > 0 else z0 + 6, sg)
# weeds and scrub on the yard margins and service roads, never on a track
wr = random.Random(909)
nwd = 0
if not LITE:
    for k in range(2600):
        x = wr.choice((-74.0, -34.5, 62.0, -146.0, 110.0, -112.0)) + wr.uniform(-3.5, 3.5)
        z = wr.uniform(-460, 460)
        if any(abs(x - sx) < 2.6 for sx in R.SIDING_X) or abs(x - R.MAIN_X[0]) < 3 or abs(x - R.MAIN_X[1]) < 3:
            continue
        if abs(x + 146) < 12 and abs(z) < 75:
            continue
        place_tree(wr.choice(GORSE + HEDGE), x, z, wr.uniform(0.25, 0.6), wr.uniform(0, 6.28), sink=0.2)
        nwd += 1
print('yard clutter', nwd, round(time.time() - t0, 1), flush=True)

# ---- gravel works: excavators, loader, drill rig, offices, weighbridge, block bays, quarry faces, lights, fences
t0 = time.time()


def excavator(x, z, rot, seed):
    g_ = gh(x, z)
    T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
    for e in (-1, 1):
        box_l(T, DARK, (0, e * 1.9, 0.6), (6.4, 0.9, 1.2))
        for t in np.arange(-2.9, 3.0, 0.45):
            box_l(T, STEEL, (t, e * 1.9, 1.22), (0.18, 0.95, 0.06))
    box_l(T, DARK, (0, 0, 1.45), (2.4, 2.4, 0.5))
    box_l(T, YELLOW, (-1.0, 0, 2.6), (5.2, 3.4, 1.8))
    box_l(T, DARK, (-3.3, 0, 2.4), (0.6, 3.4, 1.6))                     # counterweight
    box_l(T, YELLOW, (1.1, 1.0, 4.0), (1.8, 1.2, 1.9))                  # cab
    box_l(T, GLASS, (2.02, 1.0, 4.15), (0.05, 1.05, 1.3))
    boom0 = (1.4, -0.3, 3.2)
    boom1 = (6.2, -0.3, 8.0)
    stick1 = (8.6, -0.3, 3.0)
    for e in (-0.35, 0.35):
        cyl_l(T, YELLOW, (boom0[0], boom0[1] + e, boom0[2]), (boom1[0], boom1[1] + e, boom1[2]), 0.32, 6)
        cyl_l(T, YELLOW, (boom1[0], boom1[1] + e, boom1[2]), (stick1[0], stick1[1] + e, stick1[2]), 0.25, 6)
    cyl_l(T, STEEL, (2.2, -0.3, 2.8), (4.8, -0.3, 6.6), 0.13, 6)          # rams
    cyl_l(T, STEEL, (5.6, -0.3, 8.4), (7.6, -0.3, 6.0), 0.1, 6)
    q_ = loc(T, (8.9, -0.3, 0))
    blob(DARK, (q_[0], q_[1], g_ + 2.2), (0.9, 0.9, 0.8), seed, sub=1, amp=0.2)


def loader(x, z, rot, seed):
    g_ = gh(x, z)
    T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
    box_l(T, YELLOW, (-1.0, 0, 1.9), (4.4, 2.4, 1.4))
    box_l(T, YELLOW, (0.4, 0, 3.4), (1.8, 2.0, 1.8))
    box_l(T, GLASS, (0.4, 0, 3.6), (1.85, 2.05, 1.0))
    for ex in (-2.0, 1.8):
        for e in (-1, 1):
            cyl_l(T, TYRE, (ex, e * 1.1, 1.0), (ex, e * 1.8, 1.0), 1.0, 14)
    for e in (-1, 1):
        cyl_l(T, YELLOW, (1.0, e * 0.9, 2.0), (3.6, e * 0.9, 1.2), 0.18, 6)
    box_l(T, DARK, (4.0, 0, 0.8), (1.3, 3.1, 1.2))
    blob(GRAVM, loc(T, (4.0, 0, 1.4)) + np.array([0, 0, g_ * 0]), (0.6, 1.4, 0.4), seed, sub=1, amp=0.3)


def drill_rig(x, z, seed):
    g_ = gh(x, z)
    for e in (-1, 1):
        cube((x, z + e * 1.4, g_ + 0.5), (5.0, 0.7, 1.0), DARK)
    cube((x - 0.5, z, g_ + 1.8), (4.0, 2.8, 1.6), ORANGE)
    cube((x - 1.6, z, g_ + 3.3), (1.4, 1.6, 1.6), GLASS)
    cyl(ORANGE, (x + 2.0, z, g_ + 0.3), (x + 2.6, z, g_ + 13.0), 0.3, 6)
    cyl(STEEL, (x + 2.2, z, g_ - 0.5), (x + 2.2, z, g_ + 9.0), 0.08, 6)
    for k in range(10):
        cyl(RUSTM, (x - 3.5 + k * 0.25, z + 2.6, g_ + 0.15), (x - 3.5 + k * 0.25, z + 8.6, g_ + 0.15), 0.08, 6)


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


def weighbridge(x, z, rot, seed):
    g_ = gh(x, z)
    T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
    box_l(T, STEEL, (0, 0, 0.12), (18.0, 3.4, 0.25))
    for t in np.arange(-8.5, 9.0, 1.0):
        box_l(T, DARK, (t, 0, 0.26), (0.08, 3.4, 0.04))
    box_l(T, CREAM, (0, -5.0, 1.4), (3.5, 2.6, 2.8))
    box_l(T, GLASS, (0, -3.68, 1.7), (2.4, 0.05, 1.0))
    box_l(T, DARK, (0, -5.0, 2.86), (3.8, 2.9, 0.12))
    for t in (-10.5, 10.5):
        box_l(T, RED, (t, -2.4, 1.0), (0.2, 0.2, 2.0))


def block_bays(x, z, rot, seed):
    rr = random.Random(seed)
    g_ = gh(x, z)
    T = _xf((x, z, g_ - 0.1), (0, 0, math.radians(rot)), (1, 1, 1))
    walls = [((-15.0, -6.0), (15.0, -6.0))] + [((t, -6.0), (t, 6.0)) for t in (-15.0, -5.0, 5.0, 15.0)]
    for (a_, b_) in walls:
        L_ = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
        ang = math.atan2(b_[1] - a_[1], b_[0] - a_[0])
        for row in range(6):
            n = int(L_ / 1.6)
            off = 0.8 if row % 2 else 0.0
            for i in range(n):
                t = -L_ / 2 + off + 0.8 + i * 1.6
                if t > L_ / 2 - 0.8:
                    continue
                c_ = ((a_[0] + b_[0]) / 2 + math.cos(ang) * t, (a_[1] + b_[1]) / 2 + math.sin(ang) * t, 0.4 + row * 0.8)
                box_l(T, CONC, c_, (1.58, 0.8, 0.78), rot=(0, 0, ang + rr.uniform(-0.01, 0.01)))
    for j, t in enumerate((-10.0, 0.0, 10.0)):
        q_ = loc(T, (t, 1.0, 0))
        blob(rr.choice((GRAVM, GRAVM, SANDB)), (q_[0], q_[1], g_ - 0.4), (4.6, 4.6, 3.4 + j * 0.4), seed + j, sub=2, amp=0.15, flat=0.0)


for k, (kind, x, z, rot, s) in enumerate(R.covers()):
    sd = 13000 + k * 11
    if kind == 'excavator':
        excavator(x, z, rot, sd)
    elif kind == 'loader':
        loader(x, z, rot, sd)
    elif kind == 'drillrig':
        drill_rig(x, z, sd)
    elif kind == 'offices':
        offices(x, z, rot, sd)
    elif kind == 'weighbridge':
        weighbridge(x, z, rot, sd)
    elif kind == 'blocks':
        block_bays(x, z, rot, sd)
qr = random.Random(707)
for sg in (1, -1):
    # floodlights, a fuel bowser, a wheel wash and spare conveyor parts on the benches
    for (fx_, fz_) in ((340.0, 60.0), (420.0, 200.0), (300.0, 250.0), (410.0, 20.0)):
        g_ = gh(fx_, sg * fz_)
        cyl(GALV, (fx_, sg * fz_, g_ - 0.3), (fx_, sg * fz_, g_ + 22.0), 0.4, 8, r2=0.22)
        cube((fx_, sg * fz_, g_ + 22.2), (3.2, 1.0, 0.15), GALV)
        for j in range(3):
            cube((fx_ - 1.2 + j * 1.2, sg * fz_ + 0.2, g_ + 22.8), (1.0, 0.3, 0.7), GALV)
    fuel_tanks(375.0, sg * 260.0, 2, 61 + (sg > 0))
    for k in range(6):                                                     # spare idlers and belt drums
        x_, z_ = 345.0 + qr.uniform(-4, 4), sg * (230.0 + k * 2.0)
        g_ = gh(x_, z_)
        cyl(DARK, (x_ - 1.0, z_, g_ + 0.5), (x_ + 1.0, z_, g_ + 0.5), 0.5, 12)
    # chain-link fence along the bench edges
    for z_ in np.arange(-300.0, 300.0, 3.0):
        x_ = 283.0
        g_ = gh(x_, sg * abs(z_))
        if abs(z_) < 15 or abs(abs(z_) - 120) < 10 or 60 < abs(z_) < 110 or 225 < abs(z_) < 310:
            continue
        if z_ * sg < 0:
            continue
        cyl(GALV, (x_, z_, g_ - 0.2), (x_, z_, g_ + 2.2), 0.04, 4)
        cube((x_, z_ + 1.5, g_ + 1.1), (0.02, 3.0, 2.0), MESH)
# rock exposed in the bench faces and the cut slope behind the upper bench
nq = 0
for k in range(1600):
    x_, z_ = qr.uniform(262.0, 470.0), qr.uniform(-310.0, 310.0)
    e = 1.5
    sl = abs(gh(x_ + e, z_) - gh(x_ - e, z_)) / (2 * e)
    if sl < 0.8:
        continue
    place_tree(ROCKC[qr.randrange(6)], x_, z_, qr.uniform(1.0, 2.6), qr.uniform(0, 6.28), (qr.uniform(-0.3, 0.3), qr.uniform(-0.3, 0.3)), sink=1.0)
    nq += 1
# scattered gravel spill and boulders on the benches
for k in range(140):
    x_, z_ = qr.uniform(285.0, 440.0), qr.uniform(-300.0, 300.0)
    if near_road(x_, z_, 6):
        continue
    g_ = gh(x_, z_)
    if qr.random() < 0.5:
        blob(GRAVM, (x_, z_, g_ - 0.3), (qr.uniform(1.0, 3.0), qr.uniform(1.0, 3.0), qr.uniform(0.4, 1.0)), k + 300, sub=1, amp=0.3, flat=0.0)
    else:
        place_tree(ROCKW[qr.randrange(6)], x_, z_, qr.uniform(0.4, 1.0), qr.uniform(0, 6.28), sink=0.3)
print('works detail', nq, round(time.time() - t0, 1), flush=True)

# ---- village life: power poles and wires, fences, gardens, hay racks, benches, signposts
t0 = time.time()
vr = random.Random(5150)
poles = [(-245.5, z) for z in np.arange(-262.0, 263.0, 32.0)]
for (x_, z_) in poles:
    g_ = gh(x_, z_)
    cyl(WOODG, (x_, z_, g_ - 0.5), (x_, z_, g_ + 9.0), 0.16, 7, r2=0.12)
    cube((x_, z_, g_ + 8.6), (1.8, 0.14, 0.14), WOODG)
    for e in (-0.75, 0.0, 0.75):
        cyl(WHITE, (x_ + e, z_, g_ + 8.7), (x_ + e, z_, g_ + 8.95), 0.05, 6)
for (a_, b_) in zip(poles[:-1], poles[1:]):
    for e in (-0.75, 0.0, 0.75):
        wire((a_[0] + e, a_[1], gh(*a_) + 8.95), (b_[0] + e, b_[1], gh(*b_) + 8.95), 0.5, 0.02, 6)
for (x, z, w, d, h, kind) in R.buildings():
    if kind not in ('chalet', 'hotel'):
        continue
    rr = random.Random(int(abs(x) * 7 + abs(z) * 3 + (z > 0)))
    fx0, fx1, fz0, fz1 = x - w / 2 - 6, x + w / 2 + 6, z - d / 2 - 6, z + d / 2 + 6
    edges = [((fx0, fz0), (fx1, fz0)), ((fx1, fz0), (fx1, fz1)), ((fx1, fz1), (fx0, fz1)), ((fx0, fz1), (fx0, fz0))]
    for ei, (p_, q_) in enumerate(edges):
        L_ = math.hypot(q_[0] - p_[0], q_[1] - p_[1])
        n = int(L_ / 1.2)
        for i in range(n + 1):
            t = i / n
            px_, pz_ = p_[0] + (q_[0] - p_[0]) * t, p_[1] + (q_[1] - p_[1]) * t
            if ei == 1 and abs(pz_ - z) < 2.0:                          # gate on the lane side
                continue
            g_ = gh(px_, pz_)
            cube((px_, pz_, g_ + 0.5), (0.08, 0.08, 1.1), WOODG)
        g0_, g1_ = gh(*p_), gh(*q_)
        for hh_ in (0.35, 0.8):
            cyl(WOODG, (p_[0], p_[1], g0_ + hh_), (q_[0], q_[1], g1_ + hh_), 0.04, 4)
    # vegetable garden behind the house and a bench by the door
    gx, gz = x - w / 2 - 3.2, z
    for row in range(6):
        for j in range(8):
            px_, pz_ = gx + rr.uniform(-0.3, 0.3) - 0.2, gz - 4.2 + j * 1.2
            px_ = gx - 2.0 + row * 0.0
            px_ = x - w / 2 - 1.2 - row * 0.75
            g_ = gh(px_, pz_)
            if not LITE:
                blob(VEG if row % 2 else VEG2, (px_, pz_, g_ + 0.05), (0.32, 0.32, 0.28), row * 31 + j, sub=1, amp=0.4)
    g_ = gh(x + w / 2 + 1.0, z + 2.0)
    cube((x + w / 2 + 1.0, z + 2.0, g_ + 0.45), (0.45, 1.8, 0.08), WOOD)
    if rr.random() < 0.4:
        place_tree(ALDER[rr.randrange(3)] if 'ALDER' in globals() else HEDGE[0], x + w / 2 + 4.5, z - d / 2 - 3.5, rr.uniform(0.5, 0.75), rr.uniform(0, 6.28), sink=0.3)
# hay racks (Heinzen) on the meadows
for k in range(26):
    x_, z_ = vr.uniform(-388, -270), vr.choice((1, -1)) * vr.uniform(185, 290)
    g_ = gh(x_, z_)
    if g_ < 26:
        continue
    for j in range(5):
        px_ = x_ + j * 1.6
        cyl(WOODG, (px_, z_, gh(px_, z_) - 0.3), (px_, z_, gh(px_, z_) + 2.4), 0.06, 4)
        blob(STRAW, (px_, z_, gh(px_, z_) + 1.6), (0.75, 0.45, 0.9), k * 7 + j, sub=1, amp=0.3)
# signpost at the junction and a bus shelter
g_ = gh(-252.0, 6.0)
cyl(GALV, (-252.0, 6.0, g_ - 0.2), (-252.0, 6.0, g_ + 3.2), 0.06, 6)
for j, a_ in enumerate((0.3, 2.8, 4.4)):
    cube((-252.0 + math.cos(a_) * 0.6, 6.0 + math.sin(a_) * 0.6, g_ + 2.9 - j * 0.32), (1.3, 0.05, 0.26), YELLOW, rot=(0, 0, a_))
for sg in (1, -1):
    g_ = gh(-256.5, sg * 40.0)
    cube((-257.4, sg * 40.0, g_ + 1.2), (0.1, 4.0, 2.4), GLASS)
    cube((-256.5, sg * 40.0, g_ + 2.45), (2.2, 4.4, 0.12), DARK)
    for e in (-1, 1):
        cube((-256.5, sg * 40.0 + e * 2.0, g_ + 1.2), (2.0, 0.08, 2.4), GLASS)
print('village detail', round(time.time() - t0, 1), flush=True)

# ---- slopes and the open ends of the valley: scrub, boulder clusters, fallen trees, scree, river rapids, HV pylons
t0 = time.time()
sr = random.Random(2468)
nsc = 0
for k in range(5000 if not LITE else 1200):
    x_, z_ = sr.uniform(-600, 600), sr.uniform(-640, 640)
    g_ = gh(x_, z_)
    meadow = (abs(z_) > 360 and -110 < x_ < 200 and g_ < 8) or (-200 < x_ < -160 and abs(z_) > 300) or (175 < x_ < 265 and g_ > 0.5)
    if not meadow or near_road(x_, z_, 5) or abs(x_ - PX) < 14:
        continue
    if abs(abs(z_) - 528) < 30 and abs(x_) < 80:                      # keep the spawn pads clear
        continue
    if sr.random() < 0.25:
        for j in range(sr.randint(2, 5)):
            place_tree(ROCKW[sr.randrange(6)], x_ + sr.uniform(-4, 4), z_ + sr.uniform(-4, 4), sr.uniform(0.5, 1.5), sr.uniform(0, 6.28), (sr.uniform(-0.3, 0.3), sr.uniform(-0.3, 0.3)), sink=0.4)
    else:
        for j in range(sr.randint(1, 4)):
            place_tree(sr.choice(GORSE + HEDGE), x_ + sr.uniform(-3, 3), z_ + sr.uniform(-3, 3), sr.uniform(0.6, 1.3), sr.uniform(0, 6.28), sink=0.3)
    nsc += 1
# fallen and cut trees in the forest
nlog = 0
for i in idx[::25]:
    x_, z_ = float(px[i]) + sr.uniform(-6, 6), float(pz[i]) + sr.uniform(-6, 6)
    a_ = sr.uniform(0, 6.28)
    L_ = sr.uniform(8, 16)
    x1_, z1_ = x_ + math.cos(a_) * L_, z_ + math.sin(a_) * L_
    cyl(BARKM, (x_, z_, gh(x_, z_) + 0.3), (x1_, z1_, gh(x1_, z1_) + 0.25), 0.38, 7, r2=0.18)
    cyl(BARKM, (x_, z_, gh(x_, z_) - 0.3), (x_ + 0.1, z_, gh(x_, z_) + 0.6), 0.45, 7)          # stump
    nlog += 1
# rapids: white water downstream of the river boulders and below the bridges
fr_ = random.Random(1357)
for k in range(420 if not LITE else 120):
    z_ = fr_.uniform(-640, 640)
    x_ = float(R.river_x(z_)) + fr_.uniform(-8, 8)
    g_ = gh(x_, z_)
    if g_ > WL - 0.3:
        continue
    blob(FOAM2, (x_, z_, WL + 0.02), (fr_.uniform(0.4, 1.6), fr_.uniform(1.0, 3.5), 0.05), k + 77, sub=1, amp=0.6)
# gabion baskets protecting the banks at the bridges
for bz in (0.0, 120.0, -120.0, 233.0, -233.0):
    rxb = float(R.river_x(bz))
    for e in (-1, 1):
        for j in range(-3, 4):
            x_, z_ = rxb + e * 11.5, bz + j * 2.1
            g_ = gh(x_, z_)
            for lay in range(2):
                cube((x_, z_, g_ + 0.5 + lay * 1.0), (2.0, 2.0, 1.0), FIELDST)
# high-voltage line along the east slope: lattice pylons and three sagging conductors
pyl = [(470.0 + 8.0 * math.sin(z / 90.0), z) for z in np.arange(-600.0, 601.0, 150.0)]
for (x_, z_) in pyl:
    g_ = gh(x_, z_)
    b0, b1, H_ = 9.0, 2.0, 38.0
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
    for hh_, w_ in ((0.78, 7.0), (0.92, 5.0)):
        cube((x_, z_, g_ + hh_ * H_), (w_ * 2, 0.6, 0.6), GALV)
    for e in (-6.5, 6.5, -4.6):
        cyl(WHITE, (x_ + e, z_, g_ + (0.78 if abs(e) > 5 else 0.92) * H_), (x_ + e, z_, g_ + (0.78 if abs(e) > 5 else 0.92) * H_ - 2.4), 0.12, 6)
for (a_, b_) in zip(pyl[:-1], pyl[1:]):
    ga, gb = gh(*a_), gh(*b_)
    for e, hh_ in ((-6.5, 0.78), (6.5, 0.78), (-4.6, 0.92)):
        wire((a_[0] + e, a_[1], ga + hh_ * 38 - 2.4), (b_[0] + e, b_[1], gb + hh_ * 38 - 2.4), 6.0, 0.035, 10)
print('slopes', nsc, 'logs', nlog, round(time.time() - t0, 1), flush=True)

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
SUN_EL, SUN_AZ = float(os.environ.get('SUN_EL', '36')), float(os.environ.get('SUN_AZ', '215'))   # afternoon sun from the south-west, down the valley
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
vs2.inputs['Color'].default_value = (0.78, 0.85, 0.95, 1)
tc2 = N2.new('ShaderNodeTexCoord')
sp2 = N2.new('ShaderNodeSeparateXYZ')
L2.new(tc2.outputs['Object'], sp2.inputs[0])
L2.new(rng_map(N2, L2, sp2.outputs['Z'], -0.5, -0.3, float(os.environ.get('HAZE', '0.00004')), 0.00005), vs2.inputs['Density'])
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
    'aerial': ((560, -780, 340), (-20, -40, 0), 26, []),
    'aerial2': ((-520, 720, 400), (60, 20, 0), 24, []),
    'yard': ((-20, -234, '21'), (-12, 40, '3'), 24, [(R0, -6, -120, 0)]),
    'roundhouse': ((-66, -30, '17'), (22, 4, '3'), 26, [(R1, -14, 14, 250)]),
    'station': ((-112, -98, '4'), (-142, 10, '6'), 26, [(R0, -108, -40, 200)]),
    'village': ((-246, -150, '3'), (-300, -20, '10'), 24, [(R1, -272, -100, 30)]),
    'river': ((226, -192, '2.6'), (232, -40, '4'), 26, [(R0, 230, -150, 160)]),
    'works': ((306, -112, '5'), (318, 30, '10'), 24, [(R1, 318, -60, 190)]),
    'tunnel': ((-119, -462, '11'), (-125, -563, '7'), 26, [(R0, -131.5, -503, 200)]),
    'containers': ((110, -78, '3.5'), (140, -200, '6'), 24, [(R1, 112, -120, 160)]),
    'mainline': ((-126, -320, '5'), (-125, -100, '6'), 24, [(R0, -150, -190, 10)]),
    'quarry': ((420, -212, '7'), (430, -60, '5'), 24, [(R1, 408, -112, 30)]),
    'lane': ((-250, -150, '2.2'), (-250, 40, '6'), 24, [(R0, -250, -62, 180)]),
    'base': ((-40, -605, '10'), (0, -300, '4'), 26, [(R0, -10, -520, 0), (R1, 34, -526, 0)]),
}
if os.environ.get('CAM'):
    v_ = [float(t) for t in os.environ['CAM'].split(',')]
    CAMS['dbg'] = ((v_[0], v_[1], v_[2]), (v_[3], v_[4], v_[5]), v_[6], [])
for k in SHOTS:
    loc, tgt, lens, rb = CAMS[k]
    shoot(k, loc, tgt, lens, [r for r in rb if r[0]])
