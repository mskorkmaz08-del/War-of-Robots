"""
ZEPHYR - medium hover gunship (about 26 t), hard-surface model, Nov 2026.

It has no legs and no wheels. A flat lifting-body hull rides about two metres off the
ground on four ducted lift fans, one on a pylon at each corner. Two thrust nozzles at
the tail push it along. It slides through turns and can climb high for a few seconds.
On top, a low wedge turret on a slewing ring carries a gun on each side, on short
weapon arms.

Look: a broad, flat hull with a raised spine, a sensor chin and landing skids under
the hull for when the fans die. The ducts are thick rings with guide vanes underneath
and a hot glow inside, with spinning fans (parts Fan0..3). Two canted tail fins, and a
wedge turret with a slit visor and a power pack. Machine forms only.

Game rig: Pad0..3 anchors (under each fan, pointing down) are where the hover springs
push and the downwash dust comes from. Thrust0/1 anchors are the tail nozzles.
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
STAND = 3.4                       # root height: the hull's middle when hovering
HOVER = 2.1                       # height of the duct mouths above the ground
UPPER = Vector((0, -0.6, 4.35))    # turret slewing ring
ARMS = Vector((0, -0.4, 6.1))      # weapon arm pivot
R = Rig('Zephyr', STAND)
H = 'Hull'

# ---------------------------------------------------------------- hull
# Lifting body: a broad flat core, wider at the back, with a pointed nose.
core = [(0, 6.6, 0.32, 0.2, 0, 3.15), (4.8, 1.9, 0.62, 0.35, 0, 3.25), (2.2, 2.9, 0.85, 0.5, 0, 3.35),
        (-2.6, 3.0, 0.85, 0.5, 0, 3.35), (-5.0, 2.5, 0.72, 0.4, 0, 3.3), (-5.7, 1.9, 0.5, 0.3, 0, 3.3)]
loft_y(H, 'Dark', [(y, w, h, ch, cx, cz) for (y, w, h, ch, cx, cz) in core], bevel=0.06, seams=False, groove=None, name='Core')
# Upper armour: a raised spine and two broad deck plates sloping to the sides
loft_y(H, 'Primary', [(6.3, 0.35, 0.3, 0.12, 0, 3.55), (4.0, 0.95, 0.4, 0.2, 0, 4.0), (0.5, 1.25, 0.45, 0.25, 0, 4.15), (-4.6, 1.1, 0.4, 0.2, 0, 4.05)],
       bevel=0.05, seam_min=0.9, seam_w=0.2, name='Spine')
for s in (-1, 1):
    armour(H, 'Secondary', [(s * x, y, z) for (x, y, z) in ((1.2, 4.6, 3.75), (1.75, 4.4, 3.65), (2.75, 2.0, 3.95), (2.85, -2.6, 3.95), (2.35, -4.8, 3.8), (1.05, -4.9, 4.05),
                                                           (1.2, 4.6, 3.55), (1.75, 4.4, 3.45), (2.75, 2.0, 3.7), (2.85, -2.6, 3.7), (2.35, -4.8, 3.55), (1.05, -4.9, 3.8))],
           bevel=0.05, seam_min=1.0, seam_w=0.2, name='Deck')
    stripe(H, Mx((s * 2.2, 0.4, 3.98), (90, 0, -s * 4)), 0.18, 3.6)
    # Side skirt along the waterline of the hull, with a row of bolts
    armour(H, 'Secondary', [(s * x, y, z) for x in (2.9, 3.15) for (y, z) in ((2.2, 2.6), (2.2, 3.5), (-2.6, 3.5), (-2.6, 2.6))], bevel=0.04, seam_min=0.8, name='Skirt')
    bolts_line(H, (s * 3.16, 2.0, 3.35), (s * 3.16, -2.4, 3.35), 7, (s, 0, 0), 0.06)
    grille(H, Mx((s * 3.17, -0.2, 2.95), (0, 0, -s * 90)), 2.4, 0.5, slats=4, depth=0.06)
# Underside: a keel, intake scoops and landing skids
loft_y(H, 'Secondary', [(4.6, 0.6, 0.3, 0.15, 0, 2.55), (-4.6, 0.8, 0.3, 0.15, 0, 2.5)], bevel=0.04, seam_min=1.2, name='Keel')
for s in (-1, 1):
    for y in (2.6, -3.0):
        beam(H, 'Dark', (s * 1.6, y, 2.6), (s * 1.9, y - 0.3, 1.55), 0.28, name='SkidStrut')
    tube(H, 'Metal', [(s * 1.9, 4.1, 1.75), (s * 1.9, 3.4, 1.45), (s * 1.9, -3.9, 1.45), (s * 1.9, -4.4, 1.7)], 0.16, segs=8, name='Skid')
# Nose: a sensor chin with a lens bar and lamps
armour(H, 'Black', [(x, y, z) for x in (-0.75, 0.75) for (y, z) in ((5.6, 2.95), (6.0, 3.05), (5.9, 3.3), (5.4, 3.3))], bevel=0.02, seams=False, groove=None, name='Chin')
armour(H, 'Glow', [(x, y, z) for x in (-0.6, 0.6) for (y, z) in ((5.98, 3.1), (6.02, 3.11), (5.95, 3.22), (5.9, 3.22))], bevel=0.0, seams=False, groove=None, name='ChinLens')
for s in (-1, 1):
    lamp(H, Mx((s * 1.6, 4.85, 3.3), (0, 0, -s * 25)), 0.4, 0.16)
hazard(H, Mx((0, 5.0, 3.75), (-75, 0, 0)), 1.4, 0.26, n=4)

# ---------------------------------------------------------------- lift fans
DUCT = [(4.3, 3.3), (-4.3, 3.3), (4.3, -3.2), (-4.3, -3.2)]
RO, RI, DH = 1.7, 1.32, 1.25          # duct outer and inner radius, height
for i, (x, y) in enumerate(DUCT):
    s = 1 if x > 0 else -1
    c = Vector((x, y, HOVER))
    # Duct ring: a thick lip on top, a flared mouth below
    lathe(H, 'Primary', c, (0, 0, 1), [(RI, 0.0), (RO - 0.1, 0.0), (RO, 0.12), (RO, DH - 0.25), (RO - 0.15, DH), (RI + 0.12, DH), (RI, DH - 0.12), (RI - 0.04, 0.3), (RI, 0.0)],
          segs=40, name='Duct')
    lathe(H, 'Dark', c + Vector((0, 0, DH * 0.45)), (0, 0, 1), [(RO + 0.01, 0), (RO + 0.06, 0), (RO + 0.06, 0.3), (RO + 0.01, 0.3)], segs=40, name='DuctBand')
    lathe(H, 'Hot', c + Vector((0, 0, 0.32)), (0, 0, 1), [(RI - 0.06, 0), (RI - 0.03, 0), (RI - 0.03, 0.12), (RI - 0.06, 0.12)], segs=40, name='DuctGlow')
    # Guide vanes across the mouth and a stator cross holding the motor
    for kk in range(4):
        yy = -0.9 + kk * 0.6
        hw = math.sqrt(max(0.05, RI * RI - yy * yy)) - 0.05
        armour(H, 'Dark', boxpts((2 * hw, 0.08, 0.28)), Mx(c + Vector((0, yy, 0.1)), (12, 0, 0)), bevel=0, seams=False, groove=None, name='Vane')
    for a in (0, 90):
        armour(H, 'Dark', boxpts((2 * RI - 0.1, 0.14, 0.14)), Mx(c + Vector((0, 0, 0.72)), (0, 0, a + 45)), bevel=0.01, seams=False, groove=None, name='Stator')
    lathe(H, 'Metal', c + Vector((0, 0, 0.55)), (0, 0, 1), [(0, 0), (0.42, 0), (0.45, 0.1), (0.45, 0.42), (0.3, 0.5), (0, 0.52)], segs=20, name='Motor')
    # The fan itself spins in the game
    F = 'Fan%d' % i
    fc = c + Vector((0, 0, 0.98))
    lathe(F, 'Dark', fc, (0, 0, 1), [(0, -0.12), (0.36, -0.12), (0.4, 0.0), (0.36, 0.12), (0, 0.16)], segs=20, name='Hub')
    lathe(F, 'Glow', fc + Vector((0, 0, 0.16)), (0, 0, 1), [(0, 0), (0.12, 0), (0, 0.03)], segs=12, name='HubLight')
    for b in range(9):
        t = 360.0 * b / 9
        armour(F, 'Metal', boxpts((RI - 0.5, 0.36, 0.05)), Mx(fc, (0, 0, t)) @ Mx(((RI - 0.5) / 2 + 0.38, 0, 0), (28, 0, 0)), bevel=0, seams=False, groove=None, name='Blade')
    R.spin(F, fc, 'Root', (0, 0, 1), 900.0 * (1 if i % 2 == 0 else -1))
    R.anchor('Pad%d' % i, c + Vector((0, 0, 0.05)), 'Root', (0, 0, -1))
    # Pylon from the hull to the duct: two flat beams with a piston between them
    inner = Vector((s * 2.85, y, 3.3))
    outer = c + Vector((-s * (RO - 0.1), 0, DH * 0.62))
    beam(H, 'Secondary', inner + Vector((0, 0.55, 0)), outer + Vector((0, 0.55, 0)), 0.32, 0.5, name='Pylon')
    beam(H, 'Secondary', inner + Vector((0, -0.55, 0)), outer + Vector((0, -0.55, 0)), 0.32, 0.5, name='Pylon')
    armour(H, 'Primary', [(px, py, pz) for px in (inner.x, outer.x) for py in (y - 0.75, y + 0.75) for pz in (outer.z + 0.28, outer.z + 0.42)],
           bevel=0.03, seam_min=0.6, name='PylonCap')
    piston(H, inner + Vector((0, 0, -0.45)), outer + Vector((0, 0, -0.35)), 0.12)
    lamp(H, Mx(c + Vector((s * 0.3, (1 if y > 0 else -1) * RO, DH * 0.75)), (0, 0, 0 if y > 0 else 180)), 0.3, 0.12)

# ---------------------------------------------------------------- tail
for s in (-1, 1):
    n = jet(H, (s * 1.25, -5.55, 3.35), (0, -1, 0), 0.95)
    R.anchor('Thrust%d' % (0 if s < 0 else 1), n, 'Root', (0, -1, 0))
    # Canted tail fins (knocked off as the hull takes damage)
    nm = 'FinL' if s < 0 else 'FinR'
    fb = Vector((s * 2.05, -4.6, 3.95))
    armour(nm, 'Primary', [(fb.x + s * dx + t, fb.y + dy, fb.z + dz) for (dy, dz, dx) in ((0.9, 0, 0), (-0.9, 0, 0), (-1.7, 2.0, 0.6), (-0.95, 2.1, 0.6)) for t in (-0.09, 0.09)],
           bevel=0.03, seam_min=0.7, name='Fin')
    stripe(nm, Mx((fb.x + s * 0.4, fb.y - 1.0, fb.z + 1.35), (0, 0, s * 90)) @ Mx((0, 0, 0), (0, -s * 15, 0)), 0.9, 0.16)
    lamp(nm, Mx((fb.x + s * 0.62, fb.y - 1.35, fb.z + 2.0), (0, 0, -s * 90)), 0.22, 0.1, mat='Accent')
    R.rigid(nm, fb, 'Root')
R.rigid(H, (0, 0, STAND), 'Root')

# ---------------------------------------------------------------- turret
# Built at a base height, then lifted by TZ so the weapon arms clear the deck and the
# spine all the way round.
TZ = 0.95
TURRET_PARTS = ('Torso', 'Antenna', 'PauldronL', 'PauldronR', 'Arms')
T = 'Torso'
lathe(T, 'Metal', UPPER, (0, 0, 1), [(0, 0), (1.55, 0), (1.6, 0.06), (1.6, 0.26), (1.45, 0.32), (0, 0.32)], segs=48, name='RingTop')
armour(T, 'Dark', ngon(UPPER.z + 0.3, 1.45, 8, 22.5, cx=UPPER.x, cy=UPPER.y) + ngon(UPPER.z + 0.85, 1.6, 8, 22.5, cx=UPPER.x, cy=UPPER.y), bevel=0.04, seams=False, groove=None, name='Waist')
# Low wedge body: a long sloped glacis up to a flat roof, wider at the back
body = [(x, y, z) for (y, w, zb, zt) in ((2.05, 1.25, 4.85, 5.2), (1.15, 1.8, 4.8, 6.25), (0.2, 1.95, 4.8, 6.95), (-2.55, 1.95, 4.85, 7.0), (-3.0, 1.6, 5.0, 6.7))
        for x in (-w, w) for z in (zb, zt)]
armour(T, 'Dark', body, bevel=0.06, seams=False, groove=None, name='TurretCore')
# Glacis: two plates either side of a raised centre rib, standing proud of the slope
for s in (-1, 1):
    armour(T, 'Primary', [(s * x, y + 0.12 * nz, z + 0.12 * nz2) for (x, y, z) in ((0.25, 2.1, 5.25), (1.3, 2.05, 5.2), (1.85, 1.15, 6.25), (1.95, 0.25, 6.95), (0.25, 0.25, 7.0))
                           for (nz, nz2) in ((0, 0), (1, 0.9))], bevel=0.05, seam_min=0.6, seam_w=0.18, name='Glacis')
    armour(T, 'Secondary', [(s * x, y, z) for x in (1.95, 2.2) for (y, z) in ((0.9, 4.95), (0.3, 6.85), (-2.5, 6.85), (-2.5, 4.95))], bevel=0.04, seam_min=0.8, name='Cheek')
    armour(T, 'Dark', boxpts((0.55, 0.7, 0.7), ch=0.15), Mx((s * 1.7, -1.7, 5.25)), bevel=0.04, seams=False, groove=None, name='ShLug')
    lamp(T, Mx((s * 1.55, 1.75, 5.55), (-50, 0, 0)), 0.3, 0.12)
loft_y(T, 'Secondary', [(0.95, 0.2, 0.12, 0.06, 0, 6.62), (0.25, 0.25, 0.14, 0.06, 0, 7.12)], bevel=0.02, seams=False, groove=None, name='Rib')
armour(T, 'Primary', [(x, y, z) for x in (-1.75, 1.75) for (y, z) in ((0.15, 7.0), (0.15, 7.15), (-2.4, 7.2), (-2.6, 6.95))], bevel=0.05, seam_min=1.0, name='Roof')
# Visor: a slit across the glacis, lit from inside
M = Mx((0, 1.12, 6.32), (-42, 0, 0))
armour(T, 'Black', boxpts((2.4, 0.4, 0.3), ch=0.05), M, bevel=0.02, seams=False, groove=None, name='VisorSlot')
armour(T, 'Glow', boxpts((2.15, 0.1, 0.13)), M @ Mx((0, 0.17, 0)), bevel=0.0, seams=False, groove=None, name='Visor')
# Power pack at the back with a vented cover
armour(T, 'Secondary', [(x, y, z) for x in (-1.3, 1.3) for (y, z) in ((-2.6, 5.0), (-3.35, 5.15), (-3.35, 6.55), (-2.6, 6.7))], bevel=0.05, seam_min=0.7, name='Pack')
grille(T, Mx((0, -3.37, 5.85), (0, 0, 180)), 1.9, 1.1, slats=5, depth=0.08)
R.rigid(T, UPPER, 'Upper')
# Antenna mast (detachable)
mast = Vector((-1.2, -2.1, 7.15))
armour('Antenna', 'Dark', boxpts((0.3, 0.3, 0.4), ch=0.06), Mx(mast + Vector((0, 0, 0.2))), bevel=0.03, seams=False, groove=None, name='MastBase')
lathe('Antenna', 'Dark', mast, (0, 0, 1), [(0.06, 0.4), (0.045, 2.2), (0.0, 2.3)], segs=8, name='Mast')
lathe('Antenna', 'Glow', mast + Vector((0, 0, 2.1)), (0, 0, 1), [(0, 0), (0.06, 0), (0, 0.1)], segs=10, name='Tip')
R.rigid('Antenna', mast, 'Upper')
# Shoulder pods over the arm pivots (detachable)
for s, nm in ((-1, 'PauldronL'), (1, 'PauldronR')):
    cc = Vector((s * 2.75, -0.5, 7.0))
    armour(nm, 'Primary', sec(-0.45, 0.85, 1.15, 0.3) + sec(0.25, 0.8, 1.2, 0.35) + sec(0.5, 0.5, 0.85, 0.25), Mx(cc), bevel=0.05, seam_min=0.5, name='Pauldron')
    stripe(nm, Mx(cc + Vector((s * 0.86, 0, -0.1)), (0, 0, -s * 90)), 1.4, 0.14)
    R.rigid(nm, cc, 'Upper')

# ---------------------------------------------------------------- weapon arms
k = 0.78
for s in (-1, 1):
    arm(R, s, (s * 2.75, -0.4, 6.1), (s * 2.85, -0.25, 4.95), (s * 2.85, 0.85, 4.85), k=k, gauntlet=(0.95, 1.0, 0.95))
    armour('Arms', 'Dark', boxpts((0.45, 0.6, 0.6), ch=0.12), Mx((s * 2.2, -1.9, 5.65)), bevel=0.04, seams=False, groove=None, name='ArmLug')
R.rigid('Arms', ARMS, 'Arms')
lift = Matrix.Translation((0, 0, TZ))
for p_ in TURRET_PARTS:
    transform_new(p_, 0, lift)
    f = R.frames[p_]
    R.frames[p_] = (f[0] + Vector((0, TZ, 0)), f[1], f[2], f[3])
for a_ in ('MountL', 'MountR'):
    R.anchors[a_]['p'][1] += TZ
UPPER = UPPER + Vector((0, 0, TZ))
ARMS = ARMS + Vector((0, 0, TZ))
# A taller slewing column under the lifted turret
lathe(T, 'Dark', UPPER - Vector((0, 0, TZ + 0.05)), (0, 0, 1), [(0, 0), (1.25, 0), (1.25, TZ + 0.05), (0, TZ + 0.05)], segs=32, name='Column')
for kk in range(8):
    a = math.radians(22.5 + 45 * kk)
    armour(T, 'Metal', boxpts((0.22, 0.22, TZ * 0.8)), Mx(UPPER + Vector((math.cos(a) * 1.25, math.sin(a) * 1.25, -TZ * 0.5)), (0, 0, 22.5 + 45 * kk)), bevel=0.02, seams=False, groove=None, name='ColumnRib')
shoulder_rams(R, [((s * 1.7, -1.7, 5.25 + TZ), (s * 2.2, -1.9, 5.65 + TZ)) for s in (-1, 1)], k=0.7)

R.anchor('BackL', (-1.1, -2.9, 7.05 + TZ), 'Upper')
R.anchor('BackR', (1.1, -2.9, 7.05 + TZ), 'Upper')
R.anchor('Shoulder', (2.85, -0.6, 7.6 + TZ), 'Arms')
R.anchor('Smoke', (0, -1.4, 5.2 + TZ), 'Upper')

R.extra.update({'upper': list(U(UPPER)), 'arms': list(U(ARMS)), 'hover': HOVER, 'pads': 4,
                'detach': ['PauldronL', 'FinR', 'Antenna', 'PauldronR', 'FinL']})
run(R, os.path.dirname(os.path.abspath(__file__)), 4.0, 32)
