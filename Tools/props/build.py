"""
Builds every map prop, writes Assets/Resources/Props/<Set>.bytes, and optionally
renders preview sheets.

Usage: python build.py [--no-export] [--only Name,Name] [--render out_dir sheet,sheet] [--atlas path]
"""
import sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proplib as P
import trees as T
import kits as K
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ATLAS = os.path.join(HERE, '..', '..', 'Assets', 'Resources', 'Props', 'FoliageAtlas.png')


def catalogue():
    """(set, name, builder) - builder returns a mesh or (wood, leaves)."""
    C = []
    greens = [(0.42, 0.5, 0.3), (0.5, 0.55, 0.3), (0.4, 0.46, 0.32), (0.52, 0.5, 0.28)]
    for i in range(4):
        C.append(('Trees', 'Broadleaf%d' % i, lambda i=i: T.broadleaf(100 + i, h=10 + i * 1.7, leaf=greens[i])))
    for i in range(2):
        C.append(('Trees', 'Autumn%d' % i, lambda i=i: T.broadleaf(150 + i, h=11 + i * 2, leaf=(0.55, 0.5, 0.25), autumn=0.6)))
    for i in range(3):
        C.append(('Trees', 'Pine%d' % i, lambda i=i: T.pine(300 + i, h=16 + i * 2.5)))
    for i in range(3):
        C.append(('Trees', 'Spruce%d' % i, lambda i=i: T.spruce(400 + i, h=13 + i * 3)))
    for i in range(3):
        C.append(('Trees', 'SpruceSnow%d' % i, lambda i=i: T.spruce(450 + i, h=12 + i * 3, snow=True)))
    for i in range(3):
        C.append(('Trees', 'Palm%d' % i, lambda i=i: T.palm(500 + i, h=9 + i * 2)))
    for i in range(2):
        C.append(('Trees', 'Scrub%d' % i, lambda i=i: T.scrub(600 + i, h=4.5 + i)))
    for i in range(2):
        C.append(('Trees', 'Dead%d' % i, lambda i=i: T.dead_tree(700 + i, h=9 + i * 2)))
    C.append(('Trees', 'DeadGrey0', lambda: T.dead_tree(720, h=8, burnt=False)))
    for i in range(2):
        C.append(('Trees', 'Bush%d' % i, lambda i=i: T.bush(800 + i)))
    C.append(('Trees', 'BushDry0', lambda: T.bush(850, s=1.4, tint=(0.62, 0.6, 0.38))))
    rocks = {
        'Grey': dict(base=(0.47, 0.45, 0.42), top=(0.3, 0.36, 0.2), top_amt=0.35),
        'Sand': dict(base=(0.68, 0.45, 0.32), top=(0.82, 0.66, 0.48), top_amt=0.4, strata=1.0, stretch=(1.1, 0.9, 0.7)),
        'Snow': dict(base=(0.4, 0.41, 0.44), top=(0.9, 0.92, 0.95), top_amt=0.95),
        'Dark': dict(base=(0.25, 0.24, 0.23), top=(0.34, 0.31, 0.27), top_amt=0.3),
    }
    for k, kw in rocks.items():
        for i in range(2):
            C.append(('Rocks', 'Rock%s%d' % (k, i), lambda kw=kw, i=i: P.rock_cluster(900 + i * 13 + len(kw), 2.4 + i * 1.4, **kw)))
    for i in range(3):
        C.append(('Houses', 'Euro%d' % i, lambda i=i: P.house_euro(1000 + i)))
    for i in range(2):
        C.append(('Houses', 'EuroSnow%d' % i, lambda i=i: P.house_euro(1050 + i, snow=True)))
    for i in range(3):
        C.append(('Houses', 'Adobe%d' % i, lambda i=i: P.adobe_house(1100 + i)))
    for i in range(2):
        C.append(('Houses', 'Chalet%d' % i, lambda i=i: P.chalet(1200 + i)))
    for i in range(2):
        C.append(('Base', 'TWall%d' % i, lambda i=i: P.t_wall(1300 + i)))
    C.append(('Base', 'Hesco4', lambda: P.hesco(1310)))
    C.append(('Base', 'Sandbags6', lambda: P.sandbags(1320)))
    C.append(('Base', 'Watchtower', lambda: P.watchtower(1330)))
    for i in range(3):
        C.append(('Base', 'Tent%d' % i, lambda i=i: P.tent(1340 + i)))
    C.append(('Base', 'Jersey', lambda: P.jersey(1350)))
    for i in range(2):
        C.append(('Industry', 'Tank%d' % i, lambda i=i: K.storage_tank(1400 + i, r=9 + i * 4, h=12 + i * 3)))
    C.append(('Industry', 'PipeRack', lambda: K.pipe_rack(1410)))
    C.append(('Industry', 'FlareStack', lambda: K.flare_stack(1420)))
    C.append(('Industry', 'Chimney', lambda: K.chimney(1430)))
    C.append(('Industry', 'Conveyor', lambda: K.conveyor(1440)))
    for i in range(4):
        C.append(('Industry', 'Container%d' % i, lambda i=i: K.container(1450 + i, colour=[(0.6, 0.12, 0.08, 0.2), (0.12, 0.25, 0.45, 0.2), (0.78, 0.55, 0.1, 0.2), (0.15, 0.4, 0.3, 0.2)][i])))
    C.append(('Industry', 'Quay', lambda: K.quay(1460)))
    C.append(('Industry', 'Lighthouse', lambda: K.lighthouse(1470)))
    for i in range(2):
        C.append(('Industry', 'Module%d' % i, lambda i=i: K.research_module(1480 + i)))
    C.append(('Industry', 'Radome', lambda: K.radome(1490)))
    for i in range(2):
        C.append(('Industry', 'RuinBlock%d' % i, lambda i=i: K.ruin_block(1500 + i, floors=6 + i * 3)))
    for i in range(2):
        C.append(('Industry', 'Mesa%d' % i, lambda i=i: K.mesa(1600 + i, r=34 + i * 14, h=48 + i * 12)))
    return C


def build(only=None):
    out = []
    for s, name, fn in catalogue():
        if only and name not in only:
            continue
        r = fn()
        wood, leaves = r if isinstance(r, tuple) else (r, None)
        if wood.v:
            if s in ('Houses', 'Base', 'Industry'):
                wood = P.finalize(wood, ao=0.5, dist=2.5, ground=False, seed=len(out))
            elif s == 'Rocks':
                wood = P.finalize(wood, ao=0.55, dist=4.0, ground=True, seed=len(out))
            else:
                wood = P.finalize(wood, seed=len(out))
        out.append((s, name, wood, leaves))
        print('%-7s %-12s wood %6d v  leaves %5d v' % (s, name, len(wood.v), len(leaves.v) if leaves else 0), flush=True)
    return out


def place(by, name, loc, yaw=0.0, atlas=ATLAS, scale=1.0):
    s, n, wood, lf = by[name]
    objs = []
    if wood.v:
        objs.append(P.to_blender(name, wood, loc))
    if lf:
        objs.append(P.to_blender(name + 'L', lf, loc, atlas=atlas))
    for o in objs:
        o.rotation_euler = (0, 0, math.radians(yaw))
        o.scale = (scale, scale, scale)
    return objs


if __name__ == '__main__':
    argv = sys.argv
    only = argv[argv.index('--only') + 1].split(',') if '--only' in argv else None
    atlas = argv[argv.index('--atlas') + 1] if '--atlas' in argv else ATLAS
    items = build(only)
    if '--no-export' not in argv and not only:
        P.export_sets(items)
    if '--render' in argv:
        import sheets
        out_dir = argv[argv.index('--render') + 1]
        names = argv[argv.index('--render') + 2].split(',')
        by = {it[1]: it for it in items}
        for sh in names:
            sheets.SHEETS[sh](by, out_dir, lambda n, loc, yaw=0.0, scale=1.0: place(by, n, loc, yaw, atlas, scale))
