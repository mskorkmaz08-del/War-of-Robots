"""
WARDEN - heavy shield walker (about 52 t), hard-surface model, second design (Nov 2026).

A siege knight built like heavy plant. It stands hunched forward over short, thick
reverse-stance legs: a high ankle on a long armoured pastern, three splayed toes and
a rear spur, so the weight sits on its toes like a bulldog leaning into a push. The
chest is a forward-leaning prow of layered plate with a low sensor head sunk between
two raised collar walls; a power pack with radiator, stacks and lift jets humps up
behind. The right arm carries the gun under a massive layered pauldron. The left arm
carries a tower shield: a centre slab (part 'Shield', the game gives it a collider)
and two hinged wings ('ShieldWingL/R', hinged at the slab edges) that lie folded over
its face while walking and swing out to the sides when it braces.
Machine forms only: plates, drums, rams, cables.
"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mechlib import reset
import mechlib as ml
from mathutils import Vector, Matrix
from hardsurf import *
from parts import *


def beam(part, mat, a, b, w, h=None, up=(0, 0, 1), name='Beam'):
    """A square-section member from a to b (w wide, h deep)."""
    h = w if h is None else h
    A, Bb = Vector(a), Vector(b)
    ax = (Bb - A).normalized()
    u = Vector(up)
    if abs(ax.dot(u)) > 0.95:
        u = Vector((1, 0, 0)) if abs(ax.x) < 0.9 else Vector((0, 1, 0))
    side = ax.cross(u).normalized()
    up2 = side.cross(ax).normalized()
    pts = [p + side * sx * w / 2 + up2 * sz * h / 2 for p in (A, Bb) for sx in (-1, 1) for sz in (-1, 1)]
    return armour(part, mat, pts, bevel=0.02, seams=False, groove=None, name=name)


def plate(part, mat, quad, t, M=None, **kw):
    """A thick plate through four corner points (in order), t thick toward -normal."""
    q = [Vector(p) for p in quad]
    n = (q[1] - q[0]).cross(q[3] - q[0]).normalized()
    pts = [tuple(p) for p in q] + [tuple(p - n * t) for p in q]
    if M is not None:
        pts = [tuple(M @ Vector(p)) for p in pts]
    return armour(part, mat, pts, **kw)


reset()
STAND = 7.6
HIP_X, HIP_Z = 2.75, 7.2
THIGH, SHIN = 3.3, 3.5
ANKLE_Z = 2.45
ANKLE_Y = -0.55
FOOT_OUT = 0.75
LEAN = 0.75                                    # how far the chest sits forward of the hips
UPPER = Vector((0, 0, 8.6))
ARMS = Vector((0, 0.75, 13.0))
R = Rig('Warden', STAND)

# ---------------------------------------------------------------- pelvis
ring_top = pelvis(R, HIP_X, HIP_Z, k=1.05, ring_r=2.0)
# Armoured skirts over the hips: three overlapping plates each side
for s in (-1, 1):
    for kk, (y, z) in enumerate(((1.05, 7.75), (0.0, 7.9), (-1.05, 7.75))):
        armour('Hull', 'Primary' if kk != 1 else 'Secondary',
               [(s * x, y + dy, z + dz) for dy in (-0.6, 0.6) for x, dz in ((1.75, 0.5), (1.95, 0.5), (2.3, -0.95), (2.1, -0.95))],
               bevel=0.04, seam_min=0.5, name='Skirt')
# Front codpiece plate with a hazard band
armour('Hull', 'Secondary', [(x, y, z) for x in (-1.0, 1.0) for (y, z) in ((1.5, 6.1), (1.75, 6.2), (1.95, 7.9), (1.7, 7.9))], bevel=0.05, seam_min=0.5, name='Codpiece')
hazard('Hull', Mx((0, 1.97, 7.35), (-82, 0, 0)), 1.7, 0.28, n=5)

# ---------------------------------------------------------------- torso
T = 'Torso'
L = LEAN
lathe(T, 'Metal', (0, 0, ring_top), (0, 0, 1), [(0, 0), (1.9, 0), (1.95, 0.06), (1.95, 0.28), (1.8, 0.34), (0, 0.34)], segs=48, name='RingTop')
armour(T, 'Dark', ngon(ring_top + 0.3, 1.8, 8, 22.5) + ngon(ring_top + 1.0, 2.05, 8, 22.5), bevel=0.05, seams=False, groove=None, name='Waist')
# Core: a dark frame block the armour hangs on, pushed forward
armour(T, 'Dark', sec(9.4, 2.2, 1.6, 0.5, 0, 0.2 + L * 0.3) + sec(13.9, 2.55, 2.0, 0.6, 0, L), bevel=0.06, seams=False, groove=None, name='Core')

# Chest prow: the big forward-leaning front plate, split into a lower and an upper layer
for s in (-1, 1):
    # Lower chest: wraps from the side to the centre line and juts forward to a ridge
    armour(T, 'Primary', [(s * x, y + L, z) for (x, y, z) in (
        (0.0, 2.55, 9.7), (2.3, 2.15, 9.75), (0.0, 3.35, 11.9), (2.75, 2.85, 11.85), (0.0, 3.1, 12.35), (2.7, 2.6, 12.3),
        (0.0, 1.9, 9.8), (2.4, 1.6, 9.8), (2.8, 1.8, 12.3), (0.0, 1.9, 12.3))],
        bevel=0.07, seam_min=0.8, seam_w=0.2, name='ChestLow')
    # Upper chest: steps back above the ridge to the collar
    armour(T, 'Primary', [(s * x, y + L, z) for (x, y, z) in (
        (0.0, 3.05, 12.45), (2.65, 2.55, 12.4), (0.0, 2.45, 13.95), (2.4, 2.05, 13.9),
        (0.0, 1.8, 12.45), (2.7, 1.6, 12.4), (2.4, 1.4, 13.95), (0.0, 1.6, 14.0))],
        bevel=0.06, seam_min=0.8, name='ChestHigh')
    # Side armour: one heavy plate with a cut lower corner and bolted edges
    armour(T, 'Secondary', [(s * x, y, z) for x in (2.75, 3.15) for (y, z) in ((-1.8, 10.3), (2.3 + L, 10.1), (2.5 + L, 12.0), (1.9 + L, 14.0), (-1.9, 14.0))],
           bevel=0.05, seam_min=1.0, name='SidePlate')
    bolts_line(T, (s * 3.17, -1.55, 13.7), (s * 3.17, 1.9 + L, 13.7), 9, (s, 0, 0), 0.06)
    bolts_line(T, (s * 3.17, -1.55, 10.55), (s * 3.17, 2.0 + L, 10.55), 9, (s, 0, 0), 0.06)
    grille(T, Mx((s * 3.17, -0.55, 12.1), (0, 0, -s * 90)), 1.9, 0.9, slats=6, depth=0.1)
    stripe(T, Mx((s * 3.17, 0.9 + L * 0.5, 11.2), (0, 0, -s * 90)), 2.6, 0.18)
    # Floodlight pods at the lower chest corners
    lamp(T, Mx((s * 2.05, 3.0 + L, 10.6), (-12, 0, s * 25)), 0.42, 0.22)
    armour(T, 'Dark', boxpts((0.7, 0.35, 0.45), ch=0.1), Mx((s * 2.05, 2.82 + L, 10.6), (-12, 0, s * 25)), bevel=0.03, seams=False, groove=None, name='LampHood')
# Centre ridge strap and bolts down the prow
armour(T, 'Dark', [(x, y + L, z) for x in (-0.22, 0.22) for (y, z) in ((2.62, 9.7), (3.42, 11.9), (3.12, 12.4), (2.5, 13.95), (2.35, 13.95), (2.95, 12.4), (3.25, 11.9), (2.45, 9.7))],
       bevel=0.02, seams=False, groove=None, name='Strap')
hazard(T, Mx((0, 2.75 + L, 10.25), (-62, 0, 0)), 3.0, 0.3, n=8)

# Collar walls: two raised blocks either side of the head, sloped in at the top
for s in (-1, 1):
    armour(T, 'Primary', [(s * x, y, z) for (x, y, z) in (
        (1.15, 2.05 + L, 13.9), (2.55, 1.85 + L, 13.9), (1.2, 1.8 + L, 15.15), (2.2, 1.55 + L, 15.0),
        (1.15, -0.6, 14.0), (2.6, -0.6, 14.0), (1.25, -0.4, 15.2), (2.25, -0.4, 15.05))],
        bevel=0.06, seam_min=0.7, name='Collar')
    for kk in range(3):
        armour(T, 'Dark', boxpts((1.1, 0.12, 0.16)), Mx((s * 1.85, 1.9 + L - 0.05 * kk, 14.25 + kk * 0.28)), bevel=0, seams=False, groove=None, name='CollarSlat')
# Sensor head sunk between the collars: a low armoured block, a lit visor slot and side sensor drums
H = Vector((0, 1.75 + L, 14.55))
armour(T, 'Secondary', sec(-0.5, 1.0, 0.8, 0.3, 0, -0.1) + sec(0.45, 0.9, 0.62, 0.28, 0, -0.2) + [(0, 0.95, -0.25), (0.55, 0.85, -0.3), (-0.55, 0.85, -0.3)],
       Mx(H), bevel=0.05, seam_min=0.4, name='Head')
armour(T, 'Black', boxpts((1.45, 0.3, 0.26), ch=0.08), Mx(H + Vector((0, 0.72, -0.05)), (-6, 0, 0)), bevel=0.03, seams=False, groove=None, name='VisorSlot')
armour(T, 'Glow', boxpts((1.25, 0.1, 0.1)), Mx(H + Vector((0, 0.84, -0.05)), (-6, 0, 0)), bevel=0.0, seams=False, groove=None, name='Visor')
armour(T, 'Primary', sec(0.0, 1.05, 0.55, 0.25, 0, 0.25) + sec(0.22, 0.92, 0.7, 0.25, 0, 0.4), Mx(H + Vector((0, 0, 0.42))), bevel=0.04, seam_min=0.5, name='Brow')
for s in (-1, 1):
    drum(T, H + Vector((s * 1.0, 0.1, 0.0)), (1, 0, 0), 0.32, 0.3, bolts=0)
    armour(T, 'Glow', boxpts((0.06, 0.22, 0.22)), Mx(H + Vector((s * 1.17, 0.1, 0.0))), bevel=0, seams=False, groove=None, name='SensorEye')
# Back: the power pack hump with two battery cassettes, a radiator, exhaust stacks and lift jets
armour(T, 'Secondary', sec(10.2, 2.3, 1.1, 0.45, 0, -2.0) + sec(14.2, 2.4, 1.2, 0.5, 0, -1.95) + sec(15.0, 1.9, 0.9, 0.4, 0, -1.75), bevel=0.06, seam_min=1.0, name='Pack')
for s in (-1, 1):
    bc = Vector((s * 1.4, -3.25, 12.3))
    armour(T, 'Primary', boxpts((1.5, 1.0, 3.4), ch=0.25, endch=0.12), Mx(bc), bevel=0.06, seam_min=0.8, name='Cassette')
    for kk in range(4):
        armour(T, 'Dark', boxpts((1.56, 1.06, 0.1)), Mx(bc + Vector((0, 0, -1.15 + kk * 0.75))), bevel=0, seams=False, groove=None, name='CassetteBand')
    hazard(T, Mx(bc + Vector((0, -0.52, 1.25)), (0, 0, 180)), 1.2, 0.22, n=4)
    # Exhaust stack
    lathe(T, 'Dark', (s * 1.95, -2.55, 14.9), (0, -0.15, 1), [(0, 0), (0.34, 0), (0.34, 1.4), (0.4, 1.45), (0.4, 1.7), (0.3, 1.7), (0.3, 0.2), (0, 0.2)], segs=16, name='Stack')
    lathe(T, 'Black', (s * 1.95, -2.55, 16.55), (0, -0.15, 1), [(0, 0), (0.29, 0), (0.29, 0.06), (0, 0.06)], segs=16, name='StackHole')
    hose(T, [(s * 1.4, -2.7, 14.0), (s * 2.5, -2.1, 13.6), (s * 3.0, -1.0, 12.9)], 0.13)
    n = jet(T, (s * 1.45, -2.75, 9.95), (0, -0.3, -1), 1.0)
    R.anchor('Jet' + ('L' if s < 0 else 'R'), n, 'Upper', (0, -0.3, -1))
grille(T, Mx((0, -3.08, 12.4), (0, 0, 180)), 1.0, 2.8, slats=9, depth=0.12)
for kk in range(6):
    armour(T, 'Metal', boxpts((0.08, 0.5, 1.6)), Mx((-0.5 + kk * 0.2, -2.9, 15.1)), bevel=0, seams=False, groove=None, name='Fin')
lathe(T, 'Dark', (1.1, -1.4, 15.0), (0, 0, 1), [(0, 0), (0.07, 0), (0.05, 2.2), (0, 2.2)], segs=6, name='Antenna')
lathe(T, 'Dark', (-1.0, -1.5, 15.0), (0, 0, 1), [(0, 0), (0.05, 0), (0.04, 1.3), (0, 1.3)], segs=6, name='Antenna')
R.rigid('Torso', UPPER, 'Upper')

# Bolt-on prow armour, knocked off by heavy damage
for s, nm in ((-1, 'ChestL'), (1, 'ChestR')):
    c = Vector((s * 1.25, 3.35 + L, 11.0))
    M = Mx(c, (-28, 0, -s * 14))
    armour(nm, 'Primary', [(x, y, z) for x, z in ((-1.0, -0.75), (1.0, -0.75), (1.0, 0.65), (-1.0, 0.65), (0.0, 0.85)) for y in (-0.18, 0.18)], M, bevel=0.05, seam_min=0.6, name='Applique')
    stripe(nm, M @ Mx((0, 0.2, -0.45)), 1.7, 0.15)
    bolts_line(nm, M @ Vector((-0.8, 0.2, 0.45)), M @ Vector((0.8, 0.2, 0.45)), 5, M.to_3x3() @ Vector((0, 1, 0)), 0.06)
    R.rigid(nm, c, 'Upper')

# ---------------------------------------------------------------- arms
# Right: the gun arm. Left: the shield arm with a heavy yoke.
arm(R, 1, (3.95, 0.75, 12.95), (4.1, 0.95, 10.75), (4.1, 2.5, 10.45), k=1.1, gauntlet=(1.12, 1.0, 1.08))
arm(R, -1, (-3.95, 0.75, 12.95), (-4.1, 1.0, 10.9), (-4.1, 2.25, 10.75), k=1.1, gauntlet=(1.22, 1.0, 1.15))
del R.anchors['MountL']
for s in (-1, 1):
    armour('Arms', 'Dark', boxpts((0.5, 0.7, 0.7), ch=0.15), Mx((s * 3.55, -0.85, 12.2)), bevel=0.04, seams=False, groove=None, name='ArmLug')
R.rigid('Arms', ARMS, 'Arms')
shoulder_rams(R, [((s * 3.0, -0.75, 11.4), (s * 3.55, -0.85, 12.2)) for s in (-1, 1)], k=1.0)

# ---------------------------------------------------------------- shield
# Centre slab, built facing +Y at C; the wings hinge on its side edges at the face.
SH = 'Shield'
C = Vector((-4.45, 4.05, 11.15))
HW, HH, TH = 1.25, 3.9, 0.36            # slab half width, half height, thickness
WING, SWEEP = 1.25, 22.0                 # wing width (= HW, so folded wings meet in the middle), sweep back when open
HINGE_Y = 0.45                           # hinge line in front of the face layers


def sp(p):
    return tuple(C + Vector(p))


# The slab: a thick plate with chamfered top corners and a blunt toe
armour(SH, 'Secondary', [sp((x, y, z)) for y in (0.0, -TH) for (x, z) in ((-HW, -HH + 0.4), (HW, -HH + 0.4), (HW, HH - 0.55), (HW - 0.55, HH), (-HW + 0.55, HH), (-HW, HH - 0.55), (0.0, -HH))],
       bevel=0.05, seam_min=0.8, seam_w=0.22, name='ShieldSlab')
# Face layers: two raised slabs and a central spine boss
for z0, z1 in ((-HH + 0.75, -0.45), (-0.2, HH - 0.8)):
    armour(SH, 'Primary', [sp((x, y, z)) for x in (-HW + 0.15, HW - 0.15) for y in (0.0, 0.2) for z in (z0, z1)], bevel=0.04, seam_min=0.6, seam_w=0.16, name='Layer')
armour(SH, 'Dark', [sp((x, y, z)) for x in (-0.22, 0.22) for y in (0.0, 0.22) for z in (-HH + 0.5, HH - 0.5)], bevel=0.02, seams=False, groove=None, name='Spine')
hazard(SH, Mx(C + Vector((0, 0.21, -HH + 0.45))), 2 * HW - 0.3, 0.32, n=6)
for z in (-HH + 0.95, -0.6, HH - 1.0):
    bolts_line(SH, C + Vector((-HW + 0.3, 0.21, z)), C + Vector((HW - 0.3, 0.21, z)), 6, (0, 1, 0), 0.06)
# Hinge knuckles down both edges
for s in (-1, 1):
    for kk in range(4):
        z = -HH + 1.0 + kk * (2 * HH - 2.0) / 3
        cyl(SH, 'Metal', C + Vector((s * HW, HINGE_Y * 0.5, z)), (0, 0, 1), 0.2, 0.55, segs=12, name='Knuckle')
# Back frame: dark ribs, two spines and braces to the forearm yoke
for z in (-2.7, -0.9, 0.9, 2.7):
    beam(SH, 'Dark', C + Vector((-HW + 0.2, -TH - 0.12, z)), C + Vector((HW - 0.2, -TH - 0.12, z)), 0.26, 0.3, up=(0, 1, 0), name='Rib')
for x in (-0.65, 0.65):
    beam(SH, 'Dark', C + Vector((x, -TH - 0.12, -HH + 0.6)), C + Vector((x, -TH - 0.12, HH - 0.6)), 0.3, 0.3, up=(0, 1, 0), name='BackSpine')
yoke = Vector((-4.1, 2.25, 10.75))
for dz in (-0.9, 0.9):
    a = yoke + Vector((0, 0.35, dz * 0.5))
    b = C + Vector((0, -TH - 0.3, dz * 1.6))
    beam(SH, 'Metal', a, b, 0.32, name='Brace')
    piston(SH, a + Vector((-0.5, 0, 0)), b + Vector((-0.5, 0.1, 0)), 0.13)
drum(SH, yoke + Vector((0, 0.25, 0)), (0, 0, 1), 0.7, 1.4, bolts=8)
R.rigid(SH, C, 'Arms')

# Wings, built OPEN (swept back by SWEEP); the game folds them over the face.
sw = math.radians(SWEEP)
for s, nm in ((-1, 'ShieldWingL'), (1, 'ShieldWingR')):
    hinge = C + Vector((s * HW, HINGE_Y, 0))
    out = Vector((s * math.cos(sw), -math.sin(sw), 0))         # along the wing, away from the hinge
    fwd = Vector((-out.y * s, out.x * s, 0)).normalized()        # the wing's face normal when open
    face = math.degrees(math.atan2(-fwd.x, fwd.y))
    def wp(u, v, d):
        return tuple(hinge + out * u + Vector((0, 0, v)) + fwd * d)
    hw = HH - 0.25
    # Plate, the outer top corner cut
    armour(nm, 'Primary', [wp(u, v, d) for d in (-0.02, -0.02 - TH) for (u, v) in ((0.12, -hw + 0.4), (WING, -hw + 0.9), (WING, hw - 1.2), (WING - 0.6, hw - 0.2), (0.12, hw - 0.2))],
           bevel=0.05, seam_min=0.6, seam_w=0.2, name='WingPlate')
    # Face layer, a stripe and a lamp near the top
    armour(nm, 'Secondary', [wp(u, v, d) for d in (-0.02, 0.16) for (u, v) in ((0.3, -hw + 1.0), (WING - 0.18, -hw + 1.3), (WING - 0.18, hw - 1.5), (0.3, hw - 1.1))],
           bevel=0.04, seam_min=0.5, name='WingLayer')
    stripe(nm, Mx(Vector(wp(WING * 0.55, 0.3, 0.17)), (0, 0, face)), 0.16, 3.2)
    lamp(nm, Mx(Vector(wp(WING * 0.55, hw - 1.25, 0.17)), (0, 0, face)), 0.4, 0.14)
    bolts_line(nm, Vector(wp(0.35, -hw + 0.7, 0.17)), Vector(wp(0.35, hw - 0.6, 0.17)), 7, fwd, 0.06)
    # Back ribs (visible on the face side when the wing is folded over)
    for v in (-2.3, 0.0, 2.3):
        beam(nm, 'Dark', wp(0.2, v, -TH - 0.12), wp(WING - 0.15, v, -TH - 0.12), 0.24, 0.22, up=tuple(fwd), name='WingRib')
    # Hinge leaves
    for kk in range(4):
        z = -HH + 1.0 + kk * (2 * HH - 2.0) / 3 + 0.35
        cyl(nm, 'Metal', hinge + Vector((0, 0, z)), (0, 0, 1), 0.2, 0.45, segs=12, name='Knuckle')
    R.rigid(nm, hinge, 'Arms')
R.extra['shieldWings'] = {'sweep': SWEEP}

# Massive right pauldron: three stacked plates over the gun shoulder, and a hinge cowl on the left
c = Vector((4.35, 0.6, 13.75))
M = Mx(c)
armour('PauldronR', 'Primary', sec(-1.4, 1.25, 1.75, 0.45, 0.25, 0.05) + sec(0.1, 1.6, 2.15, 0.6, 0.15, 0.05) + sec(0.9, 1.35, 1.9, 0.6, 0, 0) + sec(1.3, 0.9, 1.4, 0.4, -0.15, -0.05),
       M, bevel=0.08, seam_min=0.9, seam_w=0.2, name='Pauldron')
for kk, z in enumerate((-0.9, -1.55)):
    armour('PauldronR', 'Secondary' if kk == 0 else 'Primary', sec(z - 0.35, 1.35 - kk * 0.1, 1.85 - kk * 0.1, 0.4, 0.45, 0.05) + sec(z + 0.25, 1.4 - kk * 0.1, 1.9 - kk * 0.1, 0.45, 0.4, 0.05),
           M, bevel=0.05, seam_min=0.7, name='PauldronLayer')
side_plate('PauldronR', 'Secondary', [(-1.9, 0.6), (1.9, 0.6), (1.7, -1.2), (-1.7, -1.2)], 0.2, (1.78, 0, -0.4), 1, 6, M=M,
           stripe_at=0.3, stripe_h=0.2, hazard_at=-0.9, bevel=0.05, seam_min=0.6, name='Plate')
lamp('PauldronR', M @ Mx((0.6, 2.18, 0.25)), 0.4, 0.15)
bolts_line('PauldronR', M @ Vector((-0.9, 2.1, 0.55)), M @ Vector((1.4, 2.1, 0.55)), 6, (0, 1, 0), 0.06)
R.rigid('PauldronR', c, 'Upper')
c = Vector((-4.25, 0.5, 13.45))
M = Mx(c)
armour('PauldronL', 'Secondary', sec(-1.0, 1.05, 1.45, 0.4, -0.15, 0) + sec(0.35, 1.2, 1.6, 0.45, 0, 0) + sec(0.8, 0.85, 1.2, 0.35, 0.15, 0), M, bevel=0.06, seam_min=0.7, name='Cowl')
for kk in range(3):
    armour('PauldronL', 'Dark', boxpts((0.12, 2.7, 0.2)), M @ Mx((-1.22, 0, -0.55 + kk * 0.4)), bevel=0, seams=False, groove=None, name='Slat')
stripe('PauldronL', M @ Mx((-0.2, 1.62, 0.1)), 1.4, 0.16)
R.rigid('PauldronL', c, 'Upper')

R.anchor('BackL', (-1.4, -2.6, 15.1), 'Upper')
R.anchor('BackR', (1.4, -2.6, 15.1), 'Upper')
R.anchor('Shoulder', (4.35, 0.2, 15.2), 'Arms')
R.anchor('Smoke', (0.5, -2.0, 13.4), 'Upper')

# ---------------------------------------------------------------- legs
# Short, thick reverse-stance legs: forward knee, high ankle, long pastern to the toes.
for s in (-1, 1):
    hip = (s * HIP_X, 0, HIP_Z)
    knee, Mt, Ms = walker_leg(R, s, hip, (s * (HIP_X + FOOT_OUT), ANKLE_Y, ANKLE_Z), THIGH, SHIN, ANKLE_Z, k=1.25,
                              st=dict(shin="layered", digi=True, foot_len=1.2, foot_w=1.45))
    hip_ram(R, s, hip, Mt, THIGH, k=1.1)

R.extra.update({'thigh': THIGH, 'shin': SHIN, 'ankle': ANKLE_Z, 'footOut': FOOT_OUT, 'upper': list(U(UPPER)), 'arms': list(U(ARMS)),
                'detach': ['PauldronR', 'ChestL', 'PauldronL', 'ChestR']})
run(R, os.path.dirname(os.path.abspath(__file__)), 8.2, 46)
