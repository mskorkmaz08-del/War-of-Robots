import ast, re
src = open('/home/user/war-of-robots/Tools/mapdesign/render_rail.py').read()
lines = src.split('\n')
def idx(prefix):
    for i, l in enumerate(lines):
        if l.startswith(prefix):
            return i
    raise KeyError(prefix)
head = '\n'.join(lines[:idx('# =========================================================== terrain')])
head = head.replace('import rail as R', 'import geo as R')
a = head.index('Detailed look'); b = head.index('"""', a)
head = head[:a] + '''Detailed look-development renders of map 6 (volcanic geothermal plant) in Blender.
Usage: python render_geo.py out_prefix samples shots [robot.blend ...]
env: PCT (resolution %), ATLAS (foliage atlas png), SUN_EL, SUN_AZ, EXPOSURE, LITE (skip heavy detail), NOSTEAM
The floor of an old caldera: a geothermal power plant with steam pipelines out to the well pads, a
drilling rig on a young lava plateau, a steaming crater lake, black lava ridges under grey moss.
''' + head[b:]
veg = '\n'.join(lines[idx('# =========================================================== instanced vegetation'):idx('# =========================================================== rail yard: track')])
veg = veg.replace("P.rock_cluster(700 + k, size=3.0 + k * 0.7, base=(0.3, 0.29, 0.27), top=(0.5, 0.48, 0.32)", "P.rock_cluster(700 + k, size=3.0 + k * 0.7, base=(0.09, 0.085, 0.08), top=(0.3, 0.32, 0.22)")
veg = veg.replace("P.rock(760 + k, size=2.2 + 0.4 * k, base=(0.28, 0.27, 0.25), top=(0.45, 0.43, 0.38)", "P.rock(760 + k, size=2.2 + 0.4 * k, base=(0.08, 0.075, 0.07), top=(0.2, 0.2, 0.18)")
veg = veg.replace("c = _weather(N, L, mixc(N, L, c, t, 0.35)", "c = _weather(N, L, mixc(N, L, c, t, 0.12)")
veg = veg.replace("streak=False, lichen=0.5, damp=False)", "streak=False, lichen=0.08, damp=False)")
assert "lichen=0.08" in veg
assert 'base=(0.09' in veg and 't, 0.12)' in veg
tree = ast.parse(src)
FUN = ['vboxes', 'resample', 'bez', 'ring_pt', 'slab4', 'gable_roof', 'shed', 'wire', 'hut', 'van', 'offices', 'haul_truck', 'cone', 'conveyor']
VAR = ['BRICK', 'BRICKD', 'WALLST', 'SLEEPW', 'GRAVM', 'TIMBER', 'BARKM', 'CAB', 'REDB', 'RAILM', 'RAILTOP', 'BALLM']
out_v, out_f = [], []
for nd in tree.body:
    if isinstance(nd, ast.Assign) and len(nd.targets) == 1 and isinstance(nd.targets[0], ast.Name) and nd.targets[0].id in VAR:
        out_v.append(ast.get_source_segment(src, nd))
    if isinstance(nd, ast.FunctionDef) and nd.name in FUN:
        out_f.append(ast.get_source_segment(src, nd))
assert len(out_f) == len(FUN), [n for n in FUN if not any(f.startswith('def ' + n + '(') for f in out_f)]
kit = '# =========================================================== shared kit from the rail yard\n' + '\n'.join(out_v) + '\nLITE = LITE\n\n\n' + '\n\n\n'.join(out_f) + '\n'
tail = '\n'.join(lines[idx('# =========================================================== robots'):])
a = tail.index('CAMS = {'); b = tail.index('}\n', a) + 2
cams = '''CAMS = {
    'aerial': ((560, -760, 330), (-20, -40, 0), 26, []),
    'aerial2': ((-560, 700, 380), (40, 20, 0), 24, []),
    'plant': ((-78, -150, '6'), (16, 6, '14'), 24, [(R0, -40, -112, 20)]),
    'cooling': ((128, -86, '4'), (60, 0, '14'), 24, [(R1, 116, -24, 230)]),
    'pipes': ((-150, -330, '4'), (-130, -240, '10'), 24, [(R0, -150, -265, 40)]),
    'drill': ((-262, -82, '9'), (-300, 0, '24'), 24, [(R1, -322, -44, 150)]),
    'cones': ((-300, -560, '6'), (-380, -390, '30'), 24, [(R0, -318, -505, 160)]),
    'lake': ((222, -58, '4'), (345, 20, '2'), 24, [(R0, 318, -36, 210)]),
    'bathhouse': ((196, -42, '4'), (250, 6, '6'), 24, [(R1, 270, 30, 250)]),
    'fissure': ((118, -196, '4'), (226, -250, '6'), 24, [(R1, 205, -238, 120)]),
    'lavafield': ((-120, -430, '3'), (60, -250, '4'), 24, [(R0, -40, -340, 30), (R1, 30, -300, 10)]),
    'base': ((-40, -605, '10'), (0, -300, '4'), 26, [(R0, -10, -520, 0), (R1, 34, -526, 0)]),
}
'''
tail = tail[:a] + cams + tail[b:]
_sh = "def shoot(name, loc, tgt, lens, robots=()):\n"
assert _sh in tail
tail = tail.replace(_sh, _sh + """    for o_ in STEAMS:   # volumes cost a lot: only plumes near the camera render (plus the volcano's)
        o_.hide_render = not (o_['far'] or math.hypot(o_.location.x - loc[0], o_.location.y - loc[1]) < (1100.0 if name.startswith(\"aerial\") else 520.0))
""")
tail = tail.replace("sc.cycles.volume_step_rate = 4.0", "sc.cycles.volume_step_rate = 4.0\nsc.cycles.volume_max_steps = 48")
tail = tail.replace("SUN_EL, SUN_AZ = float(os.environ.get('SUN_EL', '36')), float(os.environ.get('SUN_AZ', '215'))", "SUN_EL, SUN_AZ = float(os.environ.get('SUN_EL', '30')), float(os.environ.get('SUN_AZ', '205'))")
tail = tail.replace("vs2.inputs['Color'].default_value = (0.78, 0.85, 0.95, 1)", "vs2.inputs['Color'].default_value = (0.86, 0.85, 0.84, 1)")
tail = tail.replace("float(os.environ.get('HAZE', '0.00004'))", "float(os.environ.get('HAZE', '0.00007'))")
tail = tail.replace("os.environ.get('EXPOSURE', '-0.6')", "os.environ.get('EXPOSURE', '-1.8')")
assert "'-1.8'" in tail
assert "0.00007" in tail and "'205'" in tail
body = head + '\n\n' + open('g_terrain.py').read() + '\n\n' + veg + '\n\n' + kit + '\n\n' + open('g_props.py').read() + '\n\nflush_batches()\nprint("props", round(time.time() - T0, 1), flush=True)\n\n\n' + tail
open('/home/user/war-of-robots/Tools/mapdesign/render_geo.py', 'w').write(body)
print(len(body.split('\n')))
