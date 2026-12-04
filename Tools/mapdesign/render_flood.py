"""
Detailed look-development renders of map 2 (flooded downtown) in Blender.
Usage: python render_flood.py out_prefix samples shots [robot.blend ...]
Buildings: window-grid facades (shader), roofs with plant, slabs; ruins made with
boolean cuts: storm/flood collapses (top torn off, corner fallen, pancaked floors)
and explosion damage (blast holes through several floors, soot plumes). Moss,
flood water lines, grime streaks, cracks; murky water; thick fog.
"""
import sys, os, math, random, time
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import flood as F

prefix = sys.argv[1]
SAMPLES = int(sys.argv[2]) if len(sys.argv) > 2 else 24
SHOTS = sys.argv[3].split(',') if len(sys.argv) > 3 else ['aerial']
ROBOTS = sys.argv[4:]
TEX = os.path.join(HERE, '..', '..', 'Assets', 'Textures', 'Pbr')
FAST = os.environ.get('FAST') == '1'

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
rnd = random.Random(11)
FLOOR_H = 3.6


def gh(x, z):
    return float(F.ground(np.array(x), np.array(z)))


def link(o):
    sc.collection.objects.link(o)
    return o


# =========================================================== materials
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


def weathering(N, L, base_col, pos, normal_z, z_world, wet_line=True):
    """Shared decay layers: grime streaks, moss on tops and low down, flood water line."""
    # vertical grime streaks
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (0.9, 0.9, 0.06)
    L.new(pos, mp.inputs['Vector'])
    st = N.new('ShaderNodeTexNoise')
    st.inputs['Scale'].default_value = 1.0
    st.inputs['Detail'].default_value = 5
    L.new(mp.outputs['Vector'], st.inputs['Vector'])
    streak = rng_map(N, L, st.outputs['Fac'], 0.45, 0.75, 0.0, 0.55)
    c = mixc(N, L, base_col, (0.10, 0.10, 0.085), streak, 'MULTIPLY')
    # moss: patchy noise, strong on up-facing faces, near the water and in the low floors
    mn = N.new('ShaderNodeTexNoise')
    mn.inputs['Scale'].default_value = 0.18
    mn.inputs['Detail'].default_value = 8
    mn.inputs['Roughness'].default_value = 0.7
    L.new(pos, mn.inputs['Vector'])
    patch = rng_map(N, L, mn.outputs['Fac'], 0.42, 0.56)
    up = rng_map(N, L, normal_z, 0.3, 0.8)
    low = rng_map(N, L, z_world, 22.0, 2.0)
    reach = math_op(N, L, 'MAXIMUM', up, math_op(N, L, 'MULTIPLY', low, 0.9))
    moss_amt = math_op(N, L, 'MULTIPLY', patch, reach)
    fine = N.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value = 3.0
    fine.inputs['Detail'].default_value = 10
    L.new(pos, fine.outputs and fine.inputs['Vector'])
    mossc = mixc(N, L, (0.05, 0.075, 0.02), (0.12, 0.14, 0.04), fine.outputs['Fac'])
    c = mixc(N, L, c, mossc, moss_amt)
    if wet_line:
        # dark band where the flood stood higher last winter, and wet darkening just above the water
        band = math_op(N, L, 'MULTIPLY', rng_map(N, L, z_world, 3.4, 3.0), rng_map(N, L, z_world, 2.0, 2.4))
        wet = rng_map(N, L, z_world, 1.6, 0.0, 0.0, 0.6)
        dk = math_op(N, L, 'MAXIMUM', math_op(N, L, 'MULTIPLY', band, 0.55), wet)
        c = mixc(N, L, c, (0.06, 0.06, 0.05), dk)
    return c, moss_amt


def facade_mat(name, wall, glass=(0.05, 0.06, 0.065), win_w=3.2, win_h=FLOOR_H, mortar=0.55, broken=0.45):
    m, N, L, b = node_mat(name)
    # what the game's map exporter (export_map.py) turns this material into
    m['game'] = dict(kind='facade', col=list(wall), glass=list(glass), win_w=win_w, win_h=win_h, mortar=mortar, broken=broken, moss=1.0)
    uv = N.new('ShaderNodeUVMap')
    uv.uv_map = 'UVm'
    geo = N.new('ShaderNodeNewGeometry')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Position'], sep.inputs[0])
    sepn = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Normal'], sepn.inputs[0])
    brick = N.new('ShaderNodeTexBrick')
    brick.offset = 0.0
    brick.inputs['Scale'].default_value = 1.0
    brick.inputs['Mortar Size'].default_value = mortar
    brick.inputs['Mortar Smooth'].default_value = 0.05
    brick.inputs['Brick Width'].default_value = win_w
    brick.inputs['Row Height'].default_value = win_h
    brick.inputs['Bias'].default_value = 0.0
    brick.inputs['Color1'].default_value = (0.0, 0.0, 0.0, 1)
    brick.inputs['Color2'].default_value = (1.0, 1.0, 1.0, 1)
    brick.inputs['Mortar'].default_value = (*wall, 1)
    L.new(uv.outputs['UV'], brick.inputs['Vector'])
    # per-window random: intact grey glass, dark broken hole, boarded, or overgrown
    rnd_w = N.new('ShaderNodeSeparateColor')
    L.new(brick.outputs['Color'], rnd_w.inputs[0])
    is_wall = brick.outputs['Fac']
    hole = rng_map(N, L, rnd_w.outputs['Red'], broken - 0.02, broken + 0.02)    # 1 = intact glass
    glass_c = mixc(N, L, (0.0, 0.0, 0.0), glass, hole)
    # wall texture: concrete with dirt
    wn = N.new('ShaderNodeTexNoise')
    wn.inputs['Scale'].default_value = 0.6
    wn.inputs['Detail'].default_value = 8
    L.new(geo.outputs['Position'], wn.inputs['Vector'])
    wallc = mixc(N, L, wall, (wall[0] * 0.6, wall[1] * 0.6, wall[2] * 0.58), wn.outputs['Fac'])
    base = mixc(N, L, glass_c, wallc, is_wall)
    # soot from fires / blasts (point colour attribute)
    soot = N.new('ShaderNodeAttribute')
    soot.attribute_name = 'Soot'
    sootf = N.new('ShaderNodeSeparateColor')
    L.new(soot.outputs['Color'], sootf.inputs[0])
    sn = N.new('ShaderNodeTexNoise')
    sn.inputs['Scale'].default_value = 0.5
    sn.inputs['Detail'].default_value = 6
    L.new(geo.outputs['Position'], sn.inputs['Vector'])
    sootm = math_op(N, L, 'MULTIPLY', sootf.outputs['Red'], rng_map(N, L, sn.outputs['Fac'], 0.3, 0.6, 0.55, 1.0))
    base = mixc(N, L, base, (0.012, 0.011, 0.01), math_op(N, L, 'MINIMUM', sootm, 1.0))
    c, moss = weathering(N, L, base, geo.outputs['Position'], sepn.outputs['Z'], sep.outputs['Z'])
    L.new(c, b.inputs['Base Color'])
    rough = mixc(N, L, (0.08, 0.08, 0.08), (0.85, 0.85, 0.85), math_op(N, L, 'MAXIMUM', is_wall, math_op(N, L, 'SUBTRACT', 1.0, hole)))
    L.new(rough, b.inputs['Roughness'])
    # depth: windows recessed via bump
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.6
    bump.inputs['Distance'].default_value = 0.25
    L.new(is_wall, bump.inputs['Height'])
    b2 = N.new('ShaderNodeBump')
    b2.inputs['Strength'].default_value = 0.35
    L.new(wn.outputs['Fac'], b2.inputs['Height'])
    L.new(bump.outputs['Normal'], b2.inputs['Normal'])
    L.new(b2.outputs['Normal'], b.inputs['Normal'])
    return m


def plain_mat(name, col, rough=0.85, moss=True, metal=0.0):
    m, N, L, b = node_mat(name)
    m['game'] = dict(kind='plain', col=list(col), rough=rough, metal=metal, moss=1.0 if moss else 0.0)
    geo = N.new('ShaderNodeNewGeometry')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Position'], sep.inputs[0])
    sepn = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Normal'], sepn.inputs[0])
    wn = N.new('ShaderNodeTexNoise')
    wn.inputs['Scale'].default_value = 0.8
    wn.inputs['Detail'].default_value = 8
    L.new(geo.outputs['Position'], wn.inputs['Vector'])
    base = mixc(N, L, col, (col[0] * 0.55, col[1] * 0.55, col[2] * 0.52), wn.outputs['Fac'])
    soot = N.new('ShaderNodeAttribute')
    soot.attribute_name = 'Soot'
    sootf = N.new('ShaderNodeSeparateColor')
    L.new(soot.outputs['Color'], sootf.inputs[0])
    base = mixc(N, L, base, (0.012, 0.011, 0.01), sootf.outputs['Red'])
    if moss:
        c, _ = weathering(N, L, base, geo.outputs['Position'], sepn.outputs['Z'], sep.outputs['Z'])
    else:
        c = base
    L.new(c, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.4
    L.new(wn.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


WALLS = [(0.42, 0.40, 0.37), (0.36, 0.33, 0.30), (0.46, 0.43, 0.38), (0.33, 0.34, 0.35), (0.40, 0.30, 0.25), (0.48, 0.47, 0.44)]
# facade styles: punched windows, ribbon windows, brick-ish small windows
FACADES = []
for i, w in enumerate(WALLS):
    style = i % 3
    if style == 0:
        FACADES.append(facade_mat('fac%d' % i, w, win_w=3.4, mortar=1.5, broken=rnd.uniform(0.35, 0.6)))
    elif style == 1:
        FACADES.append(facade_mat('fac%d' % i, w, win_w=40.0, mortar=1.3, broken=rnd.uniform(0.3, 0.5)))
    else:
        FACADES.append(facade_mat('fac%d' % i, w, win_w=2.4, mortar=1.1, broken=rnd.uniform(0.4, 0.65)))
TOWER_FAC = [facade_mat('tfac0', WALLS[3], glass=(0.08, 0.10, 0.11), win_w=1.6, mortar=0.18, broken=0.3),
             facade_mat('tfac1', WALLS[0], glass=(0.07, 0.09, 0.1), win_w=60.0, mortar=1.0, broken=0.35),
             facade_mat('tfac2', WALLS[2], glass=(0.07, 0.09, 0.1), win_w=2.0, mortar=0.7, broken=0.4)]
CONC = plain_mat('conc', (0.40, 0.39, 0.37))
CONC_D = plain_mat('concd', (0.26, 0.25, 0.24))
RUST = plain_mat('rust', (0.22, 0.09, 0.04), 0.7, metal=0.3)
PAINT = [plain_mat('car%d' % i, c, 0.5, metal=0.2) for i, c in enumerate([(0.45, 0.05, 0.04), (0.08, 0.15, 0.3), (0.6, 0.6, 0.58), (0.1, 0.1, 0.1), (0.55, 0.45, 0.1), (0.2, 0.3, 0.22)])]
BUSP = plain_mat('bus', (0.6, 0.48, 0.1), 0.5, metal=0.2)
GLASSD = plain_mat('glassd', (0.02, 0.02, 0.02), 0.1, moss=False)
GREEN = plain_mat('green', (0.06, 0.10, 0.03), 0.9, moss=False)
DMETAL = plain_mat('dmetal', (0.07, 0.065, 0.06), 0.6, metal=0.4)
REBAR = plain_mat('rebar', (0.15, 0.07, 0.04), 0.6, moss=False, metal=0.5)
CARP = [plain_mat('carp%d' % i, c, 0.45, metal=0.25) for i, c in enumerate([
    (0.45, 0.05, 0.04), (0.08, 0.15, 0.3), (0.62, 0.62, 0.6), (0.08, 0.08, 0.085), (0.6, 0.48, 0.08),
    (0.2, 0.3, 0.22), (0.75, 0.74, 0.7), (0.32, 0.33, 0.35), (0.28, 0.06, 0.07), (0.15, 0.2, 0.32)])]
LIGHTW = plain_mat('lightw', (0.75, 0.74, 0.68), 0.15, moss=False)
LIGHTR = plain_mat('lightr', (0.45, 0.04, 0.03), 0.2, moss=False)
LIGHTO = plain_mat('lighto', (0.7, 0.35, 0.05), 0.2, moss=False)
PLAST = plain_mat('plast', (0.045, 0.045, 0.045), 0.7, moss=True)
PLATE = plain_mat('plate', (0.7, 0.7, 0.66), 0.4, moss=False)

BRICK = plain_mat('brick', (0.33, 0.16, 0.11), 0.85)
LEAFS = [plain_mat('leaf%d' % i, c, 0.9, moss=False) for i, c in enumerate([(0.05, 0.09, 0.025), (0.08, 0.11, 0.03), (0.04, 0.06, 0.03), (0.14, 0.11, 0.05)])]


# =========================================================== meshes
def mesh_obj(name, verts, faces, uvs=None, mats=None, mat_ids=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if uvs is not None:
        ul = me.uv_layers.new(name='UVm')
        k = 0
        for poly in me.polygons:
            for li in poly.loop_indices:
                ul.data[li].uv = uvs[poly.index][li - poly.loop_start]
    for m in (mats or []):
        me.materials.append(m)
    if mat_ids is not None:
        me.polygons.foreach_set('material_index', mat_ids)
    me.polygons.foreach_set('use_smooth', [smooth] * len(me.polygons))
    return link(bpy.data.objects.new(name, me))


def walls_mesh(name, x, z, w, d, h, base, cell, top=True, mat=None, keep=None):
    """Box walls as quad grids (cell metres), UVs in metres along each wall (windows line up)."""
    verts, faces, uvs = [], [], []
    hw, hd = w / 2, d / 2
    corners = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
    u0 = 0.0
    nz = max(1, int(round(h / cell)))
    for k in range(4):
        (ax, az), (bx, bz) = corners[k], corners[(k + 1) % 4]
        L = math.hypot(bx - ax, bz - az)
        nu = max(1, int(round(L / cell)))
        start = len(verts)
        for j in range(nz + 1):
            for i in range(nu + 1):
                t = i / nu
                verts.append((x + ax + (bx - ax) * t, z + az + (bz - az) * t, base + h * j / nz))
        for j in range(nz):
            for i in range(nu):
                a = start + j * (nu + 1) + i
                if keep is not None:
                    t = (i + 0.5) / nu
                    if not keep(x + ax + (bx - ax) * t, z + az + (bz - az) * t, base + h * (j + 0.5) / nz):
                        continue
                faces.append((a, a + 1, a + nu + 2, a + nu + 1))
                uvs.append([(u0 + L * i / nu, h * j / nz + 1.2), (u0 + L * (i + 1) / nu, h * j / nz + 1.2),
                            (u0 + L * (i + 1) / nu, h * (j + 1) / nz + 1.2), (u0 + L * i / nu, h * (j + 1) / nz + 1.2)])
        u0 += L
    if top:
        s = len(verts)
        for (cx, cz) in corners:
            verts.append((x + cx, z + cz, base + h))
        faces.append((s, s + 1, s + 2, s + 3))
        uvs.append([(0, 0), (1, 0), (1, 1), (0, 1)])
    return mesh_obj(name, verts, faces, uvs, [mat])


# All small pieces go into one big mesh per material (thousands of separate objects
# made through bpy.ops are far too slow).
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
    from mathutils import Euler
    R = np.array(Euler(rot).to_matrix())
    return lambda v: (v * np.asarray(size, np.float32)) @ R.T + np.asarray(loc, np.float32)


def cube(name, loc, size, mat, rot=(0, 0, 0)):
    bput(mat, _xf(loc, rot, size)(_CUBE_V), _CUBE_F)


def cube_mesh(loc, size):
    return _xf(loc, (0, 0, 0), size)(_CUBE_V), _CUBE_F


def cyl(mat, p, q, r, sides=8):
    p, q = np.asarray(p, np.float32), np.asarray(q, np.float32)
    d = q - p
    L = np.linalg.norm(d)
    z = d / max(L, 1e-6)
    up = np.array([0, 0, 1.0]) if abs(z[2]) < 0.9 else np.array([1.0, 0, 0])
    x = np.cross(z, up); x /= np.linalg.norm(x)
    y = np.cross(z, x)
    a = np.arange(sides) * 2 * np.pi / sides
    ring = np.cos(a)[:, None] * x + np.sin(a)[:, None] * y
    v = np.concatenate([p + ring * r, q + ring * r])
    f = [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]
    f += [tuple(range(sides))[::-1], tuple(range(sides, 2 * sides))]
    bput(mat, v, f)


_ICO = {}


def blob(mat, centre, radii, seed, sub=2, amp=0.4):
    if sub not in _ICO:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
        _ICO[sub] = (np.array([v.co[:] for v in bm.verts], np.float32), [tuple(v.index for v in f.verts) for f in bm.faces])
        bm.free()
    V, Fc = _ICO[sub]
    off = np.array([seed * 3.1, seed * 1.7, seed * 2.3])
    k = np.array([1 + amp * noise.noise(Vector(v * 1.8 + off)) + amp * 0.5 * noise.noise(Vector(v * 4.3 + off)) for v in V], np.float32)
    bput(mat, V * np.asarray(radii, np.float32) * k[:, None] + np.asarray(centre, np.float32), Fc)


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
        me.materials.append(b['mat'])
        link(bpy.data.objects.new('batch_' + name, me))
    BATCH.clear()


def apply_all(o):
    bpy.context.view_layer.objects.active = o
    for o2 in bpy.context.selected_objects:
        o2.select_set(False)
    o.select_set(True)
    for md in list(o.modifiers):
        bpy.ops.object.modifier_apply(modifier=md.name)


def boolean_cut(target, cutter):
    md = target.modifiers.new('cut', 'BOOLEAN')
    md.operation = 'DIFFERENCE'
    md.solver = 'EXACT'
    md.object = cutter
    apply_all(target)
    bpy.data.objects.remove(cutter, do_unlink=True)


def noisy_blob(name, centre, radii, seed, sub=3, amp=0.35):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    for v in bm.verts:
        k = 1 + amp * noise.noise(v.co * 1.8 + off) + amp * 0.5 * noise.noise(v.co * 4.3 + off)
        v.co = Vector((v.co.x * radii[0], v.co.y * radii[1], v.co.z * radii[2])) * k
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = link(bpy.data.objects.new(name, me))
    o.location = centre
    return o


def set_soot(o, sources):
    """Point colour attribute: soot plumes rising from blast holes / fires."""
    me = o.data
    n = len(me.vertices)
    co = np.zeros(n * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3) @ np.array(o.matrix_world)[:3, :3].T + np.array(o.matrix_world)[:3, 3]
    s = np.zeros(n, np.float32)
    for (cx, cy, cz, r) in sources:
        dxy = np.hypot(co[:, 0] - cx, co[:, 1] - cy)
        dz = co[:, 2] - cz
        width = r * (1.1 + np.clip(dz, 0, None) / (r * 2.5))       # plume widens as it rises
        vert = np.where(dz > 0, np.exp(-dz / (r * 3.0)), np.exp(dz / (r * 0.6)))
        s = np.maximum(s, np.exp(-(dxy / width) ** 2) * vert * 1.4)
    at = me.color_attributes.new('Soot', 'FLOAT_COLOR', 'POINT')
    rgba = np.stack([np.clip(s, 0, 1)] * 3 + [np.ones(n, np.float32)], 1).astype(np.float32)
    at.data.foreach_set('color', rgba.ravel())


def chunk(mat, loc, size, rot, seed):
    """Broken concrete lump: a box with every corner pushed around."""
    rr = random.Random(seed)
    v = _CUBE_V * (1 + np.array([[rr.uniform(-0.3, 0.3) for _ in range(3)] for _ in range(8)], np.float32))
    bput(mat, _xf(loc, rot, size)(v), _CUBE_F)


def rubble_pile(name, x, z, base, r, h, seed, mat=None, spill=True):
    """Collapsed-building debris: low lumpy core, angular chunks resting on its surface,
    broken floor slabs leaning at angles with rebar sticking out of their edges."""
    rr = random.Random(seed)
    core_z = base - h * 0.35
    blob(mat or CONC_D, (x, z, core_z), (r, r * 0.85, h * 0.95), seed, sub=3, amp=0.22)

    def surf(px, pz):
        q = ((px - x) / r) ** 2 + ((pz - z) / (r * 0.85)) ** 2
        return core_z + h * 0.95 * math.sqrt(max(0.0, 1 - q))
    floor = base
    for k in range(min(260, int(r * r * 0.45) + 12)):
        a = rr.uniform(0, 6.28)
        d = r * math.sqrt(rr.random()) * (1.15 if spill else 0.95)
        px, pz = x + math.cos(a) * d, z + math.sin(a) * d * 0.85
        s_ = rr.uniform(0.5, 1.8) * (2.0 if rr.random() < 0.12 else 1.0)
        size = (s_ * rr.uniform(0.9, 1.8), s_ * rr.uniform(0.7, 1.3), s_ * rr.uniform(0.35, 0.8))
        zc = max(surf(px, pz), floor) + size[2] * 0.15
        m_ = CONC if rr.random() < 0.6 else (CONC_D if rr.random() < 0.7 else BRICK)
        chunk(m_, (px, pz, zc), size, (rr.uniform(-0.5, 0.5), rr.uniform(-0.5, 0.5), rr.uniform(0, 6.28)), seed * 1000 + k)
    for k in range(int(r / 3) + 2):
        a = rr.uniform(0, 6.28)
        d = r * rr.uniform(0.1, 0.75)
        px, pz = x + math.cos(a) * d, z + math.sin(a) * d * 0.85
        sx, sy = rr.uniform(4, 8), rr.uniform(3, 6)
        tilt = rr.uniform(0.25, 0.8) * rr.choice([-1, 1])
        yaw = rr.uniform(0, 6.28)
        zc = max(surf(px, pz), floor) + math.sin(abs(tilt)) * sy * 0.3
        rot = (tilt, rr.uniform(-0.2, 0.2), yaw)
        cube(name + 's', (px, pz, zc), (sx, sy, 0.35), CONC, rot=rot)
        # rebar out of the slab's broken edge
        from mathutils import Euler
        R = Euler(rot).to_matrix()
        for q in range(rr.randint(3, 7)):
            sgn = rr.choice([-1, 1])
            e = R @ Vector((rr.uniform(-sx / 2, sx / 2), sy / 2 * sgn, 0)) + Vector((px, pz, zc))
            ln = rr.uniform(0.8, 2.5)
            mid = e + (R @ Vector((0, sgn, 0))) * ln * 0.6
            end = mid + Vector((rr.uniform(-0.6, 0.6), rr.uniform(-0.6, 0.6), rr.uniform(-0.8, 0.4)))
            cyl(REBAR, e, mid, 0.05, 4)
            cyl(REBAR, mid, end, 0.05, 4)
    # moss and weeds in the cracks of older piles
    for k in range(int(r / 2) + 2):
        a = rr.uniform(0, 6.28)
        d = r * rr.uniform(0, 0.8)
        px, pz = x + math.cos(a) * d, z + math.sin(a) * d * 0.85
        shrub(px, pz, max(surf(px, pz), floor), rr.random() * 1e4, scale=rr.uniform(0.4, 0.9))


LEAF = None


def shrub(x, z, g0, seed, scale=1.0):
    """Bush made of several lumpy clumps in mixed greens and dead browns."""
    rr = random.Random(seed)
    for q in range(rr.randint(4, 8)):
        rad = rr.uniform(0.35, 1.0) * scale
        m_ = LEAFS[rr.randrange(len(LEAFS))]
        blob(m_, (x + rr.uniform(-1.4, 1.4) * scale, z + rr.uniform(-1.4, 1.4) * scale, g0 + rad * 0.6 + rr.uniform(0, 1.2) * scale),
             (rad * rr.uniform(0.8, 1.4), rad * rr.uniform(0.8, 1.4), rad), rr.random() * 1e4, sub=2, amp=0.45)


def rooftop(x, z, w, d, top, seed):
    rr = random.Random(seed)
    # parapet
    for (cx, cz, sx, sz) in ((x, z - d / 2 + 0.3, w, 0.6), (x, z + d / 2 - 0.3, w, 0.6), (x - w / 2 + 0.3, z, 0.6, d), (x + w / 2 - 0.3, z, 0.6, d)):
        cube('par', (cx, cz, top + 0.6), (sx, sz, 1.2), CONC)
    for k in range(rr.randint(1, 4)):
        cube('ac', (x + rr.uniform(-w / 3, w / 3), z + rr.uniform(-d / 3, d / 3), top + 1.2), (rr.uniform(2, 5), rr.uniform(2, 4), 2.4), RUST)
    if rr.random() < 0.5:
        cyl(RUST, (x + w / 4, z - d / 4, top + 3), (x + w / 4, z - d / 4, top + 7), 2.2, 16)
        for sx in (-1.5, 1.5):
            for sz in (-1.5, 1.5):
                cube('leg', (x + w / 4 + sx, z - d / 4 + sz, top + 1.5), (0.25, 0.25, 3), RUST)
    # stair / lift penthouse with a door, vents, aerials, satellite dishes, skylights, pipe runs
    px_, pz_ = x + rr.uniform(-w / 4, w / 4), z + rr.uniform(-d / 4, d / 4)
    pw, pd = min(6.0, w * 0.3), min(4.5, d * 0.3)
    cube('pent', (px_, pz_, top + 1.9), (pw, pd, 3.8), CONC_D)
    cube('pentroof', (px_, pz_, top + 3.85), (pw + 0.3, pd + 0.3, 0.15), CONC)
    cube('door', (px_ + pw / 2 + 0.02, pz_, top + 1.1), (0.05, 1.0, 2.1), RUST)
    for k in range(rr.randint(2, 6)):
        vx, vz = x + rr.uniform(-w / 2.4, w / 2.4), z + rr.uniform(-d / 2.4, d / 2.4)
        cyl(DMETAL, (vx, vz, top), (vx, vz, top + rr.uniform(0.6, 1.4)), rr.uniform(0.15, 0.35), 8)
    for k in range(rr.randint(0, 3)):
        ax_, az_ = x + rr.uniform(-w / 2.5, w / 2.5), z + rr.uniform(-d / 2.5, d / 2.5)
        hh = rr.uniform(3, 9)
        lean = (rr.uniform(-0.6, 0.6), rr.uniform(-0.6, 0.6)) if rr.random() < 0.3 else (0, 0)
        cyl(DMETAL, (ax_, az_, top), (ax_ + lean[0], az_ + lean[1], top + hh), 0.05, 4)
        for q in range(rr.randint(2, 4)):
            zz = top + hh * rr.uniform(0.5, 0.95)
            cyl(DMETAL, (ax_ - 0.8, az_, zz), (ax_ + 0.8, az_, zz), 0.025, 3)
    for k in range(rr.randint(0, 3)):
        dx_, dz_ = x + rr.uniform(-w / 2.5, w / 2.5), z + rr.uniform(-d / 2.5, d / 2.5)
        cyl(DMETAL, (dx_, dz_, top), (dx_, dz_, top + 1.0), 0.06, 4)
        a_ = rr.uniform(0, 6.28)
        c_ = Vector((dx_ + 0.2 * math.cos(a_), dz_ + 0.2 * math.sin(a_), top + 1.25))
        n_ = Vector((math.cos(a_), math.sin(a_), 0.6)).normalized()
        cyl(CONC if rr.random() < 0.7 else DMETAL, c_, c_ + n_ * 0.12, rr.uniform(0.45, 0.9), 12)
    if w > 20 and d > 20 and rr.random() < 0.5:
        for k in range(rr.randint(2, 4)):
            cube('sky', (x + rr.uniform(-w / 3, w / 3), z + rr.uniform(-d / 3, d / 3), top + 0.35), (2.4, 1.6, 0.7), GLASSD, rot=(0, 0, rr.choice([0, math.pi / 2])))
    if rr.random() < 0.6:
        y0 = top + 0.5
        p0 = (x - w / 2 + 1.5, z + rr.uniform(-d / 3, d / 3), y0)
        p1 = (x + w / 2 - 1.5, p0[1], y0)
        cyl(RUST, p0, p1, 0.18, 6)
        for q in range(int(w / 4)):
            cube('pipesup', (p0[0] + q * 4 + 1, p0[1], top + 0.2), (0.3, 0.6, 0.4), DMETAL)
    if rr.random() < 0.6:   # overgrown roof
        for k in range(rr.randint(3, 8)):
            shrub(x + rr.uniform(-w / 2.5, w / 2.5), z + rr.uniform(-d / 2.5, d / 2.5), top, rr.random() * 1e4, rr.uniform(0.6, 1.3))


# =========================================================== terrain + water
t0 = time.time()
xs, X, Z, H = F.grid(2.0, F.HALF + 160)
n = len(xs)
co = np.stack([X.ravel(), Z.ravel(), H.ravel()], 1).astype(np.float32)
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
g = link(bpy.data.objects.new('ground', me))


def asphalt_mat():
    m, N, L, b = node_mat('asphalt')
    tc = N.new('ShaderNodeTexCoord')
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1 / 6, 1 / 6, 1 / 6)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    t = N.new('ShaderNodeTexImage')
    t.image = bpy.data.images.load(os.path.join(TEX, 'terrain_asphalt_albedo.jpg'))
    L.new(mp.outputs['Vector'], t.inputs['Vector'])
    # cracks: voronoi edges, moss and water in them
    vor = N.new('ShaderNodeTexVoronoi')
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs['Scale'].default_value = 0.12
    L.new(tc.outputs['Object'], vor.inputs['Vector'])
    crack = rng_map(N, L, vor.outputs['Distance'], 0.04, 0.0)
    geo = N.new('ShaderNodeNewGeometry')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Position'], sep.inputs[0])
    c = mixc(N, L, t.outputs['Color'], (0.04, 0.06, 0.02), crack)
    # puddles: low noise areas are wet and mirror-like
    pn = N.new('ShaderNodeTexNoise')
    pn.inputs['Scale'].default_value = 0.025
    pn.inputs['Detail'].default_value = 4
    L.new(tc.outputs['Object'], pn.inputs['Vector'])
    puddle = rng_map(N, L, pn.outputs['Fac'], 0.42, 0.38)
    c = mixc(N, L, c, (0.02, 0.02, 0.02), math_op(N, L, 'MULTIPLY', puddle, 0.6))
    sepn = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Normal'], sepn.inputs[0])
    c, _ = weathering(N, L, c, geo.outputs['Position'], sepn.outputs['Z'], sep.outputs['Z'], wet_line=False)
    L.new(c, b.inputs['Base Color'])
    r = mixc(N, L, (0.75, 0.75, 0.75), (0.03, 0.03, 0.03), puddle)
    L.new(r, b.inputs['Roughness'])
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.5
    L.new(crack, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


g.data.materials.append(asphalt_mat())

# water: murky, rain-pocked, with scum and floating litter near walls
bpy.ops.mesh.primitive_plane_add(size=2 * F.HALF + 320, location=(0, 0, F.WATER))
w = bpy.context.object
m, N, L, b = node_mat('water')
tc = N.new('ShaderNodeTexCoord')
sc_n = N.new('ShaderNodeTexNoise')
sc_n.inputs['Scale'].default_value = 0.09
sc_n.inputs['Detail'].default_value = 12
sc_n.inputs['Roughness'].default_value = 0.68
L.new(tc.outputs['Object'], sc_n.inputs['Vector'])
scum = rng_map(N, L, sc_n.outputs['Fac'], 0.6, 0.7)
c = mixc(N, L, (0.022, 0.030, 0.022), (0.035, 0.05, 0.018), scum)
L.new(c, b.inputs['Base Color'])
L.new(rng_map(N, L, scum, 0.0, 1.0, 0.04, 0.6), b.inputs['Roughness'])
rip = N.new('ShaderNodeTexVoronoi')
rip.inputs['Scale'].default_value = 1.6
L.new(tc.outputs['Object'], rip.inputs['Vector'])
wv = N.new('ShaderNodeTexNoise')
wv.inputs['Scale'].default_value = 0.4
L.new(tc.outputs['Object'], wv.inputs['Vector'])
bump = N.new('ShaderNodeBump')
bump.inputs['Strength'].default_value = 0.06
L.new(math_op(N, L, 'ADD', rip.outputs['Distance'], wv.outputs['Fac']), bump.inputs['Height'])
L.new(bump.outputs['Normal'], b.inputs['Normal'])
w.data.materials.append(m)
print('ground+water', round(time.time() - t0, 1), flush=True)

# =========================================================== buildings
t0 = time.time()
blds = F.buildings()
# damage plan: storm/flood collapses and explosion damage, chosen deterministically
dr = random.Random(5)
for bd in blds:
    bd.damage = 'none'
    if bd.kind in ('rubble', 'low'):
        continue
    r = dr.random()
    if r < 0.10:
        bd.damage = 'collapse'
    elif r < 0.22:
        bd.damage = 'blast'
# make sure the hero spots have one of each
for bd in blds:
    if abs(bd.x - (-60)) < 40 and -260 < bd.z < -150 and bd.kind != 'rubble':
        bd.damage = 'blast'
    if abs(bd.x - 60) < 50 and -330 < bd.z < -230 and bd.kind != 'rubble':
        bd.damage = 'collapse'

cnt = {'none': 0, 'blast': 0, 'collapse': 0, 'rubble': 0}
HOLES = []
COLLAPSES = []
for k, bd in enumerate(blds):
    base = F.STREET - 1 if abs(bd.z) < F.TERRACE_EDGE - 30 else gh(bd.x, bd.z) - 0.5
    if bd.kind == 'rubble':
        rubble_pile('rub%d' % k, bd.x, bd.z, base, min(bd.w, bd.d) * 0.55, bd.h, k)
        # stumps of walls still standing
        for q in range(3):
            cube('stump', (bd.x + dr.uniform(-bd.w / 3, bd.w / 3), bd.z + dr.uniform(-bd.d / 3, bd.d / 3), base + 4),
                 (dr.uniform(4, 12), 0.5, dr.uniform(5, 12)), CONC, rot=(dr.uniform(-0.2, 0.2), 0, dr.uniform(0, 3.14)))
        cnt['rubble'] += 1
        continue
    tower = bd.kind in ('tower', 'leaning')
    mat = TOWER_FAC[k % len(TOWER_FAC)] if tower else FACADES[k % len(FACADES)]
    h = bd.h + (base - F.STREET)
    dmg = bd.damage if not FAST else 'none'
    cell = 3.0 if dmg != 'none' else 1000.0
    o = walls_mesh('b%d' % k, bd.x, bd.z, bd.w, bd.d, bd.h + 1, base, cell, top=(dmg == 'none'), mat=mat)
    if dmg == 'none':
        rooftop(bd.x, bd.z, bd.w, bd.d, base + bd.h + 1, k)
    else:
        bpy.data.objects.remove(o, do_unlink=True)
        sources = []
        cuts = []          # ellipsoids removed: (cx, cy, cz, rx, ry, rz, seed)
        cut_fn = None
        if dmg == 'collapse':
            # top torn off along a jagged slanted line, one corner fallen away, floors hanging
            cut_h = base + bd.h * dr.uniform(0.45, 0.75)
            tilt_x, tilt_y = dr.uniform(-0.35, 0.35), dr.uniform(-0.35, 0.35)
            seed = k * 1.37

            def cut_fn(px, py, pz, cut_h=cut_h, tx=tilt_x, ty=tilt_y, seed=seed, bx=bd.x, bz=bd.z):
                hc = cut_h + (px - bx) * tx + (py - bz) * ty + 6 * noise.noise(Vector((px * 0.06 + seed, py * 0.06, seed))) + 2.5 * noise.noise(Vector((px * 0.3, py * 0.3, seed + 4)))
                return pz < hc
            cx = bd.x + bd.w / 2 * dr.choice([-1, 1])
            cz = bd.z + bd.d / 2 * dr.choice([-1, 1])
            COLLAPSES.append((k, cx, cz, cut_h, bd))
            cuts.append((cx, cz, cut_h - 8, bd.w * 0.5, bd.d * 0.5, bd.h * 0.35, k))
            rubble_pile('pile%d' % k, cx + (cx - bd.x) * 0.4, cz + (cz - bd.z) * 0.4, base, max(bd.w, bd.d) * 0.55, max(6, bd.h * 0.15), k)
        else:
            for q in range(dr.randint(1, 3)):
                side = dr.randint(0, 3)
                hz = base + dr.uniform(8, min(bd.h - 8, 32))
                r = dr.uniform(7.5, 12.5)
                if side < 2:
                    hx = bd.x + dr.uniform(-bd.w / 2.5, bd.w / 2.5)
                    hzz = bd.z + (bd.d / 2 if side == 0 else -bd.d / 2)
                else:
                    hx = bd.x + (bd.w / 2 if side == 2 else -bd.w / 2)
                    hzz = bd.z + dr.uniform(-bd.d / 2.5, bd.d / 2.5)
                cuts.append((hx, hzz, hz, r, r, r * 0.85, k * 7 + q))
                sources.append((hx, hzz, hz, r))
                nrm = (0, 1) if side == 0 else (0, -1) if side == 1 else (1, 0) if side == 2 else (-1, 0)
                HOLES.append((k, hx, hzz, hz, nrm))
                rubble_pile('deb%d_%d' % (k, q), hx + (hx - bd.x) * 0.15, hzz + (hzz - bd.z) * 0.15, base, r * 1.2, r * 0.5, k * 5 + q)
            rooftop(bd.x, bd.z, bd.w, bd.d, base + bd.h + 1, k)

        def keep(px, py, pz, cuts=cuts, cut_fn=cut_fn):
            if cut_fn is not None and not cut_fn(px, py, pz):
                return False
            for (cx_, cy_, cz_, rx, ry, rz, sd) in cuts:
                dd = ((px - cx_) / rx) ** 2 + ((py - cy_) / ry) ** 2 + ((pz - cz_) / rz) ** 2
                if dd * (1 + 0.35 * noise.noise(Vector((px * 0.25 + sd, py * 0.25, pz * 0.25)))) < 1.0:
                    return False
            return True
        o = walls_mesh('b%d' % k, bd.x, bd.z, bd.w, bd.d, bd.h + 1, base, 1.5, top=False, mat=mat, keep=keep)
        sol = o.modifiers.new('sol', 'SOLIDIFY')
        sol.thickness = 0.5
        sol.offset = -1
        sol.material_offset_rim = 1
        o.data.materials.append(CONC)
        apply_all(o)
        # floor slabs (and the roof for blast damage) as grids with the same cuts
        verts, faces = [], []
        levels = list(np.arange(base + FLOOR_H, base + bd.h, FLOOR_H)) + ([base + bd.h + 0.8] if dmg == 'blast' else [])
        cell = 1.5
        nx_, nz_ = max(1, int(bd.w / cell)), max(1, int(bd.d / cell))
        for fz in levels:
            st = len(verts)
            for j in range(nz_ + 1):
                for i in range(nx_ + 1):
                    verts.append((bd.x - bd.w / 2 + 0.6 + (bd.w - 1.2) * i / nx_, bd.z - bd.d / 2 + 0.6 + (bd.d - 1.2) * j / nz_, fz))
            for j in range(nz_):
                for i in range(nx_):
                    a_ = st + j * (nx_ + 1) + i
                    c_ = verts[a_]
                    if keep(c_[0] + bd.w / nx_ / 2, c_[1] + bd.d / nz_ / 2, fz):
                        faces.append((a_, a_ + 1, a_ + nx_ + 2, a_ + nx_ + 1))
        if dmg == 'collapse' and bd.lean == (0.0, 0.0):
            # fallen debris lying on the exposed floors
            for q in range(int(bd.w * bd.d / 18)):
                px, py = bd.x + dr.uniform(-bd.w / 2 + 1, bd.w / 2 - 1), bd.z + dr.uniform(-bd.d / 2 + 1, bd.d / 2 - 1)
                ok = [fz for fz in levels if keep(px, py, fz)]
                if not ok or ok[-1] < F.WATER:
                    continue
                s_ = dr.uniform(0.4, 1.4)
                chunk(CONC if dr.random() < 0.6 else CONC_D, (px, py, ok[-1] + 0.2 + s_ * 0.2), (s_ * 1.5, s_, s_ * 0.5),
                      (dr.uniform(-0.4, 0.4), dr.uniform(-0.4, 0.4), dr.uniform(0, 6.28)), k * 977 + q)
                if dr.random() < 0.08:
                    shrub(px, py, ok[-1] + 0.2, dr.random() * 1e4, 0.5)
        if faces:
            so = mesh_obj('slabs%d' % k, verts, faces, None, [CONC])
            sm = so.modifiers.new('sol', 'SOLIDIFY')
            sm.thickness = 0.4
            apply_all(so)
            if bd.lean != (0.0, 0.0):
                so.data.transform(Matrix.Translation((bd.x, bd.z, base)) @ Matrix.Rotation(math.radians(bd.lean[0]), 4, 'X') @
                                  Matrix.Rotation(math.radians(bd.lean[1]), 4, 'Y') @ Matrix.Translation((-bd.x, -bd.z, -base)))
        set_soot(o, sources)
    if bd.lean != (0.0, 0.0):
        o.data.transform(Matrix.Translation((bd.x, bd.z, base)) @ Matrix.Rotation(math.radians(bd.lean[0]), 4, 'X') @
                         Matrix.Rotation(math.radians(bd.lean[1]), 4, 'Y') @ Matrix.Translation((-bd.x, -bd.z, -base)))
    cnt[dmg] += 1
print('buildings', cnt, round(time.time() - t0, 1), 's', flush=True)

# facade relief on intact buildings: floor ledges, cornices, tower fins and crowns, plinths
fr2 = random.Random(808)
for k, bd in enumerate(blds):
    if bd.damage != 'none' or bd.kind == 'rubble' or bd.lean != (0.0, 0.0):
        continue
    base = F.STREET - 1 if abs(bd.z) < F.TERRACE_EDGE - 30 else gh(bd.x, bd.z) - 0.5
    top = base + bd.h + 1
    hw, hd = bd.w / 2, bd.d / 2
    tower = bd.kind in ('tower', 'leaning')
    style = fr2.random()

    def ring(zc, out, hgt, mat):
        cube('lg', (bd.x, bd.z - hd - out / 2, zc), (bd.w + 2 * out, out, hgt), mat)
        cube('lg', (bd.x, bd.z + hd + out / 2, zc), (bd.w + 2 * out, out, hgt), mat)
        cube('lg', (bd.x - hw - out / 2, bd.z, zc), (out, bd.d, hgt), mat)
        cube('lg', (bd.x + hw + out / 2, bd.z, zc), (out, bd.d, hgt), mat)
    floors = np.arange(base - 1.2 + FLOOR_H, top - 1.0, FLOOR_H)
    if not tower:
        every = 1 if style < 0.45 else (2 if style < 0.7 else 0)
        if every:
            for q, zc in enumerate(floors):
                if q % every == 0 and zc > F.WATER - 0.5:
                    ring(zc, 0.3, 0.25, CONC)
        if fr2.random() < 0.6:                 # cornice and a heavier band above the ground floor
            ring(top - 0.4, 0.7, 0.8, CONC)
            ring(top - 1.1, 0.35, 0.25, CONC)
        if fr2.random() < 0.5 and floors.size > 1:
            ring(floors[1], 0.45, 0.6, CONC_D)
    else:
        # mechanical-floor bands every 10 floors, vertical fins on some, a crown on top
        for q, zc in enumerate(floors):
            if q % 10 == 9:
                ring(zc + 0.6, 0.25, 1.6, CONC_D)
        if style < 0.5:
            sp = 3.2 if style < 0.25 else 6.4
            for side in range(4):
                span = bd.w if side < 2 else bd.d
                for t in np.arange(-span / 2 + sp / 2, span / 2, sp):
                    if side < 2:
                        c_ = (bd.x + t, bd.z + (hd + 0.25) * (1 if side == 0 else -1))
                        sz_ = (0.18, 0.5)
                    else:
                        c_ = (bd.x + (hw + 0.25) * (1 if side == 2 else -1), bd.z + t)
                        sz_ = (0.5, 0.18)
                    cube('fin', (c_[0], c_[1], (max(base, F.WATER - 1) + top) / 2), (sz_[0], sz_[1], top - max(base, F.WATER - 1)), CONC)
        cw, cd_ = bd.w * fr2.uniform(0.55, 0.75), bd.d * fr2.uniform(0.55, 0.75)
        ch = fr2.uniform(5, 9)
        cube('crown', (bd.x, bd.z, top + ch / 2), (cw, cd_, ch), CONC_D)
        for q in range(int(cw / 1.2)):      # louvres on the plant screen
            cube('louv', (bd.x - cw / 2 + 0.6 + q * 1.2, bd.z - cd_ / 2 - 0.08, top + ch / 2), (0.12, 0.16, ch * 0.8), DMETAL)
        if fr2.random() < 0.7:
            mh = fr2.uniform(10, 25)
            cyl(DMETAL, (bd.x, bd.z, top + ch), (bd.x, bd.z, top + ch + mh), 0.35, 6)
            for q in range(4):
                zz = top + ch + mh * (0.3 + q * 0.18)
                cyl(DMETAL, (bd.x - 1.2, bd.z, zz), (bd.x + 1.2, bd.z, zz), 0.06, 4)
            cube('aw', (bd.x, bd.z, top + ch + mh + 0.2), (0.4, 0.4, 0.4), LIGHTR)
    # stained concrete plinth where the building meets the water
    if base < F.WATER:
        ring(F.WATER + 0.9, 0.2, 2.2, CONC_D)

# fallen tower lying across the river, broken in two, half sunk
f = F.FALLEN
dx, dz = f['x1'] - f['x0'], f['z1'] - f['z0']
Lf = math.hypot(dx, dz)
ang = math.atan2(dz, dx)
for part, (t0_, t1_, sink, roll) in enumerate(((0.0, 0.55, 7.0, 4.0), (0.57, 1.0, 9.0, -6.0))):
    cxp = f['x0'] + dx * (t0_ + t1_) / 2
    czp = f['z0'] + dz * (t0_ + t1_) / 2
    Lp = Lf * (t1_ - t0_)
    o = walls_mesh('fallen%d' % part, 0, 0, f['h'], f['w'], Lp, -Lp / 2, 1000.0, top=True, mat=TOWER_FAC[0])
    o.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Y'))
    o.data.transform(Matrix.Rotation(math.radians(roll), 4, 'X'))
    o.rotation_euler = (0, 0, ang)
    o.location = (cxp, czp, F.STREET + f['h'] / 2 - sink)
ux_, uz_ = dx / Lf, dz / Lf
fr = random.Random(91)
for t_end, sink, sgn in ((0.0, 7.0, -1), (0.55, 7.0, 1), (0.57, 9.0, -1), (1.0, 9.0, 1)):
    ex, ez = f['x0'] + dx * t_end, f['z0'] + dz * t_end
    zc0 = F.STREET + f['h'] / 2 - sink
    for q in range(7):   # floor plates and wall pieces sticking out unevenly from the broken end
        off = fr.uniform(0.3, 4.0) * sgn
        cube('fplate', (ex + ux_ * off, ez + uz_ * off, zc0 + fr.uniform(-f['h'] / 3, f['h'] / 3)),
             (0.4, f['w'] * fr.uniform(0.3, 0.9), f['h'] * fr.uniform(0.15, 0.5)), CONC,
             rot=(fr.uniform(-0.3, 0.3), fr.uniform(-0.25, 0.25), ang))
    for q in range(16):
        p0 = Vector((ex + fr.uniform(-6, 6), ez + fr.uniform(-6, 6), zc0 + fr.uniform(-f['h'] / 3, f['h'] / 2.5)))
        p1 = p0 + Vector((ux_ * sgn * fr.uniform(1, 3.5), uz_ * sgn * fr.uniform(1, 3.5), fr.uniform(-1.5, 1.0)))
        cyl(REBAR, p0, p1, 0.06, 4)
    rubble_pile('fend%d' % int(t_end * 100), ex + ux_ * sgn * 6, ez + uz_ * sgn * 6, -4.0 if abs(ez - float(F.river_z(ex))) < F.RIVER_W else F.STREET,
                14, 6, 700 + int(t_end * 100))
# the stump the tower broke off from: jagged walls, floors open to the sky
sx_, sz_ = f['x0'] - ux_ * 20, f['z0'] - uz_ * 20
def stump_keep(px, py, pz):
    return pz < F.STREET + 14 + 7 * noise.noise(Vector((px * 0.08, py * 0.08, 3.3))) + 2 * noise.noise(Vector((px * 0.4, py * 0.4, 1.1)))
so_ = walls_mesh('stump', sx_, sz_, 32, 32, 26, F.STREET - 1, 1.5, top=False, mat=TOWER_FAC[0], keep=stump_keep)
sm_ = so_.modifiers.new('sol', 'SOLIDIFY'); sm_.thickness = 0.5; sm_.offset = -1; sm_.material_offset_rim = 1
so_.data.materials.append(CONC)
for fz in np.arange(F.STREET - 1 + FLOOR_H, F.STREET + 20, FLOOR_H):
    for gx in np.arange(-14, 15, 4.0):
        for gz in np.arange(-14, 15, 4.0):
            if stump_keep(sx_ + gx, sz_ + gz, fz + 0.5) and fr.random() < 0.85:
                cube('sslab', (sx_ + gx, sz_ + gz, fz), (4.02, 4.02, 0.4), CONC)
rubble_pile('fallpile', sx_ + ux_ * 6, sz_ + uz_ * 6, F.STREET, 16, 7, 77)

# motorway: deck on piers, two spans down, crash barriers, wrecks
for z0, z1, broken in F.motorway_spans():
    pb = min(gh(F.MOTORWAY_X, z0), F.STREET)
    cube('pier', (F.MOTORWAY_X, z0, (pb + F.MOTORWAY_Y - 1.5) / 2), (7, 3.5, F.MOTORWAY_Y - 1.5 - pb), CONC)
    cube('cap', (F.MOTORWAY_X, z0, F.MOTORWAY_Y - 2.2), (31, 3, 1.6), CONC)
    if broken:
        tilt = 19 if z0 > 0 else -19
        cube('span', (F.MOTORWAY_X + 2, (z0 + z1) / 2, F.MOTORWAY_Y / 2 - 2), (30, z1 - z0 - 1, 1.6), CONC, rot=(math.radians(tilt), math.radians(4), 0))
        rubble_pile('mpile', F.MOTORWAY_X, (z0 + z1) / 2, F.STREET, 14, 5, int(z0))
        continue
    cube('deck', (F.MOTORWAY_X, (z0 + z1) / 2, F.MOTORWAY_Y - 0.75), (30, z1 - z0 - 0.2, 1.5), CONC)
    for sx in (-14.6, 14.6, 0):
        cube('bar', (F.MOTORWAY_X + sx, (z0 + z1) / 2, F.MOTORWAY_Y + 0.5), (0.6 if sx else 0.8, z1 - z0 - 0.2, 1.0), CONC)
    # lamp posts on the central reserve, some bent or down; expansion joint; drain gullies
    zm = (z0 + z1) / 2
    if int(z0) % 80 < 40:
        lean = 0.0 if (int(z0) // 40) % 3 else 25.0
        a_ = math.radians(lean)
        p0 = Vector((F.MOTORWAY_X, zm, F.MOTORWAY_Y + 1.0))
        p1 = p0 + Vector((math.sin(a_) * 10, 0, math.cos(a_) * 10))
        cyl(DMETAL, p0, p1, 0.14, 6)
        for sx in (-1, 1):
            q1 = p1 + Vector((sx * 2.4, 0, -0.2))
            cyl(DMETAL, p1, q1, 0.07, 4)
            cube('lamp', (q1.x, q1.y, q1.z - 0.1), (0.9, 0.35, 0.18), PLAST)
    cube('joint', (F.MOTORWAY_X, z0 + 0.15, F.MOTORWAY_Y + 0.01), (29, 0.25, 0.04), DMETAL)
    for sx in (-14.0, 14.0):
        cube('gully', (F.MOTORWAY_X + sx, zm, F.MOTORWAY_Y + 0.01), (0.5, 0.9, 0.04), PLAST)
    # guardrail posts and steel rail on the outer barriers
    for zz in np.arange(z0 + 2, z1, 4):
        for sx in (-13.9, 13.9):
            cube('gpost', (F.MOTORWAY_X + sx, zz, F.MOTORWAY_Y + 0.5), (0.15, 0.15, 1.0), DMETAL)
    for sx in (-13.85, 13.85):
        cube('grail', (F.MOTORWAY_X + sx, zm, F.MOTORWAY_Y + 0.85), (0.08, z1 - z0 - 0.2, 0.32), DMETAL)
# overhead sign gantries
GSIGN = plain_mat('gsign', (0.05, 0.22, 0.12), 0.5)
for zg in (-470.0, -235.0, 235.0, 470.0):
    for sx in (-15.2, 15.2):
        cyl(DMETAL, (F.MOTORWAY_X + sx, zg, F.MOTORWAY_Y), (F.MOTORWAY_X + sx, zg, F.MOTORWAY_Y + 7.5), 0.3, 8)
    for dz in (-0.6, 0.6):
        cyl(DMETAL, (F.MOTORWAY_X - 15.2, zg + dz, F.MOTORWAY_Y + 7.3), (F.MOTORWAY_X + 15.2, zg + dz, F.MOTORWAY_Y + 7.3), 0.12, 6)
    for k, (sx, w_) in enumerate(((-8.0, 9.0), (6.0, 7.0))):
        tilt_ = 0.0 if (zg > 0) == (k == 0) else 0.35
        cube('gs', (F.MOTORWAY_X + sx, zg - 0.7, F.MOTORWAY_Y + 6.2), (w_, 0.15, 3.0), GSIGN, rot=(tilt_, 0, 0))

# rail viaduct with a steel truss over the river
zr = float(F.river_z(F.RAIL_X))
for z0, z1 in F.rail_spans():
    if abs((z0 + z1) / 2 - zr) < 70:
        continue
    pb = min(gh(F.RAIL_X, z0), F.STREET)
    cube('rpier', (F.RAIL_X, z0, (pb + F.RAIL_Y - 1.2) / 2), (4, 3, F.RAIL_Y - 1.2 - pb), CONC)
    cube('rdeck', (F.RAIL_X, (z0 + z1) / 2, F.RAIL_Y - 0.6), (14, z1 - z0 - 0.2, 1.2), CONC)
cube('tdeck', (F.RAIL_X, zr, F.RAIL_Y - 0.6), (15, 140, 1.2), RUST)
for sx in (-7.5, 7.5):
    cube('chord', (F.RAIL_X + sx, zr, F.RAIL_Y + 11), (0.9, 140, 1.0), RUST)
    for k in range(15):
        zz = zr - 70 + k * 10
        for dirn in (1, -1):
            p = Vector((F.RAIL_X + sx, zz + (0 if dirn > 0 else 10), F.RAIL_Y))
            q = Vector((F.RAIL_X + sx, zz + (10 if dirn > 0 else 0), F.RAIL_Y + 11))
            cyl(RUST, p, q, 0.35, 4)
for k in range(15):
    cube('top', (F.RAIL_X, zr - 70 + k * 10, F.RAIL_Y + 11), (15, 0.5, 0.5), RUST)
# two tracks on sleepers, catenary masts, a stranded freight train
rr_ = random.Random(77)
zt = -F.HALF + 22
while zt < F.HALF - 22:
    for tx in (-3.2, 3.2):
        if rr_.random() < 0.93:      # some sleepers missing
            cube('slp', (F.RAIL_X + tx, zt, F.RAIL_Y + 0.12), (3.0, 0.35, 0.24), CONC, rot=(0, 0, rr_.uniform(-0.05, 0.05)))
    zt += 1.6
for tx in (-3.2, 3.2):
    for gx in (-0.75, 0.75):
        cube('rail', (F.RAIL_X + tx + gx, 0, F.RAIL_Y + 0.38), (0.16, 2 * F.HALF - 44, 0.28), RUST)
zt = -F.HALF + 30
while zt < F.HALF - 30:
    if abs(zt - zr) > 72:
        for sx in (-6.6, 6.6):
            cube('mast', (F.RAIL_X + sx, zt, F.RAIL_Y + 4), (0.4, 0.4, 8), RUST)
        cube('xarm', (F.RAIL_X, zt, F.RAIL_Y + 7.8), (13.6, 0.3, 0.3), RUST)
    zt += 45
for tx in (-3.2, 3.2):
    cube('wire', (F.RAIL_X + tx, 0, F.RAIL_Y + 7.2), (0.05, 2 * F.HALF - 60, 0.05), RUST)
for q in range(6):      # freight wagons, the last one derailed and tipped
    zw = -185 + q * 15.5
    tilt = (0, 0) if q < 5 else (0, 22)
    off = 0 if q < 5 else 1.6
    cube('wagon', (F.RAIL_X + 3.2 + off, zw, F.RAIL_Y + 2.6), (3.0, 14, 3.4), PAINT[(q * 3) % len(PAINT)],
         rot=(0, math.radians(tilt[1]), math.radians(0 if q < 5 else 4)))
    for bz in (-4.5, 4.5):
        cube('bogie', (F.RAIL_X + 3.2 + off, zw + bz, F.RAIL_Y + 0.8), (2.4, 3.0, 0.9), RUST)

# =========================================================== wrecks and debris
BURNT = plain_mat('burnt', (0.05, 0.045, 0.04), 0.8, metal=0.3)
TYRE = plain_mat('tyre', (0.03, 0.03, 0.03), 0.9, moss=False)


# side profiles (x forward, z up, metres): lower body to the waistline, and the glasshouse
CAR_TYPES = {
    'sedan': dict(L=4.6, W=1.8, r=0.32, wb=1.38, body=[(-2.3, 0.3), (2.25, 0.3), (2.32, 0.5), (2.28, 0.74), (1.15, 0.88), (-1.55, 0.92), (-2.3, 0.86), (-2.34, 0.55)],
                  glass=[(1.12, 0.88), (0.3, 1.38), (-0.85, 1.38), (-1.55, 0.92)]),
    'hatch': dict(L=4.0, W=1.74, r=0.3, wb=1.25, body=[(-2.0, 0.3), (1.95, 0.3), (2.02, 0.5), (1.98, 0.72), (1.0, 0.87), (-1.96, 0.9), (-2.03, 0.55)],
                  glass=[(0.97, 0.87), (0.25, 1.4), (-1.65, 1.42), (-1.96, 0.9)]),
    'suv': dict(L=4.7, W=1.9, r=0.38, wb=1.42, body=[(-2.35, 0.42), (2.3, 0.42), (2.37, 0.7), (2.33, 1.0), (1.3, 1.12), (-2.3, 1.14), (-2.37, 0.75)],
                glass=[(1.27, 1.12), (0.6, 1.72), (-2.0, 1.74), (-2.3, 1.14)]),
    'van': dict(L=5.0, W=1.95, r=0.34, wb=1.55, body=[(-2.5, 0.38), (2.45, 0.38), (2.52, 0.7), (2.46, 1.05), (1.86, 1.15), (1.24, 2.02), (-2.5, 2.08), (-2.54, 0.7)],
                glass=[(1.88, 1.14), (1.24, 2.0), (0.85, 2.0), (0.85, 1.14)]),
    'pickup': dict(L=5.3, W=1.92, r=0.38, wb=1.65, body=[(-2.65, 0.45), (2.6, 0.45), (2.67, 0.75), (2.6, 1.05), (1.5, 1.15), (-2.65, 1.17), (-2.7, 0.7)],
                   glass=[(1.48, 1.15), (0.85, 1.8), (-0.55, 1.82), (-0.6, 1.16)], bed=(-2.55, -0.7)),
}
CAR_MIX = ['sedan'] * 4 + ['hatch'] * 3 + ['suv'] * 2 + ['van', 'pickup']


def prof_solid(mat, prof, w, T, taper=0.0, ymin=None):
    """Extrude a side profile across the width (y), narrowing toward the top by taper."""
    zs = [p[1] for p in prof]
    z0, z1 = min(zs), max(zs)
    V = []
    for (x, z) in prof:
        f = 1 - taper * (z - z0) / max(z1 - z0, 1e-6)
        V.append((x, -w / 2 * f, z))
        V.append((x, w / 2 * f, z))
    n = len(prof)
    faces = [(2 * i, 2 * ((i + 1) % n), 2 * ((i + 1) % n) + 1, 2 * i + 1) for i in range(n)]
    faces.append(tuple(2 * i for i in range(n))[::-1])
    faces.append(tuple(2 * i + 1 for i in range(n)))
    bput(mat, T(np.array(V, np.float32)), faces)


def lcube(mat, T, c, s, rz=0.0):
    """Cube in the vehicle's local frame."""
    from mathutils import Euler
    R = np.array(Euler((0, 0, rz)).to_matrix(), np.float32)
    v = (_CUBE_V * np.asarray(s, np.float32)) @ R.T + np.asarray(c, np.float32)
    bput(mat, T(v), _CUBE_F)


def lcyl(mat, T, p, q, r, sides=10):
    v = T(np.array([p, q], np.float32))
    cyl(mat, v[0], v[1], r, sides)


def wheel(T, x, y, r, w, burnt, flat=False):
    side = 1 if y > 0 else -1
    zc = r * (0.8 if flat else 1.0)
    if burnt:
        lcyl(DMETAL, T, (x, y - side * w * 0.3, zc * 0.75), (x, y + side * w * 0.3, zc * 0.75), r * 0.62, 12)
        return
    lcyl(TYRE, T, (x, y - side * w / 2, zc), (x, y + side * w / 2, zc), r, 14)
    lcyl(DMETAL, T, (x, y + side * w / 2, zc), (x, y + side * (w / 2 + 0.02), zc), r * 0.6, 10)


def vehicle(x, z, base, rot, m, seed, tilt=(0, 0), burnt=False, kind=None):
    """Car with a real side profile: body, glasshouse, roof, pillars, bumpers, lights, mirrors,
    plates, wheels; some with open doors, smashed glass, flat tyres; burnt ones are bare shells."""
    rr = random.Random(seed)
    kind = kind or CAR_MIX[seed % len(CAR_MIX)]
    t = CAR_TYPES[kind]
    L_, W_, r = t['L'], t['W'], t['r']
    T = _xf((x, z, base), (math.radians(tilt[0]), math.radians(tilt[1]), rot), (1, 1, 1))
    body = BURNT if burnt else m
    prof_solid(body, t['body'], W_, T, taper=0.06)
    gl = t['glass']
    prof_solid(BURNT if burnt else GLASSD, gl, W_ * 0.9, T, taper=0.12)
    zr = max(p[1] for p in gl)
    xs_top = [p[0] for p in gl if p[1] > zr - 0.05]
    x0, x1 = min(xs_top), max(xs_top)
    lcube(body, T, ((x0 + x1) / 2, 0, zr + 0.025), (x1 - x0 + 0.06, W_ * 0.79 + 0.04, 0.05))
    # pillars: A at the windscreen, B in the middle, C at the back
    za = min(p[1] for p in gl)
    for px in ((x0 + x1) / 2,) if kind != 'van' else ():
        lcube(body, T, (px, 0, (za + zr) / 2), (0.14, W_ * 0.8 + 0.06, zr - za))
    gx_front = max(p[0] for p in gl)
    gx_back = min(p[0] for p in gl)
    # bumpers, grille, lights, plates
    fx = max(p[0] for p in t['body'])
    bx = min(p[0] for p in t['body'])
    zb = t['body'][0][1]
    lcube(PLAST, T, (fx + 0.04, 0, zb + 0.18), (0.16, W_ * 0.98, 0.24))
    lcube(PLAST, T, (bx - 0.04, 0, zb + 0.18), (0.16, W_ * 0.98, 0.24))
    if not burnt:
        lcube(PLAST, T, (fx + 0.02, 0, zb + 0.42), (0.06, W_ * 0.4, 0.16))
        for sy in (-1, 1):
            lcube(LIGHTW, T, (fx + 0.01, sy * W_ * 0.36, zb + 0.44), (0.06, W_ * 0.2, 0.12))
            lcube(LIGHTR, T, (bx - 0.01, sy * W_ * 0.38, zb + 0.5), (0.06, W_ * 0.14, 0.16))
            lcube(LIGHTO, T, (fx - 0.1, sy * W_ * 0.5, zb + 0.4), (0.12, 0.03, 0.06))
            lcube(body, T, (gx_front - 0.15, sy * (W_ * 0.47 + 0.08), za + 0.1), (0.18, 0.14, 0.12))
        lcube(PLATE, T, (fx + 0.13, 0, zb + 0.18), (0.02, 0.5, 0.12))
        lcube(PLATE, T, (bx - 0.13, 0, zb + 0.3), (0.02, 0.5, 0.12))
    # door seams and handles
    for dxs in (0.15, -0.95) if kind not in ('van',) else (0.9,):
        for sy in (-1, 1):
            lcube(PLAST, T, (dxs, sy * W_ * 0.5, (zb + za) / 2 + 0.05), (0.02, 0.01, za - zb - 0.1))
            lcube(DMETAL, T, (dxs - 0.2, sy * W_ * 0.505, za - 0.12), (0.16, 0.02, 0.04))
    if 'bed' in t:
        b0, b1 = t['bed']
        lcube(PLAST, T, ((b0 + b1) / 2, 0, max(p[1] for p in t['body']) - 0.02), (b1 - b0, W_ * 0.86, 0.04))
    # an open door hanging out
    if not burnt and rr.random() < 0.2:
        sy = rr.choice([-1, 1])
        hx = 0.95
        ang = rr.uniform(0.6, 1.1) * -sy
        lcube(body, T, (hx - 0.55 * math.cos(ang), sy * W_ * 0.5 - 0.55 * math.sin(ang), (zb + za) / 2 + 0.1), (1.1, 0.06, za - zb), rz=ang)
    wb = t['wb']
    for sx in (-wb, wb):
        for sy in (-1, 1):
            wheel(T, sx, sy * W_ * 0.43, r, 0.24, burnt, flat=(rr.random() < 0.15))
        # dark wheel arches
        for sy in (-1, 1):
            lcube(PLAST, T, (sx, sy * W_ * 0.5, zb + r * 0.9), (r * 2.4, 0.03, 0.08))


def truck(x, z, base, rot, seed, tilt=(0, 0)):
    """Box truck: cab with windscreen, cargo box, chassis, six wheels."""
    rr = random.Random(seed)
    T = _xf((x, z, base), (math.radians(tilt[0]), math.radians(tilt[1]), rot), (1, 1, 1))
    cabm = CARP[seed % len(CARP)]
    prof_solid(cabm, [(1.6, 0.6), (3.45, 0.6), (3.55, 0.9), (3.5, 1.35), (3.05, 1.45), (2.8, 2.45), (1.6, 2.5)], 2.3, T, 0.05)
    prof_solid(GLASSD, [(3.07, 1.44), (2.82, 2.38), (2.2, 2.4), (2.2, 1.44)], 2.32, T, 0.05)
    lcube(PLAST, T, (3.6, 0, 0.75), (0.2, 2.3, 0.3))
    for sy in (-1, 1):
        lcube(LIGHTW, T, (3.56, sy * 0.85, 1.05), (0.05, 0.35, 0.15))
        lcube(PLAST, T, (3.1, sy * 1.3, 2.0), (0.1, 0.25, 0.4))
    box_c = CARP[6] if seed % 3 else CARP[2]
    lcube(box_c, T, (-1.1, 0, 2.15), (5.0, 2.45, 2.7))
    for k in range(6):
        lcube(PLAST, T, (-3.4 + k * 1.0, 0, 3.5), (0.08, 2.47, 0.05))
    lcube(PLAST, T, (-0.6, 0, 0.7), (7.6, 1.0, 0.3))
    for sx in (2.6, -1.6, -2.7):
        for sy in (-1, 1):
            wheel(T, sx, sy * 1.0, 0.5, 0.3, False)


def bus(x, z, rot, base, seed, tilt=(0, 0)):
    """City bus: window band with pillars, windscreen, doors, wheels, roof units, sign."""
    rr = random.Random(seed)
    T = _xf((x, z, base), (math.radians(tilt[0]), math.radians(tilt[1]), rot), (1, 1, 1))
    m = BUSP if seed % 3 else CARP[6]
    lcube(m, T, (0, 0, 1.15), (12, 2.55, 1.4))
    lcube(GLASSD, T, (0, 0, 2.35), (11.9, 2.5, 1.05))
    lcube(m, T, (0, 0, 3.05), (12, 2.55, 0.35))
    for k in range(9):
        lcube(m, T, (-5.6 + k * 1.4, 0, 2.35), (0.14, 2.57, 1.05))
    lcube(GLASSD, T, (6.0, 0, 2.0), (0.06, 2.3, 1.7))
    lcube(PLAST, T, (6.0, 0, 2.95), (0.08, 1.6, 0.25))
    for dx in (4.6, -0.6):
        lcube(GLASSD, T, (dx, 1.28, 1.6), (1.2, 0.04, 2.3))
    lcube(PLAST, T, (6.05, 0, 0.6), (0.15, 2.5, 0.35))
    lcube(PLAST, T, (-6.05, 0, 0.6), (0.15, 2.5, 0.35))
    for sy in (-1, 1):
        lcube(LIGHTW, T, (6.03, sy * 0.95, 0.95), (0.05, 0.3, 0.15))
        lcube(LIGHTR, T, (-6.03, sy * 1.0, 1.0), (0.05, 0.2, 0.3))
    lcube(DMETAL, T, (-1.5, 0, 3.4), (2.6, 1.6, 0.35))
    for sx in (3.8, -3.2):
        for sy in (-1, 1):
            wheel(T, sx, sy * 1.0, 0.5, 0.3, False)


def car(x, z, rot, sink, seed, tilt=(0, 0)):
    vehicle(x, z, F.STREET - sink, rot, CARP[seed % len(CARP)], seed, tilt)


cr = random.Random(21)
streets_x = [i * F.PITCH + F.PITCH / 2 for i in range(-6, 6)]
for k in range(420):
    x, z = cr.uniform(-560, 560), cr.uniform(-560, 560)
    if any(abs(b.x - x) < b.w / 2 + 3 and abs(b.z - z) < b.d / 2 + 3 for b in blds):
        continue
    if abs(z - float(F.river_z(x))) < F.RIVER_W + 4:
        continue
    g0 = gh(x, z)
    if g0 > 0.5:
        if cr.random() < 0.5:
            continue
        base = g0
        vehicle(x, z, base, cr.uniform(0, 6.28), CARP[k % len(CARP)], k)
        continue
    roll_ = cr.random()
    if roll_ < 0.07:
        bus(x, z, cr.uniform(0, 6.28), F.STREET, k, tilt=(cr.uniform(-8, 8), cr.uniform(-8, 8)))
    elif roll_ < 0.13:
        truck(x, z, F.STREET, cr.uniform(0, 6.28), k, tilt=(cr.uniform(-6, 6), cr.uniform(-6, 6)))
    else:
        car(x, z, cr.uniform(0, 6.28), cr.uniform(0, 0.8), k, tilt=(cr.uniform(-15, 15), cr.uniform(-15, 15)))
# floating debris: planks, drums, tyres, bags
WOOD = [plain_mat('wood%d' % i, c) for i, c in enumerate([(0.25, 0.18, 0.12), (0.32, 0.25, 0.17), (0.18, 0.13, 0.09)])]
for k in range(700):
    x, z = cr.uniform(-560, 560), cr.uniform(-420, 420)
    if gh(x, z) > -0.5:
        continue
    if any(abs(b.x - x) < b.w / 2 + 1 and abs(b.z - z) < b.d / 2 + 1 for b in blds):
        continue
    kind = cr.random()
    if kind < 0.5:
        cube('plank', (x, z, 0.05), (cr.uniform(1.5, 4), cr.uniform(0.2, 0.4), 0.12), WOOD[k % 3],
             rot=(0, 0, cr.uniform(0, 3.14)))
    elif kind < 0.7:
        a_ = cr.uniform(0, 3.14)
        cyl(PAINT[k % 6], (x - 0.45 * math.cos(a_), z - 0.45 * math.sin(a_), 0.1), (x + 0.45 * math.cos(a_), z + 0.45 * math.sin(a_), 0.1), 0.3, 10)
    elif kind < 0.85:
        blob(LEAFS[k % 4], (x, z, 0.0), (cr.uniform(0.4, 1.4), cr.uniform(0.3, 1.0), 0.06), k, sub=1, amp=0.5)
    else:
        cube('trash', (x, z, 0.08), (cr.uniform(0.4, 1.2), cr.uniform(0.3, 0.8), cr.uniform(0.15, 0.5)), PAINT[(k * 7) % 6],
             rot=(cr.uniform(-0.3, 0.3), cr.uniform(-0.3, 0.3), cr.uniform(0, 3.14)))
# washed-up boats, emerging bus and truck roofs, containers, cars piled on dry ground
BOAT = plain_mat('boat', (0.55, 0.55, 0.52), 0.5)
for k in range(26):
    x, z = cr.uniform(-540, 540), cr.uniform(-400, 400)
    if any(abs(b.x - x) < b.w / 2 + 4 and abs(b.z - z) < b.d / 2 + 4 for b in blds) or abs(z - float(F.river_z(x))) < F.RIVER_W:
        continue
    a_ = cr.uniform(0, 6.28)
    L_ = cr.uniform(8, 16)
    blob(BOAT, (x, z, 0.4), (L_ / 2, L_ / 6, 1.4), k + 3000, sub=2, amp=0.08)
    cube('cabin', (x, z, 1.8), (L_ * 0.3, L_ / 4, 1.6), BOAT, rot=(cr.uniform(-0.2, 0.2), cr.uniform(-0.2, 0.2), a_))
for k in range(40):
    x, z = cr.uniform(-540, 540), cr.uniform(-400, 400)
    if any(abs(b.x - x) < b.w / 2 + 8 and abs(b.z - z) < b.d / 2 + 8 for b in blds) or abs(z - float(F.river_z(x))) < F.RIVER_W:
        continue
    r_ = cr.uniform(0, 6.28)
    if k % 3 == 0:
        cube('cont', (x, z, 0.2), (12.2, 2.44, 2.6), PAINT[k % 6], rot=(cr.uniform(-0.15, 0.15), cr.uniform(-0.3, 0.3), r_))
    else:
        bus(x, z, r_, F.STREET + 0.3, k, tilt=(cr.uniform(-10, 10), cr.uniform(-10, 10)))
# cars abandoned on the motorway: queues, a pile-up, burnt shells
for k in range(170):
    zz = cr.uniform(-560, 560) if k % 3 else cr.choice([-330, -260, 230, 300]) + cr.uniform(-25, 25)
    if any(br and z0 - 4 < zz < z1 + 4 for z0, z1, br in F.motorway_spans()):
        continue
    xx = F.MOTORWAY_X + cr.choice([-10, -6, 6, 10]) + cr.uniform(-1, 1)
    m_ = BURNT if cr.random() < 0.25 else CARP[k % len(CARP)]
    if k % 11 == 0 and m_ is not BURNT:
        truck(xx, zz, F.MOTORWAY_Y, math.pi / 2 + cr.uniform(-0.2, 0.2), k)
        continue
    r_ = math.pi / 2 + cr.uniform(-0.4, 0.4)
    vehicle(xx, zz, F.MOTORWAY_Y, r_, m_, k + 5000, burnt=m_ is BURNT)
# dead street trees standing in the water
BARK = plain_mat('bark', (0.12, 0.10, 0.08), 0.9, moss=True)
for k in range(160):
    x, z = cr.uniform(-560, 560), cr.uniform(-560, 560)
    if any(abs(b.x - x) < b.w / 2 + 3 and abs(b.z - z) < b.d / 2 + 3 for b in blds) or abs(z - float(F.river_z(x))) < F.RIVER_W + 3:
        continue
    g0 = max(gh(x, z), F.STREET)
    hgt = cr.uniform(6, 12)
    lean_ = Vector((cr.uniform(-0.12, 0.12), cr.uniform(-0.12, 0.12), 1)).normalized()
    p_ = Vector((x, z, g0 - 0.5))
    pts = [p_]
    for q in range(4):     # trunk in kinked segments
        p_ = p_ + (lean_ + Vector((cr.uniform(-0.15, 0.15), cr.uniform(-0.15, 0.15), 0))).normalized() * hgt / 4
        pts.append(p_)
    for q in range(4):
        cyl(BARK, pts[q], pts[q + 1], 0.32 * (1 - q * 0.2), 7)

    def branch(p0, dirv, ln, r, depth):
        p1 = p0 + dirv * ln
        cyl(BARK, p0, p1, r, 5)
        if depth == 0:
            return
        for _ in range(cr.randint(2, 3)):
            d2 = (dirv + Vector((cr.uniform(-0.7, 0.7), cr.uniform(-0.7, 0.7), cr.uniform(0.0, 0.6)))).normalized()
            branch(p0.lerp(p1, cr.uniform(0.5, 1.0)), d2, ln * cr.uniform(0.45, 0.7), r * 0.55, depth - 1)
    for q in range(cr.randint(3, 5)):
        p0 = pts[2].lerp(pts[4], cr.uniform(0, 1))
        a_ = cr.uniform(0, 6.28)
        d0 = Vector((math.cos(a_), math.sin(a_), cr.uniform(0.4, 1.2))).normalized()
        branch(p0, d0, cr.uniform(2.0, 3.8), 0.12, 2)
    if cr.random() < 0.3:      # ivy climbing the trunk
        for q in range(cr.randint(3, 6)):
            pp = pts[0].lerp(pts[3], cr.uniform(0.1, 1.0))
            blob(LEAFS[q % 3], pp, (0.6, 0.6, 0.8), cr.random() * 1e4, sub=1, amp=0.6)
# traffic lights, signs and billboards
SIGN = plain_mat('sign', (0.12, 0.25, 0.15), 0.6)
for k in range(70):
    x, z = cr.uniform(-560, 560), cr.uniform(-560, 560)
    if any(abs(b.x - x) < b.w / 2 + 2 and abs(b.z - z) < b.d / 2 + 2 for b in blds) or abs(z - float(F.river_z(x))) < F.RIVER_W + 3:
        continue
    g0 = max(gh(x, z), F.STREET)
    lean = cr.uniform(-10, 10) if cr.random() < 0.4 else 0
    top_ = (x + math.sin(math.radians(lean)) * 7, z, g0 + 7)
    cyl(RUST, (x, z, g0), top_, 0.18, 6)
    if k % 2:
        cyl(RUST, top_, (top_[0], top_[1] + 6, top_[2]), 0.1, 4)
        cube('tl', (top_[0], top_[1] + 6, top_[2] - 0.6), (0.4, 0.4, 1.2), BURNT)
    else:
        cube('sign', (top_[0], top_[1], top_[2] + 0.8), (3.2, 0.1, 1.6), SIGN, rot=(0, 0, cr.uniform(0, 3.14)))
for k, bd in enumerate(blds):
    if bd.kind == 'block' and bd.damage == 'none' and k % 7 == 0:
        top = (F.STREET if abs(bd.z) < F.TERRACE_EDGE - 30 else gh(bd.x, bd.z)) + bd.h + 1
        for sx in (-4, 4):
            cyl(RUST, (bd.x + sx, bd.z, top), (bd.x + sx, bd.z, top + 6), 0.2, 6)
        cube('bill', (bd.x, bd.z, top + 7), (12, 0.3, 4.5), PAINT[k % 6], rot=(0, 0, cr.uniform(0, 3.14) if k % 2 else 0))
# power poles with sagging cables along the terrace roads
for side in (-1, 1):
    prev = None
    for k in range(16):
        x = -560 + k * 75
        z = side * (F.TERRACE_EDGE + 40 + 10 * math.sin(k))
        if abs(x - F.MOTORWAY_X) < 25 or abs(x - F.RAIL_X) < 20:
            prev = None
            continue
        g0 = gh(x, z)
        lean = cr.uniform(-8, 8)
        top_ = (x + math.sin(math.radians(lean)) * 11, z, g0 + 11)
        cyl(BARK, (x, z, g0), top_, 0.2, 6)
        cube('xarm', top_, (0.3, 3.2, 0.2), BARK)
        if prev is not None:
            for off in (-1.4, 1.4):
                a0 = Vector((prev[0], prev[1] + off, prev[2]))
                a1 = Vector((top_[0], top_[1] + off, top_[2]))
                pts = [a0.lerp(a1, t) + Vector((0, 0, -2.5 * math.sin(math.pi * t))) for t in np.linspace(0, 1, 9)]
                for p_, q_ in zip(pts, pts[1:]):
                    cyl(BURNT, p_, q_, 0.03, 3)
        prev = top_
# street lamps, leaning
for k in range(90):
    x, z = cr.uniform(-560, 560), cr.uniform(-560, 560)
    if any(abs(b.x - x) < b.w / 2 + 2 and abs(b.z - z) < b.d / 2 + 2 for b in blds):
        continue
    g0 = max(gh(x, z), F.STREET)
    lean = cr.uniform(-12, 12) if cr.random() < 0.5 else 0
    top_ = (x + math.sin(math.radians(lean)) * 9, z, g0 + math.cos(math.radians(lean)) * 9)
    cyl(RUST, (x, z, g0), top_, 0.15, 6)
    cyl(RUST, top_, (top_[0] + 2.0, z, top_[2] - 0.2), 0.08, 4)
# facade clutter on intact blocks: drainpipes, wall AC units, fire escapes, shop signs, balconies
fd = random.Random(404)
for k, bd in enumerate(blds):
    if bd.damage != 'none' or bd.kind not in ('block', 'low') or bd.lean != (0.0, 0.0):
        continue
    base = F.STREET - 1 if abs(bd.z) < F.TERRACE_EDGE - 30 else gh(bd.x, bd.z) - 0.5
    top = base + bd.h + 1
    lo = max(base, F.WATER) + 3.5
    hw, hd = bd.w / 2, bd.d / 2
    for cxs, czs in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        if fd.random() < 0.6:
            px, pz = bd.x + cxs * (hw + 0.25), bd.z + czs * (hd - 0.6)
            cyl(RUST, (px, pz, base), (px, pz, top - 0.2), 0.12, 6)
    for side in range(4):
        # side 0 north, 1 south, 2 east, 3 west; t runs along the wall
        span = bd.w if side < 2 else bd.d

        def at(t, out, zz):
            if side < 2:
                return (bd.x + t, bd.z + (hd + out) * (1 if side == 0 else -1), zz)
            return (bd.x + (hw + out) * (1 if side == 2 else -1), bd.z + t, zz)
        rot_ = 0 if side < 2 else math.pi / 2
        for q in range(int(span * bd.h / 60)):
            zz = lo + FLOOR_H * fd.randint(0, max(0, int((top - lo - 2) / FLOOR_H)))
            cube('acw', at(fd.uniform(-span / 2 + 1, span / 2 - 1), 0.35, zz), (0.9, 0.6, 0.6), DMETAL if fd.random() < 0.5 else CONC_D, rot=(0, 0, rot_))
        if fd.random() < 0.35 and bd.kind == 'block':
            # balconies on residential blocks, some railings gone
            for zz in np.arange(lo + 1, top - 2, FLOOR_H):
                for t in np.arange(-span / 2 + 4, span / 2 - 3, 7.5):
                    if fd.random() < 0.85:
                        cube('balc', at(t, 0.8, zz), (3.2, 1.6, 0.2), CONC, rot=(0, 0, rot_))
                        if fd.random() < 0.8:
                            cube('brail', at(t, 1.55, zz + 0.55), (3.2, 0.06, 1.0), DMETAL, rot=(0, 0, rot_))
        elif fd.random() < 0.25 and bd.h < 45:
            # fire escape: landings every floor, zig-zag stairs, some sections hanging loose
            t0 = fd.uniform(-span / 4, span / 4)
            zz = lo
            fl = 0
            while zz < top - 3:
                cube('fel', at(t0, 0.9, zz), (5.0, 1.3, 0.12), RUST, rot=(0, 0, rot_))
                cube('fer', at(t0, 1.5, zz + 0.5), (5.0, 0.05, 0.06), RUST, rot=(0, 0, rot_))
                if zz + FLOOR_H < top - 3:
                    sgn = 1 if fl % 2 else -1
                    cyl(RUST, at(t0 - sgn * 2.2, 0.9, zz + 0.1), at(t0 + sgn * 2.2, 0.9, zz + FLOOR_H), 0.12, 4)
                zz += FLOOR_H
                fl += 1
        if fd.random() < 0.4 and abs(bd.z) < F.TERRACE_EDGE - 30:
            # faded shop signs and awning frames just above the flood
            w_ = fd.uniform(4, min(12, span - 2))
            t = fd.uniform(-span / 2 + w_ / 2 + 0.5, span / 2 - w_ / 2 - 0.5)
            cube('shop', at(t, 0.2, F.WATER + 3.8), (w_, 0.25, 1.3), PAINT[fd.randrange(6)] if fd.random() < 0.6 else SIGN, rot=(0, 0, rot_))
            if fd.random() < 0.5:
                cube('awn', at(t, 1.2, F.WATER + 2.9), (w_, 2.0, 0.08), RUST, rot=((0.25 if side in (0, 2) else -0.25) if side < 2 else 0, 0 if side < 2 else (0.25 if side == 2 else -0.25), rot_))
# overgrowth on rubble and along walls
for k in range(900):
    bd = blds[cr.randrange(len(blds))]
    side = cr.randint(0, 3)
    x = bd.x + (cr.uniform(-bd.w / 2, bd.w / 2) if side < 2 else (bd.w / 2 + 0.8) * (1 if side == 2 else -1))
    z = bd.z + (cr.uniform(-bd.d / 2, bd.d / 2) if side >= 2 else (bd.d / 2 + 0.8) * (1 if side == 0 else -1))
    g0 = max(gh(x, z), F.WATER)
    if g0 > F.WATER + 0.5 or cr.random() < 0.35:
        shrub(x, z, g0, k + 900, cr.uniform(0.6, 1.2))
    if cr.random() < 0.3 and bd.damage == 'none' and bd.lean == (0.0, 0.0):   # ivy climbing the wall in strands
        top_iv = g0 + cr.uniform(5, 18)
        for q in range(cr.randint(3, 7)):
            ox = cr.uniform(-2.5, 2.5)
            zz = g0
            while zz < top_iv:
                hh = cr.uniform(0.6, 1.4)
                px = x + (ox if side < 2 else 0) + cr.uniform(-0.3, 0.3)
                pz = z + (ox if side >= 2 else 0) + cr.uniform(-0.3, 0.3)
                blob(LEAFS[q % 3], (px, pz, zz + hh / 2), (0.7 if side < 2 else 0.18, 0.18 if side < 2 else 0.7, hh), cr.random() * 1e4, sub=1, amp=0.5)
                zz += hh * 0.8
flush_batches()
print('props done', flush=True)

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
    root.location = (x, z, gh(x, z) if base is None else base)
    root.rotation_euler = (0, 0, math.radians(yaw))
    root.scale = (scale,) * 3
    robot_roots.append(root)


# =========================================================== sky, light, fog, rain
world = bpy.data.worlds.new('w')
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs['Color'].default_value = (0.36, 0.40, 0.43, 1)
bg.inputs['Strength'].default_value = 1.0
sun = bpy.data.lights.new('sun', 'SUN')
sun.energy = 0.35
sun.angle = math.radians(30)
sun.color = (0.85, 0.9, 1.0)
so = link(bpy.data.objects.new('sun', sun))
so.rotation_euler = (math.radians(45), 0, math.radians(-40))
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 90))
hz = bpy.context.object
hz.scale = (3000, 3000, 200)
m, N, L, b = node_mat('fog')
N.remove(b)
vs = N.new('ShaderNodeVolumePrincipled')
vs.inputs['Color'].default_value = (0.78, 0.82, 0.85, 1)
tc = N.new('ShaderNodeTexCoord')
sep = N.new('ShaderNodeSeparateXYZ')
L.new(tc.outputs['Object'], sep.inputs[0])
dens = rng_map(N, L, sep.outputs['Z'], -0.5, 0.2, float(os.environ.get('FOG', '0.0035')), 0.0006)   # thick low fog over the water
fn = N.new('ShaderNodeTexNoise')
fn.inputs['Scale'].default_value = 9.0
fn.inputs['Detail'].default_value = 3
L.new(tc.outputs['Object'], fn.inputs['Vector'])
dens = math_op(N, L, 'MULTIPLY', dens, rng_map(N, L, fn.outputs['Fac'], 0.3, 0.7, 0.4, 1.6))
L.new(dens, vs.inputs['Density'])
L.new(vs.outputs[0], N['Material Output'].inputs['Volume'])
hz.data.materials.append(m)

sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.volume_step_rate = 4.0
sc.cycles.max_bounces = 4
sc.cycles.volume_bounces = 0
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = int(os.environ.get('PCT', '100'))
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
sc.view_settings.exposure = float(os.environ.get('EXPOSURE', '0.9'))
cd = bpy.data.cameras.new('c')
cam = link(bpy.data.objects.new('c', cd))
sc.camera = cam
cd.clip_end = 6000


def shoot(name, loc, tgt, lens, robots=()):
    for r in robot_roots:
        r.hide_render = True
        for ch in r.children_recursive:
            ch.hide_render = True
    for rb in robots:
        add_robot(*rb)
    cam.location = loc
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    cd.lens = lens
    sc.render.filepath = f'{prefix}{name}.png'
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print('shot', name, round(time.time() - t, 1), 's', flush=True)


R0 = ROBOTS[0] if ROBOTS else None
R1 = ROBOTS[1] if len(ROBOTS) > 1 else R0
W = F.STREET
if 'aerial' in SHOTS:
    shoot('aerial', (-430, -760, 330), (0, -60, 0), 26)
if 'street' in SHOTS:
    shoot('street', (-108, -330, 9), (-70, -120, 14), 20, [(R0, -100, -270, 190, W)] if R0 else [])
if 'base' in SHOTS:
    shoot('base', (30, -440, F.TERRACE + 12), (-30, -150, 18), 20, [(R1, 0, -405, 160)] if R1 else [])
if 'fallen' in SHOTS:
    shoot('fallen', (-125, 55, 42), (-2, -5, 4), 24, [(R0, -9, -36, 150, F.STREET + F.FALLEN['h'] - 7.3)] if R0 else [])
if 'motorway' in SHOTS:
    shoot('motorway', (F.MOTORWAY_X + 6, -360, F.MOTORWAY_Y + 12), (F.MOTORWAY_X - 4, -120, F.MOTORWAY_Y), 22,
          [(R1, F.MOTORWAY_X + 4, -300, 180, F.MOTORWAY_Y)] if R1 else [])
if 'cars' in SHOTS:
    shoot('cars', (F.MOTORWAY_X - 6, -352, F.MOTORWAY_Y + 3.0), (F.MOTORWAY_X + 3, -300, F.MOTORWAY_Y + 0.4), 30)
if 'facades' in SHOTS:
    shoot('facades', (F.MOTORWAY_X + 14, -110, F.MOTORWAY_Y + 9), (-240, -170, 22), 24)
if 'rail' in SHOTS:
    shoot('rail', (F.RAIL_X - 5, -232, F.RAIL_Y + 9), (F.RAIL_X + 1, 20, F.RAIL_Y + 8), 22, [(R0, F.RAIL_X - 3.5, -96, 180, F.RAIL_Y)] if R0 else [])


def clear_spot(x, z):
    return not any(abs(b.x - x) < b.w / 2 + 3 and abs(b.z - z) < b.d / 2 + 3 for b in blds)


def visible(cam_, tgt_):
    """Line of sight from the camera to a point on a wall (ray hits near the point)."""
    dg = bpy.context.evaluated_depsgraph_get()
    c, t_ = Vector(cam_), Vector(tgt_)
    d = (t_ - c).length
    hit, loc, *_ = sc.ray_cast(dg, c, (t_ - c).normalized(), distance=d + 4)
    return (not hit) or (loc - c).length > d - 6


def side_robot(camx, camz, tx, tz, R, dist=34, side=1):
    """Robot a little off the sight line, facing the target."""
    dx, dz = tx - camx, tz - camz
    L_ = math.hypot(dx, dz)
    ux, uz = dx / L_, dz / L_
    rx, rz = camx + ux * dist - uz * 17 * side, camz + uz * dist + ux * 17 * side
    yaw = math.degrees(math.atan2(uz, ux)) - 90
    return [(R, rx, rz, yaw + 180, W)] if R else []


if os.environ.get('LIST'):
    for (k, hx, hz_, hy, nrm) in HOLES:
        print('HOLE', k, round(hx), round(hz_), round(hy), nrm, 'h', round(blds[k].h), 'w', round(blds[k].w), round(blds[k].d), flush=True)
if 'blast' in SHOTS:
    # hero blast: the 107 m tower west of the plaza, hole through the east face at 26 m
    cam_ = (-36, -240, 31)
    tgt_ = (-97, -210, 20)
    print('blast visible', visible(cam_, (-97.6, -210, 26)), flush=True)
    shoot('blast', cam_, tgt_, 28)
if 'collapse' in SHOTS:
    best = None
    for (k, cx, cz, ch, bd) in COLLAPSES:
        if bd.h < 32:
            continue
        ox, oz = (cx - bd.x), (cz - bd.z)
        L_ = math.hypot(ox, oz)
        ux, uz = ox / L_, oz / L_
        for back, rot in [(b_, r_) for b_ in (95, 130, 75, 160) for r_ in (0, 0.5, -0.5, 0.9, -0.9, 0.25, -0.25)]:
            vx = ux * math.cos(rot) - uz * math.sin(rot)
            vz = ux * math.sin(rot) + uz * math.cos(rot)
            camx, camz = cx + vx * back, cz + vz * back
            if not clear_spot(camx, camz) or abs(camz) > F.TERRACE_EDGE - 40 or gh(camx, camz) > -1:
                continue
            if not visible((camx, camz, 12), (bd.x, bd.z, ch * 0.7)):
                continue
            d = math.hypot(cx, cz) + back * 0.5
            if best is None or d < best[0]:
                best = (d, cx, cz, ch, camx, camz, bd)
    if best:
        _, cx, cz, ch, camx, camz, bd = best
        print('collapse cam', round(camx), round(camz), 'bld', round(bd.x), round(bd.z), round(ch), flush=True)
        shoot('collapse', (camx, camz, 12), ((cx + bd.x) / 2, (cz + bd.z) / 2, ch * 0.55), 18, side_robot(camx, camz, cx, cz, R0, 40, -1))
