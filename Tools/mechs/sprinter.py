"""
Fast high-tech robot (December 2026). Blank page after the approved 50 m gun walker. Not exported.

Mustafa: "a high tech fast robot that can run incredibly fast compared to the others".
What makes a fast runner (ostrich, cheetah, legged-robot research such as Cassie):
  * long legs for the body, the longest bone the lowest one (long foot bone = long stride);
  * mass high and close to the hips: drives sit in the hip and thigh, the lower leg is lean;
  * springs in the leg store each landing and give it back (here inside armoured housings);
  * small frontal area, a compact body carried level over the hips, nothing hanging off it.
So: bird-order legs that are longer and leaner than the gun walker's, a two-toed running foot,
a low wedge body balanced over the hips, rail guns fixed along the back, boost nozzles at the rear.
Designed in units and scaled to HEIGHT (default 40 m: a lighter class than the 50 m gun walker).
"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('CONCEPT', 'R')
exec(open(os.path.join(HERE, 'giant50.py')).read().split("ARM = (")[0])   # frame, door, catwalk, windows, flood, building...
from parts import in_space
from hardsurf import transform_new, count
import bpy
R = Rig('Sprinter', 20.0)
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
HIP = V((2.95, -0.2, 9.2)); KNEE = V((3.05, 2.4, 6.4)); HOCK = V((3.15, -1.9, 3.4)); ANK = V((3.2, 0.4, 1.0))
LG = 'LegR'
THICK = float(os.environ.get('SLIM', '0.86'))   # a runner: leaner sections than the gun walker's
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
in_space(LG, Mt @ FAT, thigh)
drum3(LG, HIP, (1, 0, 0), 1.12, 1.7)
lathe(LG, 'Secondary', HIP + V((0.85, 0, 0)), (1, 0, 0), [(1.06, 0), (1.06, 0.12), (0.92, 0.2), (0.45, 0.2), (0, 0.2)], segs=40, name='HipCap')
bolt_ring(LG, HIP + V((1.06, 0, 0)), (1, 0, 0), 0.78, mat='Secondary')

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
in_space(LG, Mx(tuple(KNEE), (-22, 0, 0)) @ Matrix.Scale(0.98, 4), kneef)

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
in_space(LG, Ms @ FAT, shank)

# ---------------- hock: guard on the rear, the bending side (front) stays clear ----------------
def hockf():
    drum3(LG, (0, 0, 0), (1, 0, 0), 0.78, 1.5)
    def hk_(w, yf, yb, pk):
        return [(x, -y) for x, y in ks(w, yf, yb, pk)]
    rings = [hr(0.8, hk_(0.5, 0.86, 0.45, 0.04)), hr(0.2, hk_(0.64, 1.08, 0.35, 0.22)), hr(-0.45, hk_(0.6, 1.0, 0.35, 0.14)), hr(-0.8, hk_(0.44, 0.84, 0.45, 0.02))]
    shell(LG, 'Secondary', rings, bevel=0.04, name='HockGuard')
in_space(LG, Mx(tuple(HOCK), (0, 0, 0)) @ Matrix.Scale(0.98, 4), hockf)

# ---------------- cannon bone ----------------
Mm, hm = bone(HOCK, ANK, (0, 0.8, 0.6))
def meta():
    shell(LG, 'Dark', [zring(hm - 0.3, oct(0.46, 0.52, 0.12)), zring(-hm + 0.3, oct(0.4, 0.46, 0.1))], bevel=0.03, name='Beam')
    rings = [hr(hm - 1.4, cs(0.56, 0.72, 0.15)), hr(0.0, cs(0.7, 0.96, 0.08)), hr(-hm + 1.0, cs(0.66, 0.92, 0.1)), hr(-hm + 0.7, cs(0.52, 0.76, 0.2))]
    shell(LG, 'Primary', rings, bevel=0.04, name='MetaFront', cuts=[slot((0, 0, -0.2), (0, -0.3, 1))])
    shell(LG, 'Secondary', [rb(hm - 0.8, 0.5, -0.66, -0.2), rb(0.2, 0.6, -0.88, -0.2), rb(-hm + 0.9, 0.52, -0.76, -0.2)], bevel=0.04, name='MetaRear')
    plate(LG, 'Secondary', [(-0.5, 0.9), (0.4, 0.9), (0.62, 0.3), (0.5, -0.9), (-0.3, -0.9), (-0.5, -0.3)], 0.08, Mx((s * 0.74, 0.1, -0.1), (0, 0, 90)), bevel=0.02, name='MetaPlate')
    bolts(LG, (s * 0.79, 0.4, 0.75), (s * 0.79, 0.5, -0.75), None, (s, 0, 0), mat='Secondary')
in_space(LG, Mm @ FAT, meta)

# ---------------- foot: wedge body, three toes with caps, steel pads flush on the ground ----------------
# ---------------- foot: a narrow running foot, two long toes, heel pad flush on the ground ----------------
def foot():
    g = -ANK.z
    drum3(LG, (0, 0, 0), (1, 0, 0), 0.58, 1.2)
    shell(LG, 'Dark', [zring(g + 0.4, oct(0.62, 0.8, 0.2)), zring(-0.1, oct(0.42, 0.52, 0.14))], bevel=0.03, name='AnkleBlock')
    def fs(y, w, top, bot=None):
        bot = g + 0.12 if bot is None else bot
        return [(x, y, z) for x, z in sym([(0, top), (w * 0.55, top), (w, top - 0.26), (w, bot), (0, bot)])]
    rings = [fs(-1.5, 0.5, g + 0.46), fs(-1.1, 0.72, g + 0.7), fs(-0.4, 0.84, g + 0.82), fs(0.5, 0.88, g + 0.78), fs(1.15, 0.8, g + 0.5)]
    shell(LG, 'Secondary', rings, bevel=0.05, name='FootBody', cuts=[slot((0, -0.15, 0), (0, 1, 0.1)), box(Mx((s * 0.9, 0.0, g + 0.42)), (0.2, 0.6, 0.2))])
    light(LG, Mx((s * 0.84, 0.0, g + 0.42), (0, 0, -s * 90)), 0.5, 0.1)
    r2 = [fs(-0.4, 0.54, g + 1.0), fs(0.35, 0.6, g + 1.02), fs(1.05, 0.52, g + 0.7)]
    r2 = [[(x, y, max(z, g + 0.5)) for x, y, z in r] for r in r2]
    shell(LG, 'Primary', r2, bevel=0.04, name='Instep')
    chevrons(LG, Mx((s * 0.85, -0.8, g + 0.42), (0, 0, -s * 90)), 0.5, 0.16, n=4)
    for i in (-1, 1):
        Mtoe = Mx((i * 0.42, 1.0, g), (0, 0, -i * 6))
        def ts(y, w, top, bot=0.12):
            return [(x, y, z) for x, z in sym([(0, top), (w * 0.6, top), (w, top - 0.16), (w, bot), (0, bot)])]
        shell(LG, 'Secondary', [ts(-0.05, 0.36, 0.6), ts(1.2, 0.34, 0.54), ts(2.0, 0.28, 0.4), ts(2.35, 0.2, 0.32)], Mtoe, bevel=0.04, name='Toe', cuts=[slot((0, 1.1, 0), (0, 1, 0.2))])
        shell(LG, 'Primary', [ts(1.2, 0.29, 0.64), ts(1.95, 0.24, 0.48), ts(2.3, 0.17, 0.34)], Mtoe, bevel=0.03, name='ToeCap')
        shell(LG, 'Dark', [[(x, y, z) for x, z in sym([(0, 0.14), (w, 0.14), (w, 0.0), (0, 0.0)])] for y, w in ((-0.05, 0.38), (2.33, 0.22))], Mtoe, bevel=0.0, name='ToePad')
        cyl(LG, 'Dark', Mtoe @ Vector((0, 0.0, 0.36)), Mtoe.to_3x3() @ Vector((1, 0, 0)), 0.15, 0.9, ch=0.02, segs=14, name='ToePin')
    shell(LG, 'Dark', [fs(-1.48, 0.5, g + 0.3, g), fs(-1.1, 0.72, g + 0.3, g), fs(-0.4, 0.84, g + 0.3, g), fs(1.13, 0.8, g + 0.3, g)], bevel=0.0, name='Sole')
in_space(LG, Mx(tuple(ANK)), foot)

# =====================================================================================
# BODY (centre): a low wedge balanced over the hips, small frontal area
# =====================================================================================
def hsec(w, zt, zb):
    h = zt - zb
    return sym([(0, zt), (w * 0.62, zt), (w, zt - h * 0.3), (w, zb + h * 0.3), (w * 0.7, zb), (0, zb)])
# blunt, faceted, flat-topped: no tapering fish shape (rejected on the round-2 runner)
ST = [(4.4, 1.2, 9.85, 9.25), (3.9, 1.6, 10.3, 9.0), (2.65, 1.825, 10.925, 8.875), (1.4, 2.05, 11.55, 8.75), (-2.4, 2.1, 11.95, 8.75), (-3.4, 2.0, 11.95, 8.9), (-3.65, 1.85, 11.75, 9.1)]
shell(P, 'Primary', [yring(y, hsec(w, zt, zb)) for y, w, zt, zb in ST], bevel=0.06, name='Hull',
      cuts=[slot((0, 3.2, 0), (0, 1, 0)), slot((0, -1.0, 0), (0, 1, 0.15)), slot((0, 0, 10.05), (0, 0, 1)), slot((0.6, 0, 0), (1, 0, 0)), slot((-0.6, 0, 0), (1, 0, 0)),
            box(Mx((0, -2.2, 11.95)), (1.5, 1.3, 0.24)), box(Mx((0, 4.42, 9.55)), (1.1, 0.24, 0.2))])
light(P, Mx((0, 4.38, 9.55)), 1.0, 0.1)                                     # one optics slit across the blunt prow
louvres(P, face_matrix((0, -2.2, 11.84), (0, 0, 1), up=(0, 1, 0)), 1.36, 1.16, n=9, depth=0.05)   # radiator bank in the rear deck
blockc(P, 'Dark', (1.6, 3.4, 0.5), Mx((0, -0.2, 8.6)), ch=0.15, name='Keel')
lathe(P, 'Dark', (-2.2, -0.2, 9.2), (1, 0, 0), [(0, 0), (0.55, 0), (0.55, 4.4), (0, 4.4)], segs=28, name='Axle')
blockc(P, 'Secondary', (0.7, 1.6, 0.16), Mx((0, -0.3, 11.98)), ch=0.06, name='Spine')
lathe(P, 'Dark', (0, -0.6, 12.04), (0, 0, 1), [(0, 0), (0.26, 0), (0.26, 0.3), (0.12, 0.45), (0.1, 1.1), (0, 1.1)], segs=18, name='Mast')
blockc(P, 'Secondary', (0.9, 0.12, 0.36), Mx((0, -0.6, 13.08), (-6, 0, 0)), ch=0.04, name='Sensor')
N_HULL = count(P)

def both(fn):
    n0 = count(P)
    fn()
    for o in list(ml.PARTS[P][n0:]):
        _mirror_into(o, P)
from kit3 import _mirror_into
def body_side():
    louvres(P, face_matrix((1.845, 2.6, 9.9), (0.98, 0.18, 0)), 0.9, 0.42, n=5, depth=0.05)
    light(P, face_matrix((2.105, -2.6, 10.55), (1, 0, 0)), 1.4, 0.06)           # running light strip along the chine
    chevrons(P, face_matrix((1.72, 2.6, 9.3), (0.85, 0, -0.53)), 0.7, 0.14, n=4)
    # boost nozzles in the tail of the hull, for short sprints: flat, with steering vanes
    c = V((0.85, -3.6, 10.35))
    blockc(P, 'Dark', (1.1, 0.9, 0.8), Mx(tuple(c + V((0, -0.3, 0)))), ch=0.12, name='Nozzle', cuts=[box(Mx(tuple(c + V((0, -0.8, 0)))), (0.86, 0.6, 0.56))])
    louvres(P, face_matrix(c + V((0, -0.62, 0)), (0, -1, 0)), 0.84, 0.54, n=4, depth=0.06, tilt=20.0)
    bolts(P, c + V((-0.5, -0.76, 0.36)), c + V((0.5, -0.76, 0.36)), None, (0, -1, 0), mat='Dark')
both(body_side)

# =====================================================================================
# HIP COWL AND RAIL GUN (right): armour over the hip drive, the gun fixed above it
# =====================================================================================
PD = 'PodR'
def cowl(y, dz):
    return [(x + 0.35, y, z - dz + 0.6) for x, z in [(1.5, 10.0), (1.55, 10.85), (2.55, 11.0), (3.3, 10.72), (3.66, 10.1), (3.66, 9.22), (3.35, 9.38), (1.9, 9.9)]]
shell(PD, 'Secondary', [cowl(-1.75, 0.22), cowl(-1.3, 0.0), cowl(0.9, 0.0), cowl(1.45, 0.25)], bevel=0.05, name='Cowl',
      cuts=[slot((0, -0.2, 0), (0, 1, 0)), slot((3.3, 0, 0.6), (1, 0, -0.6))])
band(PD, face_matrix((4.02, 0.4, 10.3), (1, 0, 0)), 0.9, 0.1)
blockc(PD, 'Dark', (0.5, 1.0, 0.3), Mx((2.75, -0.15, 11.7)), ch=0.08, name='GunMount')
blockc(PD, 'Secondary', (0.72, 2.6, 0.62), Mx((2.75, -0.2, 12.1)), ch=0.14, name='Receiver', cuts=[box(Mx((3.11, -0.5, 12.1)), (0.12, 1.2, 0.36))])
louvres(PD, face_matrix((3.1, -0.5, 12.1), (1, 0, 0)), 1.1, 0.3, n=6, depth=0.04)
for zz in (12.28, 11.92):
    blockc(PD, 'Primary', (0.56, 4.2, 0.17), Mx((2.75, 3.2, zz)), ch=0.05, name='Rail')
blockc(PD, 'Glow', (0.18, 4.1, 0.12), Mx((2.75, 3.2, 12.1)), ch=0.0, name='Bore')
blockc(PD, 'Dark', (0.4, 4.0, 0.22), Mx((2.75, 3.2, 12.1)), ch=0.04, name='RailCore')
blockc(PD, 'Dark', (0.74, 0.32, 0.66), Mx((2.75, 5.35, 12.1)), ch=0.1, name='Muzzle')
for yy in (1.6, 2.9, 4.2):
    blockc(PD, 'Dark', (0.66, 0.16, 0.6), Mx((2.75, yy, 12.1)), ch=0.05, name='RailClamp')
lathe(PD, 'Secondary', (2.75, -1.55, 12.1), (0, -1, 0), [(0, 0), (0.3, 0), (0.34, 0.08), (0.34, 0.5), (0, 0.5)], segs=24, name='Capacitor')

# the body carries the design: upper works 10 % wider, 20 % longer and taller, about the hip line
UPS = Matrix.Translation((0, -0.2, 9.2)) @ Matrix.Diagonal((1.1, 1.2, 1.2, 1)) @ Matrix.Translation((0, 0.2, -9.2))
for part in (P, PD):
    for o in ml.PARTS[part]:
        if o.type == 'MESH' and o.name.split('.')[0] not in ('Axle',):
            o.data.transform(UPS @ o.matrix_world); o.matrix_world = Matrix.Identity(4)

# =====================================================================================
# MIRROR, DETAIL PASS, SCALE
# =====================================================================================
symmetrize(('Hull',))
ml.PARTS.setdefault('LegL', []); ml.PARTS.setdefault('PodL', [])
mirror_pairs()
ARMOUR = ('Cuisse', 'SidePlate', 'RearArmour', 'Lame', 'CalfArmour', 'KneeGuard', 'HockGuard', 'MetaFront', 'MetaRear', 'FootBody', 'Instep', 'Hull', 'Cowl', 'Receiver')
if not os.environ.get('NODRESS'):
    dress_symmetric(ARMOUR, seed=57, armour_kw=dict(min_area=0.3), extra=[(('Hull', 'Cowl', 'Cuisse'), dict(min_area=0.1, max_area=0.3, height=(0.025, 0.04), greeble=0.25))])
top = max((o.matrix_world @ v.co).z for obs in ml.PARTS.values() for o in obs if o.type == 'MESH' for v in o.data.vertices)
K = float(os.environ.get('HEIGHT', '40')) / top
SC = Matrix.Scale(K, 4)
for part, obs in ml.PARTS.items():
    for o in obs:
        if o.type == 'MESH':
            o.data.transform(SC @ o.matrix_world); o.matrix_world = Matrix.Identity(4)
for sx in (-1, 1):
    rail(P, [(sx * 1.38 * K, (y * 1.2 + 0.04) * K, (9.2 + 2.75 * 1.2) * K) for y in (-2.6, -1.4, -0.2)], (0, 0, 1), d=1.1, r=0.03)
