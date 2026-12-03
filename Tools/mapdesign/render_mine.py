"""
Detailed look-development renders of map 1 (abandoned open-pit mine) in Blender.
Usage: python render_mine.py land.npz out_prefix samples shots [robot.blend ...]
  land.npz from mine.full() (see landgen in the README): xs, H, col, mat, talus
"""
import sys, os, math, random, time
import numpy as np
import bpy
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'props'))
import mine
import proplib as P
import minekit as K
import kits

land, prefix = sys.argv[1], sys.argv[2]
SAMPLES = int(sys.argv[3]) if len(sys.argv) > 3 else 32
SHOTS = sys.argv[4].split(',') if len(sys.argv) > 4 else ['aerial']
ROBOTS = sys.argv[5:]
TEX = os.path.join(HERE, '..', '..', 'Assets', 'Textures', 'Pbr')

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
d = np.load(land)
xs, H, colr, matm, talus = d['xs'], d['H'].astype(np.float32), d['col'].astype(np.float32), d['mat'].astype(np.float32), d['talus'].astype(np.float32)
n = len(xs)
step = float(xs[1] - xs[0])


def ground(x, y):
    fx = (x - xs[0]) / step
    fy = (y - xs[0]) / step
    i, j = int(np.clip(fx, 0, n - 2)), int(np.clip(fy, 0, n - 2))
    u, v = fx - i, fy - j
    return float(H[j, i] * (1 - u) * (1 - v) + H[j, i + 1] * u * (1 - v) + H[j + 1, i] * (1 - u) * v + H[j + 1, i + 1] * u * v)


# ------------------------------------------------------------------ terrain
t0 = time.time()
X, Y = np.meshgrid(xs, xs)
co = np.stack([X.ravel(), Y.ravel(), H.ravel()], 1).astype(np.float32)
i = np.arange(n - 1)
a = (i[None, :] + i[:, None] * n).ravel()
quads = np.stack([a, a + 1, a + n + 1, a + n], 1).astype(np.int32)
me = bpy.data.meshes.new('land')
me.vertices.add(n * n)
me.vertices.foreach_set('co', co.ravel())
me.loops.add(quads.size)
me.loops.foreach_set('vertex_index', quads.ravel())
me.polygons.add(len(quads))
me.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype=np.int32))
me.polygons.foreach_set('loop_total', np.full(len(quads), 4, dtype=np.int32))
me.update(calc_edges=True)
me.polygons.foreach_set('use_smooth', np.ones(len(quads), dtype=bool))
for name, arr in (('Col', colr.reshape(-1, 3) ** 2.2), ('Mat', matm.reshape(-1, 3))):
    at = me.color_attributes.new(name, 'FLOAT_COLOR', 'POINT')
    rgba = np.concatenate([arr, np.ones((n * n, 1), np.float32)], 1).astype(np.float32)
    at.data.foreach_set('color', rgba.ravel())
land_ob = bpy.data.objects.new('land', me)
sc.collection.objects.link(land_ob)
print('terrain', n * n, 'verts', round(time.time() - t0, 1), 's', flush=True)


def img(name):
    p = os.path.join(TEX, name)
    im = bpy.data.images.load(p, check_existing=True)
    return im


def tex_mean(name):
    from PIL import Image
    a = np.asarray(Image.open(os.path.join(TEX, name)).convert('RGB'), np.float32) / 255.0
    return (a ** 2.2).mean()


def terrain_material():
    mat = bpy.data.materials.new('terrain')
    mat.use_nodes = True
    nt = mat.node_tree
    N, L = nt.nodes, nt.links
    bsdf = N['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.92
    tc = N.new('ShaderNodeTexCoord')

    def layer(name, scale):
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (1 / scale, 1 / scale, 1 / scale)
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        t = N.new('ShaderNodeTexImage')
        t.image = img(name)
        t.projection = 'BOX'
        t.projection_blend = 0.3
        L.new(mp.outputs['Vector'], t.inputs['Vector'])
        k = N.new('ShaderNodeVectorMath')
        k.operation = 'SCALE'
        k.inputs['Scale'].default_value = 0.5 / tex_mean(name)   # texture as detail around 0.5
        L.new(t.outputs['Color'], k.inputs[0])
        return k.outputs[0], t
    rock, rock_t = layer('terrain_cliff_albedo.jpg', 9.0)
    rock2, _ = layer('terrain_rock_albedo.jpg', 3.0)
    grav, grav_t = layer('terrain_gravel_albedo.jpg', 3.5)
    dirt, _ = layer('terrain_dirt_albedo.jpg', 6.0)
    road, _ = layer('terrain_gravel_albedo.jpg', 2.0)
    vc = N.new('ShaderNodeVertexColor')
    vc.layer_name = 'Col'
    mm = N.new('ShaderNodeVertexColor')
    mm.layer_name = 'Mat'
    sep = N.new('ShaderNodeSeparateColor')
    L.new(mm.outputs['Color'], sep.inputs[0])
    # big-scale noise to break the flat-ground texture repeats
    nz = N.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 0.05
    nz.inputs['Detail'].default_value = 6
    L.new(tc.outputs['Object'], nz.inputs['Vector'])

    def mixv(a, b, fac):
        m = N.new('ShaderNodeMix')
        m.data_type = 'RGBA'
        L.new(fac, m.inputs['Factor'])
        L.new(a, m.inputs['A'])
        L.new(b, m.inputs['B'])
        return m.outputs['Result']
    flat = mixv(grav, dirt, nz.outputs['Fac'])
    rocks = mixv(rock, rock2, nz.outputs['Fac'])
    base = mixv(flat, rocks, sep.outputs['Red'])
    base = mixv(base, road, sep.outputs['Green'])
    mul = N.new('ShaderNodeVectorMath')
    mul.operation = 'MULTIPLY'
    L.new(vc.outputs['Color'], mul.inputs[0])
    L.new(base, mul.inputs[1])
    two = N.new('ShaderNodeVectorMath')
    two.operation = 'SCALE'
    two.inputs['Scale'].default_value = 2.0
    L.new(mul.outputs[0], two.inputs[0])
    L.new(two.outputs[0], bsdf.inputs['Base Color'])
    # damp: darker and a bit glossier
    rr = N.new('ShaderNodeMapRange')
    rr.inputs['To Min'].default_value = 0.92
    rr.inputs['To Max'].default_value = 0.6
    L.new(sep.outputs['Blue'], rr.inputs['Value'])
    L.new(rr.outputs['Result'], bsdf.inputs['Roughness'])
    # bump from the albedo luminance
    bw = N.new('ShaderNodeRGBToBW')
    L.new(base, bw.inputs[0])
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.6
    bump.inputs['Distance'].default_value = 0.15
    L.new(bw.outputs[0], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


land_ob.data.materials.append(terrain_material())

# outer land beyond the mesh edge
FAR = bpy.data.materials.new('far')
FAR.use_nodes = True
FAR.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.30, 0.20, 0.12, 1)
E, B = float(xs[-1]) - 25, 9000.0
EDGE_H = float(np.mean(np.concatenate([H[0], H[-1], H[:, 0], H[:, -1]]))) - 1.0
for (x0, x1, y0, y1) in ((-B, B, E, B), (-B, B, -B, -E), (-B, -E, -E, E), (E, B, -E, E)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, EDGE_H - 2.5))
    o = bpy.context.object
    o.scale = (x1 - x0, y1 - y0, 1)
    o.data.materials.append(FAR)

# sump water: milky turquoise mine water
cx, cy, rx, ry = mine.SUMP
bpy.ops.mesh.primitive_circle_add(vertices=96, radius=1, fill_type='NGON', location=(cx, cy, -mine.DEPTH - 0.4))
w = bpy.context.object
w.scale = (rx * 1.15, ry * 1.15, 1)
wm = bpy.data.materials.new('water')
wm.use_nodes = True
wb = wm.node_tree.nodes['Principled BSDF']
wb.inputs['Base Color'].default_value = (0.03, 0.17, 0.15, 1)
wb.inputs['Roughness'].default_value = 0.06
wb.inputs['Specular IOR Level'].default_value = 0.6
w.data.materials.append(wm)


# ------------------------------------------------------------------ props
def weathered_material():
    """Vertex colour + rust blotches, rust streaks running down, dust settled on top faces."""
    mat = bpy.data.materials.new('weathered')
    mat.use_nodes = True
    nt = mat.node_tree
    N, L = nt.nodes, nt.links
    bsdf = N['Principled BSDF']
    vc = N.new('ShaderNodeVertexColor')
    vc.layer_name = 'Col'
    tc = N.new('ShaderNodeTexCoord')
    geo = N.new('ShaderNodeNewGeometry')
    # rust blotches
    n1 = N.new('ShaderNodeTexNoise')
    n1.inputs['Scale'].default_value = 0.22
    n1.inputs['Detail'].default_value = 10
    n1.inputs['Roughness'].default_value = 0.65
    L.new(tc.outputs['Object'], n1.inputs['Vector'])
    r1 = N.new('ShaderNodeMapRange')
    r1.inputs['From Min'].default_value = 0.63
    r1.inputs['From Max'].default_value = 0.71
    L.new(n1.outputs['Fac'], r1.inputs['Value'])
    # streaks: noise squashed vertically
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (3.0, 3.0, 0.08)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    n2 = N.new('ShaderNodeTexNoise')
    n2.inputs['Scale'].default_value = 1.0
    n2.inputs['Detail'].default_value = 4
    L.new(mp.outputs['Vector'], n2.inputs['Vector'])
    r2 = N.new('ShaderNodeMapRange')
    r2.inputs['From Min'].default_value = 0.5
    r2.inputs['From Max'].default_value = 0.7
    L.new(n2.outputs['Fac'], r2.inputs['Value'])
    rust_c = N.new('ShaderNodeMix')
    rust_c.data_type = 'RGBA'
    L.new(r1.outputs['Result'], rust_c.inputs['Factor'])
    L.new(vc.outputs['Color'], rust_c.inputs['A'])
    rust_c.inputs['B'].default_value = (0.19, 0.065, 0.022, 1)
    streak = N.new('ShaderNodeMix')
    streak.data_type = 'RGBA'
    streak.blend_type = 'MULTIPLY'
    sf = N.new('ShaderNodeMath')
    sf.operation = 'MULTIPLY'
    sf.inputs[1].default_value = 0.75
    L.new(r2.outputs['Result'], sf.inputs[0])
    L.new(sf.outputs[0], streak.inputs['Factor'])
    L.new(rust_c.outputs['Result'], streak.inputs['A'])
    streak.inputs['B'].default_value = (0.22, 0.1, 0.05, 1)
    # dust on up-facing surfaces
    sepn = N.new('ShaderNodeSeparateXYZ')
    L.new(geo.outputs['Normal'], sepn.inputs[0])
    dr = N.new('ShaderNodeMapRange')
    dr.inputs['From Min'].default_value = 0.45
    dr.inputs['From Max'].default_value = 0.95
    dr.inputs['To Max'].default_value = 0.75
    L.new(sepn.outputs['Z'], dr.inputs['Value'])
    dust = N.new('ShaderNodeMix')
    dust.data_type = 'RGBA'
    L.new(dr.outputs['Result'], dust.inputs['Factor'])
    L.new(streak.outputs['Result'], dust.inputs['A'])
    dust.inputs['B'].default_value = (0.36, 0.25, 0.16, 1)
    L.new(dust.outputs['Result'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.78
    bsdf.inputs['Metallic'].default_value = 0.3
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    L.new(n1.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


WMAT = weathered_material()
_mesh_cache = {}


def prop_mesh(key, build, ao=True):
    if key in _mesh_cache:
        return _mesh_cache[key]
    m = build()
    f = P.finalize(m, rays=12, dist=8.0) if ao else P.finalize(m, rays=4, dist=2.0)
    me = bpy.data.meshes.new(key)
    tris = []
    for fc in f.f:
        for k in range(1, len(fc) - 1):
            tris.append((fc[0], fc[k], fc[k + 1]))
    me.from_pydata([tuple(p) for p in f.v], [], tris)
    at = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
    cc = np.array([c[:3] for c in f.c], np.float32) ** 2.2
    at.data.foreach_set('color', np.concatenate([cc, np.ones((len(cc), 1), np.float32)], 1).ravel())
    me.normals_split_custom_set_from_vertices([tuple(nn) for nn in f.n])
    me.materials.append(WMAT)
    _mesh_cache[key] = me
    return me


def place(key, build, x, y, rot=0.0, z=None, sink=0.0, tilt=(0.0, 0.0), scale=1.0):
    me = prop_mesh(key, build)
    o = bpy.data.objects.new(key, me)
    sc.collection.objects.link(o)
    zz = ground(x, y) if z is None else z
    o.location = (x, y, zz - sink)
    o.rotation_euler = (math.radians(tilt[0]), math.radians(tilt[1]), math.radians(rot))
    o.scale = (scale, scale, scale)
    return o


rnd = random.Random(7)
t0 = time.time()

# bucket-wheel excavator on the west wall, boom collapsed onto the bench below
ex, ey, hd = mine.EXCAVATOR
a = math.radians(hd)
g0 = ground(ex, ey)
boom = -17.0
for _ in range(4):
    reach = 14 + 74 * math.cos(math.radians(boom)) + 2
    gw = ground(ex + math.cos(a) * reach, ey + math.sin(a) * reach) - g0
    sb = max(-0.95, min(0.3, (gw - 4.5 + 1.5) / 74))
    boom = math.degrees(math.asin(sb))
print('excavator boom', round(boom, 1), 'deg', flush=True)
place('bwe', lambda: K.bucket_wheel_excavator(1, boom_deg=boom), ex, ey, hd)
for k, (dd, side) in enumerate(((86, 9), (92, -10), (80, 14))):
    place('bucket%d' % k, lambda k=k: K.bucket(20 + k), ex + math.cos(a) * dd - math.sin(a) * side, ey + math.sin(a) * dd + math.cos(a) * side,
          rnd.uniform(0, 360), tilt=(rnd.uniform(-25, 25), rnd.uniform(-30, 30)), sink=0.4)

# haul trucks: some on the floor, one on its side, a line abandoned on the ramp
trucks = [
    ('truckA', lambda: K.haul_truck(2, flat=(1,)), -120, -60, 35, (0, 0)),
    ('truckB', lambda: K.haul_truck(3, missing=(4, 5), raise_deg=38), 40, 70, 200, (0, 0)),
    ('truckC', lambda: K.haul_truck(4, flat=(0, 3)), 120, 40, 280, (0, 0)),
    ('truckD', lambda: K.haul_truck(5, missing=(0,), flat=(2,)), -150, 30, 140, (0, 0)),
    ('truckE', lambda: K.haul_truck(6), -60, 85, 95, (96, 0)),     # rolled onto its side
]
for key, fn, x, y, r, tl in trucks:
    place(key, fn, x, y, r, tilt=tl, sink=(-3.9 if tl[0] else 0.25))
pts, hs = mine.ramp_path(0)
for k, idx in enumerate((60, 95, 150, 230)):
    p, q = pts[idx], pts[idx + 3]
    heading = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
    off = 9 if k % 2 else -8
    nx_, ny_ = -(q[1] - p[1]), (q[0] - p[0])
    ln = math.hypot(nx_, ny_)
    x, y = p[0] + nx_ / ln * off, p[1] + ny_ / ln * off
    place('rampT%d' % k, lambda k=k: K.haul_truck(30 + k, flat=((k % 3),), missing=((5,) if k == 2 else ()), raise_deg=(25 if k == 1 else 0)), x, y,
          heading + rnd.uniform(-12, 12), sink=0.3)
pts1, _ = mine.ramp_path(1)
for k, idx in enumerate((80, 170, 260)):
    p, q = pts1[idx], pts1[idx + 3]
    heading = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
    place('rampU%d' % k, lambda k=k: K.haul_truck(40 + k, flat=((k + 1) % 4,)), p[0], p[1], heading + 180 + rnd.uniform(-15, 15), sink=0.3)

# drill rigs left on the benches and the Saddle
for k, (x, y, r, mast) in enumerate(((150, -190, 20, 78), (-210, -150, 120, 90), (232, 70, 260, 70), (-180, 200, 300, 12))):
    place('drill%d' % k, lambda k=k, mast=mast: K.drill_rig(50 + k, mast), x, y, r, sink=0.2)

# crusher plant on the west rim
px, py = mine.PLANT
place('crusher', lambda: K.crusher_house(5), px + 10, py - 45, 0)
place('screen', lambda: K.screen_house(6), px - 45, py - 60, 90)
place('ttower', lambda: K.transfer_tower(7), px + 40, py + 5, 0)
place('ttower2', lambda: K.transfer_tower(8, h=24), px - 30, py + 62, 30)
for k, (dx, dy, b) in enumerate(((-52, 20, 0.0), (-30, 28, 0.0), (-8, 36, 0.0), (18, 46, 1.0))):
    place('silo%d' % k, lambda k=k, b=b: K.silo(60 + k, buckled=b), px + dx, py + dy, rnd.uniform(0, 360))
# conveyor from the excavator up to the plant, and the overland one, partly collapsed
c0 = Vector((ex - 25, ey - 20, 0))
c1 = Vector((px + 30, py - 5, 0))
cv = place('conv1', lambda: K.conveyor_run(70, (0, 0, 0), (float((c1 - c0).length), 0, 0), h=9, collapsed=(0.45, 0.62)),
           c0.x, c0.y, math.degrees(math.atan2(c1.y - c0.y, c1.x - c0.x)), z=max(ground(c0.x, c0.y), ground(c1.x, c1.y)))
c2 = Vector((px - 30, py + 60, 0))
c3 = Vector((-660, 250, 0))
place('conv2', lambda: K.conveyor_run(71, (0, 0, 0), (float((c3 - c2).length), 0, 0), h=10, collapsed=(0.3, 0.42)),
      c2.x, c2.y, math.degrees(math.atan2(c3.y - c2.y, c3.x - c2.x)))
# ore stockpile under the overland conveyor
place('stock', lambda: (lambda m: (P.blob(m, (0, 0, 0), (34, 30, 17), K.col(0.36, 0.27, 0.21), random.Random(3), lumpy=0.22, sub=4, flatten_bottom=0.05), m)[1])(P.M()),
      px - 70, py + 210, 0, sink=2)

# base workshops, yards and junk
for team, (bx, by) in ((0, (0, -mine.BASE_Z)), (1, (0, mine.BASE_Z))):
    s = 1 if team == 0 else -1
    rot = 180 if team == 0 else 0
    for k, dx in enumerate((-95, 0, 95)):
        place('shed%d%d' % (team, k), lambda k=k, team=team: K.workshop(80 + k + team * 5), bx + dx * s, by - 55 * s, rot, sink=0.1)
    for k in range(5):
        place('tyre%d%d' % (team, k), lambda k=k: K.mining_tyre(90 + k, flat=0.0), bx + s * (140 + k * 4.5), by - s * (20 + k * 1.5), 90 + rnd.uniform(-10, 10),
              tilt=((rnd.uniform(-8, 8)), 0))
    for k in range(4):
        place('drums%d%d' % (team, k), lambda k=k: K.drums(100 + k), bx + s * rnd.uniform(-160, 160), by - s * rnd.uniform(-10, 30), rnd.uniform(0, 360))
    place('lt%d' % team, lambda: K.light_tower(110), bx + s * 60, by + s * 40, rnd.uniform(0, 360))
    place('scrap%d' % team, lambda team=team: K.scrap_pile(120 + team, 7), bx - s * 150, by - s * 10, rnd.uniform(0, 360))
    for k in range(3):
        place('cont%d%d' % (team, k), lambda k=k: kits.container(130 + k, colour=K.weathered(K.PAINT if k else K.CLAD_R, random.Random(k), 0.7)),
              bx + s * (180 + k * 3), by - s * (55 + k * 3.2), 90 + rnd.uniform(-6, 6), sink=0.05)
    place('fence%d' % team, lambda: K.fence(140, 90), bx - 45, by + s * 70, 0)
    place('truckY%d' % team, lambda team=team: K.haul_truck(150 + team, missing=(2,), flat=(4,)), bx + s * 45, by + s * 18, 90 * s + 20)
# power line poles to the plant, leaning
for k in range(10):
    t = k / 9
    x = -560 + t * 120
    y = -560 + t * 480
    place('pole%d' % k, lambda k=k: K.pole(160 + k, lean=rnd.uniform(-9, 9)), x, y, 90 + rnd.uniform(-10, 10))
# scattered junk in the pit
for k in range(10):
    ang = rnd.uniform(0, 6.28)
    rr = rnd.uniform(0.2, 0.9)
    place('pitdrums%d' % k, lambda k=k: K.drums(200 + k, 4), math.cos(ang) * mine.PIT_A * rr, math.sin(ang) * mine.PIT_B * rr, rnd.uniform(0, 360))
# cover, laid out the way a real mine would have it (mine.covers())
for ci, (kind, x, y, hd_, ex_) in enumerate(mine.covers()):
    if kind == 'windrow':
        x1, y1 = ex_
        L_ = math.hypot(x1 - x, y1 - y)
        npc = max(1, int(L_ / 7.5))
        head = math.degrees(math.atan2(y1 - y, x1 - x))
        for q in range(npc):
            t = (q + 0.5) / npc
            place('wrow%d' % ((ci + q) % 5), lambda v=(ci + q) % 5: K.windrow_piece(500 + v), x + (x1 - x) * t, y + (y1 - y) * t,
                  head + rnd.uniform(-6, 6), sink=0.4)
    elif kind == 'muck':
        place('muck%d' % (ci % 3), lambda v=ci % 3: K.muck_pile(520 + v), x, y, hd_, sink=0.5)
    elif kind == 'containers':
        a_ = math.radians(hd_)
        for q in range(4):
            off = (q - 1.5) * 2.6
            cx, cy = x - math.sin(a_) * off, y + math.cos(a_) * off
            g_ = ground(cx, cy)
            for lv in range(ex_ if q % 3 else 1):
                place('cnt%d' % ((ci + q + lv) % 6), lambda v=(ci + q + lv) % 6: kits.container(540 + v, colour=K.weathered(
                      [K.PAINT, K.CLAD_R, K.CLAD_B, K.GREYP, K.PAINT_D, K.CLAD][v], random.Random(v), 0.7)),
                      cx, cy, hd_ + rnd.uniform(-2, 2), z=g_ + lv * 2.6 + 0.02)
    elif kind == 'tyres':
        for q in range(ex_):
            place('tst%d' % (q % 3), lambda v=q % 3: K.tyre_stack(560 + v), x + (q % 3) * 5.2, y + (q // 3) * 5.2, rnd.uniform(0, 360))
    elif kind == 'fuel':
        place('fuel', lambda: K.fuel_farm(570, ex_), x, y, hd_, sink=0.1)
    elif kind == 'magazine':
        place('mag', lambda: K.magazine(575), x, y, hd_, sink=0.3)
    elif kind == 'bays':
        place('bays', lambda: K.lego_bays(580), x, y, hd_, sink=0.05)
    elif kind == 'jersey':
        place('jer%d' % (ci % 3), lambda v=ci % 3: P.jersey(590 + v), x, y, hd_ + rnd.uniform(-4, 4))
print('props', round(time.time() - t0, 1), 's', flush=True)

# ------------------------------------------------------------------ rocks
t0 = time.time()
rock_meshes = []
for k in range(10):
    s = 2.0 + k * 0.6
    rock_meshes.append(prop_mesh('rock%d' % k, lambda k=k, s=s: P.rock_cluster(300 + k, s, base=(0.48, 0.40, 0.33), top=(0.62, 0.52, 0.40), top_amt=0.6, strata=0.4), ao=False))
small = [prop_mesh('pebble%d' % k, lambda k=k: P.rock(400 + k, 0.9 + k * 0.2, base=(0.5, 0.42, 0.35), top=(0.62, 0.52, 0.4), top_amt=0.5), ao=False) for k in range(6)]
rng = np.random.default_rng(5)
cand = np.argwhere(talus > 0.35)
cand = cand[matm[cand[:, 0], cand[:, 1], 1] < 0.2]
pick = cand[rng.choice(len(cand), size=min(650, len(cand)), replace=False)]
cnt = 0
for j, i2 in pick:
    x, y = float(xs[i2]) + rng.uniform(-step / 2, step / 2), float(xs[j]) + rng.uniform(-step / 2, step / 2)
    me = rock_meshes[rng.integers(0, 6)] if rng.random() < 0.15 else small[rng.integers(0, 6)]
    o = bpy.data.objects.new('rock', me)
    sc.collection.objects.link(o)
    o.location = (x, y, ground(x, y) - 0.3)
    o.rotation_euler = (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 6.28))
    s = rng.uniform(0.6, 1.4)
    o.scale = (s, s, s)
    cnt += 1
# loose boulders all over the benches and floor
for k in range(700):
    x, y = rng.uniform(-mine.PIT_A, mine.PIT_A), rng.uniform(-mine.PIT_B, mine.PIT_B)
    if mine.rho(np.array(x), np.array(y)) > 1.0:
        continue
    if matm[int((y - xs[0]) / step), int((x - xs[0]) / step), 1] > 0.2:
        continue
    me = small[rng.integers(0, 6)] if rng.random() < 0.7 else rock_meshes[rng.integers(0, 6)]
    o = bpy.data.objects.new('rock', me)
    sc.collection.objects.link(o)
    o.location = (x, y, ground(x, y) - 0.3)
    o.rotation_euler = (0, 0, rng.uniform(0, 6.28))
    s = rng.uniform(0.5, 1.2)
    o.scale = (s, s, s)
    cnt += 1
# dry scrub on the rim land and the quieter benches; more stones on the rim
shrubs = [prop_mesh('shrub%d' % k, lambda k=k: K.dry_shrub(500 + k, 0.9 + 0.25 * k), ao=False) for k in range(6)]
gzs, gxs = np.gradient(H, step)
slope = np.hypot(gxs, gzs)
for k in range(5000):
    x, y = rng.uniform(-680, 680), rng.uniform(-680, 680)
    i2, j = int((x - xs[0]) / step), int((y - xs[0]) / step)
    if slope[j, i2] > 0.35:
        continue
    rr_ = float(mine.rho(np.array(x), np.array(y)))
    if rr_ < 1.0 and rng.random() < 0.75:
        continue
    near_base = min(abs(y - mine.BASE_Z), abs(y + mine.BASE_Z)) < 90 and abs(x) < 220
    if near_base and rng.random() < 0.8:
        continue
    me = shrubs[rng.integers(0, 6)] if rng.random() < 0.8 else small[rng.integers(0, 6)]
    o = bpy.data.objects.new('shrub', me)
    sc.collection.objects.link(o)
    o.location = (x, y, ground(x, y) - 0.15)
    o.rotation_euler = (0, 0, rng.uniform(0, 6.28))
    s = rng.uniform(0.6, 1.5)
    o.scale = (s, s, s)
    cnt += 1
for k in range(9000):
    x, y = rng.uniform(-680, 680), rng.uniform(-680, 680)
    me = small[rng.integers(0, 6)]
    o = bpy.data.objects.new('stone', me)
    sc.collection.objects.link(o)
    o.location = (x, y, ground(x, y) - 0.1)
    o.rotation_euler = (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 6.28))
    s = rng.uniform(0.2, 0.6)
    o.scale = (s, s, s)
print('rocks', cnt, round(time.time() - t0, 1), 's', flush=True)

# ------------------------------------------------------------------ robots for scale
robot_objs = []


def add_robot(path, x, y, yaw, scale=1.4):
    with bpy.data.libraries.load(path) as (src, dst):
        dst.objects = list(src.objects)
    root = bpy.data.objects.new('robot_root', None)
    sc.collection.objects.link(root)
    for o in dst.objects:
        if o is None or o.type not in ('MESH', 'EMPTY'):
            continue
        sc.collection.objects.link(o)
        if o.parent is None:
            o.parent = root
    root.location = (x, y, ground(x, y))
    root.rotation_euler = (0, 0, math.radians(yaw))
    root.scale = (scale, scale, scale)
    robot_objs.append(root)
    return root


# ------------------------------------------------------------------ light, sky, dust
world = bpy.data.worlds.new('w')
sc.world = world
world.use_nodes = True
wn = world.node_tree
sky = wn.nodes.new('ShaderNodeTexSky')
try:
    sky.sky_type = 'MULTIPLE_SCATTERING'
except Exception:
    sky.sky_type = 'NISHITA'
SUN_EL, SUN_AZ = float(os.environ.get('SUN_EL', '12')), float(os.environ.get('SUN_AZ', '290'))   # low sun, compass bearing (WNW)
sky.sun_elevation = math.radians(SUN_EL)
sky.sun_rotation = math.radians(SUN_AZ)
sky.altitude = 600
sky.air_density = 1.4
sky.aerosol_density = 6.0
sky.ozone_density = 1.0
bg = wn.nodes['Background']
wn.links.new(sky.outputs['Color'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = 0.18
sun = bpy.data.lights.new('sun', 'SUN')
sun.energy = 4.2
sun.color = (1.0, 0.80, 0.58)
sun.angle = math.radians(1.2)
so = bpy.data.objects.new('sun', sun)
sv = Vector((math.sin(math.radians(SUN_AZ)) * math.cos(math.radians(SUN_EL)), math.cos(math.radians(SUN_AZ)) * math.cos(math.radians(SUN_EL)), math.sin(math.radians(SUN_EL))))
so.rotation_euler = (-sv).to_track_quat('-Z', 'Y').to_euler()
sc.collection.objects.link(so)

# dust: thick near the ground, thinning with height; heavier down in the pit
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 60))
hz = bpy.context.object
hz.scale = (2600, 2600, 260)
hm = bpy.data.materials.new('dust')
hm.use_nodes = True
hn = hm.node_tree
hn.nodes.remove(hn.nodes['Principled BSDF'])
vs = hn.nodes.new('ShaderNodeVolumePrincipled')
vs.inputs['Color'].default_value = (0.92, 0.72, 0.50, 1)
vs.inputs['Anisotropy'].default_value = 0.55
tc = hn.nodes.new('ShaderNodeTexCoord')
sep = hn.nodes.new('ShaderNodeSeparateXYZ')
hn.links.new(tc.outputs['Object'], sep.inputs[0])
rr = hn.nodes.new('ShaderNodeMapRange')         # object z -0.5..0.5 -> world -70..190
rr.inputs['From Min'].default_value = -0.5
rr.inputs['From Max'].default_value = 0.1
rr.inputs['To Min'].default_value = float(os.environ.get('DUST', '0.0011'))
rr.inputs['To Max'].default_value = 0.00008
hn.links.new(sep.outputs['Z'], rr.inputs['Value'])
nz = hn.nodes.new('ShaderNodeTexNoise')          # drifting clouds of dust
nz.inputs['Scale'].default_value = 6.0
nz.inputs['Detail'].default_value = 3
hn.links.new(tc.outputs['Object'], nz.inputs['Vector'])
nr = hn.nodes.new('ShaderNodeMapRange')
nr.inputs['From Min'].default_value = 0.35
nr.inputs['From Max'].default_value = 0.7
nr.inputs['To Min'].default_value = 0.35
nr.inputs['To Max'].default_value = 1.8
hn.links.new(nz.outputs['Fac'], nr.inputs['Value'])
mulv = hn.nodes.new('ShaderNodeMath')
mulv.operation = 'MULTIPLY'
hn.links.new(rr.outputs['Result'], mulv.inputs[0])
hn.links.new(nr.outputs['Result'], mulv.inputs[1])
hn.links.new(mulv.outputs[0], vs.inputs['Density'])
hn.links.new(vs.outputs[0], hn.nodes['Material Output'].inputs['Volume'])
hz.data.materials.append(hm)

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
sc.view_settings.exposure = float(os.environ.get('EXPOSURE', '0.0'))
cam_d = bpy.data.cameras.new('cam')
cam = bpy.data.objects.new('cam', cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
cam_d.clip_end = 8000


def shoot(name, loc, target, lens, robots=()):
    for r in robot_objs:
        r.hide_render = True
        for ch in r.children_recursive:
            ch.hide_render = True
    for path, x, y, yaw in robots:
        add_robot(path, x, y, yaw)
    lx, ly, lz = loc
    if lz is None or isinstance(lz, str):
        lz = ground(lx, ly) + float(lz or 12)
    tx, ty, tz = target
    if tz is None or isinstance(tz, str):
        tz = ground(tx, ty) + float(tz or 0)
    cam.location = (lx, ly, lz)
    dv = Vector((tx - lx, ty - ly, tz - lz))
    cam.rotation_euler = dv.to_track_quat('-Z', 'Y').to_euler()
    cam_d.lens = lens
    sc.render.filepath = f'{prefix}{name}.png'
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print('shot', name, round(time.time() - t, 1), 's', flush=True)


R0 = ROBOTS[0] if ROBOTS else None
R1 = ROBOTS[1] if len(ROBOTS) > 1 else R0
if 'aerial' in SHOTS:
    shoot('aerial', (-430, -820, 360), (-40, -20, -50), 26)
if 'gate' in SHOTS:
    shoot('gate', (40, -292, '13'), (-210, 40, -45), 20,
          robots=[(R0, -25, -235, 25)] if R0 else [])
if 'floor' in SHOTS:
    shoot('floor', (-150, -30, '7'), (-300, 70, -25), 20,
          robots=[(R1, -195, 5, 120)] if R1 else [])
if 'saddle' in SHOTS:
    shoot('saddle', (236, -215, '10'), (225, 120, '-6'), 22,
          robots=[(R0, 245, -150, 10)] if R0 else [])
if 'plant' in SHOTS:
    shoot('plant', (-590, 120, '10'), (-455, -30, '14'), 20,
          robots=[(R1, -548, 70, 300)] if R1 else [])
if 'ramp' in SHOTS:
    p = mine.ramp_path(0)[0]
    shoot('ramp', (float(p[250][0]), float(p[250][1]), '10'), (float(p[90][0]), float(p[90][1]), '2'), 22)
