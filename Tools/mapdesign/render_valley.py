"""
Detailed look-development renders of map 3 (snowy logging valley) in Blender.
Usage: python render_valley.py out_prefix samples shots [robot.blend ...]
env: PCT (resolution %), ATLAS (foliage atlas png), TREES (max tree count), SUN_EL, SUN_AZ, EXPOSURE
Snow terrain (snow / rock / ploughed road / churned clear-cut), frozen river and lake,
snow-laden spruce forest from the props tree builder, an abandoned sawmill with a
wigwam waste burner, a log landing with a yarder tower, a concrete dam with a frozen
spillway, cold low winter sun and valley mist.
"""
import sys, os, math, random, time
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'props'))
import snow as S
import proplib as P
import trees as TR

prefix = sys.argv[1]
SAMPLES = int(sys.argv[2]) if len(sys.argv) > 2 else 24
SHOTS = sys.argv[3].split(',') if len(sys.argv) > 3 else ['aerial']
ROBOTS = sys.argv[4:]
TEX = os.path.join(HERE, '..', '..', 'Assets', 'Textures', 'Pbr')
ATLAS = os.environ.get('ATLAS', '')
MAXT = int(os.environ.get('TREES', '12000'))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
T0 = time.time()


def gh(x, z):
    return float(S.ground(np.array(x, float), np.array(z, float)))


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


SNOWC = (0.82, 0.85, 0.9)


def snowy_mat(name, col, rough=0.8, metal=0.0, snow=0.85, streak=True):
    """Weathered surface with snow lying on everything that faces up, drifted by noise,
    a thin frost on the sides, and icicle-dark drip streaks under edges."""
    m, N, L, b = node_mat(name)
    geo = N.new('ShaderNodeNewGeometry')
    sepn = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Normal'], sepn.inputs[0])
    wn = N.new('ShaderNodeTexNoise')
    wn.inputs['Scale'].default_value = 0.7
    wn.inputs['Detail'].default_value = 8
    L.new(geo.outputs['Position'], wn.inputs['Vector'])
    c = mixc(N, L, col, (col[0] * 0.55, col[1] * 0.52, col[2] * 0.5), wn.outputs['Fac'])
    if streak:
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (1.2, 1.2, 0.08)
        L.new(geo.outputs['Position'], mp.inputs['Vector'])
        st = N.new('ShaderNodeTexNoise')
        st.inputs['Scale'].default_value = 1.0
        L.new(mp.outputs['Vector'], st.inputs['Vector'])
        c = mixc(N, L, c, (0.12, 0.1, 0.08), rng_map(N, L, st.outputs['Fac'], 0.5, 0.75, 0.0, 0.5), 'MULTIPLY')
    dn = N.new('ShaderNodeTexNoise')
    dn.inputs['Scale'].default_value = 0.35
    dn.inputs['Detail'].default_value = 6
    L.new(geo.outputs['Position'], dn.inputs['Vector'])
    up = rng_map(N, L, sepn.outputs['Z'], 0.35, 0.75)
    cover = math_op(N, L, 'MULTIPLY', up, rng_map(N, L, dn.outputs['Fac'], 0.3, 0.5, 0.35, 1.0))
    cover = math_op(N, L, 'MULTIPLY', cover, snow)
    frost = math_op(N, L, 'MULTIPLY', rng_map(N, L, dn.outputs['Fac'], 0.6, 0.75, 0.0, 0.07), snow)
    if not os.environ.get('DBG_NOSNOW'):
        c = mixc(N, L, c, SNOWC, math_op(N, L, 'MAXIMUM', cover, frost))
    L.new(c, b.inputs['Base Color'])
    L.new(rng_map(N, L, cover, 0.0, 1.0, rough, 0.55), b.inputs['Roughness'])
    b.inputs['Metallic'].default_value = metal
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35
    L.new(wn.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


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
WOODW = snowy_mat('woodwall', (0.19, 0.045, 0.03), 0.85)          # faded barn red board walls
WOODG = snowy_mat('woodgrey', (0.17, 0.15, 0.125), 0.9)           # silvered old timber
TIN = snowy_mat('tin', (0.2, 0.2, 0.19), 0.5, metal=0.6)       # galvanised roof sheet
RUSTM = snowy_mat('rust', (0.26, 0.11, 0.05), 0.7, metal=0.3)
CONC = snowy_mat('conc', (0.33, 0.32, 0.3), 0.85)
BRICK = snowy_mat('brick', (0.16, 0.055, 0.035), 0.85)
DARK = snowy_mat('dark', (0.02, 0.02, 0.02), 0.4, snow=0.0, streak=False)
GLASS = snowy_mat('glass', (0.03, 0.035, 0.04), 0.08, snow=0.15, streak=False)
STEEL = snowy_mat('steel', (0.12, 0.12, 0.12), 0.5, metal=0.6)
YELLOW = snowy_mat('yellow', (0.62, 0.45, 0.08), 0.5, metal=0.2)
LOGM = snowy_mat('logs', (0.13, 0.09, 0.06), 0.9, snow=0.7)
LOGEND = snowy_mat('logend', (0.42, 0.3, 0.17), 0.85, snow=0.4, streak=False)
LUMBER = snowy_mat('lumber', (0.36, 0.25, 0.14), 0.85)
TARP = snowy_mat('tarp', (0.12, 0.2, 0.28), 0.6)
BARKM = snowy_mat('bark', (0.16, 0.12, 0.09), 0.9, snow=0.6)
SAWDUST = snowy_mat('sawdust', (0.3, 0.2, 0.1), 0.95, snow=0.5)
SNOWM = snowy_mat('snowpile', (0.8, 0.83, 0.88), 0.6, snow=1.0, streak=False)
TYRE = snowy_mat('tyre', (0.03, 0.03, 0.03), 0.9, snow=0.4, streak=False)
RED = snowy_mat('red', (0.45, 0.06, 0.04), 0.5, metal=0.2)
GREENP = snowy_mat('greenp', (0.12, 0.22, 0.14), 0.5, metal=0.2)

# =========================================================== terrain
t0 = time.time()
STEP = 2.0
xs = np.arange(-S.HALF - 200, S.HALF + 200 + 0.1, STEP)
X, Z = np.meshgrid(xs, xs)
H = S.ground(X, Z)
n = len(xs)
gz, gx = np.gradient(H, STEP)
slope = np.hypot(gx, gz)
# masks: R road (ploughed), G rock (steep), B churned clear-cut
road = np.zeros_like(H)
rdist = np.full(H.shape, 1e9)
for name, p in S.roads():
    p = np.asarray(p, float)
    seg_d = np.full(H.shape, 1e9)
    for i in range(len(p) - 1):
        a, b_ = p[i], p[i + 1]
        ab = b_ - a
        L2 = max(ab @ ab, 1e-6)
        lo, hi = np.minimum(a, b_) - 20, np.maximum(a, b_) + 20
        sel = (X > lo[0]) & (X < hi[0]) & (Z > lo[1]) & (Z < hi[1])
        if not sel.any():
            continue
        px, pz = X[sel] - a[0], Z[sel] - a[1]
        t = np.clip((px * ab[0] + pz * ab[1]) / L2, 0, 1)
        d = np.hypot(px - t * ab[0], pz - t * ab[1])
        seg_d[sel] = np.minimum(seg_d[sel], d)
    road = np.maximum(road, 1 - S.smooth(S.ROAD_W * 0.35, S.ROAD_W * 0.6, seg_d))
    rdist = np.minimum(rdist, seg_d)
rock = np.clip((slope - 0.55) / 0.35, 0, 1)
# wind-scoured crests: rock shows through in patches along the upper slopes and ridge tops
RIDGE_BAND = S.smooth(250, 320, np.abs(X)) * (1 - S.smooth(480, 540, np.abs(X)))
scour = np.clip((S.noise(X, Z, 0.011, 3.3) - 0.3) / 0.3, 0, 1) * RIDGE_BAND
rock = np.maximum(rock, scour * 0.9)
# plough banks: snow thrown up either side of the roads
bank = S.smooth(S.ROAD_W * 0.42, S.ROAD_W * 0.75, rdist) * (1 - S.smooth(S.ROAD_W * 0.8, S.ROAD_W * 1.6, rdist))
bank = bank * (0.8 + 0.25 * S.noise(X, Z, 0.05, 6.1, 2))
q = ((X - S.CAMP[0]) / 160.0) ** 2 + ((Z - S.CAMP[1]) / 230.0) ** 2
cut = (1 - S.smooth(0.6, 1.0, q)) * S.smooth(S.FLOOR_W + 10, S.FLOOR_W + 60, np.abs(X))
# flatten roads a touch into the slope (cut-and-fill)
co = np.stack([X.ravel(), Z.ravel(), (H - road * 0.25 + bank).ravel()], 1).astype(np.float32)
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
at.data.foreach_set('color', np.stack([road.ravel(), rock.ravel(), cut.ravel(), np.ones(n * n)], 1).astype(np.float32).ravel())
g = link(bpy.data.objects.new('ground', me))


def terrain_mat():
    m, N, L, b = node_mat('terrain')
    tc = N.new('ShaderNodeTexCoord')

    def tex(name, scale):
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (1 / scale,) * 3
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        t = N.new('ShaderNodeTexImage')
        t.image = img(name)
        L.new(mp.outputs['Vector'], t.inputs['Vector'])
        return t.outputs['Color']
    snowt = tex('terrain_snow_albedo.jpg', 7)
    rockt = tex('terrain_rock_albedo.jpg', 9)
    gravt = tex('terrain_gravel_albedo.jpg', 5)
    dirtt = tex('terrain_dirt_albedo.jpg', 6)
    mk = N.new('ShaderNodeVertexColor')
    mk.layer_name = 'Mask'
    sp = N.new('ShaderNodeSeparateColor')
    L.new(mk.outputs['Color'], sp.inputs[0])
    nz = N.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 0.05
    nz.inputs['Detail'].default_value = 8
    L.new(tc.outputs['Object'], nz.inputs['Vector'])
    fine = N.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value = 0.6
    fine.inputs['Detail'].default_value = 6
    L.new(tc.outputs['Object'], fine.inputs['Vector'])
    # snow, slightly blue in the hollows and brighter on the drifts
    c = mixc(N, L, snowt, (0.86, 0.89, 0.94), 0.55)
    c = mixc(N, L, c, (0.70, 0.76, 0.86), rng_map(N, L, nz.outputs['Fac'], 0.35, 0.6, 0.35, 0.0))
    # rock on steep ground, dusted with snow
    rk = mixc(N, L, rockt, (0.3, 0.3, 0.32), 0.3)
    rk = mixc(N, L, rk, SNOWC, rng_map(N, L, fine.outputs['Fac'], 0.45, 0.6, 0.0, 0.45))
    c = mixc(N, L, c, rk, rng_map(N, L, math_op(N, L, 'ADD', sp.outputs['Green'], rng_map(N, L, nz.outputs['Fac'], 0.4, 0.6, -0.25, 0.25)), 0.35, 0.7))
    # clear-cut: churned snow with mud and bark showing through in tracks
    mud = mixc(N, L, dirtt, (0.18, 0.13, 0.09), 0.4)
    churn = math_op(N, L, 'MULTIPLY', sp.outputs['Blue'], rng_map(N, L, fine.outputs['Fac'], 0.42, 0.58, 0.0, 0.85))
    c = mixc(N, L, c, mud, churn)
    # ploughed road: packed snow and gravel, wheel ruts darker, snow banks either side
    rut = N.new('ShaderNodeTexNoise')
    rut.inputs['Scale'].default_value = 0.4
    rut.inputs['Detail'].default_value = 10
    L.new(tc.outputs['Object'], rut.inputs['Vector'])
    rd = mixc(N, L, gravt, (0.58, 0.58, 0.6), rng_map(N, L, rut.outputs['Fac'], 0.4, 0.65, 0.65, 0.25))
    c = mixc(N, L, c, rd, rng_map(N, L, sp.outputs['Red'], 0.45, 0.8))
    L.new(c, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.7
    try:
        b.inputs['Subsurface Weight'].default_value = 0.05
    except KeyError:
        pass
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35
    L.new(fine.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


g.data.materials.append(terrain_mat())

# distant mountains: the valley sits in a range; peaks rise beyond the outer land (scenery only, out of bounds)
fx = np.concatenate([np.linspace(-12000, -6100, 30), np.linspace(-6000, 6000, 241), np.linspace(6100, 12000, 30)])
FX, FZ = np.meshgrid(fx, fx)
rr_ = np.hypot(FX, FZ)
ridged = 1 - np.abs(S.noise(FX, FZ, 0.00045, 12.7, 5))
FH = S.OUTER_H + S.smooth(900, 2600, rr_) * (120 + 900 * ridged ** 2.2) * (0.6 + 0.4 * S.noise(FX, FZ, 0.0002, 4.4, 2))
FH = np.where(rr_ < 820, -60.0, FH)          # hole under the play area (the detailed ground covers it)
fn_ = len(fx)
fgz, fgx = np.gradient(FH, fx, fx)
frock = np.clip((np.hypot(fgx, fgz) - 0.3) / 0.25, 0, 1)
frock = np.maximum(frock, np.clip((S.noise(FX, FZ, 0.003, 9.1, 3) - 0.1) / 0.3, 0, 1) * S.smooth(250, 700, FH))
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
fat.data.foreach_set('color', np.stack([np.zeros(fn_ * fn_), frock.ravel(), np.zeros(fn_ * fn_), np.ones(fn_ * fn_)], 1).astype(np.float32).ravel())
fo = link(bpy.data.objects.new('far', fme))
fo.data.materials.append(g.data.materials[0])
fo.visible_shadow = False      # the far range must not throw the whole valley into shadow at low sun


def ice_mat(name, tint=(0.55, 0.68, 0.76)):
    m, N, L, b = node_mat(name)
    tc = N.new('ShaderNodeTexCoord')
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1 / 8,) * 3
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    t = N.new('ShaderNodeTexImage')
    t.image = img('terrain_ice_albedo.jpg')
    L.new(mp.outputs['Vector'], t.inputs['Vector'])
    vor = N.new('ShaderNodeTexVoronoi')
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs['Scale'].default_value = 0.06
    wn = N.new('ShaderNodeTexNoise')
    wn.inputs['Scale'].default_value = 0.15
    wn.inputs['Detail'].default_value = 4
    L.new(tc.outputs['Object'], wn.inputs['Vector'])
    wv = N.new('ShaderNodeVectorMath')
    wv.operation = 'MULTIPLY_ADD'
    L.new(wn.outputs['Color'], wv.inputs[0])
    wv.inputs[1].default_value = (5.0, 5.0, 5.0)
    L.new(tc.outputs['Object'], wv.inputs[2])
    L.new(wv.outputs[0], vor.inputs['Vector'])
    vor2 = N.new('ShaderNodeTexVoronoi')
    vor2.feature = 'DISTANCE_TO_EDGE'
    vor2.inputs['Scale'].default_value = 0.35
    L.new(wv.outputs[0], vor2.inputs['Vector'])
    c1 = rng_map(N, L, vor.outputs['Distance'], 0.012, 0.0, 0.0, 0.7)
    c2 = rng_map(N, L, vor2.outputs['Distance'], 0.01, 0.0, 0.0, 0.3)
    cm = N.new('ShaderNodeMath')
    cm.operation = 'MAXIMUM'
    L.new(c1, cm.inputs[0])
    L.new(c2, cm.inputs[1])
    crack = cm.outputs[0]
    dn = N.new('ShaderNodeTexNoise')
    dn.inputs['Scale'].default_value = 0.04
    dn.inputs['Detail'].default_value = 7
    L.new(tc.outputs['Object'], dn.inputs['Vector'])
    c = mixc(N, L, t.outputs['Color'], tint, 0.6)
    c = mixc(N, L, c, (0.12, 0.2, 0.25), rng_map(N, L, dn.outputs['Fac'], 0.45, 0.35, 0.0, 0.6))   # clear black ice
    c = mixc(N, L, c, (0.9, 0.93, 0.97), crack)
    drift = rng_map(N, L, dn.outputs['Fac'], 0.55, 0.68)                                             # wind-blown snow on the ice
    c = mixc(N, L, c, SNOWC, drift)
    L.new(c, b.inputs['Base Color'])
    L.new(rng_map(N, L, drift, 0.0, 1.0, 0.06, 0.6), b.inputs['Roughness'])
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    L.new(crack, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


bpy.ops.mesh.primitive_plane_add(size=2 * S.HALF + 400, location=(0, 0, S.ice_level()))
bpy.context.object.data.materials.append(ice_mat('riverice'))
cx, cz, rx, rz = S.LAKE
bpy.ops.mesh.primitive_circle_add(vertices=96, radius=1.0, fill_type='NGON', location=(cx, cz, S.LAKE_Y - 0.6))
lk = bpy.context.object
lk.scale = (rx * 1.25, rz * 1.25, 1)
lk.data.materials.append(ice_mat('lakeice', (0.5, 0.64, 0.74)))
print('terrain', round(time.time() - t0, 1), flush=True)

# =========================================================== forest
t0 = time.time()
_tree_cache = {}


def tree_objects(key, build):
    """Build one tree variant (wood + leaves) as meshes once; instances share them."""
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


VARIANTS = []
for k in range(6):
    VARIANTS.append(tree_objects('spr%d' % k, lambda k=k: TR.spruce(100 + k, h=17.0 + k * 1.2, snow=True)))
DEAD = [tree_objects('dead%d' % k, lambda k=k: TR.dead_tree(200 + k, h=13.0, burnt=False)) for k in range(2)]


def place_tree(data, x, z, s, rotz, lean=(0, 0)):
    wd, ld = data
    for d in (wd, ld):
        if d is None:
            continue
        o = bpy.data.objects.new('t', d)
        o.location = (x, z, gh(x, z) - 0.4)
        o.rotation_euler = (lean[0], lean[1], rotz)
        o.scale = (s, s, s)
        link(o)


SKID = np.array([(140, -262), (190, -238), (245, -220), (300, -188), (340, -140)], float)


def _seg_d(x, z, P_):
    best = 1e9
    for a_, b_ in zip(P_[:-1], P_[1:]):
        ab = b_ - a_
        t = np.clip(((x - a_[0]) * ab[0] + (z - a_[1]) * ab[1]) / (ab @ ab), 0, 1)
        best = min(best, math.hypot(x - a_[0] - t * ab[0], z - a_[1] - t * ab[1]))
    return best


rnd = np.random.default_rng(11)
pts = rnd.uniform(-S.HALF - 150, S.HALF + 150, (60000, 2))
dens = S.forest_density(pts[:, 0], pts[:, 1])
keep = rnd.random(len(pts)) < dens * 0.62
tp = pts[keep]
# keep trees off roads, the sawmill yard, the river and the lake
ok = []
roads_all = [np.asarray(p, float) for _, p in S.roads()]
for (x, z) in tp:
    if abs(x - float(S.river_x(z))) < S.RIVER_W + 4:
        continue
    if ((x - cx) / (rx + 8)) ** 2 + ((z - cz) / (rz + 8)) ** 2 < 1:
        continue
    if abs(x) < 120 and abs(z) < 130:
        continue
    if 140 < x < cx - rx + 4 and abs(z - cz) < 40 + (cx - rx - x) * 0.25:     # cleared spillway channel and work area below the dam
        continue
    if min(_seg_d(x, z, SKID), _seg_d(x, z, -SKID)) < 7.5:                      # skid trails cut through the east/west slope forest
        continue
    near = False
    for p in roads_all:
        d = np.min(np.hypot(p[:, 0] - x, p[:, 1] - z))
        if d < 14:
            near = True
            break
    if not near:
        ok.append((x, z))
ok = ok[:MAXT]
rr = random.Random(5)
for (x, z) in ok:
    s = rr.uniform(1.05, 1.55)
    place_tree(VARIANTS[rr.randrange(len(VARIANTS))], x, z, s, rr.uniform(0, 6.28), (rr.uniform(-0.03, 0.03), rr.uniform(-0.03, 0.03)))
print('trees', len(ok), round(time.time() - t0, 1), flush=True)

ROCKV = [tree_objects('rock%d' % k, lambda k=k: (P.rock_cluster(700 + k, size=3.5 + k * 0.6, base=(0.3, 0.3, 0.31), top=(0.85, 0.88, 0.93), top_amt=0.85, strata=0.35), None)) for k in range(5)]
rk = random.Random(77)
nrock = 0
for k in range(5000):
    x, z = rk.uniform(-560, 560), rk.uniform(-560, 560)
    if not (270 < abs(x) < 520) or float(S.noise(np.array(x), np.array(z), 0.011, 3.3)) < 0.42:
        continue
    if ((x - S.CAMP[0]) / 170) ** 2 + ((z - S.CAMP[1]) / 240) ** 2 < 1 or ((x - cx) / (rx + 15)) ** 2 + ((z - cz) / (rz + 15)) ** 2 < 1:
        continue
    if min(np.min(np.hypot(p[:, 0] - x, p[:, 1] - z)) for p in roads_all) < 16:
        continue
    place_tree(ROCKV[rk.randrange(5)], x, z, rk.uniform(0.6, 1.5), rk.uniform(0, 6.28), (rk.uniform(-0.15, 0.15), rk.uniform(-0.15, 0.15)))
    nrock += 1
    if nrock > 220:
        break
print('rocks', nrock, flush=True)
# stumps and bucked logs along the skid trails
sk = random.Random(91)
for P_ in (SKID, -SKID):
    for a_, b_ in zip(P_[:-1], P_[1:]):
        ab = b_ - a_
        Ln = float(np.hypot(*ab))
        u = ab / Ln
        nv = np.array([-u[1], u[0]])
        for t in np.arange(2, Ln, 3.5):
            if sk.random() < 0.6:
                c_ = a_ + u * t + nv * sk.choice((-1, 1)) * sk.uniform(5.5, 8.5)
                g0 = gh(*c_)
                r = sk.uniform(0.25, 0.45)
                hh = sk.uniform(0.3, 0.8)
                cyl(BARKM, (c_[0], c_[1], g0 - 0.3), (c_[0], c_[1], g0 + hh), r, 8, caps=False)
                cyl(LOGEND, (c_[0], c_[1], g0 + hh), (c_[0], c_[1], g0 + hh + 0.02), r, 8)
                blob(SNOWM, (c_[0], c_[1], g0 + hh + 0.05), (r * 1.15, r * 1.15, 0.14), int(t * 7) % 991, sub=1, amp=0.3)
            if sk.random() < 0.12:
                c_ = a_ + u * t + nv * sk.choice((-1, 1)) * 6.5
                e_ = c_ + u * sk.uniform(6, 11) + nv * sk.uniform(-1.5, 1.5)
                cyl(LOGM, (c_[0], c_[1], gh(*c_) + 0.25), (e_[0], e_[1], gh(*e_) + 0.25), 0.3, 8)

# clear-cut: stumps, slash piles, a few snags and wind-thrown trunks
cr = random.Random(31)
for k in range(1400):
    x = S.CAMP[0] + cr.uniform(-170, 170)
    z = S.CAMP[1] + cr.uniform(-240, 240)
    q = ((x - S.CAMP[0]) / 160.0) ** 2 + ((z - S.CAMP[1]) / 230.0) ** 2
    if q > 1.0 or abs(x) < S.FLOOR_W + 30:
        continue
    g0 = gh(x, z)
    if cr.random() < 0.85:
        r = cr.uniform(0.25, 0.5)
        hh = cr.uniform(0.4, 1.0)
        cyl(BARKM, (x, z, g0 - 0.3), (x, z, g0 + hh), r, 8, caps=False)
        cyl(LOGEND, (x, z, g0 + hh), (x, z, g0 + hh + 0.02), r, 8)
        blob(SNOWM, (x, z, g0 + hh + 0.05), (r * 1.1, r * 1.1, 0.12), k, sub=1, amp=0.3)
    else:
        a = cr.uniform(0, 6.28)
        Ln = cr.uniform(6, 16)
        p0 = Vector((x, z, g0 + 0.3))
        p1 = p0 + Vector((math.cos(a) * Ln, math.sin(a) * Ln, 0))
        p1.z = gh(p1.x, p1.y) + 0.25
        cyl(BARKM, p0, p1, cr.uniform(0.18, 0.35), 7)
        for q2 in range(cr.randint(4, 9)):
            t = cr.uniform(0.2, 1.0)
            b0 = p0.lerp(p1, t)
            b1 = b0 + Vector((cr.uniform(-1.5, 1.5), cr.uniform(-1.5, 1.5), cr.uniform(0.2, 1.2)))
            cyl(BARKM, b0, b1, 0.05, 4)
for k in range(40):     # slash piles of branches, snow on top
    x = S.CAMP[0] + cr.uniform(-140, 140)
    z = S.CAMP[1] + cr.uniform(-220, 220)
    if ((x - S.CAMP[0]) / 160.0) ** 2 + ((z - S.CAMP[1]) / 230.0) ** 2 > 0.9 or abs(x) < S.FLOOR_W + 40:
        continue
    g0 = gh(x, z)
    blob(BARKM, (x, z, g0), (cr.uniform(3, 6), cr.uniform(2, 4), cr.uniform(1.2, 2.2)), k + 50, sub=2, amp=0.55)
    blob(SNOWM, (x, z, g0 + 0.6), (cr.uniform(2.5, 5), cr.uniform(1.8, 3.5), cr.uniform(1.0, 1.8)), k + 90, sub=2, amp=0.45)
# fallen and leaning trees inside the forest, and dead snags
for k in range(160):
    x, z = cr.uniform(-560, 560), cr.uniform(-560, 560)
    if S.forest_density(np.array(x), np.array(z)) < 0.5:
        continue
    g0 = gh(x, z)
    if k % 3 == 0:
        place_tree(DEAD[k % 2], x, z, cr.uniform(1.0, 1.5), cr.uniform(0, 6.28))
        continue
    a = cr.uniform(0, 6.28)
    Ln = cr.uniform(10, 20)
    p0 = Vector((x, z, g0 + 0.4))
    p1 = p0 + Vector((math.cos(a) * Ln, math.sin(a) * Ln, 0))
    p1.z = gh(p1.x, p1.y) + 0.4
    cyl(BARKM, p0, p1, cr.uniform(0.25, 0.4), 8)
    blob(SNOWM, (p0 + p1) / 2 + Vector((0, 0, 0.35)), (Ln * 0.45, 0.4, 0.18), k, sub=1, amp=0.2)
    blob(BARKM, p0 - Vector((math.cos(a), math.sin(a), 0)) * 0.5, (1.2, 1.2, 1.5), k + 7, sub=1, amp=0.5)   # root plate


# =========================================================== sawmill
def gable_building(x, z, w, d, h, rise, rot, wall, roof, seed, doors=1, windows=True):
    """Timber/steel shed: walls, gable roof with overhang and snow, doors, windows, gutters."""
    rr = random.Random(seed)
    T = _xf((x, z, gh(x, z) - 0.3), (0, 0, rot), (1, 1, 1))
    prof = [(-w / 2, 0), (w / 2, 0), (w / 2, h), (0, h + rise), (-w / 2, h)]
    # walls: profile across width, extruded along depth (local y)
    V = []
    for (px, pz) in prof:
        V.append((px, -d / 2, pz))
        V.append((px, d / 2, pz))
    nn = len(prof)
    faces = [(2 * i, 2 * ((i + 1) % nn), 2 * ((i + 1) % nn) + 1, 2 * i + 1) for i in range(nn)]
    faces += [tuple(2 * i for i in range(nn))[::-1], tuple(2 * i + 1 for i in range(nn))]
    bput(wall, T(np.array(V, np.float32)), faces)
    # board battens on the long walls
    for t in np.arange(-d / 2 + 0.6, d / 2, 0.6 if wall is WOODW or wall is WOODG else 1.0):
        for sx in (-1, 1):
            bput(wall, T((_CUBE_V * np.array([0.06, 0.08, h], np.float32)) + np.array([sx * (w / 2 + 0.03), t, h / 2], np.float32)), _CUBE_F)
    # roof planes with overhang, sagging a little; missing sheets on some
    ov = 0.8
    sl = math.hypot(w / 2 + ov, rise + ov * rise / (w / 2))
    ang = math.atan2(rise, w / 2)
    for sx in (-1, 1):
        cxr = sx * (w / 4 - ov / 2 * 0.0)
        bput(roof, T(_xf((sx * (w / 4), 0, h + rise / 2 + 0.1), (0, sx * ang, 0), (sl, d + 2 * ov, 0.12))(_CUBE_V)), _CUBE_F)
        bput(SNOWM, T(_xf((sx * (w / 4), 0, h + rise / 2 + 0.35), (0, sx * ang, 0), (sl * 0.98, d + 2 * ov - 0.2, 0.35))(_CUBE_V)), _CUBE_F)
        # gutter and icicles along the eave
        bput(RUSTM, T(_xf((sx * (w / 2 + ov * 0.9), 0, h - ov * rise / (w / 2) + 0.05), (0, 0, 0), (0.18, d + 2 * ov, 0.15))(_CUBE_V)), _CUBE_F)
        for t in np.arange(-d / 2 - ov + 0.3, d / 2 + ov, 0.35):
            if rr.random() < 0.55:
                ll = rr.uniform(0.2, 1.3)
                p = T(np.array([[sx * (w / 2 + ov * 0.9), t, h - ov * rise / (w / 2)], [sx * (w / 2 + ov * 0.9), t, h - ov * rise / (w / 2) - ll]], np.float32))
                cyl(ICE, p[0], p[1], 0.05, 4, r2=0.005)
    # big doors on the gable ends, windows along the sides
    for q in range(doors):
        dw = min(w * 0.5, 6.0)
        bput(DARK, T(_xf((rr.uniform(-w / 4, w / 4) * 0.5, -d / 2 - 0.05, min(h * 0.75, 5.0) / 2), (0, 0, 0), (dw, 0.1, min(h * 0.75, 5.0)))(_CUBE_V)), _CUBE_F)
        bput(wall, T(_xf((dw * 0.3, -d / 2 - 0.4, min(h * 0.75, 5.0) / 2), (0, 0, rr.uniform(0.3, 0.9)), (dw * 0.5, 0.12, min(h * 0.75, 5.0) * 0.95))(_CUBE_V)), _CUBE_F)
    if windows:
        for t in np.arange(-d / 2 + 3, d / 2 - 2, 4.5):
            for sx in (-1, 1):
                broken = rr.random() < 0.5
                bput(DARK if broken else GLASS, T(_xf((sx * (w / 2 + 0.05), t, h * 0.62), (0, 0, 0), (0.1, 1.6, 1.2))(_CUBE_V)), _CUBE_F)
                bput(WOODG, T(_xf((sx * (w / 2 + 0.1), t, h * 0.62 - 0.65), (0, 0, 0), (0.18, 1.8, 0.1))(_CUBE_V)), _CUBE_F)
    # snow drifted against the walls
    for sx in (-1, 1):
        c_ = T(np.array([[sx * (w / 2 + 0.8), 0, 0.0]], np.float32))[0]
        blob(SNOWM, c_, (1.6 if rot % math.pi < 0.1 else d / 2, d / 2 if rot % math.pi < 0.1 else 1.6, 0.9), seed + sx, sub=2, amp=0.25)


ICE = snowy_mat('icicle', (0.75, 0.85, 0.92), 0.05, snow=0.0, streak=False)


def wigwam_burner(x, z, r=9.0, h=22.0, seed=1):
    """Wigwam (teepee) waste burner: rusty steel cone on a concrete ring, mesh dome on top, feed conveyor."""
    g0 = gh(x, z)
    cyl(CONC, (x, z, g0 - 0.5), (x, z, g0 + 1.2), r + 0.6, 32)
    rings = 9
    for k in range(rings):
        z0 = g0 + 1.2 + k * (h - 5) / rings
        z1 = z0 + (h - 5) / rings
        r0 = r * (1 - 0.68 * k / rings)
        r1 = r * (1 - 0.68 * (k + 1) / rings)
        cyl(RUSTM, (x, z, z0), (x, z, z1), r0, 32, r2=r1, caps=False)
        cyl(STEEL, (x, z, z1 - 0.05), (x, z, z1 + 0.05), r1 + 0.08, 32, caps=False)
    rt = r * 0.32
    for k in range(16):      # mesh dome ribs
        a = k / 16 * 2 * math.pi
        pts = [Vector((x + math.cos(a) * rt * math.cos(t), z + math.sin(a) * rt * math.cos(t), g0 + h - 3.8 + rt * 1.3 * math.sin(t))) for t in np.linspace(0, math.pi / 2, 5)]
        for p, q in zip(pts, pts[1:]):
            cyl(STEEL, p, q, 0.06, 4)
    cyl(DARK, (x, z, g0 + h - 3.85), (x, z, g0 + h - 3.8), rt, 24)
    for k in range(6):      # doors and hatches
        a = k / 6 * 2 * math.pi
        cube((x + math.cos(a) * (r - 0.3), z + math.sin(a) * (r - 0.3), g0 + 2.4), (0.3, 2.0, 2.2), DARK, rot=(0, 0, a))
    cyl(SNOWM, (x, z, g0 + 1.2), (x, z, g0 + 1.25), r + 0.4, 32)


def log_stack(x, z, Ln, rows, hd, seed, r=0.32):
    """Deck of logs: pyramid of cylinders with cut ends, snow on top, bark strips around."""
    rr = random.Random(seed)
    a = math.radians(hd)
    ux, uz = math.cos(a), math.sin(a)
    px, pz = -uz, ux
    g0 = gh(x, z)
    for row in range(rows):
        nrow = rows * 2 - row * 2 + 1
        for i in range(nrow):
            rr_ = r * rr.uniform(0.8, 1.25)
            off = (i - (nrow - 1) / 2) * r * 2.02
            cxl, czl = x + px * off, z + pz * off
            zz = g0 + r + row * r * 1.75
            sh = rr.uniform(-0.6, 0.6)
            p0 = (cxl - ux * (Ln / 2 + sh), czl - uz * (Ln / 2 + sh), zz)
            p1 = (cxl + ux * (Ln / 2 - sh), czl + uz * (Ln / 2 - sh), zz)
            cyl(LOGM, p0, p1, rr_, 9, caps=False)
            cyl(LOGEND, p0, (p0[0] - ux * 0.02, p0[1] - uz * 0.02, zz), rr_, 9)
            cyl(LOGEND, p1, (p1[0] + ux * 0.02, p1[1] + uz * 0.02, zz), rr_, 9)
    top = g0 + r + (rows - 1) * r * 1.75 + r
    blob(SNOWM, (x, z, top - 0.2), (Ln * 0.5, (rows * 2 - (rows - 1) * 2 + 1) * r * 1.4, 0.4), seed, sub=2, amp=0.2)


def lumber_stack(x, z, rot, seed):
    """Sawn boards stacked with stickers between layers, some under a torn tarp."""
    rr = random.Random(seed)
    g0 = gh(x, z)
    L_, W_ = rr.uniform(4.5, 6.0), rr.uniform(1.8, 2.4)
    layers = rr.randint(6, 12)
    T = _xf((x, z, g0), (0, 0, rot), (1, 1, 1))
    bput(LUMBER, T(_CUBE_V * np.array([L_, W_, 0.12 * layers], np.float32) + np.array([0, 0, 0.3 + 0.06 * layers], np.float32)), _CUBE_F)
    for k in range(layers // 2):
        for t in (-L_ / 3, 0, L_ / 3):
            bput(WOODG, T(_CUBE_V * np.array([0.08, W_ + 0.1, 0.05], np.float32) + np.array([t, 0, 0.3 + k * 0.24], np.float32)), _CUBE_F)
    for t in (-L_ / 3, L_ / 3):
        bput(WOODG, T(_CUBE_V * np.array([0.15, W_, 0.2], np.float32) + np.array([t, 0, 0.12], np.float32)), _CUBE_F)
    if rr.random() < 0.4:
        bput(TARP, T(_CUBE_V * np.array([L_ * 0.8, W_ + 0.2, 0.05], np.float32) + np.array([-L_ * 0.1, 0, 0.32 + 0.12 * layers], np.float32)), _CUBE_F)
    blob(SNOWM, T(np.array([[0, 0, 0.35 + 0.12 * layers]], np.float32))[0], (L_ * 0.5, W_ * 0.55, 0.2), seed, sub=2, amp=0.2)


def conveyor(p0, p1, w=1.4, seed=0):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    Ln = d.length
    u = d.normalized()
    side = u.cross(Vector((0, 0, 1))).normalized()
    for s in (-1, 1):
        cyl(RUSTM, p0 + side * s * w / 2, p1 + side * s * w / 2, 0.12, 4)
        cyl(RUSTM, p0 + side * s * w / 2 + Vector((0, 0, 0.8)), p1 + side * s * w / 2 + Vector((0, 0, 0.8)), 0.06, 4)
    cyl(DARK, p0, p1, w * 0.45, 6)
    for t in np.arange(0, 1, 6 / Ln):
        p = p0.lerp(p1, t)
        gz_ = gh(p.x, p.y)
        for s in (-1, 1):
            cyl(RUSTM, (p.x + side.x * s * w / 2, p.y + side.y * s * w / 2, gz_ - 0.3), p + side * s * w / 2, 0.1, 4)


def log_truck(x, z, rot, seed, loaded=True):
    rr = random.Random(seed)
    g0 = gh(x, z)
    T = _xf((x, z, g0), (0, 0, rot), (1, 1, 1))
    cab = [RED, GREENP, YELLOW][seed % 3]
    prof_solid(cab, [(3.0, 0.9), (5.4, 0.9), (5.5, 1.3), (5.4, 2.0), (4.6, 2.2), (4.3, 3.4), (3.0, 3.5)], 2.5, T)
    prof_solid(GLASS, [(4.62, 2.18), (4.32, 3.3), (3.6, 3.35), (3.6, 2.18)], 2.52, T)
    bput(STEEL, T(_CUBE_V * np.array([13, 1.0, 0.4], np.float32) + np.array([-1.5, 0, 1.1], np.float32)), _CUBE_F)
    for t in (-6.5, -3.5, -0.5, 1.5):
        for s in (-1, 1):
            bput(STEEL, T(_CUBE_V * np.array([0.2, 0.2, 2.2], np.float32) + np.array([t, s * 1.2, 2.3], np.float32)), _CUBE_F)
    for t in (4.5, 0.5, -0.8, -5.0, -6.3):
        for s in (-1, 1):
            p = T(np.array([[t, s * 1.1, 0.55], [t, s * 1.45, 0.55]], np.float32))
            cyl(TYRE, p[0], p[1], 0.55, 12)
    if loaded:
        for row in range(3):
            for i in range(4 - row):
                yy = (i - (3 - row) / 2) * 0.62
                p = T(np.array([[-7.2, yy, 1.65 + row * 0.55], [2.0, yy, 1.65 + row * 0.55]], np.float32))
                cyl(LOGM, p[0], p[1], 0.3, 8)
    blob(SNOWM, T(np.array([[4.0, 0, 3.55]], np.float32))[0], (0.7, 1.2, 0.15), seed, sub=1, amp=0.2)


def yarder_tower(x, z, h=30.0, seed=3):
    """Cable yarder: tracked base, lattice steel mast with guy lines, skyline cable down the slope."""
    g0 = gh(x, z)
    cube((x, z, g0 + 1.2), (8, 4, 2.0), YELLOW)
    cube((x - 1.5, z, g0 + 2.9), (3.0, 3.2, 1.6), YELLOW)
    cube((x - 1.5, z, g0 + 3.0), (2.4, 3.25, 0.8), GLASS)
    for s in (-1, 1):
        cube((x, z + s * 2.2, g0 + 0.5), (8.4, 0.9, 1.0), STEEL)
    base = Vector((x + 2, z, g0 + 2.2))
    top = Vector((x + 2, z, g0 + h))
    leg = 0.7
    for (dx, dz) in ((-leg, -leg), (leg, -leg), (leg, leg), (-leg, leg)):
        cyl(YELLOW, base + Vector((dx * 2, dz * 2, 0)), top + Vector((dx * 0.5, dz * 0.5, 0)), 0.12, 6)
    for k in range(int(h / 2.5)):
        t0_, t1_ = k / int(h / 2.5), (k + 1) / int(h / 2.5)
        for (a_, b_) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
            w0, w1 = leg * (2 - 1.5 * t0_), leg * (2 - 1.5 * t1_)
            p = base.lerp(top, t0_) + Vector((a_[0] * w0, a_[1] * w0, 0))
            q = base.lerp(top, t1_) + Vector((b_[0] * w1, b_[1] * w1, 0))
            cyl(YELLOW, p, q, 0.05, 4)
    for k in range(6):
        a = k / 6 * 2 * math.pi + 0.3
        gp = Vector((x + 2 + math.cos(a) * h * 0.9, z + math.sin(a) * h * 0.9, 0))
        gp.z = gh(gp.x, gp.y)
        cyl(STEEL, top - Vector((0, 0, 1)), gp, 0.04, 3)
        cube((gp.x, gp.y, gp.z + 0.4), (1.2, 1.2, 0.8), CONC)
    # skyline cable down to the valley floor with a carriage hanging on it
    end = Vector((S.CAMP[0] + 200, S.CAMP[1] + 30, 0))
    end.z = gh(end.x, end.y) + 6
    pts = [top.lerp(end, t) + Vector((0, 0, -9 * math.sin(math.pi * t))) for t in np.linspace(0, 1, 16)]
    for p, q in zip(pts, pts[1:]):
        cyl(STEEL, p, q, 0.05, 3)
    cube(tuple(pts[6] - Vector((0, 0, 0.6))), (1.4, 0.6, 1.0), YELLOW)
    cyl(STEEL, pts[6] - Vector((0, 0, 1.1)), pts[6] - Vector((0, 0, 7)), 0.03, 3)
    end_pole = Vector((end.x, end.y, gh(end.x, end.y)))
    cyl(BARKM, end_pole, end_pole + Vector((0, 0, 8)), 0.35, 8)


def dam():
    """Concrete gravity dam across the lake's west outlet: stepped spillway frozen solid,
    crest walkway with railings and a gate house, ice and icicles down the face."""
    xd = cx - rx - 4
    z0, z1 = cz - 46, cz + 46
    crest = S.LAKE_Y + 2.5
    gfoot = min(gh(xd - 14, cz), crest - 12)
    T = _xf((xd, cz, 0), (0, 0, math.pi / 2), (1, 1, 1))
    prof = [(-(z1 - z0) / 2, 0)]
    # cross-section in x (downstream west = -x), extruded along z: build as prof_solid with rotation
    sec = [(3.0, gfoot - 2), (3.0, crest), (-1.5, crest), (-14.0, gfoot - 2)]
    T2 = _xf((xd, cz, 0), (0, 0, 0), (1, 1, 1))
    V = []
    for (px, pz) in sec:
        V.append((px, -(z1 - z0) / 2, pz))
        V.append((px, (z1 - z0) / 2, pz))
    nn = len(sec)
    faces = [(2 * i, 2 * ((i + 1) % nn), 2 * ((i + 1) % nn) + 1, 2 * i + 1) for i in range(nn)]
    faces += [tuple(2 * i for i in range(nn))[::-1], tuple(2 * i + 1 for i in range(nn))]
    bput(CONC, T2(np.array(V, np.float32)), faces)
    # spillway steps in the middle, frozen water over them
    for k in range(8):
        zz = crest - 1 - k * (crest - gfoot) / 8
        xx = xd - 1.5 - k * 12.5 / 8
        cube((xx - 0.6, cz, zz - 0.4), (1.6, 18, 0.8), CONC)
        ir = random.Random(600 + k)
        for j in range(34):                       # icicle curtain hanging off each step lip
            zj = cz + ir.uniform(-8.6, 8.6)
            ll = ir.uniform(0.4, 1.0) * (crest - gfoot) / 8 * 0.9
            cyl(ICE, (xx - 1.35, zj, zz - 0.05), (xx - 1.4 - ir.uniform(0, 0.25), zj, zz - 0.05 - ll), ir.uniform(0.08, 0.22), 5, r2=0.015)
        for j in range(10):                       # lumpy ice flow over the tread
            blob(ICE, (xx - 0.4 - ir.uniform(0, 0.8), cz + ir.uniform(-8, 8), zz + 0.05), (ir.uniform(0.5, 1.2), ir.uniform(0.8, 2.2), 0.22), 650 + k * 10 + j, sub=1, amp=0.35)
    # ice sheet poured down the middle of the spillway
    Ls = math.hypot(12.5, crest - gfoot)
    th = math.atan2(crest - gfoot, 12.5)
    for j, (w_, off) in enumerate(((7.0, 0.0), (2.5, 4.5), (2.0, -5.0))):
        cube((xd - 1.5 - 6.25 - 0.3, cz + off, (crest + gfoot) / 2 + 0.35), (Ls, w_, 0.35), ICE, rot=(0, -th, 0))
    # construction joints and seepage stains on the downstream face
    for t in np.arange(z0 + 6, z1 - 3, 7.5):
        if abs(t - cz) < 10:
            continue
        cube((xd - 7.8, t, (crest + gfoot) / 2), (Ls, 0.12, 0.08), DARK, rot=(0, -th, 0))
    for k in range(60):
        zz = cz + random.Random(k).uniform(-9, 9)
        ll = random.Random(k + 1).uniform(2, 8)
        cyl(ICE, (xd - 1.6, zz, crest - 0.5), (xd - 1.6 - ll * 0.3, zz, crest - 0.5 - ll), 0.25, 5, r2=0.02)
    # crest walkway, railings, gate house with hoist
    for s in (-1, 1):
        for t in np.arange(z0, z1, 2.0):
            cyl(STEEL, (xd + 0.75 * s - 0.75, t, crest), (xd + 0.75 * s - 0.75, t, crest + 1.1), 0.04, 4)
        cyl(STEEL, (xd + 0.75 * s - 0.75, z0, crest + 1.1), (xd + 0.75 * s - 0.75, z1, crest + 1.1), 0.04, 4)
    cube((xd + 0.5, cz + 14, crest + 2.2), (4.5, 5, 4.4), CONC)
    cube((xd + 0.5, cz + 14, crest + 4.5), (5.2, 5.8, 0.3), TIN)
    cube((xd - 1.8, cz + 14, crest + 1.8), (0.1, 1.2, 2.2), DARK)
    for t in (-6, 0, 6):
        cube((xd + 1.5, cz + t, crest + 1.8), (0.6, 3.6, 3.6), RUSTM)
    blob(SNOWM, (xd + 0.5, cz + 14, crest + 4.75), (2.7, 3.0, 0.3), 77, sub=2, amp=0.2)
    # ice pushed up against the upstream face
    for k in range(40):
        rr_ = random.Random(k + 900)
        cube((xd + 4 + rr_.uniform(0, 6), cz + rr_.uniform(-44, 44), S.LAKE_Y - 0.4), (rr_.uniform(1, 3), rr_.uniform(1, 3), 0.3), ICE,
             rot=(rr_.uniform(-0.4, 0.4), rr_.uniform(-0.4, 0.4), rr_.uniform(0, 3)))


t0 = time.time()
for (x, z, w, d, h, kind) in S.sawmill_buildings():
    rot = 0.0
    if kind == 'mill':
        gable_building(x, z, w, d, h, 5.0, math.pi / 2, WOODW, TIN, 11, doors=2)
        # head rig and the outfeed: open-sided lean-to with rollers
        cube((x, z + d / 2 + 4, gh(x, z) + 4.5), (w * 0.7, 8, 0.25), TIN)
        for t in np.arange(-w * 0.33, w * 0.34, 5):
            for s in (0, 1):
                cyl(WOODG, (x + t, z + d / 2 + s * 8, gh(x, z)), (x + t, z + d / 2 + s * 8, gh(x, z) + 4.5), 0.18, 6)
        conveyor((x + w / 2, z, gh(x, z) + 3), (0, 0, gh(0, 0) + 14), seed=5)
    elif kind == 'boiler':
        gable_building(x, z, w, d, h, 2.5, 0.0, BRICK, TIN, 12, doors=1)
    elif kind == 'chimney':
        g0 = gh(x, z)
        cyl(BRICK, (x, z, g0 - 0.5), (x, z, g0 + h), 2.4, 16, r2=1.6)
        for k in range(4):
            rk_ = 2.4 - 0.8 * (6 + k * 6) / h + 0.07
            cyl(STEEL, (x, z, g0 + 6 + k * 6), (x, z, g0 + 6.4 + k * 6), rk_, 16, caps=False)
        cyl(DARK, (x, z, g0 + h - 2.5), (x, z, g0 + h + 0.05), 1.7, 16)     # soot-blackened top
        cyl(STEEL, (x, z, g0 + h - 0.3), (x, z, g0 + h + 0.2), 1.75, 16, caps=False)
    elif kind == 'shed':
        gable_building(x, z, w, d, h, 3.5, math.pi / 2, WOODG, TIN, 13, doors=1)
    elif kind == 'kiln':
        gable_building(x, z, w, d, h, 1.2, 0.0, TIN, TIN, 14, doors=3, windows=False)
    elif kind == 'burner':
        wigwam_burner(x, z, w / 2, h, 2)
for k, (x, z, Ln, rows, hd) in enumerate(S.log_decks()):
    log_stack(x, z, Ln, rows, hd, k)
lr = random.Random(41)
for k in range(30):
    x, z = lr.uniform(-110, 110), lr.uniform(-60, 60)
    if any(abs(x - bx) < bw / 2 + 4 and abs(z - bz) < bd / 2 + 4 for bx, bz, bw, bd, _, _ in S.sawmill_buildings()) or math.hypot(x, z) < 14:
        continue
    lumber_stack(x, z, lr.choice([0, math.pi / 2]) + lr.uniform(-0.1, 0.1), k)
for k, (x, z) in enumerate(((60, 30), (-62, -36), (95, -10), (-96, 12))):        # sawdust and bark heaps
    blob(SAWDUST, (x, z, gh(x, z) - 1), (9, 7, 4.5), k + 300, sub=3, amp=0.2)
    blob(SNOWM, (x, z, gh(x, z) - 0.6), (8.4, 6.5, 4.4), k + 310, sub=3, amp=0.2, flat=0.0)
for k, (x, z, r_) in enumerate(((30, 75, 0.4), (-34, -78, 3.2), (115, 40, 1.6), (-120, -45, 4.7))):
    log_truck(x, z, r_, k, loaded=k % 2 == 0)
# the log landing on the west ridge (and its stacks come from S.log_decks)
yarder_tower(S.CAMP[0] - 10, S.CAMP[1] + 40)
log_truck(S.CAMP[0] + 20, S.CAMP[1] - 20, 1.2, 7)
dam()
# timber bridges where the valley road crosses the river near each base
def bridge(c, ang):
    u = Vector((math.cos(ang), math.sin(ang), 0))
    nv = Vector((-u.y, u.x, 0))
    g0 = min(gh(*(c + u * 24).xy), gh(*(c - u * 24).xy))
    for t in np.arange(-26, 27, 1.0):
        p = c + u * t
        cube((p.x, p.y, g0 + 0.6), (0.9, 14.0, 0.18), WOODG, rot=(0, 0, ang + random.Random(int(t * 10)).uniform(-0.03, 0.03)))
    for s_ in (-1, 1):
        p = c + nv * s_ * 6.9
        cube((p.x, p.y, g0 + 0.3), (54, 0.5, 0.6), WOODG, rot=(0, 0, ang))
        p = c + nv * s_ * 7.1
        cube((p.x, p.y, g0 + 1.6), (54, 0.2, 0.2), WOODG, rot=(0, 0, ang))
        blob(SNOWM, (p.x, p.y, g0 + 1.72), (26, 0.16, 0.08), 41 + s_, sub=2, amp=0.1)
        for t in np.arange(-26, 27, 3.0):
            q = p + u * t
            cube((q.x, q.y, g0 + 1.0), (0.2, 0.2, 1.4), WOODG, rot=(0, 0, ang))
    for t in (-18, -6, 6, 18):
        for s_ in (-1, 1):
            q = c + u * t + nv * s_ * 5
            cyl(WOODG, (q.x, q.y, g0 - 4), (q.x, q.y, g0 + 0.3), 0.35, 8)
            blob(ICE, (q.x, q.y, S.ice_level() + 0.1), (0.9, 0.9, 0.35), int(t) + s_ * 50, sub=1, amp=0.3)


# timber bridges where the east switchback crosses the river near each base
_ea, _eb = Vector((60, -500, 0)), Vector((170, -470, 0))
for _k in range(200):
    _p = _ea.lerp(_eb, _k / 199)
    if _p.x > float(S.river_x(_p.y)):
        break
BRIDGE_C = _p.copy()
BRIDGE_ANG = math.atan2(_eb.y - _ea.y, _eb.x - _ea.x)
bridge(BRIDGE_C, BRIDGE_ANG)
bridge(-BRIDGE_C, BRIDGE_ANG + math.pi)
# power line down the valley road, poles leaning, wires sagging
prev = None
for k in range(24):
    zz = -560 + k * 48
    xx = float(S.river_x(zz)) - 72
    g0 = gh(xx, zz)
    top = Vector((xx + random.Random(k).uniform(-0.8, 0.8), zz, g0 + 10))
    cyl(WOODG, (xx, zz, g0 - 0.5), top, 0.18, 6)
    cube(tuple(top), (2.6, 0.18, 0.18), WOODG)
    if prev is not None:
        for off in (-1.1, 1.1):
            a0 = prev + Vector((off, 0, 0))
            a1 = top + Vector((off, 0, 0))
            pts = [a0.lerp(a1, t) + Vector((0, 0, -1.6 * math.sin(math.pi * t))) for t in np.linspace(0, 1, 8)]
            for p, q in zip(pts, pts[1:]):
                cyl(DARK, p, q, 0.025, 3)
    prev = top
print('props', round(time.time() - t0, 1), flush=True)
flush_batches()


# =========================================================== robots
robot_roots = []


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
    root.location = (x, z, gh(x, z) - 0.3 if base is None else base)
    root.rotation_euler = (0, 0, math.radians(yaw))
    root.scale = (scale,) * 3
    robot_roots.append(root)


# =========================================================== sky, sun, mist
world = bpy.data.worlds.new('w')
sc.world = world
world.use_nodes = True
wn = world.node_tree
sky = wn.nodes.new('ShaderNodeTexSky')
try:
    sky.sky_type = 'MULTIPLE_SCATTERING'
except Exception:
    sky.sky_type = 'NISHITA'
SUN_EL, SUN_AZ = float(os.environ.get('SUN_EL', '18')), float(os.environ.get('SUN_AZ', '150'))   # low winter sun from the south-south-east
sky.sun_elevation = math.radians(SUN_EL)
sky.sun_rotation = math.radians(SUN_AZ)
sky.altitude = 800
sky.air_density = 1.0
sky.aerosol_density = 1.0
bg = wn.nodes['Background']
wn.links.new(sky.outputs['Color'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = 0.3
sun = bpy.data.lights.new('sun', 'SUN')
sun.energy = float(os.environ.get('SUN_E', '2.7'))
sun.color = (1.0, 0.9, 0.78)
sun.angle = math.radians(0.8)
so = link(bpy.data.objects.new('sun', sun))
sv = Vector((math.sin(math.radians(SUN_AZ)) * math.cos(math.radians(SUN_EL)), math.cos(math.radians(SUN_AZ)) * math.cos(math.radians(SUN_EL)), math.sin(math.radians(SUN_EL))))
so.rotation_euler = (-sv).to_track_quat('-Z', 'Y').to_euler()
# valley mist: thin, lying low on the floor and in the forest
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 60))
hz = bpy.context.object
hz.scale = (3000, 3000, 160)
m, N, L, b = node_mat('mist')
N.remove(b)
vs = N.new('ShaderNodeVolumePrincipled')
vs.inputs['Color'].default_value = (0.82, 0.87, 0.95, 1)
tc = N.new('ShaderNodeTexCoord')
sep = N.new('ShaderNodeSeparateXYZ')
L.new(tc.outputs['Object'], sep.inputs[0])
dens = rng_map(N, L, sep.outputs['Z'], -0.4, -0.15, float(os.environ.get('MIST', '0.0008')), 0.0002)
fn = N.new('ShaderNodeTexNoise')
fn.inputs['Scale'].default_value = 7.0
L.new(tc.outputs['Object'], fn.inputs['Vector'])
dens = math_op(N, L, 'MULTIPLY', dens, rng_map(N, L, fn.outputs['Fac'], 0.3, 0.7, 0.3, 1.6))
L.new(dens, vs.inputs['Density'])
L.new(vs.outputs[0], N['Material Output'].inputs['Volume'])
hz.data.materials.append(m)
# far haze: aerial perspective on the distant range
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 600))
hz2 = bpy.context.object
hz2.scale = (26000, 26000, 1400)
m2, N2, L2, b2 = node_mat('haze')
N2.remove(b2)
vs2 = N2.new('ShaderNodeVolumePrincipled')
vs2.inputs['Color'].default_value = (0.78, 0.85, 0.95, 1)
vs2.inputs['Density'].default_value = float(os.environ.get('HAZE', '0.00007'))
L2.new(vs2.outputs[0], N2['Material Output'].inputs['Volume'])
hz2.data.materials.append(m2)

sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.volume_step_rate = 4.0
sc.cycles.max_bounces = 5
sc.cycles.transparent_max_bounces = 24
sc.cycles.volume_bounces = 0
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = int(os.environ.get('PCT', '100'))
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
sc.view_settings.exposure = float(os.environ.get('EXPOSURE', '-0.3'))
cd = bpy.data.cameras.new('c')
cam = link(bpy.data.objects.new('c', cd))
sc.camera = cam
cd.clip_end = 20000


def shoot(name, loc, tgt, lens, robots=()):
    for r in robot_roots:
        r.hide_render = True
        for ch in r.children_recursive:
            ch.hide_render = True
    for rb in robots:
        add_robot(*rb)
    if isinstance(loc[2], str):
        loc = (loc[0], loc[1], gh(loc[0], loc[1]) + float(loc[2]))
    if isinstance(tgt[2], str):
        tgt = (tgt[0], tgt[1], gh(tgt[0], tgt[1]) + float(tgt[2]))
    cam.location = loc
    dg = bpy.context.evaluated_depsgraph_get()
    near, nob = 1e9, ''
    for d in [Vector(v) for v in ((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))] + [(Vector(tgt) - Vector(loc)).normalized()]:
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
if 'aerial' in SHOTS:
    shoot('aerial', (-520, -820, 300), (0, -60, 0), 26)
if 'base' in SHOTS:
    shoot('base', (BRIDGE_C.x - 85, BRIDGE_C.y - 42, '7'), (BRIDGE_C.x + 20, BRIDGE_C.y + 8, '4'), 30, [(R1, BRIDGE_C.x - 12, BRIDGE_C.y - 3, math.degrees(BRIDGE_ANG) - 90)] if R1 else [])
if 'sawmill' in SHOTS:
    shoot('sawmill', (70, -130, '9'), (-5, -10, '10'), 22, [(R0, 12, -78, 205)] if R0 else [])
if 'river' in SHOTS:
    zr_ = -250.0
    xr_ = float(S.river_x(zr_))
    shoot('river', (xr_ + 8, zr_ - 60, '8'), (xr_ - 10, zr_ + 120, '10'), 22, [(R1, xr_, zr_ + 10, 190)] if R1 else [])
if 'landing' in SHOTS:
    shoot('landing', (S.CAMP[0] - 60, S.CAMP[1] - 150, '12'), (S.CAMP[0] + 60, S.CAMP[1] + 40, '6'), 22, [(R0, S.CAMP[0] + 10, S.CAMP[1] - 90, 160)] if R0 else [])
if 'dam' in SHOTS:
    shoot('dam', (cx - rx - 100, cz - 26, '10'), (cx - rx - 2, cz + 4, '12'), 30, [(R1, cx - rx - 52, cz - 4, 250)] if R1 else [])
if 'forest' in SHOTS:
    shoot('forest', (148, -258, '3.2'), (245, -221, '7'), 28, [(R0, 186, -239, 245)] if R0 else [])
