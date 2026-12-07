"""
Turns one of the approved map scenes into the game's map file.

Runs the map's own render script (render_mine.py, render_flood.py, render_valley.py)
with no camera shots, so the game gets exactly the scene that was approved, then
writes Assets/StreamingAssets/Maps/<Name>.bytes (format WMP1, read by Game/MapData.cs):

  "WMP1", u32 json length, json, then binary blobs the json points at (offset, length).

json:
  ground  : n, x0, step (fine 2 m grid of the battlefield); blobs h (u16 quantised
            heights, hmin/hscale), col (u8 rgba: sRGB tint + spare), mask (u8 rgba:
            rock, road, damp/churn, ice)
  far     : the land beyond the battlefield, coarse grid, same blobs
  tiles   : static geometry merged per 160 m tile, one mesh per tile with submeshes
            per game material (surf / facade / leaf), plus a collision mesh
  scatter : repeated meshes (rocks, berms, shrubs, trees) as templates + instances,
            drawn instanced near the camera; big ones carry box colliders
  water   : flat water / ice surfaces (polygon outline + level + kind)

Coordinates are converted to Unity's (x, y up, z north); triangle winding flipped.

Usage (Blender's Python module):
  python export_map.py mine  <render args...>  -> needs land npz, see main()
  python export_map.py flood
  python export_map.py valley
"""
import sys, os, json, math, struct, time, runpy, collections
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT_DIR = os.path.join(HERE, '..', '..', 'Assets', 'StreamingAssets', 'Maps')
TILE = 160.0
FINE_HALF = 640.0
FINE_STEP = 2.0
FAR_HALF = 2400.0
FAR_STEP = 24.0

MAP = sys.argv[1]
EXTRA = sys.argv[2:]

import bpy  # noqa: E402

T0 = time.time()


def log(*a):
    print('[export %5.1fs]' % (time.time() - T0), *a, flush=True)


# ---------------------------------------------------------------- run the scene
if MAP == 'mine':
    import mine as MOD
    land = EXTRA[0]
    script = os.path.join(HERE, 'render_mine.py')
    sys.argv = [script, land, '/tmp/x', '1', 'none']
    NAME = 'Mine'
elif MAP == 'flood':
    import flood as MOD
    script = os.path.join(HERE, 'render_flood.py')
    sys.argv = [script, '/tmp/x', '1', 'none']
    NAME = 'Flood'
elif MAP == 'coast':
    import coast as MOD
    script = os.path.join(HERE, 'render_coast.py')
    sys.argv = [script, '/tmp/x', '1', 'none']
    NAME = 'Coast'
else:
    import snow as MOD
    script = os.path.join(HERE, 'render_valley.py')
    sys.argv = [script, '/tmp/x', '1', 'none']
    NAME = 'Valley'
runpy.run_path(script, run_name='__main__')
log('scene built')
sc = bpy.context.scene

# Game budget: the renders could afford millions of triangles; a phone can't. Flat
# slabs cut by booleans lose their needless splits, and the leafy crowns of the
# flooded city's trees are simplified (they are soft blobs, so it barely shows).
for o in sc.objects:
    if o.type != 'MESH' or o.hide_render:
        continue
    if o.name.startswith('slabs') or (o.name.startswith('b') and o.name[1:2].isdigit()):
        d = o.modifiers.new('dissolve', 'DECIMATE')
        d.decimate_type = 'DISSOLVE'
        d.angle_limit = math.radians(2.0)
        d.delimit = {'NORMAL', 'MATERIAL', 'UV'}
    elif o.name.startswith('batch_leaf'):
        d = o.modifiers.new('simplify', 'DECIMATE')
        d.ratio = 0.22
    elif MAP == 'coast' and o.name.startswith('batch_'):
        # the harbour's masonry: thousands of chamfered stones and boxes. Flat runs merge;
        # the rough field stones and grass tufts are simplified (soft shapes, it barely shows).
        rough = {'batch_fieldstone': 0.12, 'batch_granite': 0.18, 'batch_grass': 0.15, 'batch_thrift': 0.3, 'batch_straw': 0.4, 'batch_whitepaint': 0.4, 'batch_dark': 0.5, 'batch_tyre': 0.4, 'batch_galv': 0.5,
                 'batch_door0': 0.5, 'batch_door1': 0.5, 'batch_door2': 0.5, 'batch_door3': 0.5, 'batch_door4': 0.5, 'batch_door5': 0.5}
        if o.name not in ('batch_grass', 'batch_thrift'):
            d = o.modifiers.new('dissolve', 'DECIMATE')
            d.decimate_type = 'DISSOLVE'
            d.angle_limit = math.radians(2.0)
            d.delimit = {'NORMAL', 'MATERIAL', 'UV'}
        if o.name in rough:
            d = o.modifiers.new('simplify', 'DECIMATE')
            d.ratio = rough[o.name]
dg = bpy.context.evaluated_depsgraph_get()

# ---------------------------------------------------------------- materials
SKIP_MATS = {'dust', 'fog', 'mist', 'haze', 'far', 'foam', 'seavol'} if MAP != 'valley' else {'dust', 'fog', 'mist', 'haze'}
GROUND_NAMES = {'land', 'ground'}
WATER_MATS = {'water': 'water', 'riverice': 'ice', 'lakeice': 'ice', 'sea': 'water'}
WEATHER = {'mine': 1.0, 'flood': 0.0, 'valley': 0.0, 'coast': 0.3}


def lin2srgb(c):
    c = np.clip(np.asarray(c, np.float32), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def game_mat(m):
    """(kind, params) for a Blender material."""
    if m is None:
        return ('surf', dict(col=(0.4, 0.4, 0.4), rough=0.8, metal=0.0, weather=0.0))
    g = m.get('game')
    if g is not None:
        g = {k: (list(v) if hasattr(v, '__len__') and not isinstance(v, str) else v) for k, v in g.items()}
        if g['kind'] == 'facade':
            return ('facade', g)
        w = g.get('snow', g.get('moss', 0.0))
        return ('surf', dict(col=g['col'], rough=g.get('rough', 0.85), metal=g.get('metal', 0.0), weather=w))
    if m.name.startswith('Leaf'):
        return ('leaf', {})
    if m.name in ('VC', 'weathered', 'rockmat') or m.name.startswith('VC'):
        return ('vc', dict(weather=WEATHER[MAP]))
    log('unknown material', m.name, '-> grey')
    return ('surf', dict(col=(0.3, 0.3, 0.3), rough=0.8, metal=0.0, weather=0.0))


# ---------------------------------------------------------------- mesh extraction
def mesh_data(ob, world=True):
    """Triangle corners of an object: pos (3n,3), nrm, col (rgba sRGB 0..1), uv (2), extra (4), kind per tri."""
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    if nt == 0:
        ev.to_mesh_clear()
        return None
    tl = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get('loops', tl)
    tp = np.empty(nt, np.int32)
    me.loop_triangles.foreach_get('polygon_index', tp)
    nl = len(me.loops)
    lv = np.empty(nl, np.int32)
    me.loops.foreach_get('vertex_index', lv)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    cn = np.empty(nl * 3, np.float32)
    me.corner_normals.foreach_get('vector', cn)
    cn = cn.reshape(-1, 3)
    pm = np.zeros(len(me.polygons), np.int32)
    me.polygons.foreach_get('material_index', pm)

    def attr(name, ncomp):
        a = me.attributes.get(name) or me.color_attributes.get(name)
        if a is None:
            return None
        if a.data_type in ('FLOAT_COLOR', 'BYTE_COLOR'):
            arr = np.empty(len(a.data) * 4, np.float32)
            a.data.foreach_get('color', arr)
            arr = arr.reshape(-1, 4)
        else:
            return None
        if a.domain == 'POINT':
            return arr[lv]
        if a.domain == 'CORNER':
            return arr
        return None
    col = attr('Col', 4)
    soot = attr('Soot', 4)
    uv = None
    for nm in ('UVm', 'UV'):
        if nm in me.uv_layers:
            u = np.empty(nl * 2, np.float32)
            me.uv_layers[nm].data.foreach_get('uv', u)
            uv = u.reshape(-1, 2)
            break
    mats = [s.material for s in ob.material_slots] or [None]
    ev.to_mesh_clear()

    P = co[lv[tl]]
    N = cn[tl]
    if world:
        M = np.array(ob.matrix_world, np.float32)
        P = P @ M[:3, :3].T + M[:3, 3]
        Nm = np.linalg.inv(M[:3, :3]).T
        N = N @ Nm.T
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-8)
    C = col[tl] if col is not None else None
    S = soot[tl][:, 0] if soot is not None else None
    UV = uv[tl] if uv is not None else None
    tmat = pm[tp]
    if world:
        P, N = orient_outward(P, N, lv[tl], ob.name)
    return dict(P=P, N=N, C=C, S=S, UV=UV, tmat=tmat, mats=mats)


ORIENT_FLIPS = [0, 0]


def orient_outward(P, N, vid, name):
    """Blender renders both sides of a face, so some scene pieces were modelled inside
    out without it showing. The game culls back faces, so each connected piece whose
    faces point inward (negative volume about its own centre) is turned the right way."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    nt = len(vid) // 3
    if nt == 0:
        return P, N
    tri = vid.reshape(nt, 3)
    nv = int(vid.max()) + 1
    rows = np.repeat(np.arange(nt), 3)
    g = coo_matrix((np.ones(nt * 3), (rows, tri.ravel() + nt)), shape=(nt + nv, nt + nv))
    ncomp, lab = connected_components(g, directed=False)
    lab = lab[:nt]
    T = P.reshape(nt, 3, 3).astype(np.float64)
    cen = np.zeros((ncomp, 3))
    cnt = np.bincount(lab, minlength=ncomp).astype(float)
    for k in range(3):
        cen[:, k] = np.bincount(lab, T[:, :, k].mean(1), minlength=ncomp) / np.maximum(cnt, 1)
    a, b, c = (T[:, i] - cen[lab] for i in range(3))
    vol = np.bincount(lab, np.einsum('ij,ij->i', a, np.cross(b, c)) / 6.0, minlength=ncomp)
    lo = np.full((ncomp, 3), np.inf); hi = np.full((ncomp, 3), -np.inf)
    for k in range(3):
        np.minimum.at(lo[:, k], lab, T[:, :, k].min(1))
        np.maximum.at(hi[:, k], lab, T[:, :, k].max(1))
    box = np.prod(np.maximum(hi - lo, 1e-3), 1)
    bad = vol < -0.1 * box
    if not bad.any():
        return P, N
    ft = bad[lab]
    ORIENT_FLIPS[0] += int(ft.sum()); ORIENT_FLIPS[1] += int(bad.sum())
    P = P.reshape(nt, 3, 3).copy(); N = N.reshape(nt, 3, 3).copy()
    P[ft] = P[ft][:, [0, 2, 1]]
    N[ft] = -N[ft][:, [0, 2, 1]]
    return P.reshape(-1, 3), N.reshape(-1, 3)


def to_unity(P):
    return np.stack([P[:, 0], P[:, 2], P[:, 1]], 1)


def flip(arr):
    """Swap the 2nd and 3rd corner of every triangle (Blender right-handed z-up -> Unity)."""
    a = arr.reshape(-1, 3, *arr.shape[1:])
    return a[:, [0, 2, 1]].reshape(arr.shape)


KIND_ID = {'surf': 0, 'facade': 1, 'leaf': 2}


def corners_for(md):
    """Per-corner game vertex attributes, grouped by game kind. Returns {kind: dict(P,N,C,UV,X)}."""
    out = {}
    tm = md['tmat']
    for mi in np.unique(tm):
        m = md['mats'][min(mi, len(md['mats']) - 1)]
        if m is not None and m.name in SKIP_MATS:
            continue
        kind, p = game_mat(m)
        sel = np.repeat(tm == mi, 3)
        n = int(sel.sum())
        P, N = md['P'][sel], md['N'][sel]
        X = np.zeros((n, 4), np.float32)
        UV = np.zeros((n, 2), np.float32)
        if kind == 'vc':
            C = md['C'][sel].copy() if md['C'] is not None else np.full((n, 4), 0.2, np.float32)
            C[:, :3] = lin2srgb(C[:, :3])     # alpha stays smoothness
            X[:, 1] = p['weather']
            if MAP == 'mine':                 # the mine's weathered paint: roughness 0.78, metallic 0.3
                C[:, 3] = 0.22
                X[:, 0] = 0.3
            kind = 'surf'
        elif kind == 'surf':
            C = np.zeros((n, 4), np.float32)
            C[:, :3] = lin2srgb(p['col'])
            C[:, 3] = 1 - p['rough']
            X[:, 0] = p['metal']
            X[:, 1] = p['weather']
        elif kind == 'facade':
            C = np.zeros((n, 4), np.float32)
            C[:, :3] = lin2srgb(p['col'])
            C[:, 3] = 0.15
            if md['UV'] is not None:
                UV = md['UV'][sel]
            X[:, 0] = min(p['mortar'] / 2.0, 1.0)
            X[:, 1] = p.get('moss', 1.0)
            X[:, 2] = min(p['win_w'] / 64.0, 1.0)
            X[:, 3] = p['broken']
        else:  # leaf
            C = md['C'][sel].copy() if md['C'] is not None else np.full((n, 4), 0.5, np.float32)
            C[:, :3] = lin2srgb(C[:, :3])
            if md['UV'] is not None:
                UV = md['UV'][sel]
        if md['S'] is not None:
            s = np.clip(md['S'][sel], 0, 1)[:, None]
            C[:, :3] = C[:, :3] * (1 - s) + 0.04 * s
        d = out.setdefault(kind, dict(P=[], N=[], C=[], UV=[], X=[]))
        for k, v in (('P', P), ('N', N), ('C', C), ('UV', UV), ('X', X)):
            d[k].append(v)
    return {k: {kk: np.concatenate(vv) for kk, vv in d.items()} for k, d in out.items()}


# ---------------------------------------------------------------- binary writer
class Blobs:
    def __init__(self):
        self.parts = []
        self.size = 0

    def add(self, b):
        b = bytes(b)
        off = self.size
        self.parts.append(b)
        self.size += len(b)
        pad = (-len(b)) % 4
        if pad:
            self.parts.append(b'\0' * pad)
            self.size += pad
        return [off, len(b)]


BL = Blobs()


def pack_mesh(groups, with_attrs=True):
    """groups: list of (kind_id, dict P,N,C,UV,X) in Unity space, already flipped.
    Dedupes identical corners. Returns json header (blobs added)."""
    allP = np.concatenate([g['P'] for _, g in groups])
    bmin = allP.min(0)
    bsize = np.maximum(allP.max(0) - bmin, 1e-3)
    qs = []
    subs = []
    verts = []
    idx_all = []
    base = 0
    for kid, g in groups:
        q = np.round((g['P'] - bmin) / bsize * 65535).astype(np.uint16)
        if with_attrs:
            nq = np.round(np.clip(g['N'], -1, 1) * 127).astype(np.int8)
            cq = np.round(np.clip(g['C'], 0, 1) * 255).astype(np.uint8)
            uq = g['UV'].astype(np.float16)
            xq = np.round(np.clip(g['X'], 0, 1) * 255).astype(np.uint8)
            rec = np.concatenate([q.view(np.uint8).reshape(-1, 6), nq.view(np.uint8).reshape(-1, 3), np.zeros((len(q), 1), np.uint8),
                                  cq, uq.view(np.uint8).reshape(-1, 4), xq], 1)
        else:
            rec = q.view(np.uint8).reshape(-1, 6)
        recv = np.ascontiguousarray(rec).view(np.dtype((np.void, rec.shape[1]))).ravel()
        u, inv = np.unique(recv, return_inverse=True)
        tris = inv.reshape(-1, 3)
        if not with_attrs:
            ok = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
            tris = tris[ok]
        verts.append(u.view(np.uint8).reshape(len(u), rec.shape[1]))
        idx_all.append(tris.ravel() + base)
        subs.append([kid, int(sum(len(i) for i in idx_all[:-1])), int(tris.size)])
        base += len(u)
    V = np.concatenate(verts)
    I = np.concatenate(idx_all).astype(np.uint32)
    wide = base > 65535
    hdr = dict(vc=int(base), ic=int(I.size), bmin=[float(x) for x in bmin], bsize=[float(x) for x in bsize],
               subs=[x for sub in subs for x in sub], stride=int(V.shape[1]), wide=bool(wide))
    hdr['v'] = BL.add(V.tobytes())
    hdr['i'] = BL.add((I if wide else I.astype(np.uint16)).tobytes())
    return hdr


# ---------------------------------------------------------------- classify objects
objs = [o for o in sc.objects if o.type == 'MESH' and not o.hide_render]
ground_obs = [o for o in objs if o.name in GROUND_NAMES]
water_obs = [o for o in objs if o.material_slots and o.material_slots[0].material is not None and o.material_slots[0].material.name in WATER_MATS]
far_obs = [o for o in objs if o.name == 'far' and MAP in ('valley', 'coast')]
rest = [o for o in objs if o not in ground_obs and o not in water_obs and o not in far_obs]
rest = [o for o in rest if not (o.material_slots and o.material_slots[0].material is not None and o.material_slots[0].material.name in SKIP_MATS)]
by_mesh = collections.defaultdict(list)
for o in rest:
    by_mesh[o.data.name].append(o)
scatter_keys = [k for k, v in by_mesh.items() if len(v) >= 6 and not k.startswith('batch_') and not v[0].modifiers]
static_obs = [o for o in rest if o.data.name not in scatter_keys]
log('objects', len(objs), 'ground', [o.name for o in ground_obs], 'water', [o.name for o in water_obs],
    'scatter templates', len(scatter_keys), 'static', len(static_obs))

# ---------------------------------------------------------------- ground
def sample_grid(src_xs, A, xs):
    """Bilinear resample a square grid (rows = y/z, cols = x) to new coordinates."""
    n = len(src_xs)
    step = src_xs[1] - src_xs[0]
    f = np.clip((xs - src_xs[0]) / step, 0, n - 1.0001)
    i = np.floor(f).astype(int)
    t = (f - i)
    Z, X = np.meshgrid(np.arange(len(xs)), np.arange(len(xs)), indexing='ij')
    i0, j0 = i[X], i[Z]
    u, v = t[X], t[Z]
    if A.ndim == 3:
        u, v = u[..., None], v[..., None]
    return (A[j0, i0] * (1 - u) * (1 - v) + A[j0, i0 + 1] * u * (1 - v) + A[j0 + 1, i0] * (1 - u) * v + A[j0 + 1, i0 + 1] * u * v)


def grid_of(ob):
    me = ob.data
    nv = len(me.vertices)
    n = int(round(math.sqrt(nv)))
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(n, n, 3)
    xs = co[0, :, 0].astype(np.float64)
    H = co[:, :, 2].astype(np.float64)
    attrs = {}
    for a in me.color_attributes:
        arr = np.empty(nv * 4, np.float32)
        a.data.foreach_get('color', arr)
        attrs[a.name] = arr.reshape(n, n, 4)
    return xs, H, attrs


def coast_paint(Hg, M1, M2, Xg, Zg):
    """The harbour's ground for the game's tinted recipe (GroundMode 1): the colour the
    Blender terrain material gives each place, as sRGB, plus masks (rock, road, wet)."""
    paved, rock, sand, cobble = (M1[..., k] for k in range(4))
    crop, track, shingle = M2[..., 0], M2[..., 1], M2[..., 2]
    stops = np.array([0.0, 0.2, 0.45, 0.7, 0.95])
    cols = np.array([(0.045, 0.1, 0.018), (0.07, 0.11, 0.025), (0.13, 0.13, 0.04), (0.3, 0.22, 0.07), (0.09, 0.055, 0.03)])
    k = np.clip(np.searchsorted(stops, crop, side='right') - 1, 0, 4)
    g = cols[k] * 1.9
    nz = MOD.noise(Xg, Zg, 0.03, 4.4)[..., None]
    g = g * (0.85 + 0.3 * nz)
    dirt = np.array((0.3, 0.25, 0.17))
    g = g + (dirt - g) * (track[..., None] * 0.8)
    sandc = np.array((0.52, 0.45, 0.33)) * (1 - shingle[..., None]) + np.array((0.4, 0.39, 0.37)) * shingle[..., None]
    wet = np.clip((0.8 - Hg) / 0.7, 0, 1)[..., None]
    sandc = sandc * (1 - 0.35 * wet)
    seabed = np.clip((-0.5 - Hg) / 1.5, 0, 1)[..., None]
    sandc = sandc + (np.array((0.16, 0.17, 0.09)) - sandc) * seabed * 0.6
    c = g + (sandc - g) * sand[..., None]
    rk = np.array((0.24, 0.23, 0.21))
    c = c + (rk - c) * rock[..., None]
    road = np.clip(np.maximum(paved, cobble), 0, 1)
    c = c + (np.array((0.17, 0.17, 0.17)) - c) * road[..., None]
    mk = np.zeros(Hg.shape + (4,))
    mk[..., 0] = rock
    mk[..., 1] = road
    mk[..., 2] = wet[..., 0] * sand
    return lin2srgb(c * 1.15), mk


gob = ground_obs[0]
gxs, GH, GA = grid_of(gob)
fx = np.arange(-FINE_HALF, FINE_HALF + 0.01, FINE_STEP)
H = sample_grid(gxs, GH, fx)
nF = len(fx)
col = np.zeros((nF, nF, 4))
mask = np.zeros((nF, nF, 4))
X, Z = np.meshgrid(fx, fx)
if MAP == 'mine':
    col[..., :3] = lin2srgb(sample_grid(gxs, GA['Col'][..., :3], fx))
    m = sample_grid(gxs, GA['Mat'][..., :3], fx)
    mask[..., 0], mask[..., 1], mask[..., 2] = m[..., 0], m[..., 1], m[..., 2]
    # sump lake: flat water surface (drawn) over the dug hollow
elif MAP == 'flood':
    col[..., :3] = 0.5
    # dry terraces (above the water) are cracked old asphalt with moss; mud on the river bed
    mask[..., 2] = np.clip((-H - 3.0) / 6.0, 0, 1)      # river bed silt
    gz, gx = np.gradient(H, FINE_STEP)
    mask[..., 0] = np.clip((np.hypot(gx, gz) - 0.6) / 0.6, 0, 1)
elif MAP == 'coast':
    col[..., :3], mask = coast_paint(H, sample_grid(gxs, GA['Mask'], fx), sample_grid(gxs, GA['Mask2'], fx), X, Z)
else:
    m = sample_grid(gxs, GA['Mask'][..., :3], fx)
    col[..., :3] = 0.5
    mask[..., 0], mask[..., 1], mask[..., 2] = m[..., 1], m[..., 0], m[..., 2]   # rock, road, churn
    ice = MOD.ice_level()
    river = H < ice + 0.05
    cx, cz, rx, rz = MOD.LAKE
    lake = (((X - cx) / (rx * 1.25)) ** 2 + ((Z - cz) / (rz * 1.25)) ** 2 < 1.0) & (H < MOD.LAKE_Y - 0.6)
    mask[..., 3] = np.maximum(river, lake).astype(float)
    H = np.where(river, ice, H)
    H = np.where(lake, MOD.LAKE_Y - 0.6, H)
    mask[..., 0] *= 1 - mask[..., 3]
    mask[..., 1] *= 1 - mask[..., 3]


def put_grid(Hg, colg, maskg, x0, step):
    hmin = float(Hg.min())
    hscale = float(max(Hg.max() - hmin, 1.0))
    hq = np.round((Hg - hmin) / hscale * 65535).astype(np.uint16)
    return dict(n=int(Hg.shape[0]), x0=float(x0), step=float(step), hmin=hmin, hscale=hscale,
                h=BL.add(hq.tobytes()),
                col=BL.add(np.round(np.clip(colg, 0, 1) * 255).astype(np.uint8).tobytes()),
                mask=BL.add(np.round(np.clip(maskg, 0, 1) * 255).astype(np.uint8).tobytes()))


J = dict(name=NAME, version=1)
J['ground'] = put_grid(H, col, mask, -FINE_HALF, FINE_STEP)
log('ground', H.shape, round(float(H.min()), 1), round(float(H.max()), 1))

# far land: coarse grid of the same land maths (fine grid wins inside the battlefield)
ax = np.arange(-FAR_HALF, FAR_HALF + 0.01, FAR_STEP)
AX, AZ = np.meshgrid(ax, ax)
if MAP == 'mine':
    FH, _ = MOD.height(AX, AZ)
    fcol = np.zeros(FH.shape + (4,))
    fcol[..., :3] = (0.62, 0.52, 0.41)
    fmask = np.zeros(FH.shape + (4,))
    gz, gx = np.gradient(FH, FAR_STEP)
    fmask[..., 0] = np.clip((np.hypot(gx, gz) - 0.5) / 0.4, 0, 1)
elif MAP == 'flood':
    FH = MOD.ground(AX, AZ)
    fcol = np.zeros(FH.shape + (4,))
    fcol[..., :3] = 0.5
    fmask = np.zeros(FH.shape + (4,))
elif MAP == 'coast':
    # the plateau rolls on inland into hills; the sea floor falls away (render_coast's 'far' formula)
    FH = MOD.ground(AX, AZ)
    hills = MOD.smooth(800, 4000, -AX + 0.3 * np.abs(AZ)) * (60 + 260 * (0.5 + 0.5 * MOD.noise(AX, AZ, 0.0004, 3.1, 4)))
    FH = np.where(FH > 1, FH + hills, np.minimum(FH, -6.0 - 30 * MOD.smooth(700, 3000, AX)))
    gz, gx = np.gradient(FH, FAR_STEP)
    frock = np.clip((np.hypot(gx, gz) - 0.6) / 0.4, 0, 1)
    fsand = 1 - MOD.smooth(2.5, 7.0, FH)
    fcrop = ((np.floor(AX / 140) * 7 + np.floor(AZ / 120) * 3) * 12.9898 % 1.0)
    fcrop = np.round(np.abs(np.sin(fcrop * 91.7)) * 4) / 4 * 0.75
    M1 = np.stack([np.zeros_like(FH), frock, fsand, np.zeros_like(FH)], -1)
    M2 = np.stack([fcrop, np.zeros_like(FH), np.zeros_like(FH), np.ones_like(FH)], -1)
    fcol = np.zeros(FH.shape + (4,))
    fcol[..., :3], fmask = coast_paint(FH, M1, M2, AX, AZ)
else:
    # The distant range, from the same formula as render_valley's 'far' mesh (that mesh's
    # vertex spacing is uneven, so it is not resampled here).
    S = MOD
    FH = MOD.ground(AX, AZ)
    rr_ = np.hypot(AX, AZ)
    ridged = 1 - np.abs(S.noise(AX, AZ, 0.00045, 12.7, 5))
    big = S.OUTER_H + S.smooth(900, 2600, rr_) * (120 + 900 * ridged ** 2.2) * (0.6 + 0.4 * S.noise(AX, AZ, 0.0002, 4.4, 2))
    FH = np.where(rr_ < 820, FH, np.maximum(FH, big))
    fcol = np.zeros(FH.shape + (4,))
    fcol[..., :3] = 0.5
    fmask = np.zeros(FH.shape + (4,))
    gz, gx = np.gradient(FH, FAR_STEP)
    fmask[..., 0] = np.clip((np.hypot(gx, gz) - 0.3) / 0.25, 0, 1)
J['far'] = put_grid(FH, fcol, fmask, -FAR_HALF, FAR_STEP)

# ---------------------------------------------------------------- water / ice
J['water'] = []
for o in water_obs:
    md = mesh_data(o)
    if md is None:
        continue
    kind = WATER_MATS[o.material_slots[0].material.name]
    P = md['P']
    level = float(np.median(P[:, 2]))
    if kind == 'ice' and MAP == 'valley':
        continue          # folded into the ground above (flat, walkable ice)
    # outline: convex hull of the corners (planes and discs)
    pts = np.unique(np.round(P[:, :2], 2), axis=0)
    from scipy.spatial import ConvexHull
    hull = pts[ConvexHull(pts).vertices]
    hull = np.clip(hull, -FAR_HALF, FAR_HALF)
    J['water'].append(dict(kind=kind, level=level, outline=[float(v) for xz in hull for v in xz]))
log('water', [(w['kind'], round(w['level'], 1), len(w['outline'])) for w in J['water']])

# ---------------------------------------------------------------- static tiles
NT = int(math.ceil(2 * FAR_HALF / TILE))
tiles = collections.defaultdict(lambda: collections.defaultdict(lambda: dict(P=[], N=[], C=[], UV=[], X=[])))
colls = collections.defaultdict(list)


def tile_of(xz):
    return (np.floor((xz[:, 0] + FAR_HALF) / TILE).astype(int), np.floor((xz[:, 1] + FAR_HALF) / TILE).astype(int))


def add_collision(P):
    """P: triangle corners (3n,3) Blender world space."""
    if len(P) == 0:
        return
    c = P.reshape(-1, 3, 3).mean(1)
    ti, tj = tile_of(c[:, :2])
    key = ti * 1000 + tj
    for k in np.unique(key):
        sel = np.repeat(key == k, 3)
        colls[int(k)].append(P[sel])


def component_ids(md):
    """Connected pieces of a batch mesh (shared positions)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    P = md['P']
    q = np.round(P * 100).astype(np.int64)
    _, vid = np.unique(q, axis=0, return_inverse=True)
    vid = vid.ravel()
    t = vid.reshape(-1, 3)
    nv = vid.max() + 1
    r = np.concatenate([t[:, 0], t[:, 1]])
    cc = np.concatenate([t[:, 1], t[:, 2]])
    g = coo_matrix((np.ones(len(r)), (r, cc)), shape=(nv, nv))
    _, lab = connected_components(g, directed=False)
    return lab[t[:, 0]]


def collidable(P):
    lo, hi = P.min(0), P.max(0)
    ext = hi - lo
    return ext[2] >= 2.5 and max(ext[0], ext[1]) >= 1.0


PER_OB = collections.Counter()
n_static_tris = 0
for o in static_obs:
    md = mesh_data(o)
    if md is None:
        continue
    groups = corners_for(md)
    if not groups:
        continue
    # route each triangle to its tile by centroid
    for kind, g in groups.items():
        c = g['P'].reshape(-1, 3, 3).mean(1)
        ti, tj = tile_of(c[:, :2])
        key = ti * 1000 + tj
        for k in np.unique(key):
            sel = np.repeat(key == k, 3)
            d = tiles[int(k)][kind]
            for kk in ('P', 'N', 'C', 'UV', 'X'):
                d[kk].append(g[kk][sel])
        n_static_tris += len(c)
        PER_OB[o.name] += len(c)
    # collision
    if o.data.name.startswith('batch_'):
        lab = component_ids(md)
        P3 = md['P'].reshape(-1, 3, 3)
        order = np.argsort(lab, kind='stable')
        labs = lab[order]
        cuts = np.flatnonzero(np.diff(labs)) + 1
        for grp in np.split(order, cuts):
            Pc = P3[grp].reshape(-1, 3)
            if collidable(Pc):
                add_collision(Pc)
    elif collidable(md['P']):
        add_collision(md['P'])
log('static tris', n_static_tris, 'tiles', len(tiles))
log('heaviest', PER_OB.most_common(25))

J['tiles'] = []
tot_v = 0
for k, kinds in sorted(tiles.items()):
    ti, tj = k // 1000, k % 1000
    groups = []
    for kind, d in kinds.items():
        g = {kk: np.concatenate(v) for kk, v in d.items()}
        g['P'] = flip(to_unity(g['P']))
        g['N'] = flip(to_unity(g['N']))
        for kk in ('C', 'UV', 'X'):
            g[kk] = flip(g[kk])
        groups.append((KIND_ID[kind], g))
    hdr = pack_mesh(groups)
    tot_v += hdr['vc']
    t = dict(i=int(ti), j=int(tj), mesh=hdr)
    if colls.get(k):
        Pc = np.concatenate(colls[k])
        Pc = flip(to_unity(Pc))
        Pq = np.round(Pc * 4) / 4      # 25 cm is plenty for physics
        t['col'] = pack_mesh([(0, dict(P=Pq))], with_attrs=False)
    J['tiles'].append(t)
log('tiles written, verts', tot_v, 'collision tiles', len(colls))

# ---------------------------------------------------------------- scatter
J['scatter'] = []
for key in scatter_keys:
    obs = by_mesh[key]
    md = mesh_data(obs[0], world=False)
    if md is None:
        continue
    groups = corners_for(md)
    if not groups:
        continue
    gl = []
    for kind, g in groups.items():
        g['P'] = flip(to_unity(g['P']))
        g['N'] = flip(to_unity(g['N']))
        for kk in ('C', 'UV', 'X'):
            g[kk] = flip(g[kk])
        gl.append((KIND_ID[kind], g))
    hdr = pack_mesh(gl)
    lo, hi = md['P'].min(0), md['P'].max(0)
    ext = hi - lo
    inst = []
    for o in obs:
        M = np.array(o.matrix_world, np.float64)
        # Unity matrix = S * M * S with S swapping y and z
        Sw = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], np.float64)
        U = Sw @ M @ Sw
        inst.append(U[:3, :4].T.ravel())     # column-major 3x4
    inst = np.array(inst, np.float32)
    tree = key.startswith('spr') or key.startswith('dead')
    small = max(ext) < 3.0
    collide = (not tree) and ext[2] >= 3.0 and max(ext[0], ext[1]) >= 2.0
    far = 140.0 if small else (130.0 if tree else 900.0)
    J['scatter'].append(dict(name=key, mesh=hdr, n=len(obs), m=BL.add(inst.tobytes()),
                             lo=[float(lo[0]), float(lo[2]), float(lo[1])], hi=[float(hi[0]), float(hi[2]), float(hi[1])],
                             collide=bool(collide), far=far, tree=bool(tree)))
    log('scatter', key, len(obs), 'x', hdr['vc'], 'verts', 'collide' if collide else '')

# ---------------------------------------------------------------- write
js = json.dumps(J, separators=(',', ':')).encode()
os.makedirs(OUT_DIR, exist_ok=True)
out = os.path.join(OUT_DIR, NAME + '.bytes')
with open(out, 'wb') as f:
    f.write(b'WMP1')
    f.write(struct.pack('<I', len(js)))
    f.write(js)
    pad = (-(8 + len(js))) % 4
    f.write(b'\0' * pad)
    for p in BL.parts:
        f.write(p)
log('turned outward', ORIENT_FLIPS[0], 'triangles in', ORIENT_FLIPS[1], 'pieces')
log('wrote', out, round(os.path.getsize(out) / 1e6, 1), 'MB')
