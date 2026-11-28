"""
WARDEN - heavy shield-bearer walker (about 46 t), hard-surface model, Nov 2026.

A breaching machine: it walks into fire behind a 7.8 m tower shield carried on the
left forearm and fights with the gun on its right arm. The shield is a separate part
('Shield', on the Arms bone) so the game can give it a collider, dent it and knock it
loose when it breaks.

Look: a low, wide casemate chest like an armoured bulldozer cab, with the crew cupola
set off-centre to the right so the commander can see past the shield edge; a heavy
right pauldron, a hinged shield yoke on the left shoulder, battery cassettes and lift
jets on the back, and short thick legs with layered shins and broad feet.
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


reset()
STAND = 8.2
HIP_X, HIP_Z = 2.85, 7.7
THIGH, SHIN = 3.8, 3.9
ANKLE_Z = 1.25
FOOT_OUT = 0.85
UPPER = Vector((0, 0, 9.6))
ARMS = Vector((0, 0.2, 12.7))
R = Rig('Warden', STAND)

ring_top = pelvis(R, HIP_X, HIP_Z, k=1.05, ring_r=2.0)
# Armoured skirts hanging over the hips: three overlapping plates each side
for s in (-1, 1):
    for kk, (y, z) in enumerate(((1.0, 8.2), (0.0, 8.35), (-1.0, 8.2))):
        armour('Hull', 'Primary' if kk != 1 else 'Secondary',
               [(s * x, y + dy, z + dz) for dy in (-0.62, 0.62) for x, dz in ((1.75, 0.55), (1.95, 0.55), (2.35, -1.0), (2.15, -1.0))],
               bevel=0.04, seam_min=0.5, name='Skirt')

# ---------------------------------------------------------------- torso
T = 'Torso'
lathe(T, 'Metal', (0, 0, ring_top), (0, 0, 1), [(0, 0), (1.9, 0), (1.95, 0.06), (1.95, 0.28), (1.8, 0.34), (0, 0.34)], segs=48, name='RingTop')
armour(T, 'Dark', ngon(ring_top + 0.3, 1.8, 8, 22.5) + ngon(ring_top + 1.0, 2.0, 8, 22.5), bevel=0.05, seams=False, groove=None, name='Waist')
# Casemate: wide, low, steep sloped front, flat roof
case = sec(10.3, 2.4, 1.6, 0.5) + sec(11.2, 3.1, 2.1, 0.6, 0, 0.2) + sec(13.4, 3.2, 2.05, 0.6, 0, 0.05) + sec(14.3, 2.7, 1.55, 0.5, 0, -0.3)
armour(T, 'Dark', case, bevel=0.08, seams=False, groove=None, name='Casemate')
# Front glacis in two steep plates, with a lower bumper plate
armour(T, 'Primary', [(x, y, z) for x in (-3.0, 3.0) for (y, z) in ((2.35, 11.15), (2.65, 11.25), (2.5, 13.35), (2.2, 13.35))], bevel=0.06, seam_min=1.0, seam_w=0.25, name='Glacis')
armour(T, 'Secondary', [(x, y, z) for x in (-2.75, 2.75) for (y, z) in ((2.2, 13.3), (2.5, 13.4), (1.45, 14.45), (1.2, 14.35))], bevel=0.05, seam_min=1.0, seam_w=0.2, name='UpperGlacis')
armour(T, 'Secondary', [(x, y, z) for x in (-2.6, 2.6) for (y, z) in ((1.75, 10.2), (2.0, 10.3), (2.4, 11.2), (2.2, 11.25))], bevel=0.05, seam_min=0.6, name='Bumper')
hazard(T, Mx((0, 2.42, 10.85), (-60, 0, 0)), 4.6, 0.32, n=9)
# Side armour: thick flat plates with bolt rows
for s in (-1, 1):
    armour(T, 'Secondary', [(s * x, y, z) for x in (3.05, 3.4) for (y, z) in ((-1.9, 10.9), (2.0, 10.9), (1.9, 13.6), (-1.9, 13.6))], bevel=0.05, seam_min=1.2, name='SidePlate')
    bolts_line(T, (s * 3.42, -1.7, 13.35), (s * 3.42, 1.7, 13.35), 8, (s, 0, 0), 0.06)
    bolts_line(T, (s * 3.42, -1.7, 11.15), (s * 3.42, 1.7, 11.15), 8, (s, 0, 0), 0.06)
    grille(T, Mx((s * 3.42, -0.6, 12.25), (0, 0, -s * 90)), 1.8, 0.8, slats=5, depth=0.1)
    armour(T, 'Dark', boxpts((0.5, 0.7, 0.7), ch=0.15), Mx((s * 3.2, -1.4, 11.6)), bevel=0.04, seams=False, groove=None, name='ShLug')
# Roof deck with rails and a hatch
armour(T, 'Secondary', sec(14.25, 2.65, 1.5, 0.45, 0, -0.3) + sec(14.6, 2.3, 1.25, 0.4, 0, -0.35), bevel=0.05, seam_min=1.0, name='Roof')
armour(T, 'Dark', boxpts((1.1, 1.1, 0.16), ch=0.15), Mx((-1.2, -0.6, 14.65)), bevel=0.03, seams=False, groove=None, name='Hatch')
tube(T, 'Metal', [(-2.3, -1.4, 14.55), (-2.3, -1.4, 15.05), (-2.3, 0.4, 15.05), (-2.3, 0.4, 14.55)], 0.05, segs=6)
# Off-centre crew cupola (right): an armoured drum with periscope slots and a lit vision band
H = Vector((1.15, 0.35, 14.6))
armour(T, 'Primary', ngon(0.0, 1.05, 10, 18, cx=0, cy=0) + ngon(0.85, 0.95, 10, 18) + ngon(1.15, 0.7, 10, 18), Mx(H), bevel=0.05, seam_min=0.4, name='Cupola')
armour(T, 'Black', [(x, y, z) for x in (-0.65, 0.65) for (y, z) in ((0.8, 0.45), (0.98, 0.45), (0.98, 0.72), (0.8, 0.72))], Mx(H), bevel=0.02, seams=False, groove=None, name='VisionSlot')
armour(T, 'Glow', [(x, y, z) for x in (-0.55, 0.55) for (y, z) in ((0.99, 0.52), (1.02, 0.52), (1.02, 0.64), (0.99, 0.64))], Mx(H), bevel=0.0, seams=False, groove=None, name='Vision')
for a in (-55, 55):
    armour(T, 'Black', boxpts((0.22, 0.16, 0.16)), Mx(H + Vector((math.sin(math.radians(a)) * 0.98, math.cos(math.radians(a)) * 0.98, 0.6)), (0, 0, -a)), bevel=0, seams=False, groove=None, name='Periscope')
lathe(T, 'Dark', H + Vector((0.2, -0.3, 1.15)), (0, 0, 1), [(0, 0), (0.08, 0), (0.06, 1.6), (0, 1.6)], segs=6, name='Antenna')
lamp(T, Mx(H + Vector((-0.75, 0.75, 0.3)), (0, 0, 35)), 0.24, 0.12)
# Back: two battery cassettes, a radiator between them, two lift jets under
for s in (-1, 1):
    bc = Vector((s * 1.55, -2.55, 12.2))
    armour(T, 'Primary', boxpts((1.6, 1.3, 3.6), ch=0.3, endch=0.12), Mx(bc), bevel=0.06, seam_min=0.8, name='Cassette')
    for kk in range(4):
        armour(T, 'Dark', boxpts((1.66, 1.36, 0.1)), Mx(bc + Vector((0, 0, -1.2 + kk * 0.8))), bevel=0, seams=False, groove=None, name='CassetteBand')
    hazard(T, Mx(bc + Vector((0, -0.66, 1.35)), (0, 0, 180)), 1.3, 0.24, n=4)
    hose(T, [(s * 1.55, -1.9, 13.9), (s * 2.6, -1.6, 13.6), (s * 3.1, -0.6, 12.8)], 0.13)
    n = jet(T, (s * 1.55, -2.6, 9.85), (0, -0.3, -1), 1.0)
    R.anchor('Jet' + ('L' if s < 0 else 'R'), n, 'Upper', (0, -0.3, -1))
grille(T, Mx((0, -2.45, 12.4), (0, 0, 180)), 1.2, 2.6, slats=8, depth=0.12)
R.rigid('Torso', UPPER, 'Upper')

# Detachable glacis armour (two plates bolted on the front)
for s, nm in ((-1, 'ChestL'), (1, 'ChestR')):
    c = Vector((s * 1.45, 2.85, 12.3))
    M = Mx(c, (-4, 0, -s * 8))
    armour(nm, 'Primary', [(x, y, z) for x, z in ((-1.35, -1.0), (1.35, -1.0), (1.35, 0.85), (-1.35, 0.85)) for y in (-0.2, 0.2)], M, bevel=0.06, seam_min=0.8, name='Applique')
    stripe(nm, M @ Mx((0, 0.22, -0.6)), 2.4, 0.16)
    bolts_line(nm, M @ Vector((-1.15, 0.22, 0.65)), M @ Vector((1.15, 0.22, 0.65)), 6, M.to_3x3() @ Vector((0, 1, 0)), 0.06)
    R.rigid(nm, c, 'Upper')

# ---------------------------------------------------------------- arms
# Right: the gun arm. Left: a shorter shield arm with a heavy yoke.
arm(R, 1, (3.95, 0.2, 12.7), (4.05, 0.45, 10.4), (4.05, 1.75, 10.1), k=1.05, gauntlet=(1.1, 1.0, 1.05))
arm(R, -1, (-3.95, 0.2, 12.7), (-4.05, 0.45, 10.6), (-4.05, 1.55, 10.4), k=1.05, gauntlet=(1.2, 1.0, 1.15))
del R.anchors['MountL']     # the left arm holds the shield, not a gun
for s in (-1, 1):
    armour('Arms', 'Dark', boxpts((0.5, 0.7, 0.7), ch=0.15), Mx((s * 3.6, -1.55, 12.15)), bevel=0.04, seams=False, groove=None, name='ArmLug')
R.rigid('Arms', ARMS, 'Arms')
shoulder_rams(R, [((s * 3.2, -1.4, 11.6), (s * 3.6, -1.55, 12.15)) for s in (-1, 1)], k=1.0)

# Tower shield, built in its own frame: centre C, face toward +Y. Three faceted panels,
# the side panels swept back so it wraps round the left of the body.
SH = 'Shield'
C = Vector((-4.3, 3.55, 11.6))
HW, HH, TH = 1.05, 3.75, 0.32       # centre panel half width, half height, plate thickness
WING, SWEEP = 1.35, 20.0           # side panel width, sweep back (degrees)


def panel(xa, xb, ya, yb, z0, z1, cut_top, mat, inset=0.0, name='Panel'):
    """A thick plate between two vertical edges (x, y) at a and b, z0..z1, top corners chamfered."""
    pts = []
    for (x, y) in ((xa, ya), (xb, yb)):
        for t in (0.0, -TH):
            ct = cut_top if abs(x) > HW + 0.01 else 0.0
            pts += [(x, y + t, z0 + inset), (x, y + t, z1 - ct - inset)]
    armour(SH, mat, [tuple(C + Vector(p)) for p in pts], bevel=0.05, seam_min=0.8, seam_w=0.22, name=name)


sw = math.radians(SWEEP)
wx, wy = HW + WING * math.cos(sw), -WING * math.sin(sw)
# Bottom edge comes to a blunt point in the middle so it can bite into the ground
panel(-HW, HW, 0.0, 0.0, -HH, HH, 0.0, 'Primary', name='ShieldCentre')
armour(SH, 'Primary', [tuple(C + Vector(p)) for p in ((-HW, 0, -HH), (HW, 0, -HH), (0, 0, -HH - 0.3), (-HW, -TH, -HH), (HW, -TH, -HH), (0, -TH, -HH - 0.3))], bevel=0.04, seams=False, groove=None, name='ShieldToe')
for s in (-1, 1):
    # The inner wing (towards the body) stops short at the bottom so it clears the thigh when the body turns.
    panel(s * HW, s * wx, 0.0, wy, -HH + (2.6 if s > 0 else 0.35), HH - 0.1, 0.7, 'Secondary', name='ShieldWing')
# Applique armour layers on the face: two raised slabs and a heavy top brow
for z0, z1 in ((-HH + 0.5, -0.55), (-0.3, HH - 1.5)):
    armour(SH, 'Primary', [tuple(C + Vector((x, y, z))) for x in (-HW + 0.12, HW - 0.12) for y in (0.0, 0.2) for z in (z0, z1)], bevel=0.04, seam_min=0.6, seam_w=0.16, name='Layer')
armour(SH, 'Secondary', [tuple(C + Vector((x, y, z))) for x in (-wx + 0.2, wx - 0.2) for (y, z) in ((0.0, HH - 1.25), (0.32, HH - 1.05), (0.32, HH - 0.6), (0.0, HH - 0.35))], bevel=0.04, seam_min=10, name='Brow')
# Vision slit under the brow, lit from behind, and a lamp each side
armour(SH, 'Black', [tuple(C + Vector((x, y, z))) for x in (-0.75, 0.75) for y in (0.05, 0.24) for z in (HH - 1.45, HH - 1.3)], bevel=0, seams=False, groove=None, name='Slit')
armour(SH, 'Glow', [tuple(C + Vector((x, y, z))) for x in (-0.6, 0.6) for y in (0.06, 0.1) for z in (HH - 1.42, HH - 1.33)], bevel=0, seams=False, groove=None, name='SlitGlow')
for s in (-1, 1):
    lamp(SH, Mx(C + Vector((s * (HW + 0.55), 0.02 + wy * 0.4, HH - 1.0)), (0, 0, -s * SWEEP)), 0.3, 0.14)
# Hazard band near the bottom and a painted stripe up each wing
hazard(SH, Mx(C + Vector((0, 0.03, -HH + 0.32))), 2 * HW - 0.1, 0.36, n=5)
for s in (-1, 1):
    stripe(SH, Mx(C + Vector((s * (HW + WING * 0.5), wy * 0.5 + 0.03, 1.0)), (0, 0, -s * SWEEP)), 0.18, 3.4)
# Bolt rows round the face
for z in (-HH + 0.85, HH - 1.75):
    bolts_line(SH, C + Vector((-HW + 0.25, 0.22, z)), C + Vector((HW - 0.25, 0.22, z)), 5, (0, 1, 0), 0.07)
for s in (-1, 1):
    bolts_line(SH, C + Vector((s * (HW + 0.15), 0.03, -HH + 0.8)), C + Vector((s * (HW + 0.15), 0.03, HH - 0.8)), 7, (s * math.sin(sw), math.cos(sw), 0), 0.06)
# Back frame: a ladder of dark ribs and two braces down to the forearm yoke
for z in (-2.6, -0.8, 1.0, 2.8):
    xi = wx - 0.3 if z > -HH + 2.7 else HW - 0.2      # below the cut-back inner wing, stop at the centre panel
    beam(SH, 'Dark', C + Vector((-wx + 0.3, wy - TH - 0.1, z)), C + Vector((xi, wy - TH - 0.1, z)), 0.26, 0.3, up=(0, 1, 0), name='Rib')
for x in (-0.7, 0.7):
    beam(SH, 'Dark', C + Vector((x, -TH - 0.12, -HH + 0.6)), C + Vector((x, -TH - 0.12, HH - 0.5)), 0.3, 0.3, up=(0, 1, 0), name='Spine')
yoke = Vector((-4.05, 1.55, 10.4))
for dz in (-0.9, 0.9):
    a = yoke + Vector((0, 0.35, dz * 0.5))
    b = C + Vector((0, -TH - 0.3, dz * 1.6))
    beam(SH, 'Metal', a, b, 0.32, name='Brace')
    piston(SH, a + Vector((-0.55, 0, 0)), b + Vector((-0.55, 0.1, 0)), 0.13)
drum(SH, yoke + Vector((0, 0.25, 0)), (0, 0, 1), 0.7, 1.4, bolts=8)
R.rigid(SH, C, 'Arms')

# Heavy right pauldron (detachable) and a low hinge cowl on the left
c = Vector((4.3, 0.1, 14.0))
M = Mx(c)
armour('PauldronR', 'Primary', sec(-1.5, 1.2, 1.6, 0.45, 0.25, 0.05) + sec(-0.1, 1.5, 2.0, 0.6, 0.15, 0) + sec(0.75, 1.3, 1.8, 0.6, 0, 0) + sec(1.1, 0.85, 1.35, 0.4, -0.15, -0.05),
       M, bevel=0.08, seam_min=0.9, seam_w=0.2, name='Pauldron')
side_plate('PauldronR', 'Secondary', [(-1.8, 0.5), (1.8, 0.5), (1.6, -1.3), (-1.6, -1.3)], 0.2, (1.66, 0, -0.45), 1, 6, M=M,
           stripe_at=0.25, stripe_h=0.2, hazard_at=-0.95, bevel=0.05, seam_min=0.6, name='Plate')
lamp('PauldronR', M @ Mx((0.7, 2.0, 0.2)), 0.36, 0.14)
R.rigid('PauldronR', c, 'Upper')
c = Vector((-4.2, 0.0, 13.75))
M = Mx(c)
armour('PauldronL', 'Secondary', sec(-1.0, 1.0, 1.35, 0.4, -0.15, 0) + sec(0.3, 1.15, 1.5, 0.45, 0, 0) + sec(0.75, 0.8, 1.15, 0.35, 0.15, 0), M, bevel=0.06, seam_min=0.7, name='Cowl')
for kk in range(3):
    armour('PauldronL', 'Dark', boxpts((0.12, 2.6, 0.2)), M @ Mx((-1.2, 0, -0.55 + kk * 0.4)), bevel=0, seams=False, groove=None, name='Slat')
R.rigid('PauldronL', c, 'Upper')

R.anchor('BackL', (-1.55, -2.0, 14.6), 'Upper')
R.anchor('BackR', (1.55, -2.0, 14.6), 'Upper')
R.anchor('Shoulder', (4.3, -0.2, 15.3), 'Arms')
R.anchor('Smoke', (0.5, -1.6, 13.4), 'Upper')

# ---------------------------------------------------------------- legs
for s in (-1, 1):
    hip = (s * HIP_X, 0, HIP_Z)
    knee, Mt, Ms = walker_leg(R, s, hip, (s * (HIP_X + FOOT_OUT), 0, ANKLE_Z), THIGH, SHIN, ANKLE_Z, k=1.22,
                              st=dict(shin='layered', toes=3, foot_len=1.25, foot_w=1.15))
    hip_ram(R, s, hip, Mt, THIGH, k=1.1)

R.extra.update({'thigh': THIGH, 'shin': SHIN, 'ankle': ANKLE_Z, 'footOut': FOOT_OUT, 'upper': list(U(UPPER)), 'arms': list(U(ARMS)),
                'detach': ['PauldronR', 'ChestL', 'PauldronL', 'ChestR']})
run(R, os.path.dirname(os.path.abspath(__file__)), 8.4, 46)
