"""
50 m two-legged design, round 3 (December 2026). Not exported to the game. Real metres.

Mustafa on round 2: the biped looked like "a 90s superman in a funny suit"; robots must not
have humanoid arms or hands and no weapons on the ends of arms; legs need a lot more detail
and should be neither too thin nor too thick. So this one has no arms at all. It is a gun
citadel on two legs: a pelvis block with armoured hip guards, a slewing ring at the waist,
and a rotating armoured citadel that carries its guns in turrets on its own roof and
shoulders, with the bridge between them.
"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('CONCEPT', 'R')
exec(open(os.path.join(HERE, 'giant50v3.py')).read().split("def leg(")[0])   # helpers: giant50 kit + detailed seg(), kneecap()
R = Rig('GiantBiped', 26.0)
ARM = ('FootBody', 'Instep', 'ToeShoe', 'HeelShoe', 'Upper', 'Shank', 'Citadel', 'Bridge', 'GunHouse', 'Pelvis', 'HipGuard', 'Bustle', 'ShinGuard')

# ---------------- legs: thigh forward-down to the knee, shin back-down to the ankle, knees slightly bent ----------------
for s in (-1, 1):
    hip = Vector((s * 8.8, 0.0, 25.6)); knee = Vector((s * 9.5, 4.4, 15.0)); ank = Vector((s * 10.0, -1.4, 3.1))
    ax = Vector((1, 0, 0))
    joint(hip, ax, 3.0, 4.2)
    seg(hip, knee, 2.6, 2.0, 3.3, 2.5, swell=1.12, at=0.3, front=(0, 0.92, 0.4), name='Upper', collars=(0.2, 0.46, 0.72), rear=(0.26, 0.74), ladder_side=s)
    joint(knee, ax, 2.2, 3.9)
    kneecap(knee, 2.2, 3.6, (0, 1.0, 0.1))
    seg(knee, ank, 2.0, 1.45, 2.5, 1.7, swell=1.16, at=0.28, front=(0, 0.9, -0.45), name='Shank', collars=(0.16, 0.4, 0.64, 0.86), rear=(0.3, 0.72), ladder_side=s)
    joint(ank, ax, 1.8, 3.4)
    foot(ank + Vector((0, 1.6, 0)), L=13.5, W=7.2, H=2.6, yaw=-s * 4, pads=3, side=s)
    flood(knee + Vector((s * 2.2, 0.8, -2.2)), (s * 0.4, 0.5, -1))
    flood(hip + Vector((s * 2.3, 2.6, -1.0)), (s * 0.3, 0.6, -1))

# ---------------- pelvis: hip axle through a deep block, guards over the hip joints ----------------
def ps(y, w, zt, zb):
    h = zt - zb
    return [(x, y, z) for x, z in sym([(0, zt), (w * 0.86, zt), (w, zt - h * 0.2), (w, zb + h * 0.25), (w * 0.82, zb), (0, zb)])]
shell(P, 'Secondary', [ps(-6.4, 5.6, 28.6, 25.4), ps(-4.6, 6.6, 29.2, 23.2), ps(4.6, 6.6, 29.2, 23.2), ps(6.6, 5.6, 28.6, 25.4)], bevel=0.16, name='Pelvis')
lathe(P, 'Dark', (-7.0, 0.0, 25.6), (1, 0, 0), [(0, 0), (2.4, 0), (2.4, 14.0), (0, 14.0)], segs=32, name='Axle')
def guard(s, y, zt, zb):
    h = zt - zb
    return [(s * x, y, z) for x, z in [(6.6, zb), (6.6, zt), (10.0, zt), (11.7, zt - h * 0.28), (11.7, zb + h * 0.13), (11.0, zb)]][::s]
for s in (-1, 1):
    shell(P, 'Primary', [guard(s, -4.9, 29.6, 28.6), guard(s, -4.3, 30.2, 27.6), guard(s, -3.0, 30.8, 26.4), guard(s, 3.0, 30.8, 26.4), guard(s, 4.3, 30.2, 27.6), guard(s, 4.9, 29.6, 28.6)], bevel=0.16, name='HipGuard')
    door((s * 5.42, 0.0, 23.2), (s, 0, 0)) if False else None
bx('Dark', (6.0, 9.0, 1.0), (0, 0.0, 22.9), ch=0.4, name='Keel')
for y in (-2.6, 2.6):
    bx('Secondary', (2.2, 2.2, 0.3), (0, y, 22.35), ch=0.2, name='BellyHatch')

# ---------------- waist: slewing ring, the whole citadel turns on it ----------------
lathe(P, 'Dark', (0, 0, 29.0), (0, 0, 1), [(0, 0), (6.6, 0), (6.6, 0.5), (6.0, 0.7), (6.0, 1.5), (6.5, 1.7), (6.5, 2.2), (0, 2.2)], segs=48, name='Slew')
bolt_ring(P, (0, 0, 29.5), (0, 0, 1), 5.3, 64) if False else None

# ---------------- citadel: stepped armoured box, wide at the hips of the ring, no chest, no waist taper ----------------
cp = sym([(0, 9.0), (5.0, 8.0), (9.6, 3.4), (9.6, -4.6), (6.4, -7.0), (0, -7.0)])
shell(P, 'Primary', [zring(31.0, cp, k=0.74), zring(33.4, cp), zring(37.0, cp), zring(40.2, cp, k=0.9, ky=0.74, cy=-1.2)], bevel=0.18, name='Citadel')
# rear bustle: engine and magazine block with exhausts
bs = sym([(0, 2.6), (4.6, 2.6), (5.4, 1.4), (5.4, -2.0), (4.4, -2.8), (0, -2.8)])
shell(P, 'Secondary', [zring(32.4, bs, k=0.86), zring(33.6, bs), zring(38.6, bs), zring(39.6, bs, k=0.9)], Mx((0, -9.0, 0)), bevel=0.14, name='Bustle')
vents((0, -11.86, 36.0), (0, -1, 0), 7.0, 2.6, rows=9)
catwalk((-4.2, -11.8, 33.0), (4.2, -11.8, 33.0), (0, -1, 0))
door((0, -11.84, 33.1), (0, -1, 0))
# deck edge walkways, doors, windows: crew-scale detail
for s in (-1, 1):
    catwalk((s * 9.6, -4.0, 33.6), (s * 9.6, 3.0, 33.6), (s, 0, 0))
    door((s * 9.62, -1.0, 33.7), (s, 0, 0))
    windows((s * 9.62, -0.6, 36.2), (s, 0, 0), 5.0, h=0.5)
    vents((s * 5.46, -9.0, 36.6), (s, 0, 0), 3.0, 2.0)
    stack((s * 2.8, -9.6, 39.4), h=5.4, r=1.0, lean=(0, -0.35, 1))
    
    # shoulder barbettes: armoured drums let into the citadel corners, each carrying a twin turret
    lathe(P, 'Secondary', (s * 4.9, -0.4, 39.4), (0, 0, 1), [(0, 0), (3.3, 0), (3.3, 2.0), (2.9, 2.4), (0, 2.4)], segs=40, name='Shoulder')
    turret((s * 4.9, -0.4, 43.2), yaw=-s * 3, k=0.72, guns=2, L=13.5, elev=5)
    ciws((s * 6.4, -5.2, 40.2))

# hull gun: one heavy gun in a casemate in the citadel front, low between the shoulders
bx('Dark', (4.8, 2.0, 3.4), (0, 8.4, 35.0), ch=0.7, name='Casemate')
lathe(P, 'Dark', (0, 9.0, 35.0), (0, 1, 0), [(0, 0), (1.3, 0), (1.3, 1.6), (0.75, 2.4), (0, 2.4)], segs=28, name='Mantlet')
lathe(P, 'Metal', (0, 11.0, 35.0), (0, 1, 0), [(0, 0), (0.62, 0), (0.55, 11.0), (0.74, 11.0), (0.74, 12.4), (0.4, 12.4), (0.4, 11.8), (0, 11.8)], segs=24, name='HullGun')

# ---------------- bridge: a low armoured block between the turrets, not a head on a neck ----------------
bp = sym([(0, 3.0), (2.2, 3.0), (3.2, 1.8), (3.2, -2.6), (2.2, -3.4), (0, -3.4)])
shell(P, 'Secondary', [zring(40.0, bp, k=1.12), zring(43.6, bp), zring(45.6, bp, k=0.86), zring(46.6, bp, k=0.66, cy=-0.2)], Mx((0, -5.2, 0)), bevel=0.12, name='Bridge')
windows((0, -2.58, 44.6), (0, 1, 0), 3.6, h=0.7)
for s in (-1, 1):
    windows((s * 3.02, -5.4, 44.6), (s, 0, 0), 3.0, h=0.7)
mast((0, -6.0, 46.4), h=3.6)

if not os.environ.get('NODRESS'):
    dress_symmetric(ARM, seed=31, armour_kw=dict(min_area=5.0, height=(0.1, 0.16), tile=3.0, greeble=0.4, split_area=1e9), mech=False)
if os.environ.get('SCALE', '1') == '1':
    building((-30, 14))
