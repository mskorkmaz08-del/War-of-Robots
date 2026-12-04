"""Bird's-eye massing render of the map-1 terrain in Blender (bpy).
Usage: python birdseye.py land.npz out_prefix"""
import sys
import math
import numpy as np
import bpy
import mine

data = np.load(sys.argv[1])
prefix = sys.argv[2]
xs, H, col = data["xs"], data["H"], data["col"]
k = 1                                   # 2 m grid -> 4 m mesh
xs, H, col = xs[::k], H[::k, ::k], col[::k, ::k]
n = len(xs)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---- terrain mesh ----------------------------------------------------------
X, Z = np.meshgrid(xs, xs)
verts = np.stack([X.ravel(), Z.ravel(), H.ravel()], 1)   # blender: z up, y = north
i = np.arange(n - 1)
a = (i[None, :] + i[:, None] * n).ravel()
faces = np.stack([a, a + 1, a + n + 1, a + n], 1)
me = bpy.data.meshes.new("land")
me.from_pydata(verts.tolist(), [], faces.tolist())
attr = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
rgba = np.concatenate([col.reshape(-1, 3) ** 2.2, np.ones((n * n, 1))], 1).astype(np.float32)
attr.data.foreach_set("color", rgba.ravel())
ob = bpy.data.objects.new("land", me)
sc.collection.objects.link(ob)
me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))

mat = bpy.data.materials.new("landmat")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
vc = nt.nodes.new("ShaderNodeVertexColor")
vc.layer_name = "Col"
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 0.4
noise.inputs["Detail"].default_value = 8
mix = nt.nodes.new("ShaderNodeMixRGB")
mix.blend_type = "MULTIPLY"
mix.inputs["Fac"].default_value = 0.35
nt.links.new(vc.outputs["Color"], mix.inputs[1])
nt.links.new(noise.outputs["Color"], mix.inputs[2])
nt.links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.95
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.3
nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
me.materials.append(mat)


def solid(name, c, rough=0.7, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


YEL = solid("yel", (0.55, 0.36, 0.05), 0.6, 0.3)
GREY = solid("grey", (0.30, 0.31, 0.32), 0.6, 0.5)
RUST = solid("rust", (0.30, 0.14, 0.07), 0.8)
WATER = solid("water", (0.04, 0.12, 0.11), 0.05)
BLUE = solid("blue", (0.05, 0.25, 0.7), 0.5)
REDM = solid("red", (0.7, 0.07, 0.05), 0.5)


def ground(x, z):
    j = np.argmin(np.abs(xs - x))
    i = np.argmin(np.abs(xs - z))
    return float(H[i, j])


def box(x, z, sx, sz, sy, m, y=None, rot=0.0):
    y = ground(x, z) if y is None else y
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, z, y + sy / 2), rotation=(0, 0, math.radians(rot)))
    o = bpy.context.object
    o.scale = (sx, sz, sy)
    o.data.materials.append(m)
    return o


def cyl(x, z, r, h, m, y=None, rot=None, verts=24):
    y = ground(x, z) if y is None else y
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, vertices=verts, location=(x, z, y + h / 2))
    o = bpy.context.object
    if rot:
        o.rotation_euler = rot
    o.data.materials.append(m)
    return o


# far land beyond the mesh
FAR = solid("far", (0.42, 0.33, 0.24), 0.95)
E, B = 676.0, 9000.0
for (x0, x1, y0, y1) in ((-B, B, E, B), (-B, B, -B, -E), (-B, -E, -E, E), (E, B, -E, E)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, 24))
    o = bpy.context.object
    o.scale = (x1 - x0, y1 - y0, 1)
    o.data.materials.append(FAR)

# sump lake
cx, cz, rx, rz = mine.SUMP
bpy.ops.mesh.primitive_circle_add(vertices=48, radius=1, fill_type="NGON", location=(cx, cz, -mine.DEPTH + 0.6))
o = bpy.context.object
o.scale = (rx, rz, 1)
o.data.materials.append(WATER)

# bucket-wheel excavator (massing only)
ex, ez, hd = mine.EXCAVATOR
g = ground(ex, ez)
box(ex, ez, 46, 36, 30, YEL, y=g + 6, rot=hd)              # superstructure
box(ex, ez, 40, 30, 6, GREY, y=g, rot=hd)                   # crawlers
box(ex, ez, 6, 6, 40, YEL, y=g + 36, rot=hd)                # mast
a = math.radians(hd)
L = 110
bx, bz = ex + math.cos(a) * L / 2, ez + math.sin(a) * L / 2
bpy.ops.mesh.primitive_cube_add(size=1, location=(bx, bz, g + 34))
o = bpy.context.object
o.scale = (L, 7, 7)
o.rotation_euler = (0, math.radians(8), a)
o.data.materials.append(YEL)
wx, wz = ex + math.cos(a) * (L + 4), ez + math.sin(a) * (L + 4)
bpy.ops.mesh.primitive_torus_add(major_radius=11, minor_radius=2.2, location=(wx, wz, g + 26),
                                 rotation=(math.pi / 2, 0, a + math.pi / 2))
bpy.context.object.data.materials.append(YEL)
# counterweight boom
cx2, cz2 = ex - math.cos(a) * 50, ez - math.sin(a) * 50
box(cx2, cz2, 70, 6, 6, YEL, y=g + 46, rot=hd)

# crusher plant + silos
px, pz = mine.PLANT
box(px - 10, pz - 40, 60, 50, 34, RUST)
box(px + 40, pz - 5, 22, 70, 22, GREY)
for dx, dz in ((-40, 30), (5, 40), (-17, 60)):
    cyl(px + dx, pz + dz, 12, 42, GREY)
# conveyor (excavator -> plant), raised gantry
pts = [(ex - 10, ez - 10), (-360, 20), (px + 20, pz + 10), (-560, 160), (-660, 240)]
for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
    mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
    L2 = math.hypot(x1 - x0, z1 - z0)
    y = max(ground(x0, z0), ground(x1, z1), 0) + 14
    o = box(mx, mz, L2, 4, 3, GREY, y=y, rot=math.degrees(math.atan2(z1 - z0, x1 - x0)))

# haul trucks
rng = np.random.default_rng(4)
for x, z in ((-120, -60), (-60, 80), (40, 70), (120, 40), (-150, 30), (170, -120), (-170, 120), (100, -170)):
    r = rng.uniform(0, 180)
    box(x, z, 15, 9, 7, YEL, rot=r)

# bases: workshop sheds + team marker columns
ally, enemy, _, _ = mine.bases()
for pts_, m, s in ((ally, BLUE, -1), (enemy, REDM, 1)):
    bx0, bz0 = pts_[0]
    for dx in (-110, -40, 40, 110):
        box(bx0 + dx, bz0 + s * 50, 50, 30, 18, GREY)
    for x, z in pts_:
        cyl(x, z, 3, 26, m)

# explosive magazines
for x, z in ((-300, 300), (380, 260), (40, 360)):
    box(x, z, 14, 10, 6, solid("mag", (0.5, 0.2, 0.08), 0.7))

# ---- light, sky, haze --------------------------------------------------------
world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
wn = world.node_tree
sky = wn.nodes.new("ShaderNodeTexSky")
try:
    sky.sky_type = "MULTIPLE_SCATTERING"
except Exception:
    sky.sky_type = "NISHITA"
sky.sun_elevation = math.radians(16)
sky.sun_rotation = math.radians(230)
sky.altitude = 400
sky.air_density = 1.6
sky.aerosol_density = 3.0
wn.links.new(sky.outputs["Color"], wn.nodes["Background"].inputs["Color"])
wn.nodes["Background"].inputs["Strength"].default_value = 0.22

sun = bpy.data.lights.new("sun", "SUN")
sun.energy = 5.0
sun.color = (1.0, 0.86, 0.68)
sun.angle = math.radians(1.5)
so = bpy.data.objects.new("sun", sun)
so.rotation_euler = (math.radians(74), 0, math.radians(230 - 90))
sc.collection.objects.link(so)

# volume haze
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 150))
hz = bpy.context.object
hz.scale = (3000, 3000, 340)
hm = bpy.data.materials.new("haze")
hm.use_nodes = True
hn = hm.node_tree
hn.nodes.remove(hn.nodes["Principled BSDF"])
vs = hn.nodes.new("ShaderNodeVolumePrincipled")
vs.inputs["Density"].default_value = 0.00004
vs.inputs["Color"].default_value = (0.95, 0.78, 0.6, 1)
hn.links.new(vs.outputs[0], hn.nodes["Material Output"].inputs["Volume"])
hz.data.materials.append(hm)

sc.render.engine = "CYCLES"
sc.cycles.samples = int(sys.argv[3]) if len(sys.argv) > 3 else 48
sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 1600, 900
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.view_settings.exposure = -0.2

cam_d = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
cam_d.clip_end = 6000


def shoot(name, loc, target, lens):
    cam.location = loc
    d = np.array(target) - np.array(loc)
    yaw = math.atan2(d[1], d[0]) - math.pi / 2
    pitch = math.atan2(d[2], math.hypot(d[0], d[1]))
    cam.rotation_euler = (math.pi / 2 + pitch, 0, yaw)
    cam_d.lens = lens
    sc.render.filepath = f"{prefix}{name}.png"
    bpy.ops.render.render(write_still=True)


shots = sys.argv[4].split(",") if len(sys.argv) > 4 else ["sw", "base"]
if "sw" in shots:     # high oblique from behind your base, looking north over the pit
    shoot("sw", (-520, -1050, 520), (0, -40, -40), 30)
if "base" in shots:   # robot eye height at your base gate, looking into the pit
    shoot("base", (70, -300, 14), (-80, 120, -45), 22)
if "saddle" in shots:
    shoot("saddle", (230, -250, 14), (230, 200, -10), 24)
if "floor" in shots:
    shoot("floor", (-60, -60, -60), (-290, 60, 10), 22)
