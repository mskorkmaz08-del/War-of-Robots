"""Preview sheets for build.py --render: lineups of the props, lit like the game."""
import os, math
import proplib as P

HDRI = os.environ.get('HDRI_DIR', '')


def _hdri(name):
    return os.path.join(HDRI, name + '.hdr')


def trees(by, out, place):
    P.scene(_hdri('kloofendal_48d_partly_cloudy_puresky'), ground=(0.3, 0.33, 0.2), sun=(40, -50))
    names = ['Broadleaf0', 'Broadleaf2', 'Autumn0', 'Pine1', 'Spruce1', 'SpruceSnow2', 'Palm1', 'Palm2', 'Scrub0', 'Dead0', 'Bush0', 'BushDry0']
    x = -62
    for n in names:
        place(n, (x, 0, 0), 20)
        x += 11.3
    P.shoot(os.path.join(out, 'trees.png'), (0, 0, 7), 112, 0, 4, lens=40)
    P.shoot(os.path.join(out, 'trees_close.png'), (-35, 0, 7), 45, 12, 6, lens=40)


def rocks(by, out, place):
    P.scene(_hdri('kloofendal_48d_partly_cloudy_puresky'), ground=(0.32, 0.3, 0.26), sun=(35, -60))
    names = ['RockGrey0', 'RockGrey1', 'RockSand0', 'RockSand1', 'RockSnow0', 'RockSnow1', 'RockDark0', 'RockDark1']
    for i, n in enumerate(names):
        place(n, (-42 + i * 12, 0, 0), i * 40)
    P.shoot(os.path.join(out, 'rocks.png'), (0, 0, 2), 62, 0, 16, lens=28)


def houses(by, out, place):
    P.scene(_hdri('kloofendal_48d_partly_cloudy_puresky'), ground=(0.33, 0.33, 0.3), sun=(38, -35))
    names = ['Euro0', 'Euro1', 'Euro2', 'EuroSnow0', 'Adobe0', 'Adobe2', 'Chalet0']
    for i, n in enumerate(names):
        place(n, (-54 + i * 18, 0, 0), 0)
    P.shoot(os.path.join(out, 'houses.png'), (0, 0, 4), 95, 18, 10, lens=50)
    P.shoot(os.path.join(out, 'houses_close.png'), (-54, 0, 4), 26, 25, 8, lens=40)


SHEETS = {'trees': trees, 'rocks': rocks, 'houses': houses}


def _scatter(place, names, n, area, rnd, avoid=(), min_gap=6.0, yaw=True):
    pts = []
    tries = 0
    while len(pts) < n and tries < n * 60:
        tries += 1
        x, y = rnd.uniform(area[0], area[1]), rnd.uniform(area[2], area[3])
        if any((x - a) ** 2 + (y - b) ** 2 < r * r for a, b, r in avoid):
            continue
        if any((x - a) ** 2 + (y - b) ** 2 < min_gap * min_gap for a, b in pts):
            continue
        pts.append((x, y))
        place(rnd.choice(names), (x, y, 0), rnd.uniform(0, 360) if yaw else 0)
    return pts


def _hills(colour, seed, size=(260, 260), amp=10.0, flat_r=40.0):
    """A gently rolling ground mesh, flat in the middle where the village stands."""
    import bpy, random as _r
    from mathutils import noise, Vector
    old = bpy.data.objects.get('Plane')
    if old:
        bpy.data.objects.remove(old)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=120, y_subdivisions=120, size=size[0])
    g = bpy.context.object
    off = Vector((seed * 3.1, seed * 1.7, 0))
    for v in g.data.vertices:
        d = math.hypot(v.co.x, v.co.y)
        k = max(0.0, min(1.0, (d - flat_r) / 60.0)) ** 1.5
        v.co.z = amp * k * (0.6 + noise.noise(v.co * 0.015 + off)) + 1.2 * noise.noise(v.co * 0.08 + off) * k
    for p in g.data.polygons:
        p.use_smooth = True
    m = bpy.data.materials.new('Hills'); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes.get('Principled BSDF')
    b.inputs['Roughness'].default_value = 0.95
    tex = nt.nodes.new('ShaderNodeTexNoise'); tex.inputs['Scale'].default_value = 0.6
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    c0 = [x ** 2.2 for x in colour]
    ramp.color_ramp.elements[0].color = (c0[0] * 0.8, c0[1] * 0.8, c0[2] * 0.8, 1)
    ramp.color_ramp.elements[1].color = (*c0, 1)
    nt.links.new(tex.outputs['Fac'], ramp.inputs[0]); nt.links.new(ramp.outputs[0], b.inputs['Base Color'])
    g.data.materials.append(m)
    return g


def village_snow(by, out, place):
    import random as _r
    rnd = _r.Random(5)
    P.scene(_hdri('kloppenheim_06_puresky'), ground=(0.85, 0.87, 0.9), sun=(22, -60), strength=0.9, sun_e=2.6, sun_c=(1, 0.9, 0.8))
    _hills((0.86, 0.88, 0.92), 3, amp=18)
    houses = [('Chalet0', (-14, 6), 10), ('Chalet1', (12, 10), -15), ('EuroSnow0', (-2, -16), 5), ('EuroSnow1', (24, -12), 80)]
    for n, (x, y), yw in houses:
        place(n, (x, y, 0), yw)
    avoid = [(x, y, 11) for _, (x, y), _ in houses] + [(0, -60, 18)]
    _scatter(place, ['SpruceSnow0', 'SpruceSnow1', 'SpruceSnow2', 'Spruce0'], 70, (-110, 110, -10, 110), rnd, avoid, 7)
    _scatter(place, ['RockSnow0', 'RockSnow1'], 8, (-60, 60, -40, 60), rnd, avoid, 12)
    P.shoot(os.path.join(out, 'village_snow.png'), (4, 0, 6), 78, 12, 9, lens=32)


def village_desert(by, out, place):
    import random as _r
    rnd = _r.Random(8)
    P.scene(_hdri('kloofendal_48d_partly_cloudy_puresky'), ground=(0.78, 0.62, 0.44), sun=(48, -30), sun_e=4.5, sun_c=(1, 0.92, 0.8))
    _hills((0.8, 0.63, 0.45), 5, amp=8)
    houses = [('Adobe0', (-16, 4), 0), ('Adobe1', (0, 8), 0), ('Adobe2', (14, 2), 90), ('Adobe0', (-4, -14), 90), ('Adobe2', (20, -18), 0)]
    for n, (x, y), yw in houses:
        place(n, (x, y, 0), yw)
    avoid = [(x, y, 9) for _, (x, y), _ in houses] + [(0, -60, 18)]
    _scatter(place, ['Palm0', 'Palm1', 'Palm2'], 14, (-40, 40, -30, 40), rnd, avoid, 6)
    _scatter(place, ['Scrub0', 'Scrub1', 'BushDry0'], 18, (-90, 90, -20, 90), rnd, avoid, 8)
    _scatter(place, ['RockSand0', 'RockSand1'], 10, (-90, 90, -10, 90), rnd, avoid, 14)
    P.shoot(os.path.join(out, 'village_desert.png'), (2, 0, 5), 72, 15, 10, lens=32)


def village_green(by, out, place):
    import random as _r
    rnd = _r.Random(11)
    P.scene(_hdri('kloofendal_48d_partly_cloudy_puresky'), ground=(0.3, 0.38, 0.2), sun=(40, -45))
    _hills((0.3, 0.4, 0.2), 9, amp=12)
    houses = [('Euro0', (-16, 4), 0), ('Euro1', (2, 10), 0), ('Euro2', (18, 4), 0), ('Euro1', (-6, -16), 180), ('Euro0', (16, -16), 180)]
    for n, (x, y), yw in houses:
        place(n, (x, y, 0), yw)
    avoid = [(x, y, 10) for _, (x, y), _ in houses] + [(0, -60, 18)]
    _scatter(place, ['Broadleaf0', 'Broadleaf1', 'Broadleaf2', 'Broadleaf3', 'Autumn0'], 30, (-100, 100, -20, 100), rnd, avoid, 10)
    _scatter(place, ['Pine0', 'Pine1', 'Pine2'], 14, (-120, 120, 40, 120), rnd, avoid, 9)
    _scatter(place, ['Bush0', 'Bush1'], 24, (-50, 50, -30, 40), rnd, avoid, 5)
    _scatter(place, ['RockGrey0', 'RockGrey1'], 6, (-80, 80, 10, 80), rnd, avoid, 14)
    P.shoot(os.path.join(out, 'village_green.png'), (2, 0, 5), 74, 14, 10, lens=32)


SHEETS.update({'snow': village_snow, 'desert': village_desert, 'green': village_green})


def base_desert(by, out, place):
    """A desert outpost corner: T-walls, gabions, sandbags, a watch tower and tents."""
    P.scene(_hdri('kloofendal_48d_partly_cloudy_puresky'), ground=(0.74, 0.6, 0.43), sun=(42, -35), sun_e=4.2, sun_c=(1, 0.93, 0.82))
    for i in range(8):
        place('TWall%d' % (i % 2), (-8 + i * 1.65, 10, 0), 0)
    for i in range(3):
        place('Hesco4', (12 + i * 4.5, 8 - i * 3.2, 0), -35)
    place('Sandbags6', (-3, -2, 0), 0)
    place('Sandbags6', (-9, 1, 0), 60)
    place('Watchtower', (-14, 12, 0), 0)
    place('Tent0', (2, 2, 0), 90)
    place('Tent1', (10, -6, 0), 75)
    for i in range(4):
        place('Jersey', (-18 + i * 3.1, -8, 0), 0)
    P.shoot(os.path.join(out, 'base_desert.png'), (0, 2, 2.5), 40, 30, 16, lens=32)


SHEETS['base'] = base_desert


# ---------------------------------------------------------------- map moods
# One small scene per map, in that map's sky and light, with its own kit, to judge
# whether the maps now look different from each other.

def _water(colour=(0.16, 0.22, 0.25), z=-1.2, size=600, y0=0.0):
    import bpy
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, y0 - size / 2, z))
    w = bpy.context.object
    m = bpy.data.materials.new('Water'); m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (*[c ** 2.2 for c in colour], 1)
    b.inputs['Roughness'].default_value = 0.08
    w.data.materials.append(m)


def _ground(colour):
    import bpy
    g = bpy.data.objects.get('Plane')
    m = g.data.materials[0]
    m.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (*[c ** 2.2 for c in colour], 1)


def mood_foundry(by, out, place):
    P.scene(_hdri('industrial_sunset_02_puresky'), sun=(14, 120), sun_e=3.0, sun_c=(1, 0.7, 0.45), strength=0.9)
    _ground((0.32, 0.29, 0.26))
    place('Chimney', (-30, 60, 0)); place('Chimney', (-12, 70, 0), 30)
    place('Conveyor', (20, 30, 0), 20)
    place('PipeRack', (-10, 10, 0), 0)
    place('Tank0', (-45, 20, 0))
    place('RuinBlock0', (40, -5, 0), 90)
    for i in range(5):
        place('Container%d' % (i % 4), (-38 + i * 3.0, -18, 0), 90)
    place('Dead0', (8, -14, 0)); place('Dead1', (-20, -20, 0))
    P.shoot(os.path.join(out, 'mood_foundry.png'), (0, 10, 14), 95, -10, 7, lens=30)


def mood_refinery(by, out, place):
    P.scene(_hdri('industrial_sunset_puresky'), sun=(10, -140), sun_e=2.6, sun_c=(1, 0.62, 0.4), strength=1.0)
    _ground((0.4, 0.37, 0.33))
    place('Tank1', (-40, 40, 0)); place('Tank0', (0, 50, 0)); place('Tank1', (42, 45, 0), 50)
    place('FlareStack', (25, 95, 0))
    place('PipeRack', (-15, 8, 0), 0); place('PipeRack', (24, 8, 0), 0)
    place('Chimney', (-60, 90, 0))
    P.shoot(os.path.join(out, 'mood_refinery.png'), (0, 30, 16), 110, 8, 8, lens=30)


def mood_dockyard(by, out, place):
    P.scene(_hdri('kloofendal_overcast_puresky'), sun=(35, -30), sun_e=1.2, sun_c=(0.9, 0.93, 1.0), strength=1.1)
    import bpy
    g = bpy.data.objects.get('Plane')
    g.scale = (1, 0.25, 1); g.location = (0, 249, 0)      # land only behind the quay
    _ground((0.42, 0.42, 0.42))
    _water((0.16, 0.24, 0.27), z=-1.3, y0=0.0)
    for i in range(4):
        place('Quay', (-60 + i * 40, -1.0, 0))
    import random as _r
    rnd = _r.Random(3)
    for row in range(4):
        for col_ in range(3):
            n = rnd.randint(1, 4)
            for k in range(n):
                place('Container%d' % rnd.randint(0, 3), (-40 + col_ * 14, 14 + row * 2.6, k * 2.6), 0)
    place('Lighthouse', (70, -30, 0))
    P.shoot(os.path.join(out, 'mood_dockyard.png'), (0, 10, 4), 70, 25, 10, lens=30)


def mood_canyon(by, out, place):
    import random as _r
    rnd = _r.Random(8)
    P.scene(_hdri('qwantani_noon_puresky'), ground=(0.74, 0.55, 0.38), sun=(62, -30), sun_e=5.0, sun_c=(1, 0.95, 0.86))
    _hills((0.72, 0.52, 0.36), 5, amp=6)
    for (x, y, n, yw) in ((-110, 170, 'Mesa1', 10), (90, 210, 'Mesa0', 70), (190, 110, 'Mesa1', 140), (-200, 80, 'Mesa0', 0)):
        place(n, (x, y, 0), yw)
    for n, (x, y), yw in [('Adobe0', (-16, 4), 0), ('Adobe1', (0, 8), 0), ('Adobe2', (14, 2), 90), ('Adobe0', (-4, -14), 90)]:
        place(n, (x, y, 0), yw)
    avoid = [(x, y, 9) for x, y in ((-16, 4), (0, 8), (14, 2), (-4, -14))]
    _scatter(place, ['Palm0', 'Palm1', 'Palm2'], 10, (-40, 40, -30, 40), rnd, avoid, 6)
    _scatter(place, ['Scrub0', 'Scrub1', 'BushDry0'], 14, (-90, 90, -20, 90), rnd, avoid, 8)
    P.shoot(os.path.join(out, 'mood_canyon.png'), (0, 20, 10), 85, 10, 7, lens=30)


def mood_frozen(by, out, place):
    import random as _r
    rnd = _r.Random(5)
    P.scene(_hdri('snow_field_puresky'), ground=(0.85, 0.87, 0.9), sun=(18, -60), strength=1.0, sun_e=1.6, sun_c=(1, 0.92, 0.85))
    _hills((0.86, 0.88, 0.92), 3, amp=22)
    place('Module0', (-10, 6, 0), 0); place('Module1', (14, 14, 0), 80); place('Radome', (-30, 26, 0))
    avoid = [(-10, 6, 14), (14, 14, 14), (-30, 26, 10), (0, -60, 18)]
    _scatter(place, ['SpruceSnow0', 'SpruceSnow1', 'SpruceSnow2'], 70, (-110, 110, -10, 110), rnd, avoid, 7)
    _scatter(place, ['RockSnow0', 'RockSnow1'], 8, (-60, 60, -40, 60), rnd, avoid, 12)
    P.shoot(os.path.join(out, 'mood_frozen.png'), (0, 10, 6), 70, 12, 9, lens=32)


def mood_ruined(by, out, place):
    import random as _r
    rnd = _r.Random(12)
    P.scene(_hdri('overcast_soil_puresky'), sun=(30, -50), sun_e=1.0, sun_c=(0.95, 0.9, 0.85), strength=1.0)
    _ground((0.36, 0.34, 0.32))
    place('RuinBlock1', (-30, 30, 0), 0); place('RuinBlock0', (20, 40, 0), 180); place('RuinBlock1', (55, 10, 0), 90)
    place('RuinBlock0', (-60, -5, 0), 90)
    _scatter(place, ['Dead0', 'Dead1', 'DeadGrey0'], 8, (-40, 40, -20, 10), rnd, [(-30, 30, 16), (20, 40, 16)], 8)
    _scatter(place, ['RockDark0'], 6, (-40, 40, -20, 10), rnd, [], 8)
    P.shoot(os.path.join(out, 'mood_ruined.png'), (0, 20, 12), 85, -5, 7, lens=30)


SHEETS.update({'foundry': mood_foundry, 'refinery': mood_refinery, 'dockyard': mood_dockyard,
               'canyon': mood_canyon, 'frozen': mood_frozen, 'ruined': mood_ruined})
