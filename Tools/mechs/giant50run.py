"""
50 m runner, round 3 (December 2026). Not exported to the game. Real metres.

Mustafa on round 2: the bird legs are better now, but the body "looks like a fish with
chicken legs". So the legs stay (now with the fortress's level of leg detail) and the body
is new: no hull tapering to a point at both ends, no tail fin shape. It is a walking tank:
an angular armoured hull with a sloped front plate and a flat, boxy engine deck, a hip girder
carrying it, and one big rotating turret with a single long gun.
"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('CONCEPT', 'R')
exec(open(os.path.join(HERE, 'giant50v3.py')).read().split("def leg(")[0])   # helpers: giant50 kit + detailed seg(), kneecap()
R = Rig('GiantRunner', 27.0)
ARM = ('FootBody', 'Instep', 'ToeShoe', 'HeelShoe', 'Upper', 'Shank', 'Lower', 'Hull', 'Tower', 'GunHouse', 'Sponson', 'Glacis', 'Engine', 'Girder', 'HipGuard')

# ---------------- bird legs: thigh forward-down, shin back-down, long foot bone forward-down ----------------
for s in (-1, 1):
    hip = Vector((s * 7.4, -1.0, 27.0)); knee = Vector((s * 8.0, 5.6, 20.4)); ank = Vector((s * 8.4, -4.2, 11.2)); toe = Vector((s * 8.6, 0.8, 2.9))
    ax = Vector((1, 0, 0))
    joint(hip, ax, 3.1, 4.2)
    seg(hip, knee, 2.5, 1.75, 3.2, 2.0, swell=1.14, at=0.3, front=(0, 0.75, 0.66), name='Upper', collars=(0.32, 0.68), rear=(0.3, 0.7))
    joint(knee, ax, 2.0, 3.8)
    kneecap(knee, 2.0, 3.5, (0, 0.9, -0.2))
    seg(knee, ank, 1.75, 1.2, 2.05, 1.35, swell=1.18, at=0.28, front=(0, 0.72, -0.7), name='Shank', collars=(0.18, 0.42, 0.66, 0.86), ladder_side=s)
    joint(ank, ax, 1.65, 3.2)
    seg(ank, toe, 1.2, 1.05, 1.4, 1.2, swell=1.04, front=(0, 0.86, 0.5), name='Lower', collars=(0.3, 0.7), rear=(0.3, 0.7), mat='Secondary')
    foot(toe + Vector((0, 1.6, 0)), L=12.5, W=6.6, H=2.4, yaw=-s * 5, pads=3, side=s)
    flood(knee + Vector((s * 2.0, 0.6, -2.0)), (s * 0.4, 0.5, -1))

# ---------------- hip block: the hull is built around it; armoured guards cover the hip joints ----------------
bx('Secondary', (11.0, 8.0, 4.4), (0, -1.0, 26.6), ch=1.2, name='Girder')
lathe(P, 'Dark', (-5.6, -1.0, 27.0), (1, 0, 0), [(0, 0), (2.5, 0), (2.5, 11.2), (0, 11.2)], segs=32, name='Axle')
def guard(s, y, hw, zt, zb):
    return [(s * x, y, z) for x, z in [(5.6, zb), (5.6, zt), (8.6, zt), (10.3, zt - (zt - zb) * 0.28), (10.3, zb + (zt - zb) * 0.13), (9.6, zb)]][::s]
for s in (-1, 1):
    shell(P, 'Primary', [guard(s, -6.7, 0, 30.9, 30.2), guard(s, -6.2, 0, 31.6, 29.6), guard(s, -4.6, 0, 32.6, 28.0), guard(s, 2.6, 0, 32.6, 28.0), guard(s, 4.4, 0, 31.4, 29.8), guard(s, 4.9, 0, 30.9, 30.2)], bevel=0.16, name='HipGuard')

# ---------------- hull: deep, angular, flat-topped, blunt at both ends ----------------
ZT, ZB = 36.4, 26.6
def cs(y, w, zt, zb):
    return [(x, y, z) for x, z in sym([(0, zt), (w * 0.7, zt), (w, zt - (zt - zb) * 0.2), (w, zb + (zt - zb) * 0.35), (w * 0.55, zb), (0, zb)])]
shell(P, 'Primary', [cs(-7.0, 6.4, ZT, ZB), cs(8.0, 6.4, ZT, ZB)], bevel=0.18, name='Hull')
# sloped front plate (glacis) with a blunt nose
shell(P, 'Primary', [cs(8.0, 6.35, ZT - 0.05, ZB + 0.05), cs(12.0, 5.9, 34.0, 27.6), cs(14.6, 4.9, 31.6, 28.6)], bevel=0.16, name='Glacis')
# engine deck and counterweight: boxy, flat end with exhaust louvres
shell(P, 'Secondary', [cs(-15.5, 5.3, 35.2, 28.2), cs(-7.0, 6.1, 36.0, 27.0)], bevel=0.16, name='Engine')
vents((0, -15.78, 33.0), (0, -1, 0), 7.0, 2.6, rows=9)
catwalk((-4.6, -15.6, 29.6), (4.6, -15.6, 29.6), (0, -1, 0))
door((0, -15.72, 29.7), (0, -1, 0))
windows((0, 14.8, 30.5), (0, 1, 0), 5.0, h=0.45)
# belly: keel box with service hatches, so the underside is not a bare plate
bx('Dark', (5.0, 16.0, 1.2), (0, 0.0, 26.2), ch=0.5, name='Keel')
for y in (-5.0, 0.0, 5.0):
    bx('Secondary', (2.4, 2.4, 0.3), (0, y, 25.55), ch=0.2, name='BellyHatch')
for s in (-1, 1):
    vents((s * 5.75, -11.4, 32.6), (s, 0.09, 0), 5.6, 2.6)
    windows((s * 6.42, 5.6, 33.2), (s, 0, 0), 3.6, h=0.5)
    catwalk((s * 6.4, 3.4, 30.2), (s * 6.4, 7.8, 30.2), (s, 0, 0))
    door((s * 6.42, 6.6, 30.3), (s, 0, 0))
    stack((s * 2.6, -12.4, 35.0), h=6.0, r=1.05, lean=(0, -0.4, 1))
    ciws((s * 3.8, -4.6, ZT)); ciws((s * 3.2, 11.0, 34.7))
    bx('Secondary', (3.2, 4.8, 2.4), (s * 7.2, 7.0, 34.2), ch=0.6, name='Sponson')
    turret((s * 7.6, 7.0, 36.4), yaw=-s * 10, k=0.48, guns=2, L=12.0, elev=5)
    rail(P, [(s * 4.5, y, ZT) for y in (-6.8, -2.0, 3.0, 7.8)], (0, 0, 1), d=1.1, r=0.03)
# main turret: one long gun, the reason this machine exists
bx('Dark', (8.4, 8.4, 1.4), (0, 1.6, 37.0), ch=1.4, name='BarbetteDeck')
turret((0, 1.6, 39.2), k=1.25, guns=1, L=18.0, elev=4)
# command tower behind the turret, mast
tw = sym([(0, 2.6), (1.9, 2.6), (2.9, 1.4), (2.9, -2.0), (1.8, -2.8), (0, -2.8)])
shell(P, 'Secondary', [zring(35.6, tw, k=1.1), zring(41.0, tw), zring(43.6, tw, k=0.84), zring(44.8, tw, k=0.62, cy=-0.2)], Mx((0, -8.0, 0)), bevel=0.12, name='Tower')
windows((0, -5.48, 42.6), (0, 1, 0), 3.2, h=0.7)
for s in (-1, 1):
    windows((s * 2.75, -8.0, 42.6), (s, 0, 0), 2.8, h=0.7)
mast((0, -8.6, 44.6), h=5.2)

if not os.environ.get("NODRESS"): dress_symmetric(ARM, seed=29, armour_kw=dict(min_area=5.0, height=(0.1, 0.16), tile=3.0, greeble=0.4, split_area=1e9), mech=False)
if os.environ.get('SCALE', '1') == '1':
    building((-30, 14))
