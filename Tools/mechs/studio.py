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

# Paint: per-panel tone variation, grime in recesses, rain streaks, chipped edges showing bare steel
def weather(mname, chips=True):
    mat = bpy.data.materials[mname]
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    col = tuple(bsdf.inputs['Base Color'].default_value)
    rough = bsdf.inputs['Roughness'].default_value
    N = nt.nodes.new; L = nt.links.new
    geo = N('ShaderNodeNewGeometry'); oi = N('ShaderNodeObjectInfo')
    # per-panel tone: each plate a slightly different batch of paint
    tone = N('ShaderNodeMapRange'); tone.inputs['To Min'].default_value = 0.88; tone.inputs['To Max'].default_value = 1.08
    L(oi.outputs['Random'], tone.inputs['Value'])
    base = N('ShaderNodeMix'); base.data_type = 'RGBA'; base.blend_type = 'MULTIPLY'; base.inputs['Factor'].default_value = 1.0
    base.inputs['A'].default_value = col
    comb = N('ShaderNodeCombineColor'); L(tone.outputs['Result'], comb.inputs[0]); L(tone.outputs['Result'], comb.inputs[1]); L(tone.outputs['Result'], comb.inputs[2])
    L(comb.outputs['Color'], base.inputs['B'])
    # mottled fading
    n1 = N('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = 0.6; n1.inputs['Detail'].default_value = 4
    L(geo.outputs['Position'], n1.inputs['Vector'])
    r1 = N('ShaderNodeMapRange'); r1.inputs['To Min'].default_value = 0.92; r1.inputs['To Max'].default_value = 1.04
    L(n1.outputs['Fac'], r1.inputs['Value'])
    m1 = N('ShaderNodeMix'); m1.data_type = 'RGBA'; m1.blend_type = 'MULTIPLY'; m1.inputs['Factor'].default_value = 1.0
    L(base.outputs['Result'], m1.inputs['A']); c1 = N('ShaderNodeCombineColor')
    for i in range(3): L(r1.outputs['Result'], c1.inputs[i])
    L(c1.outputs['Color'], m1.inputs['B'])
    # rain streaks: noise stretched vertically
    mp = N('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (14.0, 14.0, 0.5)
    L(geo.outputs['Position'], mp.inputs['Vector'])
    n2 = N('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = 3.0; n2.inputs['Detail'].default_value = 2
    L(mp.outputs['Vector'], n2.inputs['Vector'])
    r2 = N('ShaderNodeMapRange'); r2.inputs['From Min'].default_value = 0.55; r2.inputs['From Max'].default_value = 0.8
    r2.inputs['To Min'].default_value = 1.0; r2.inputs['To Max'].default_value = 0.84
    L(n2.outputs['Fac'], r2.inputs['Value'])
    m2 = N('ShaderNodeMix'); m2.data_type = 'RGBA'; m2.blend_type = 'MULTIPLY'; m2.inputs['Factor'].default_value = 1.0
    L(m1.outputs['Result'], m2.inputs['A']); c2 = N('ShaderNodeCombineColor')
    for i in range(3): L(r2.outputs['Result'], c2.inputs[i])
    L(c2.outputs['Color'], m2.inputs['B'])
    # grime in recesses
    ao = N('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 0.5; ao.samples = 8
    m3 = N('ShaderNodeMix'); m3.data_type = 'RGBA'; m3.blend_type = 'MULTIPLY'; m3.inputs['Factor'].default_value = 0.9
    L(m2.outputs['Result'], m3.inputs['A']); L(ao.outputs['Color'], m3.inputs['B'])
    out_col = m3.outputs['Result']
    rough_out = None
    if chips:
        # chipped edges: rounded-edge normal differs from the true normal near edges
        bev = N('ShaderNodeBevel'); bev.inputs['Radius'].default_value = 0.035; bev.samples = 8
        dp = N('ShaderNodeVectorMath'); dp.operation = 'DOT_PRODUCT'
        L(bev.outputs['Normal'], dp.inputs[0]); L(geo.outputs['Normal'], dp.inputs[1])
        edge = N('ShaderNodeMapRange'); edge.inputs['From Min'].default_value = 0.995; edge.inputs['From Max'].default_value = 0.93
        L(dp.outputs['Value'], edge.inputs['Value'])
        n3 = N('ShaderNodeTexNoise'); n3.inputs['Scale'].default_value = 14.0; n3.inputs['Detail'].default_value = 10; n3.inputs['Roughness'].default_value = 0.7
        L(geo.outputs['Position'], n3.inputs['Vector'])
        mul = N('ShaderNodeMath'); mul.operation = 'MULTIPLY'
        L(edge.outputs['Result'], mul.inputs[0]); L(n3.outputs['Fac'], mul.inputs[1])
        th = N('ShaderNodeMapRange'); th.inputs['From Min'].default_value = 0.42; th.inputs['From Max'].default_value = 0.5
        L(mul.outputs['Value'], th.inputs['Value'])
        mc = N('ShaderNodeMix'); mc.data_type = 'RGBA'
        L(th.outputs['Result'], mc.inputs['Factor']); L(out_col, mc.inputs['A']); mc.inputs['B'].default_value = (0.32, 0.31, 0.3, 1)
        out_col = mc.outputs['Result']
        L(th.outputs['Result'], bsdf.inputs['Metallic']) if mname != 'Dark' else None
        rr = N('ShaderNodeMapRange'); rr.inputs['To Min'].default_value = rough; rr.inputs['To Max'].default_value = 0.35
        L(th.outputs['Result'], rr.inputs['Value']); rough_out = rr.outputs['Result']
    L(out_col, bsdf.inputs['Base Color'])
    if rough_out is not None:
        L(rough_out, bsdf.inputs['Roughness'])
    bsdf.inputs['Specular IOR Level'].default_value = 0.35


bpy.data.materials['Dark'].node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (0.075, 0.078, 0.085, 1)
if os.environ.get('WEAR', 'battle') == 'battle':
    import battleworn
    for mname in ('Primary', 'Secondary', 'Accent'):
        battleworn.battle(mname, chips=True)
    battleworn.battle('Dark', chips=False)
else:
    for mname in ('Primary', 'Secondary', 'Accent'):
        weather(mname, chips=True)
    weather('Dark', chips=False)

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
bpy.ops.mesh.primitive_plane_add(size=float(os.environ.get('GROUND', '600')), location=(0, 0, 0))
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
