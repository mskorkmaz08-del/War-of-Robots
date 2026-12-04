"""
Review renders for the redesigned robots (not used by the game).
Usage: python studio.py <script.py> out.png "yaw,pitch[,dist[,tx,ty,tz]];..."   env: SAMPLES, RES=w,h, NOGUN=1, FIG=0
Outdoor sky light, a concrete apron, a 1.8 m person for scale, weapons fitted.
"""
import sys, os, runpy, tempfile, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
script, out = sys.argv[1], sys.argv[2]
views = [tuple(float(x) for x in v.split(',')) for v in (sys.argv[3] if len(sys.argv) > 3 else '35,10').split(';')]
sys.argv = ['x', '--', tempfile.mkdtemp()]
ns = runpy.run_path(os.path.join(HERE, script))
R = ns['R']
import bpy
import mechlib as ml
from mathutils import Vector, Matrix
import weapons as W

LOAD = {'lancer': ('rail_rifle', 'swarm', (0.85, 0.85, 0.8))}
name = R.name.lower()


def B(p):
    return Vector((p[0], p[2], p[1]))


def place(fn, anchor, k, side):
    before = set(bpy.context.scene.objects)
    fn()
    M = Matrix.Translation(B(R.anchors[anchor]['p'])) @ Matrix.Diagonal((k * (-1 if side < 0 else 1), k, k, 1))
    for ob in set(bpy.context.scene.objects) - before:
        ob.data.transform(M)
        if side < 0:
            ob.data.flip_normals()


if name in LOAD and not os.environ.get('NOGUN'):
    prim, spec, sc = LOAD[name]
    for a in ('MountL', 'MountR'):
        if a in R.anchors:
            place(getattr(W, prim), a, sc[0], -1 if a.endswith('L') else 1)
    backs = [a for a in ('BackL', 'BackR', 'Back') if a in R.anchors]
    for a in backs:
        side = -1 if a.endswith('L') else 1
        if spec == 'swarm':
            place(lambda: W.swarm(4 if len(backs) == 1 else 3), a, sc[2], side)
        elif spec == 'mortar':
            place(lambda: W.mortar(3 if len(backs) == 1 else 2), a, sc[2], side)

sc = bpy.context.scene
# Shade like the game's exporter: big faces stay flat, bevels carry the highlight
for ob in sc.objects:
    if ob.type == 'MESH' and len(ob.data.polygons) > 0:
        m = ob.modifiers.new('wn', 'WEIGHTED_NORMAL')
        m.keep_sharp = True
        m.weight = 100
        m.mode = 'FACE_AREA'

# Paint: slight grime and edge wear, close to the game's weathered shader
for mname in ('Primary', 'Secondary', 'Accent', 'Dark'):
    mat = bpy.data.materials[mname]
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    col = tuple(bsdf.inputs['Base Color'].default_value)
    noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 1.6; noise.inputs['Detail'].default_value = 9
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 0.6; ao.samples = 4
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.35; ramp.color_ramp.elements[1].position = 0.75
    nt.links.new(geo.outputs['Position'], noise.inputs['Vector'])
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    mix.inputs['A'].default_value = (col[0] * 0.72, col[1] * 0.7, col[2] * 0.68, 1)
    mix.inputs['B'].default_value = col
    nt.links.new(ramp.outputs['Color'], mix.inputs['Factor'])
    mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs['Factor'].default_value = 0.85
    nt.links.new(mix.outputs['Result'], mul.inputs['A'])
    nt.links.new(ao.outputs['Color'], mul.inputs['B'])
    nt.links.new(mul.outputs['Result'], bsdf.inputs['Base Color'])
    rr = nt.nodes.new('ShaderNodeMapRange'); rr.inputs['To Min'].default_value = bsdf.inputs['Roughness'].default_value - 0.1
    rr.inputs['To Max'].default_value = bsdf.inputs['Roughness'].default_value + 0.15
    nt.links.new(noise.outputs['Fac'], rr.inputs['Value'])
    nt.links.new(rr.outputs['Result'], bsdf.inputs['Roughness'])

sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = int(os.environ.get('SAMPLES', '32'))
sc.cycles.use_denoising = True
res = tuple(int(v) for v in os.environ.get('RES', '1280,960').split(','))
sc.render.resolution_x, sc.render.resolution_y = res
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
sc.view_settings.exposure = float(os.environ.get('EXPO', '-1.6'))
world = bpy.data.worlds.new('W'); sc.world = world; world.use_nodes = True
nt = world.node_tree
bg = nt.nodes.get('Background')
sky = nt.nodes.new('ShaderNodeTexSky')
try:
    sky.sky_type = 'MULTIPLE_SCATTERING'
except Exception:
    sky.sky_type = 'NISHITA'
sky.sun_elevation = math.radians(38)
sky.sun_rotation = math.radians(float(os.environ.get('SUNAZ', '215')))
sky.sun_intensity = 1.0
nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = float(os.environ.get('SKY', '0.32'))

# Concrete apron with expansion joints
bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0))
g = bpy.context.object
gm = bpy.data.materials.new('Ground'); gm.use_nodes = True
gn = gm.node_tree
gb = gn.nodes.get('Principled BSDF'); gb.inputs['Roughness'].default_value = 0.85
tc = gn.nodes.new('ShaderNodeNewGeometry')
br = gn.nodes.new('ShaderNodeTexBrick'); br.inputs['Scale'].default_value = 0.12; br.inputs['Mortar Size'].default_value = 0.006
br.inputs['Color1'].default_value = (0.11, 0.11, 0.105, 1); br.inputs['Color2'].default_value = (0.125, 0.12, 0.115, 1); br.inputs['Mortar'].default_value = (0.03, 0.03, 0.03, 1)
no = gn.nodes.new('ShaderNodeTexNoise'); no.inputs['Scale'].default_value = 0.35; no.inputs['Detail'].default_value = 8
mx = gn.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs['Factor'].default_value = 0.6
gn.links.new(tc.outputs['Position'], br.inputs['Vector']); gn.links.new(tc.outputs['Position'], no.inputs['Vector'])
gn.links.new(br.outputs['Color'], mx.inputs['A']); gn.links.new(no.outputs['Fac'], mx.inputs['B'])
gn.links.new(mx.outputs['Result'], gb.inputs['Base Color'])
g.data.materials.append(gm)

# A person, 1.8 m at battle scale, in hi-vis, for scale
if os.environ.get('FIG', '1') == '1':
    fm = bpy.data.materials.new('Fig'); fm.use_nodes = True
    fm.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (0.9, 0.35, 0.02, 1)
    fx, fy = (float(v) for v in os.environ.get('FIGPOS', '4.6,2.2').split(','))
    FK = 1.0 / float(os.environ.get('BATTLE', '1.4'))   # robots are 1.4x this size in battle: shrink the person instead
    def cap(p0, p1, r):
        p0 = (fx + (p0[0] - fx) * FK, p0[1], p0[2] * FK); p1 = (fx + (p1[0] - fx) * FK, p1[1], p1[2] * FK); r = r * FK
        d = Vector(p1) - Vector(p0)
        bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=d.length, location=(Vector(p0) + Vector(p1)) / 2, vertices=10)
        o = bpy.context.object
        o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
        o.data.materials.append(fm)
    cap((fx - 0.1, fy, 0), (fx - 0.1, fy, 0.88), 0.075); cap((fx + 0.1, fy, 0), (fx + 0.1, fy, 0.88), 0.075)
    cap((fx, fy, 0.85), (fx, fy, 1.5), 0.17)
    cap((fx - 0.24, fy, 0.85), (fx - 0.22, fy, 1.45), 0.05); cap((fx + 0.24, fy, 0.85), (fx + 0.22, fy, 1.45), 0.05)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12 * FK, location=(fx, fy, 1.68 * FK), segments=12, ring_count=8)
    bpy.context.object.data.materials.append(fm)

cam = bpy.data.cameras.new('Cam'); cam.lens = float(os.environ.get('LENS', '55'))
co = bpy.data.objects.new('Cam', cam); sc.collection.objects.link(co); sc.camera = co
for i, v in enumerate(views):
    yaw, pitch = v[0], v[1]
    dist = v[2] if len(v) > 2 else 31
    tgt = Vector(v[3:6]) if len(v) > 5 else Vector((0, 0, 7.0))
    d = Vector((math.sin(math.radians(yaw)) * math.cos(math.radians(pitch)), math.cos(math.radians(yaw)) * math.cos(math.radians(pitch)), math.sin(math.radians(pitch))))
    co.location = tgt + d * dist
    co.rotation_euler = (tgt - co.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = out.replace('.png', '_%d.png' % i)
    bpy.ops.render.render(write_still=True)
tris = sum(len(o.data.loop_triangles) if o.data.loop_triangles else sum(len(p.vertices) - 2 for p in o.data.polygons) for obs in ml.PARTS.values() for o in obs)
print('TRIS', tris)
