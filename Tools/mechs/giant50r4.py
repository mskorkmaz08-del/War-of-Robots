"""
50 m robot, round 4 (December 2026). Blank page. Not exported to the game.

Rounds 1 to 3 were all rejected. They were ship and tank hulls with turrets, set on legs,
built from plain lofted boxes. This one is designed as a robot and built the way the
accepted Lancer was built: a dark structural frame, shaped armour shells layered over it,
real panel breaks, recessed vents and lights, machined joint drums, bolted side plates.

Layout: bird-order legs (thigh forward-down, shank back-down, cannon bone forward-down,
three-toed foot), a cast pelvis with a toothed waist ring, a faceted torso with the bridge
window band under its brow, a reactor pack on the back, and the weapons carried in two
gun pods on trunnions at the sides of the torso (no arms, no hands). Two missile boxes
ride on the pack. Designed in units of 2.5 m and scaled at the end: 20 units = 50 m.
Paint (2026-12-08, Mustafa: red, not blue): PAINT="0.22,0.03,0.025;0.1,0.1,0.105;0.75,0.42,0.06".
"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('CONCEPT', 'R')
exec(open(os.path.join(HERE, 'giant50.py')).read().split("ARM = (")[0])   # frame, door, catwalk, windows, flood, building...
from parts import in_space
from hardsurf import transform_new, count
import bpy
R = Rig('Giant4', 26.0)
K = 2.5
S = 1   # the right side is modelled; the left is its mirror


def hr(z, pts, **kw):
    return zring(z, sym(pts), **kw)


def bone(a, b, front):
    """Frame at the midpoint of a->b: local Z up the bone (towards a), local Y the given front side."""
    a, b = V(a), V(b)
    z = (a - b).normalized()
    f = V(front)
    y = (f - z * f.dot(z)).normalized()
    x = y.cross(z)
    M = Matrix.Identity(4)
    for r in range(3):
        M[r][0], M[r][1], M[r][2] = x[r], y[r], z[r]
    M.translation = (a + b) / 2
    return M, (a - b).length / 2


# =====================================================================================
# LEG (right)
# =====================================================================================
HIP = V((3.0, -0.3, 10.7)); KNEE = V((3.3, 2.5, 7.85)); HOCK = V((3.5, -1.8, 4.4)); ANK = V((3.6, 0.3, 1.35))
LG = 'LegR'
LEGPARTS = ('Thigh', 'Knee', 'Shin', 'Hock', 'Meta', 'Foot')
THICK = 1.2   # legs thickened on Mustafa's ask (2026-12-08): cross-sections 20 % larger, joints to match
FAT = Matrix.Diagonal((THICK, THICK, 1, 1))
s = S


def cs(w, yf, yb):
    return [(0, yf), (w * 0.5, yf - 0.1), (w, yf - 0.5), (w, yb), (0, yb)]


def rb(z, w, yb, y0=-0.5):
    return [(w, y0, z), (w, yb + 0.22, z), (w * 0.55, yb, z), (-w * 0.55, yb, z), (-w, yb + 0.22, z), (-w, y0, z)]


# ---------------- thigh ----------------
Mt, ht = bone(HIP, KNEE, (0, 0.7, 0.7))
def thigh():
    shell(LG, 'Dark', [zring(ht - 0.3, oct(0.62, 0.7, 0.16), cy=-0.1), zring(-ht + 0.3, oct(0.5, 0.56, 0.14))], bevel=0.03, name='Beam')
    rings = [hr(ht - 0.7, cs(0.8, 0.95, 0.25)), hr(ht - 1.4, cs(1.0, 1.35, 0.1)), hr(0.0, cs(0.96, 1.4, 0.1)), hr(-ht + 1.2, cs(0.8, 1.2, 0.15)), hr(-ht + 0.75, cs(0.6, 1.0, 0.3))]
    shell(LG, 'Primary', rings, bevel=0.05, name='Cuisse',
          cuts=[slot((0, 0, 0.9), (0, -0.35, 1)), slot((0, 0, -0.6), (0, -0.35, 1)), box(Mx((s * 0.74, 1.1, 0.25), (0, 0, -s * 40)), (0.5, 0.3, 0.5))])
    louvres(LG, Mx((s * 0.68, 1.02, 0.25), (0, 0, -s * 40)), 0.46, 0.44, n=5, depth=0.06)
    band(LG, Mx((0, 1.405, -0.1)), 0.16, 0.5)
    outline = [(-0.9, 1.3), (-0.35, 1.75), (0.65, 1.75), (1.0, 1.3), (1.0, -0.4), (0.68, -1.3), (0.0, -1.65), (-0.5, -1.3), (-0.5, -0.3), (-0.9, 0.2)]
    plate(LG, 'Secondary', outline, 0.12, Mx((s * 1.06, 0, 0), (0, 0, 90)), bevel=0.025, name='SidePlate')
    for a, b in (((0.88, 1.2), (0.88, -0.35)), ((-0.78, 1.25), (-0.78, 0.3)), ((-0.25, 1.63), (0.55, 1.63))):
        bolts(LG, (s * 1.125, a[0], a[1]), (s * 1.125, b[0], b[1]), None, (s, 0, 0), mat='Secondary')
    chevrons(LG, face_matrix((s * 1.125, 0.2, -0.75), (s, 0, 0)), 1.0, 0.2, n=5)
    light(LG, face_matrix((s * 1.125, 0.25, 0.6), (s, 0, 0)), 0.5, 0.1)
    shell(LG, 'Secondary', [rb(1.2, 0.66, -0.85), rb(0.7, 0.74, -1.12), rb(-0.3, 0.7, -1.1), rb(-ht + 1.5, 0.62, -0.95)], bevel=0.04, name='RearArmour')
    shell(LG, 'Primary', [rb(0.5, 0.6, -1.22), rb(-0.2, 0.58, -1.2)], bevel=0.03, name='RearPad')
    bolts(LG, (-0.5, -1.13, 0.62), (0.5, -1.13, 0.62), None, (0, -1, 0), mat='Secondary')
LG = 'ThighR'
in_space(LG, Mt @ FAT, thigh)
drum3(LG, HIP, (1, 0, 0), 1.32, 2.0)
lathe(LG, 'Secondary', HIP + V((1.0, 0, 0)), (1, 0, 0), [(1.26, 0), (1.26, 0.12), (1.1, 0.2), (0.45, 0.2), (0, 0.2)], segs=40, name='HipCap')
bolt_ring(LG, HIP + V((1.21, 0, 0)), (1, 0, 0), 0.92, mat='Secondary')

# ---------------- knee: guard on the front, the bending side (rear) stays clear ----------------
def ks(w, yf, yb, pk):
    return [(0, yf + pk), (w * 0.55, yf), (w, yf - 0.5), (w, yb), (0, yb)]
def kneef():
    drum3(LG, (0, 0, 0), (1, 0, 0), 0.9, 1.7)
    rings = [hr(1.0, ks(0.56, 1.0, 0.55, 0.05)), hr(0.3, ks(0.74, 1.28, 0.4, 0.32)), hr(-0.5, ks(0.7, 1.2, 0.4, 0.2)), hr(-0.95, ks(0.5, 1.0, 0.55, 0.03))]
    shell(LG, 'Primary', rings, bevel=0.045, name='KneeGuard', cuts=[slot((0, 0, -0.1), (0, 0.15, 1))])
    light(LG, Mx((0, 1.565, 0.12), (6, 0, 0)), 0.34, 0.07)
    for xs in (-1, 1):
        bolts(LG, (xs * 0.66, 0.6, 0.6), (xs * 0.66, 0.74, -0.6), None, (xs, 0.4, 0), mat='Primary')
LG = 'KneeR'
in_space(LG, Mx(tuple(KNEE), (-22, 0, 0)) @ Matrix.Scale(1.16, 4), kneef)

# ---------------- shank: three overlapping lames on the front, closed calf behind ----------------
Ms, hs = bone(KNEE, HOCK, (0, 0.7, -0.7))
def shank():
    shell(LG, 'Dark', [zring(hs - 0.3, oct(0.56, 0.64, 0.14)), zring(-hs + 0.3, oct(0.44, 0.5, 0.12))], bevel=0.03, name='Beam')
    def lame(zt, zb, wt, wb, yft, yfb, mat, yb=-0.05, cuts=()):
        def ring(z, w, yf, drop):
            pts = sym([(0, yf), (w * 0.48, yf - 0.1), (w, yf - 0.55), (w, yb), (0, yb)])
            out = []
            for x, y in pts:
                d = drop * max(0.0, 1 - abs(x) / (w * 0.9)) if y > yb + 0.2 else 0.0
                out.append((x, y, z - d))
            return out
        zm = zb + (zt - zb) * 0.22
        rings = [ring(zt, wt * 0.9, yft - 0.12, 0), ring(zt - 0.15, wt, yft, 0), ring(zm, wb, yfb, 0.06), ring(zb, wb * 0.96, yfb - 0.04, 0.32)]
        return shell(LG, mat, rings, bevel=0.04, name='Lame', cuts=cuts)
    lame(hs - 0.8, 0.9, 0.8, 0.92, 1.0, 1.2, 'Primary', cuts=[slot((s * 0.3, 0, 0), (1, 0, 0))])
    lame(1.3, -0.5, 0.74, 0.8, 0.98, 1.08, 'Secondary')
    lame(-0.2, -hs + 1.5, 0.66, 0.66, 0.9, 0.88, 'Primary')
    band(LG, Mx((s * 0.12, 1.2, 1.3), (4, 0, 0)), 0.36, 0.12)
    def cb(z, w, yb):
        return rb(z, w, yb, y0=-0.2)
    shell(LG, 'Secondary', [cb(hs - 1.6, 0.62, -0.8), cb(0.4, 0.72, -1.05), cb(-1.2, 0.64, -0.95), cb(-hs + 0.9, 0.5, -0.7)], bevel=0.04, name='CalfArmour',
          cuts=[slot((0, 0, -0.4), (0, 0.3, 1))])
    shell(LG, 'Primary', [cb(0.2, 0.58, -1.16), cb(-0.9, 0.54, -1.06)], bevel=0.03, name='CalfPad')
    chevrons(LG, face_matrix((0, -1.0, -1.45), (0, -1, -0.15)), 0.6, 0.14, n=4)
    louvres(LG, face_matrix((s * 0.735, -0.5, 0.2), (s, 0, 0)), 0.5, 0.7, n=6, depth=0.05)
    ladder(LG, (-s * 0.66, -0.35, -1.9), (-s * 0.66, -0.35, 1.2), 24, (0, 1, 0), (-s, 0, 0), w=0.2, d=0.08)
LG = 'ShinR'
in_space(LG, Ms @ FAT, shank)

# ---------------- hock: guard on the rear, the bending side (front) stays clear ----------------
def hockf():
    drum3(LG, (0, 0, 0), (1, 0, 0), 0.78, 1.5)
    def hk_(w, yf, yb, pk):
        return [(x, -y) for x, y in ks(w, yf, yb, pk)]
    rings = [hr(0.8, hk_(0.5, 0.86, 0.45, 0.04)), hr(0.2, hk_(0.64, 1.08, 0.35, 0.22)), hr(-0.45, hk_(0.6, 1.0, 0.35, 0.14)), hr(-0.8, hk_(0.44, 0.84, 0.45, 0.02))]
    shell(LG, 'Secondary', rings, bevel=0.04, name='HockGuard')
LG = 'HockR'
in_space(LG, Mx(tuple(HOCK), (0, 0, 0)) @ Matrix.Scale(1.16, 4), hockf)

# ---------------- cannon bone ----------------
Mm, hm = bone(HOCK, ANK, (0, 0.8, 0.6))
def meta():
    shell(LG, 'Dark', [zring(hm - 0.3, oct(0.46, 0.52, 0.12)), zring(-hm + 0.3, oct(0.4, 0.46, 0.1))], bevel=0.03, name='Beam')
    rings = [hr(hm - 1.4, cs(0.56, 0.72, 0.15)), hr(0.0, cs(0.7, 0.96, 0.08)), hr(-hm + 1.0, cs(0.66, 0.92, 0.1)), hr(-hm + 0.7, cs(0.52, 0.76, 0.2))]
    shell(LG, 'Primary', rings, bevel=0.04, name='MetaFront', cuts=[slot((0, 0, -0.2), (0, -0.3, 1))])
    shell(LG, 'Secondary', [rb(hm - 0.8, 0.5, -0.66, -0.2), rb(0.2, 0.6, -0.88, -0.2), rb(-hm + 0.9, 0.52, -0.76, -0.2)], bevel=0.04, name='MetaRear')
    plate(LG, 'Secondary', [(-0.5, 0.9), (0.4, 0.9), (0.62, 0.3), (0.5, -0.9), (-0.3, -0.9), (-0.5, -0.3)], 0.08, Mx((s * 0.74, 0.1, -0.1), (0, 0, 90)), bevel=0.02, name='MetaPlate')
    bolts(LG, (s * 0.79, 0.4, 0.75), (s * 0.79, 0.5, -0.75), None, (s, 0, 0), mat='Secondary')
LG = 'MetaR'
in_space(LG, Mm @ FAT, meta)

# ---------------- foot: wedge body, three toes with caps, steel pads flush on the ground ----------------
def foot():
    g = -ANK.z
    drum3(LG, (0, 0, 0), (1, 0, 0), 0.7, 1.4)
    shell(LG, 'Dark', [zring(g + 0.45, oct(0.8, 1.0, 0.24)), zring(-0.1, oct(0.5, 0.62, 0.16))], bevel=0.03, name='AnkleBlock')
    def fs(y, w, top, bot=None):
        bot = g + 0.14 if bot is None else bot
        return [(x, y, z) for x, z in sym([(0, top), (w * 0.55, top), (w, top - 0.3), (w, bot), (0, bot)])]
    rings = [fs(-1.9, 0.66, g + 0.56), fs(-1.45, 0.9, g + 0.8), fs(-0.7, 1.04, g + 0.95), fs(0.5, 1.1, g + 0.92), fs(1.35, 1.04, g + 0.6)]
    shell(LG, 'Secondary', rings, bevel=0.05, name='FootBody', cuts=[slot((0, -0.2, 0), (0, 1, 0.1)), box(Mx((s * 1.1, 0.1, g + 0.46)), (0.2, 0.7, 0.24))])
    light(LG, Mx((s * 1.03, 0.1, g + 0.46), (0, 0, -s * 90)), 0.6, 0.12)
    r2 = [fs(-0.45, 0.66, g + 1.15), fs(0.4, 0.74, g + 1.18), fs(1.25, 0.66, g + 0.8)]
    r2 = [[(x, y, max(z, g + 0.6)) for x, y, z in r] for r in r2]
    shell(LG, 'Primary', r2, bevel=0.04, name='Instep')
    chevrons(LG, Mx((s * 1.04, -1.0, g + 0.5), (0, 0, -s * 90)), 0.6, 0.18, n=4)
    for i in (-1, 0, 1):
        Mtoe = Mx((i * 0.74, 1.3, g), (0, 0, -i * 12))
        def ts(y, w, top, bot=0.12):
            return [(x, y, z) for x, z in sym([(0, top), (w * 0.6, top), (w, top - 0.16), (w, bot), (0, bot)])]
        shell(LG, 'Secondary', [ts(-0.05, 0.36, 0.58), ts(0.9, 0.35, 0.52), ts(1.5, 0.3, 0.38), ts(1.8, 0.22, 0.34)], Mtoe, bevel=0.04, name='Toe', cuts=[slot((0, 0.8, 0), (0, 1, 0.2))])
        shell(LG, 'Primary', [ts(0.92, 0.3, 0.62), ts(1.45, 0.26, 0.46), ts(1.74, 0.19, 0.33)], Mtoe, bevel=0.03, name='ToeCap')
        shell(LG, 'Dark', [[(x, y, z) for x, z in sym([(0, 0.14), (w, 0.14), (w, 0.0), (0, 0.0)])] for y, w in ((-0.05, 0.38), (1.78, 0.26))], Mtoe, bevel=0.0, name='ToePad')
        cyl(LG, 'Dark', Mtoe @ Vector((0, 0.0, 0.36)), Mtoe.to_3x3() @ Vector((1, 0, 0)), 0.15, 0.9, ch=0.02, segs=14, name='ToePin')
    shell(LG, 'Dark', [fs(-1.88, 0.66, g + 0.3, g), fs(-1.45, 0.9, g + 0.3, g), fs(-0.7, 1.04, g + 0.3, g), fs(1.33, 1.04, g + 0.3, g)], bevel=0.0, name='Sole')
LG = 'FootR'
in_space(LG, Mx(tuple(ANK)) @ Matrix.Diagonal((1.14, 1.06, 1, 1)), foot)

# =====================================================================================
# PELVIS AND WAIST (centre)
# =====================================================================================
def ps(y, w, zt, zb):
    h = zt - zb
    return [(x, y, z) for x, z in sym([(0, zt), (w * 0.7, zt), (w, zt - h * 0.2), (w, zb + h * 0.28), (w * 0.55, zb), (0, zb)])]
shell(P, 'Secondary', [ps(-2.0, 1.5, 12.5, 11.0), ps(-1.3, 2.1, 12.8, 10.3), ps(1.2, 2.1, 12.8, 10.3), ps(1.9, 1.5, 12.5, 11.0)], bevel=0.05, name='Pelvis',
      cuts=[slot((0, 0, 11.9), (0, 0, 1)), slot((0.9, 0, 0), (1, 0, 0)), slot((-0.9, 0, 0), (1, 0, 0))])
lathe(P, 'Dark', (-2.6, -0.3, 11.6), (1, 0, 0), [(0, 0), (0.7, 0), (0.7, 5.2), (0, 5.2)], segs=32, name='Axle')
blockc(P, 'Dark', (2.0, 2.4, 0.4), Mx((0, -0.05, 10.2)), ch=0.15, name='Keel')
for sx in (-1, 1):
    light(P, Mx((sx * 0.45, 1.56, 11.5), (-17, 0, 0)), 0.5, 0.1)
    louvres(P, face_matrix((sx * 1.6, 1.62, 12.2), (sx * 0.2, 1, 0.1)), 0.7, 0.36, n=4, depth=0.05)
N_PELVIS = count(P)
# waist ring: toothed slewing ring between two machined flanges
lathe(P, 'Dark', (0, 0, 12.7), (0, 0, 1), [(0, 0), (2.5, 0), (2.5, 0.2), (2.28, 0.26), (2.28, 0.5), (2.56, 0.56), (2.56, 0.8), (0, 0.8)], segs=64, name='Slew')
NT = 72
for i in range(NT):
    a = 2 * math.pi * (i + 0.5) / NT
    armour(P, 'Metal', boxpts((0.11, 0.12, 0.22), ch=0.02), Mx((2.33 * math.sin(a), 2.33 * math.cos(a), 13.08), (0, 0, -math.degrees(a))), bevel=0, seams=False, groove=None, name='Tooth')
bolt_ring(P, (0, 0, 13.5), (0, 0, 1), 2.44, mat='Dark')

# =====================================================================================
# TORSO (centre)
# =====================================================================================
def to(w, yf, yb, ch):
    return [(0, yf), (w * 0.5, yf - 0.15), (w, yf - ch), (w, yb + ch * 0.6), (w * 0.6, yb), (0, yb)]
core = [hr(13.45, to(2.3, 2.0, -2.3, 1.0)), hr(14.3, to(3.0, 3.4, -2.8, 1.4)), hr(15.5, to(3.2, 3.9, -2.9, 1.6)), hr(16.5, to(2.8, 2.6, -2.8, 1.2)), hr(17.1, to(2.1, 1.5, -2.5, 0.9))]
shell(P, 'Primary', core, bevel=0.06, name='Core',
      cuts=[slot((0, 0, 14.7), (0, 0, 1)), slot((1.45, 0, 0), (1, 0, 0)), slot((-1.45, 0, 0), (1, 0, 0)), slot((0, 0, 16.2), (0, 0.2, 1)),
            box(Mx((0, 3.66, 15.1), (-22, 0, 0)), (2.5, 0.5, 0.3))])
light(P, Mx((0, 3.56, 15.1), (-22, 0, 0)), 2.3, 0.16)                       # bridge window band under the brow, looking down at the ground ahead
def both(fn):
    n0 = count(P)
    fn()
    for o in list(ml.PARTS[P][n0:]):
        kit3_mirror(o, P)
from kit3 import _mirror_into as kit3_mirror
def chest_side():
    # cheek plates bolted over the lower chest corners
    n = V((0.66, 0.75, -0.2)).normalized()
    plate(P, 'Secondary', [(-0.75, -0.5), (0.75, -0.6), (0.85, 0.2), (0.3, 0.52), (-0.65, 0.52)], 0.12, face_matrix(V((2.32, 2.86, 14.95)) + n * 0.03, n), bevel=0.025, name='Cheek')
    # collar block on the shoulder of the torso, flanking the centre valley
    def col(x, k):
        return [(x, y * k, 16.45 + (z - 16.45) * k) for y, z in [(2.5, 16.45), (2.1, 17.55), (-0.5, 17.85), (-1.7, 17.3), (-1.7, 16.45)]]
    shell(P, 'Primary', [col(0.95, 0.94), col(1.25, 1.0), col(2.3, 1.0), col(2.62, 0.9)], bevel=0.05, name='Collar', cuts=[slot((0, 0.6, 0), (0, 1, 0.25))])
    louvres(P, face_matrix((1.7, -1.72, 17.0), (0, -1, 0)), 0.9, 0.5, n=5, depth=0.05)
    # flank vents in a recess
    louvres(P, face_matrix((3.16, -0.9, 14.9), (1, 0, -0.1)), 1.1, 0.5, n=5, depth=0.05)
    # reactor pack details: side radiators, rear radiator bank, exhaust stack, missile box
    louvres(P, face_matrix((2.42, -3.7, 15.9), (1, 0, 0)), 1.3, 1.3, n=8, depth=0.06)
    louvres(P, face_matrix((1.0, -5.06, 15.5), (0, -1, 0)), 1.3, 1.7, n=10, depth=0.06)
    lathe(P, 'Dark', (0.6, -4.5, 16.8), (0, -0.35, 1), [(0, 0), (0.42, 0), (0.42, 1.3), (0.48, 1.34), (0.48, 1.6), (0.36, 1.6), (0.36, 0.6), (0, 0.6)], segs=24, name='Stack')
    Ml = Mx((1.62, -3.4, 17.85), (16, 0, 0))
    cells = [box(Ml @ Mx((cx, 1.2, cz)), (0.42, 0.5, 0.36)) for cx in (-0.5, 0, 0.5) for cz in (-0.22, 0.22)]
    blockc(P, 'Secondary', (1.7, 2.5, 1.0), Ml, ch=0.12, cuts=cells, name='Launcher')
    for cx in (-0.5, 0, 0.5):
        for cz in (-0.22, 0.22):
            lathe(P, 'Accent', Ml @ Vector((cx, 0.98, cz)), Ml.to_3x3() @ Vector((0, 1, 0)), [(0, 0), (0.15, 0), (0.1, 0.12), (0, 0.16)], segs=12, name='Warhead')
    blockc(P, 'Dark', (1.0, 1.2, 0.5), Mx((1.62, -3.5, 17.2)), ch=0.1, name='LauncherBase')
    # ammunition feed from the pack to the gun pod
    tube(P, 'Dark', [(2.3, -3.6, 14.5), (3.6, -3.4, 14.4), (4.9, -2.9, 14.7)], 0.24, segs=10, name='Feed')
both(chest_side)
def bp(y, w, zt, zb):
    h = zt - zb
    return [(x, y, z) for x, z in sym([(0, zt), (w * 0.72, zt), (w, zt - h * 0.16), (w, zb + h * 0.2), (w * 0.6, zb), (0, zb)])]
shell(P, 'Secondary', [bp(-2.5, 2.25, 16.8, 13.8), bp(-4.2, 2.4, 17.0, 13.6), bp(-5.0, 1.9, 16.5, 14.1)], bevel=0.05, name='Pack',
      cuts=[slot((0, -3.4, 0), (0, 1, 0)), slot((0, 0, 15.0), (0, 0, 1))])
# top centre: hatch, sensor mast, radar
blockc(P, 'Secondary', (1.2, 1.6, 0.3), Mx((0, 0.2, 17.2)), ch=0.1, name='Hatch')
lathe(P, 'Dark', (0, -1.3, 17.0), (0, 0, 1), [(0, 0), (0.4, 0), (0.4, 0.5), (0.2, 0.7), (0.16, 2.3), (0, 2.3)], segs=20, name='Mast')
blockc(P, 'Secondary', (1.5, 0.2, 0.68), Mx((0, -1.3, 19.64), (-8, 0, 0)), ch=0.06, name='Radar')
blockc(P, 'Dark', (0.5, 0.5, 0.3), Mx((0, -1.3, 19.3)), ch=0.08, name='RadarHead')

# =====================================================================================
# GUN POD (right) on a trunnion at the side of the torso
# =====================================================================================
PD = 'PodR'
TR = V((3.95, 0.2, 15.3))
drum3(PD, TR, (1, 0, 0), 1.25, 1.5)
def hood(y, zt, zb=16.3):
    return [(3.15, y, zb), (3.15, y, zt), (4.5, y, zt), (5.0, y, zt - 0.3), (5.0, y, zb)]
shell(PD, 'Primary', [hood(-1.4, 16.55, 16.35), hood(-0.8, 16.98), hood(1.1, 16.98), hood(1.8, 16.55, 16.35)], bevel=0.05, name='Hood', cuts=[slot((0, 0.15, 0), (0, 1, 0))])
PC = V((5.85, 0, 15.3))
def pr(y, w, h):
    return [(PC.x + x, y, PC.z + z) for x, z in oct(w, h, min(w, h) * 0.3)]
shell(PD, 'Primary', [pr(-2.7, 0.8, 0.72), pr(-2.1, 1.12, 1.0), pr(1.7, 1.12, 1.0), pr(2.7, 0.86, 0.8)], bevel=0.05, name='Receiver',
      cuts=[slot((0, 0.5, 0), (0, 1, 0)), slot((0, -1.1, 0), (0, 1, 0)), box(Mx((6.97, -0.3, 15.75)), (0.2, 1.0, 0.44))])
louvres(PD, face_matrix((6.9, -0.3, 15.75), (1, 0, 0)), 0.94, 0.4, n=5, depth=0.05)
light(PD, face_matrix((6.98, 1.2, 15.8), (1, 0, 0)), 0.6, 0.08)
blockc(PD, 'Secondary', (1.7, 3.2, 0.14), Mx((5.85, -0.2, 16.36)), ch=0.2, name='PodRoof')
for a, b in (((5.15, -1.6), (5.15, 1.2)), ((6.55, -1.6), (6.55, 1.2))):
    bolts(PD, (a[0], a[1], 16.44), (b[0], b[1], 16.44), None, (0, 0, 1), mat='Secondary')
blockc(PD, 'Dark', (2.0, 0.7, 1.5), Mx((5.85, 2.85, 15.3)), ch=0.3, name='Mantlet')
for bxo in (-0.52, 0.52):
    c = (PC.x + bxo, 3.1, 15.3)
    lathe(PD, 'Dark', c, (0, 1, 0), [(0, 0), (0.42, 0), (0.42, 1.5), (0.36, 1.62), (0, 1.62)], segs=28, name='Jacket')
    lathe(PD, 'Metal', c, (0, 1, 0), [(0, 1.5), (0.27, 1.5), (0.24, 5.2), (0.34, 5.26), (0.34, 6.0), (0.17, 6.0), (0.17, 5.5), (0, 5.5)], segs=28, name='Barrel')
    for yb_ in (5.42, 5.62, 5.82):
        armour(PD, 'Black', boxpts((0.7, 0.1, 0.12)), Mx((c[0], 3.1 + yb_, 15.3)), bevel=0, seams=False, groove=None, name='BrakePort')
lathe(PD, 'Secondary', (PC.x, -3.5, 15.3), (0, 1, 0), [(0, 0), (0.6, 0), (0.74, 0.14), (0.74, 0.8), (0, 0.8)], segs=32, name='AmmoDrum')
bolt_ring(PD, (PC.x, -3.5, 15.3), (0, -1, 0), 0.45, mat='Secondary')

# =====================================================================================
# MIRROR, DETAIL PASS, SCALE TO 50 m
# =====================================================================================
# proportions: legs a little shorter, the whole upper body 22 % larger, so the torso carries the design
# 2026-12-08: Mustafa: "for its size the legs are too small". The whole leg is scaled up by LEGS about the
# hip's x line on the ground (the hip stays on the pelvis side, the soles stay on the ground) and the
# pelvis and upper body ride up with the hip. The total is still rescaled to 50 m below.
LEGS = float(os.environ.get('LEGS', '1.15'))
LT = Matrix.Translation((HIP.x, 0, 0)) @ Matrix.Diagonal((LEGS, LEGS, LEGS, 1)) @ Matrix.Translation((-HIP.x, 0, 0))
for o in [o for pn in LEGPARTS for o in ml.PARTS[pn + 'R']]:
    if o.type == 'MESH':
        o.data.transform(LT @ o.matrix_world); o.matrix_world = Matrix.Identity(4)
DROP, UP, WZ = -0.9 + HIP.z * (LEGS - 1), 1.22, 12.7
T1 = Matrix.Translation((0, 0, DROP))
T2 = T1 @ Matrix.Translation((0, 0, WZ)) @ Matrix.Scale(UP, 4) @ Matrix.Translation((0, 0, -WZ))
for i, o in enumerate(ml.PARTS[P]):
    o.data.transform(T1 if i < N_PELVIS else T2)
for o in ml.PARTS[PD]:
    o.data.transform(T2)
K = 50.0 / ((20.0 - WZ) * UP + WZ + DROP)
def UB(x, y, z):
    return tuple(T2 @ Vector((x, y, z)) * K)
def LB(x, y, z):
    return tuple(T1 @ Vector((x, y, z)) * K)
# In-game model (GAME_EXPORT=1): the gun barrels and missile boxes are left out, because the game
# fits the robot's chosen weapons (they can be swapped) at the gun pods and on the back.
GAME = os.environ.get('GAME_EXPORT') == '1'
if GAME:
    DROP_NAMES = ('Barrel', 'Jacket', 'BrakePort', 'Launcher', 'Warhead')
    for part in list(ml.PARTS):
        keep = []
        for o in ml.PARTS[part]:
            if o.name.split('.')[0].split('_')[0] in DROP_NAMES:
                bpy.data.objects.remove(o, do_unlink=True)
            else:
                keep.append(o)
        ml.PARTS[part] = keep
symmetrize(('Core', 'Pack', 'Pelvis'))
for pn in LEGPARTS: ml.PARTS.setdefault(pn + 'L', [])
ml.PARTS.setdefault('PodL', [])
mirror_pairs()
ARMOUR = ('Cuisse', 'SidePlate', 'RearArmour', 'Lame', 'CalfArmour', 'KneeGuard', 'HockGuard', 'MetaFront', 'MetaRear', 'FootBody', 'Instep',
          'Core', 'Pelvis', 'Pack', 'Collar', 'Hood', 'Receiver', 'Launcher', 'PodRoof')
if not os.environ.get('NODRESS'):
    dress_symmetric(ARMOUR, seed=41, armour_kw=dict(min_area=0.3), extra=[(('Core', 'Pack', 'Receiver', 'Cuisse'), dict(min_area=0.1, max_area=0.3, height=(0.025, 0.04), greeble=0.3))])
SC = Matrix.Scale(K, 4)
for part, obs in ml.PARTS.items():
    for o in obs:
        if o.type == 'MESH':
            o.data.transform(SC @ o.matrix_world); o.matrix_world = Matrix.Identity(4)

# crew-scale furniture in real metres: this is what tells the eye how big the machine is
catwalk(UB(-1.8, -5.07, 13.9), UB(1.8, -5.07, 13.9), (0, -1, 0))
door(UB(0, -5.08, 13.93), (0, -1, 0))
for sx in (-1, 1):
    catwalk(LB(sx * 2.12, -1.2, 11.5), LB(sx * 2.12, 1.1, 11.5), (sx, 0, 0), w=1.0) if False else None
    rail(P, [UB(sx * 2.45, y, 17.1) for y in (-2.3, -1.0, 0.3)], (0, 0, 1), d=1.1, r=0.03)
    rail(P, [UB(sx * 5.0, y, 16.43) for y in (-1.7, -0.6, 0.5, 1.3)], (0, 0, 1), d=1.1, r=0.03)
if os.environ.get('SCALE', '1') == '1':
    building((-36, 16))


# =====================================================================================
# GAME EXPORT: rig as a game walker (Resources/RobotModels/Goliath.bytes)
# =====================================================================================
if GAME:
    from rig import U
    from mechlib import frame_look, frame_identity
    G = 1.0 / 1.4                      # model units: the game shows robots 1.4x their model size in battle
    GS = Matrix.Scale(G, 4)
    for part, obs in ml.PARTS.items():
        for o in obs:
            if o.type == 'MESH':
                o.data.transform(GS)
    def legp(p, side=1):
        q = (LT @ V(p)) * K * G
        return V((q.x * side, q.y, q.z))
    def upp(p):
        return (T2 @ V(p)) * K * G
    waist_z = (WZ + DROP) * K * G
    # pelvis below the waist ring rides on the root; everything above turns with the turret
    hull, torso = [], []
    for o in ml.PARTS[P]:
        if o.type != 'MESH' or len(o.data.vertices) == 0:
            continue
        cz = sum((v.co.z for v in o.data.vertices)) / len(o.data.vertices)
        (hull if cz < waist_z else torso).append(o)
    ml.PARTS['Hull'] = hull
    ml.PARTS['Torso'] = torso
    ml.PARTS['Arms'] = ml.PARTS.pop('PodR') + ml.PARTS.pop('PodL')
    del ml.PARTS[P]
    R.name = 'Goliath'
    hipR = legp(HIP)
    stand = hipR.z
    R.stand = stand
    R.extra['stand'] = stand
    R.rigid('Hull', (0, 0, stand), 'Root')
    UPPER = V((0, 0, waist_z))
    ARMSP = upp((0, TR.y, TR.z))
    R.rigid('Torso', UPPER, 'Upper')
    R.rigid('Arms', ARMSP, 'Arms')
    import math as _m
    for side, L in ((-1, 'L'), (1, 'R')):
        h, k_, hk, a = legp(HIP, side), legp(KNEE, side), legp(HOCK, side), legp(ANK, side)
        for nm, A_, B_ in (('Thigh', h, k_), ('Shin', k_, hk), ('Meta', hk, a)):
            R.frames[nm + L] = frame_look(U((A_ + B_) / 2), U(B_ - A_), (0, 0, 1)); R.parents[nm + L] = nm + L
        for nm, c in (('Knee', k_), ('Hock', hk), ('Foot', a)):
            R.frames[nm + L] = frame_identity(U(c)); R.parents[nm + L] = nm + L
        R.anchor('Hip' + L, h, 'Root')
        R.leg(L, h, a, (0, 1, 0))
        R.extra['legs'][-1].update({'hip': list(U(h)), 'knee': list(U(k_)), 'hock': list(U(hk)), 'ankle': list(U(a))})
        mount = upp((side * PC.x, 3.2, PC.z))
        R.anchor('Mount' + L, mount, 'Arms')
        R.anchor('Back' + L, upp((side * 1.62, -3.4, 17.6)), 'Upper')
    h, k_, hk, a = legp(HIP), legp(KNEE), legp(HOCK), legp(ANK)
    virt = ((k_ - h) + (a - hk)).length
    R.anchor('Shoulder', upp((0, 0.2, 17.4)), 'Upper')
    R.anchor('Smoke', upp((0, -1.0, 16.6)), 'Upper')
    R.extra.update({'thigh': virt, 'shin': (hk - k_).length, 'ankle': a.z, 'footOut': a.x - h.x,
                    'upper': list(U(UPPER)), 'arms': list(U(ARMSP))})
    top = max(v.co.z for obs in ml.PARTS.values() for o in obs if o.type == 'MESH' for v in o.data.vertices)
    print('GOLIATH stand %.2f hip %s ankle %.2f virt %.2f shank %.2f top %.2f (x1.4 = %.1f m) waist %.2f arms %s mount %s' % (
        stand, tuple(round(x, 2) for x in h), a.z, virt, (hk - k_).length, top, top * 1.4, waist_z, tuple(round(x, 2) for x in ARMSP), tuple(round(x, 2) for x in upp((PC.x, 3.2, PC.z)))))
    for part in ('Hull', 'Torso', 'Arms'):
        vs = [v.co for o in ml.PARTS[part] for v in o.data.vertices]
        lo = [min(v[i] for v in vs) for i in range(3)]; hi = [max(v[i] for v in vs) for i in range(3)]
        print('BOUNDS', part, [round(x, 2) for x in lo], [round(x, 2) for x in hi])
    R.out(os.environ.get('GAME_OUT', '/tmp/goliath'))
