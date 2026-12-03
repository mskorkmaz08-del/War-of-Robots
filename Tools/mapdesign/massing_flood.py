"""Massing views of map 2 (flooded downtown) in Blender. Usage: python massing_flood.py out_prefix samples shots"""
import sys, math
import numpy as np
import bpy
from mathutils import Vector
import flood as F

prefix = sys.argv[1]
SAMPLES = int(sys.argv[2]) if len(sys.argv) > 2 else 16
SHOTS = sys.argv[3].split(',') if len(sys.argv) > 3 else ['aerial']
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def mat(name, c, rough=0.7, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*c, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    return m


GROUND = mat('ground', (0.16, 0.15, 0.14), 0.8)
CONC = mat('conc', (0.30, 0.30, 0.29), 0.75)
TOWER = mat('tower', (0.22, 0.25, 0.28), 0.35, 0.2)
RUB = mat('rubble', (0.25, 0.23, 0.21), 0.9)
ROAD = mat('road', (0.09, 0.09, 0.09), 0.6)
RUST = mat('rust', (0.20, 0.08, 0.04), 0.7, 0.3)
BLUE = mat('blue', (0.05, 0.25, 0.7), 0.5)
RED = mat('red', (0.7, 0.07, 0.05), 0.5)

# ground
xs, X, Z, H = F.grid(4.0, F.HALF + 120)
n = len(xs)
verts = np.stack([X.ravel(), Z.ravel(), H.ravel()], 1)
i = np.arange(n - 1)
a = (i[None, :] + i[:, None] * n).ravel()
faces = np.stack([a, a + 1, a + n + 1, a + n], 1)
me = bpy.data.meshes.new('ground')
me.from_pydata(verts.tolist(), [], faces.tolist())
me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
me.materials.append(GROUND)
o = bpy.data.objects.new('ground', me)
sc.collection.objects.link(o)

# water
bpy.ops.mesh.primitive_plane_add(size=2 * F.HALF + 240, location=(0, 0, F.WATER))
w = bpy.context.object
wm = bpy.data.materials.new('water')
wm.use_nodes = True
nt = wm.node_tree
b = nt.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (0.035, 0.05, 0.045, 1)
b.inputs['Roughness'].default_value = 0.08
nz = nt.nodes.new('ShaderNodeTexNoise')
nz.inputs['Scale'].default_value = 0.8
nz.inputs['Detail'].default_value = 6
tc = nt.nodes.new('ShaderNodeTexCoord')
nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
bump = nt.nodes.new('ShaderNodeBump')
bump.inputs['Strength'].default_value = 0.08
nt.links.new(nz.outputs['Fac'], bump.inputs['Height'])
nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
w.data.materials.append(wm)


def box(x, y, z0, sx, sy, sz, m, rx=0.0, ry=0.0, rz=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z0 + sz / 2))
    o = bpy.context.object
    o.scale = (sx, sy, sz)
    if rx or ry or rz:
        # tilt about the base centre
        o.location = (x, y, z0)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        me = o.data
        for v in me.vertices:
            v.co.z += sz / 2
        o.rotation_euler = (math.radians(rx), math.radians(ry), math.radians(rz))
    o.data.materials.append(m)
    return o


def gh(x, z):
    return float(F.ground(np.array(x), np.array(z)))


for bd in F.buildings():
    base = min(gh(bd.x, bd.z), F.WATER) if abs(bd.z) < F.TERRACE_EDGE else gh(bd.x, bd.z)
    base = F.STREET if abs(bd.z) < F.TERRACE_EDGE - 30 else gh(bd.x, bd.z)
    if bd.kind == 'rubble':
        box(bd.x, bd.z, base, bd.w, bd.d, bd.h, RUB, rx=4, ry=-3)
        continue
    m = TOWER if bd.kind in ('tower', 'leaning') else CONC
    box(bd.x, bd.z, base - 1, bd.w, bd.d, bd.h + 1, m, rx=bd.lean[0], ry=bd.lean[1])

# fallen tower lying across the river, half sunk
f = F.FALLEN
dx, dz = f['x1'] - f['x0'], f['z1'] - f['z0']
L = math.hypot(dx, dz)
bpy.ops.mesh.primitive_cube_add(size=1, location=((f['x0'] + f['x1']) / 2, (f['z0'] + f['z1']) / 2, F.STREET + f['h'] / 2 - 6))
o = bpy.context.object
o.scale = (f['w'], L, f['h'])
o.rotation_euler = (0, math.radians(6), -math.atan2(dx, dz))
o.data.materials.append(TOWER)
# stump of the fallen tower and its broken top in the rubble
box(f['x0'] - dx / L * 22, f['z0'] - dz / L * 22, F.STREET, 32, 32, 18, CONC)

# motorway deck on piers, two spans down
for z0, z1, broken in F.motorway_spans():
    for zz in (z0,):
        box(F.MOTORWAY_X, zz, min(gh(F.MOTORWAY_X, zz), F.STREET), 6, 3, F.MOTORWAY_Y - min(gh(F.MOTORWAY_X, zz), F.STREET) - 1.5, CONC)
    if broken:
        box(F.MOTORWAY_X, (z0 + z1) / 2, F.STREET, 30, z1 - z0 - 2, 2, CONC, rx=(18 if z0 > 0 else -18))
        continue
    box(F.MOTORWAY_X, (z0 + z1) / 2, F.MOTORWAY_Y - 1.5, 30, z1 - z0 - 0.3, 1.5, CONC)
    box(F.MOTORWAY_X - 14.5, (z0 + z1) / 2, F.MOTORWAY_Y, 1, z1 - z0, 1.1, CONC)
    box(F.MOTORWAY_X + 14.5, (z0 + z1) / 2, F.MOTORWAY_Y, 1, z1 - z0, 1.1, CONC)
# rail viaduct with a steel truss over the river
zr = float(F.river_z(F.RAIL_X))
for z0, z1 in F.rail_spans():
    if abs((z0 + z1) / 2 - zr) < 70:
        continue
    g = min(gh(F.RAIL_X, z0), F.STREET)
    box(F.RAIL_X, z0, g, 4, 4, F.RAIL_Y - g - 1.2, CONC)
    box(F.RAIL_X, (z0 + z1) / 2, F.RAIL_Y - 1.2, 16, z1 - z0 - 0.3, 1.2, CONC)
box(F.RAIL_X, zr, F.RAIL_Y - 1.2, 16, 140, 1.2, RUST)
for sx in (-8, 8):
    for k in range(15):
        zz = zr - 70 + k * 10
        bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=14, location=(F.RAIL_X + sx, zz + 5, F.RAIL_Y + 5))
        o = bpy.context.object
        o.rotation_euler = (math.radians(35 if k % 2 else -35), 0, 0)
        o.data.materials.append(RUST)
    box(F.RAIL_X + sx, zr, F.RAIL_Y + 10, 1, 140, 1, RUST)

# bases
ally, enemy, _, _ = F.bases()
for pts, m in ((ally, BLUE), (enemy, RED)):
    for x, z in pts:
        bpy.ops.mesh.primitive_cylinder_add(radius=3, depth=26, location=(x, z, gh(x, z) + 13))
        bpy.context.object.data.materials.append(m)

# overcast sky
world = bpy.data.worlds.new('w')
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs['Color'].default_value = (0.42, 0.46, 0.5, 1)
bg.inputs['Strength'].default_value = 1.2
sun = bpy.data.lights.new('sun', 'SUN')
sun.energy = 0.6
sun.angle = math.radians(25)
so = bpy.data.objects.new('sun', sun)
so.rotation_euler = (math.radians(40), 0, math.radians(30))
sc.collection.objects.link(so)
# mist
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 100))
hz = bpy.context.object
hz.scale = (3000, 3000, 220)
hm = bpy.data.materials.new('mist')
hm.use_nodes = True
hn = hm.node_tree
hn.nodes.remove(hn.nodes['Principled BSDF'])
vs = hn.nodes.new('ShaderNodeVolumePrincipled')
vs.inputs['Density'].default_value = 0.0006
vs.inputs['Color'].default_value = (0.75, 0.8, 0.85, 1)
hn.links.new(vs.outputs[0], hn.nodes['Material Output'].inputs['Volume'])
hz.data.materials.append(hm)

sc.render.engine = 'CYCLES'
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 1600, 900
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
cd = bpy.data.cameras.new('c')
cam = bpy.data.objects.new('c', cd)
sc.collection.objects.link(cam)
sc.camera = cam
cd.clip_end = 6000


def shoot(name, loc, tgt, lens):
    cam.location = loc
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    cd.lens = lens
    sc.render.filepath = f'{prefix}{name}.png'
    bpy.ops.render.render(write_still=True)


if 'aerial' in SHOTS:
    shoot('aerial', (-520, -900, 430), (0, -30, 0), 26)
if 'base' in SHOTS:
    shoot('base', (30, -440, F.TERRACE + 12), (-20, -100, 20), 22)
if 'fallen' in SHOTS:
    shoot('fallen', (-150, -78, 9), (0, 0, 4), 22)
if 'motorway' in SHOTS:
    shoot('motorway', (F.MOTORWAY_X + 5, -330, F.MOTORWAY_Y + 12), (F.MOTORWAY_X, 60, 14), 24)
