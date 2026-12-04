"""
LANCER, third-generation model (December 2026 redesign): a tall marksman walker.

What changed from the second generation, and why:
  * the upper body no longer floats on a thin ring: a deep armoured waist collar and a
    proper cast pelvis carry it
  * the chest is one shaped prow (a ship's bow pointing at the target) instead of a box
    with plates hung on it
  * the head sits low between collar guards: a wedge sensor housing with a visor band
    and a long rangefinder scope on its right side (the marksman's mark)
  * the back is one power pack: reactor housing, radiator banks, exhaust stacks and the
    two jump thrusters built into its underside
  * legs: shaped cuisse, pointed knee guard, three overlapping greave lames with chevron
    edges, larger two-toed feet with a heel spur that look able to carry the machine
  * real panel breaks, stencilled markings, rungs and rails at human size for scale
Skeleton, anchors and part names match the second-generation Lancer, so the game rig,
gait and weapon mounts are unchanged.
"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mechlib import reset
from mathutils import Vector, Matrix
from hardsurf import *
from parts import live_ram, gear, shoulder_rams, jet, in_space
from rig import Rig, U, leg_pose, bone_matrix, run
from mechlib import frame_look, frame_identity
from kit3 import *

reset()
STAND = 7.6
HIP_X, HIP_Z = 2.0, 7.35
THIGH, SHIN, ANKLE_Z, FOOT_OUT = 3.8, 4.0, 1.0, 0.45
UPPER = Vector((0, 0, 8.7))
ARMS = Vector((0, 0.1, 11.6))
R = Rig('Lancer', STAND)
UNIT = '07'


def half(z, pts):
    """Ring at height z from a half outline [(x, y)]."""
    return zring(z, sym(pts))


# =====================================================================================
# LEGS
# =====================================================================================

def leg(s):
    L = 'L' if s < 0 else 'R'
    hip = V((s * HIP_X, 0, HIP_Z)); ank = V((s * (HIP_X + FOOT_OUT), 0, ANKLE_Z))
    knee = leg_pose(hip, ank, THIGH, SHIN, (0, 1, 0))
    Mt = bone_matrix(hip, knee)
    Ms = bone_matrix(knee, ank)
    ht, hs = THIGH / 2, SHIN / 2
    T, K, S_, F = 'Thigh' + L, 'Knee' + L, 'Shin' + L, 'Foot' + L

    # ---------------- THIGH ----------------
    def thigh():
        drum(T, (0, 0, ht), (1, 0, 0), 0.86, 1.2, bolts=12)
        # armoured hub cap on the outer face
        lathe(T, 'Secondary', (s * 0.6, 0, ht), (s, 0, 0), [(0.82, 0), (0.82, 0.1), (0.7, 0.2), (0.34, 0.2), (0.3, 0.12), (0, 0.12)], segs=32, name='HipCap')
        bolt_ring(T, (s * 0.79, 0, ht), (s, 0, 0), 0.52, 8, 0.05)
        # structural beam, tapering to the knee
        shell(T, 'Dark', [zring(ht - 0.2, oct(0.5, 0.55, 0.14), cy=-0.08), zring(-ht + 0.2, oct(0.44, 0.48, 0.12), cy=-0.05)], bevel=0.03, segs=1, name='Beam')
        # cuisse: one shaped front shell with a keel, swelling below the hip and tucking in above the knee
        def cs(w, yf, yb):
            return [(0, yf), (w * 0.5, yf - 0.1), (w, yf - 0.42), (w, yb), (0, yb)]
        rings = [half(ht + 0.1, cs(0.66, 0.74, 0.2)), half(ht - 0.55, cs(0.76, 1.02, 0.1)), half(0.1, cs(0.72, 1.06, 0.1)),
                 half(-ht + 1.25, cs(0.6, 0.94, 0.15)), half(-ht + 0.85, cs(0.48, 0.8, 0.25))]
        shell(T, 'Primary', rings, bevel=0.05, name='Cuisse',
              cuts=[slot((0, 0, 0.75), (0, -0.35, 1)), slot((0, 0, -0.55), (0, -0.35, 1)), box(Mx((s * 0.56, 0.9, 1.12), (0, 0, -s * 40)), (0.46, 0.3, 0.42))])
        louvres(T, Mx((s * 0.5, 0.82, 1.12), (0, 0, -s * 40)), 0.42, 0.38, n=5, depth=0.06)
        band(T, Mx((0, 1.065, -0.05)), 0.14, 0.9)
        # outer side plate, cut with a notch, bolted
        outline = [(-0.72, 1.15), (-0.3, 1.5), (0.5, 1.5), (0.78, 1.1), (0.78, -0.35), (0.52, -1.15), (0.0, -1.42), (-0.42, -1.1), (-0.42, -0.25), (-0.72, 0.15)]
        Mp = Mx((s * 0.82, 0, 0), (0, 0, 90))
        plate(T, 'Secondary', outline, 0.1, Mp, bevel=0.025, name='SidePlate')
        for a, b, n in (((0.68, 1.0), (0.68, -0.3), 5), ((-0.62, 1.05), (-0.62, 0.3), 3), ((-0.2, 1.4), (0.42, 1.4), 3)):
            bolts(T, (s * 0.875, a[0], a[1]), (s * 0.875, b[0], b[1]), n, (s, 0, 0), 0.04)
        text(T, UNIT, face_matrix((s * 0.875, 0.2, 0.55), (s, 0, 0)), 0.5)
        chevrons(T, face_matrix((s * 0.875, 0.18, -0.6), (s, 0, 0)), 0.85, 0.18, n=5)
        # inner side: maintenance rungs up the frame (a person climbs these)
        ladder(T, (-s * 0.5, 0.1, -1.4), (-s * 0.5, 0.1, 1.1), 11, (0, 1, 0), (-s, 0, 0))
        # knee rams live inside an armoured channel down the back of the thigh: a back wall and two
        # side walls, open at the bottom where the calf anchor swings in as the knee bends
        for xs in (-1, 1):
            blockc(T, 'Dark', (0.12, 0.34, 0.4), Mx((xs * 0.52, -0.66, 0.55)), ch=0.03, bevel=0.015, name='KneeRamCheek')
        cyl(T, 'Metal', (0, -0.76, 0.55), (1, 0, 0), 0.085, 1.02, ch=0.015, segs=10, name='KneeRamPin')
        def ch_(z, w, yb):
            return [(w, -0.5, z), (w, yb + 0.2, z), (w - 0.2, yb, z), (-w + 0.2, yb, z), (-w, yb + 0.2, z), (-w, -0.5, z),
                    (-w + 0.09, -0.5, z), (-w + 0.09, yb + 0.24, z), (-w + 0.24, yb + 0.09, z), (w - 0.24, yb + 0.09, z), (w - 0.09, yb + 0.24, z), (w - 0.09, -0.5, z)]
        shell(T, 'Secondary', [ch_(1.25, 0.6, -1.12), ch_(0.9, 0.66, -1.34), ch_(-0.9, 0.66, -1.5), ch_(-ht - 0.25, 0.62, -1.62)], bevel=0.03, name='RearGuard',
              cuts=[slot((0, 0, -0.1), (0, 0.3, 1))])
        shell(T, 'Secondary', [zring(1.6, oct(0.5, 0.12, 0.05), cy=-0.62), zring(1.22, oct(0.6, 0.34, 0.1), cy=-0.8)], bevel=0.03, name='RearGuardCap')
        chevrons(T, face_matrix((0, -1.42, 0.3), (0, -1, 0.08)), 0.7, 0.14, n=4)
        bolts(T, (-0.4, -1.365, 0.75), (0.4, -1.365, 0.75), 4, (0, -1, 0.1), 0.04)
        # lines down the back
        cable(T, [(-s * 0.06, -0.6, 0.2), (-s * 0.08, -0.62, -0.6), (-s * 0.06, -0.56, -ht + 0.5)], 0.05)
    in_space(T, Mt, thigh)
    R.frames[T] = frame_look(U((hip + knee) / 2), U(knee - hip), (0, 0, 1)); R.parents[T] = T

    # ---------------- KNEE (world aligned) ----------------
    def kneef():
        drum(K, (0, 0, 0), (1, 0, 0), 0.66, 1.3, bolts=8)
        def ks(w, yf, yb, pk):
            return [(0, yf + pk), (w * 0.55, yf), (w, yf - 0.4), (w, yb), (0, yb)]
        rings = [half(0.8, ks(0.44, 0.8, 0.45, 0.04)), half(0.25, ks(0.58, 1.0, 0.3, 0.26)), half(-0.4, ks(0.55, 0.95, 0.3, 0.16)), half(-0.76, ks(0.4, 0.8, 0.45, 0.02))]
        shell(K, 'Primary', rings, bevel=0.045, name='KneeGuard')
        light(K, Mx((0, 1.2, -0.08), (-6, 0, 0)), 0.26, 0.06)
        for xs in (-1, 1):
            bolt(K, (xs * 0.5, 0.68, 0.0), (xs, 0.4, 0), 0.05)
    kneef()
    transform_new(K, 0, Matrix.Translation(knee))
    R.frames[K] = frame_identity(U(knee)); R.parents[K] = K

    # ---------------- SHIN ----------------
    def shin():
        shell(S_, 'Dark', [zring(hs - 0.3, oct(0.46, 0.52, 0.12), cy=-0.05), zring(-hs + 0.25, oct(0.36, 0.4, 0.1))], bevel=0.03, segs=1, name='Beam')
        # greave: three overlapping lames, each flaring at its lower edge and cut to a chevron
        def lame(zt, zb, wt, wb, yft, yfb, mat, yb=-0.05, cuts=()):
            def ring(z, w, yf, drop):
                pts = sym([(0, yf), (w * 0.48, yf - 0.08), (w, yf - 0.46), (w, yb), (0, yb)])
                out = []
                for x, y in pts:
                    d = drop * max(0.0, 1 - abs(x) / (w * 0.9)) if y > yb + 0.2 else 0.0
                    out.append((x, y, z - d))
                return out
            zm = zb + (zt - zb) * 0.22
            wm = wb * 1.0; yfm = yfb
            rings = [ring(zt, wt * 0.9, yft - 0.1, 0), ring(zt - 0.12, wt, yft, 0), ring(zm, wm, yfm, 0.05), ring(zb, wb * 0.96, yfb - 0.03, 0.26)]
            return shell(S_, mat, rings, bevel=0.04, name='Lame', cuts=cuts)
        lame(hs - 0.68, 0.5, 0.66, 0.76, 0.86, 1.0, 'Primary', cuts=[slot((s * 0.26, 0, 0), (1, 0.0, 0))])
        lame(0.78, -0.55, 0.6, 0.66, 0.82, 0.9, 'Secondary')
        lame(-0.3, -1.5, 0.52, 0.54, 0.74, 0.74, 'Primary')
        band(S_, Mx((s * 0.1, 0.975, 0.95), (4, 0, 0)), 0.3, 0.1)
        text(S_, 'LNC-' + UNIT, Mx((-s * 0.3, 0.94, 1.02), (6, 0, 0)), 0.14, 'Accent')
        cable(S_, [(0, -0.5, 0.0), (s * 0.04, -0.5, -0.8), (0, -0.42, -hs + 0.6)], 0.045)
        # knee-ram anchor at the top of the calf, ankle-ram anchor below it
        blockc(S_, 'Dark', (0.4, 0.5, 0.46), Mx((0, -0.66, hs - 0.9)), ch=0.08, bevel=0.02, name='KneeRamAnchor')
        cyl(S_, 'Metal', (0, -0.8, hs - 0.9), (1, 0, 0), 0.085, 1.02, ch=0.015, segs=10, name='KneeRamPin')
        blockc(S_, 'Dark', (0.26, 0.36, 0.4), Mx((0, -0.52, 0.3)), ch=0.06, bevel=0.02, name='AnkleRamAnchor')
        cyl(S_, 'Metal', (0, -0.62, 0.3), (1, 0, 0), 0.06, 0.74, ch=0.01, segs=10, name='AnkleRamPin')
        def cg(z, w, yb):
            return [(w, -0.2, z), (w, yb + 0.16, z), (w - 0.16, yb, z), (-w + 0.16, yb, z), (-w, yb + 0.16, z), (-w, -0.2, z),
                    (-w + 0.08, -0.2, z), (-w + 0.08, yb + 0.2, z), (-w + 0.2, yb + 0.08, z), (w - 0.2, yb + 0.08, z), (w - 0.08, yb + 0.2, z), (w - 0.08, -0.2, z)]
        shell(S_, 'Secondary', [cg(0.72, 0.5, -0.86), cg(0.2, 0.52, -0.98), cg(-1.0, 0.5, -1.0), cg(-1.45, 0.46, -0.94)], bevel=0.03, name='CalfGuard',
              cuts=[slot((0, 0, -0.4), (0, 0.2, 1))])
        # ankle fork
        for xs in (-1, 1):
            plate(S_, 'Dark', [(-0.4, -hs + 0.75), (0.4, -hs + 0.75), (0.52, -hs + 0.1), (0.3, -hs - 0.42), (-0.3, -hs - 0.42), (-0.52, -hs + 0.1)], 0.16,
                  Mx((xs * 0.52, 0, 0), (0, 0, 90)), bevel=0.03, name='AnkleFork')
            lathe(S_, 'Metal', (xs * 0.6, 0, -hs), (xs, 0, 0), [(0, 0), (0.2, 0), (0.2, 0.05), (0.12, 0.09), (0, 0.09)], segs=12, name='AnklePin')
    in_space(S_, Ms, shin)
    R.frames[S_] = frame_look(U((knee + ank) / 2), U(ank - knee), (0, 0, 1)); R.parents[S_] = S_

    # ---------------- FOOT (at the ankle, yaw only) ----------------
    def foot():
        g = -ANKLE_Z
        drum(F, (0, 0, 0), (1, 0, 0), 0.5, 0.84, bolts=6)
        shell(F, 'Dark', [zring(g + 0.35, oct(0.62, 0.8, 0.2)), zring(-0.1, oct(0.4, 0.5, 0.14))], bevel=0.03, segs=1, name='AnkleBlock')
        # foot body: a low wedge chassis from heel to ball
        def fs(y, w, top):
            pts = sym([(0, top), (w * 0.55, top), (w, top - 0.26), (w, g + 0.12), (0, g + 0.12)])
            return [(x, y, z) for x, z in pts]
        rings = [fs(-1.0, 0.5, g + 0.5), fs(-0.6, 0.76, g + 0.72), fs(0.35, 0.84, g + 0.72), fs(1.05, 0.8, g + 0.46)]
        shell(F, 'Secondary', rings, bevel=0.045, name='FootBody', cuts=[slot((0, -0.15, 0), (0, 1, 0.1)), box(Mx((s * 0.84, 0.1, g + 0.36)), (0.16, 0.5, 0.2))])
        light(F, Mx((s * 0.78, 0.1, g + 0.36), (0, 0, -s * 90)), 0.42, 0.1, 'Glow')
        # instep cover
        rings = [fs(-0.35, 0.5, g + 0.9), fs(0.3, 0.56, g + 0.92), fs(0.95, 0.5, g + 0.62)]
        rings = [[(x, y, max(z, g + 0.5)) for x, y, z in r] for r in rings]
        shell(F, 'Primary', rings, bevel=0.04, name='Instep')
        chevrons(F, Mx((s * 0.845, -0.62, g + 0.42), (0, 0, -s * 90)), 0.5, 0.16, n=4)
        # two toes, splayed, each with cap, pad, hinge pin and a working-looking ram
        for i in (-1, 1):
            Mtoe = Mx((i * 0.44, 1.0, g), (0, 0, -i * 11))
            def ts(y, w, top):
                pts = sym([(0, top), (w * 0.6, top), (w, top - 0.14), (w, 0.1), (0, 0.1)])
                return [(x, y, z) for x, z in pts]
            shell(F, 'Secondary', [ts(-0.05, 0.36, 0.46), ts(0.7, 0.35, 0.42), ts(1.2, 0.3, 0.3), ts(1.42, 0.22, 0.27)], Mtoe, bevel=0.04, name='Toe',
                  cuts=[slot((0, 0.62, 0), (0, 1, 0.2))])
            shell(F, 'Primary', [ts(0.72, 0.3, 0.5), ts(1.15, 0.26, 0.37), ts(1.36, 0.19, 0.26)], Mtoe, bevel=0.03, name='ToeCap')
            shell(F, 'Rubber', [ts(-0.05, 0.38, 0.11), ts(1.4, 0.26, 0.11)], Mtoe @ Mx((0, 0, -0.1)), bevel=0.02, segs=1, name='ToePad')
            cyl(F, 'Metal', Mtoe @ Vector((0, 0.0, 0.3)), Mtoe.to_3x3() @ Vector((1, 0, 0)), 0.13, 0.86, segs=12, name='ToePin')
            blockc(F, 'Dark', (0.2, 0.22, 0.16), Mx((i * 0.42, 0.5, g + 0.8)), ch=0.04, bevel=0.015, name='ToeRamBase')
            blockc(F, 'Dark', (0.2, 0.2, 0.12), Mtoe @ Mx((0, 0.5, 0.47)), ch=0.04, bevel=0.015, name='ToeRamLug')
            piston(F, Vector((i * 0.42, 0.52, g + 0.86)), Mtoe @ Vector((0, 0.5, 0.56)), 0.085)
            shell(F, 'Primary', [[(i * 0.42 + x, 0.3, g + z) for x, z in ((0.2, 0.74), (0.2, 0.98), (0.1, 1.06), (-0.1, 1.06), (-0.2, 0.98), (-0.2, 0.74))],
                                 [(i * 0.44 + x, 1.12, g + z) for x, z in ((0.19, 0.62), (0.19, 0.8), (0.1, 0.87), (-0.1, 0.87), (-0.19, 0.8), (-0.19, 0.62))]], bevel=0.025, name='ToeRamHood')
        # heel spur
        def hsr(y, w, top):
            pts = sym([(0, top), (w * 0.6, top), (w, top - 0.14), (w, g + 0.1), (0, g + 0.1)])
            return [(x, y, z) for x, z in pts]
        shell(F, 'Secondary', [hsr(-0.9, 0.46, g + 0.5), hsr(-1.35, 0.42, g + 0.42), hsr(-1.7, 0.3, g + 0.3)], bevel=0.04, name='Heel')
        shell(F, 'Rubber', [hsr(-1.02, 0.44, g + 0.11), hsr(-1.68, 0.3, g + 0.11)], Mx((0, 0, -0.1)), bevel=0.02, segs=1, name='HeelPad')
        shell(F, 'Rubber', [fs(-0.98, 0.5, g + 0.26), fs(-0.6, 0.76, g + 0.26), fs(1.03, 0.8, g + 0.26)], Mx((0, 0, -0.12)), bevel=0.02, segs=1, name='Sole')
        # bracket for the ankle ram
        blockc(F, 'Dark', (0.22, 0.46, 0.5), Mx((0, -0.8, -0.3)), ch=0.05, bevel=0.02, taper=(1.0, 0.6), name='RamLug')
        cyl(F, 'Metal', (0, -0.8, -0.15), (1, 0, 0), 0.06, 0.74, ch=0.01, segs=10, name='AnkleRamPin')
        # heel shield: covers the ankle rams' lower ends from behind and from the sides
        shell(F, 'Secondary', [[(x, y, z) for x, y in ((0.46, -0.62), (0.46, -1.0), (0.36, -1.1), (-0.36, -1.1), (-0.46, -1.0), (-0.46, -0.62),
                                                         (-0.39, -0.62), (-0.39, -0.97), (-0.33, -1.03), (0.33, -1.03), (0.39, -0.97), (0.39, -0.62))]
                               for z in (-0.52, 0.12)], bevel=0.025, name='HeelShield')
    foot()
    transform_new(F, 0, Matrix.Translation(ank))
    R.frames[F] = frame_identity(U(ank)); R.parents[F] = F

    # ---------------- working hydraulics ----------------
    for i, xo in enumerate((-0.36, 0.36)):
        live_ram(R, 'RamKnee%s%d' % (L, i), Mt, (xo, -0.76, 0.55), T, Ms, (xo, -0.8, hs - 0.9), S_, 0.14)
    for i, xo in enumerate((-0.25, 0.25)):
        live_ram(R, 'RamAnkle%s%d' % (L, i), Ms, (xo, -0.62, 0.3), S_, Matrix.Translation(ank), (xo, -0.8, -0.15), F, 0.1)
    R.anchor('Hip' + L, hip, 'Root')
    R.leg(L, hip, ank, (0, 1, 0))


# =====================================================================================
# PELVIS
# =====================================================================================
P = 'Hull'
hz = HIP_Z


def ps(x, yf, yb, zt, zb, ch=0.3):
    pts = [(yf - ch, zt), (yf, zt - ch), (yf, zb + ch * 1.3), (yf - ch * 1.6, zb), (yb + ch * 1.2, zb), (yb, zb + ch), (yb, zt - ch), (yb + ch, zt)]
    return [(x, y, z) for y, z in pts]


# cast hip block: deepest at the hip housings, arched up in the middle
shell(P, 'Dark', [ps(-1.12, 1.0, -1.1, hz + 0.95, hz - 0.95), ps(-0.6, 1.05, -1.15, hz + 1.0, hz - 0.7), ps(0, 1.05, -1.15, hz + 1.0, hz - 0.45),
                  ps(0.6, 1.05, -1.15, hz + 1.0, hz - 0.7), ps(1.12, 1.0, -1.1, hz + 0.95, hz - 0.95)], bevel=0.05, name='HipBlock')
for s in (-1, 1):
    lathe(P, 'Secondary', (s * 1.1, 0, hz), (s, 0, 0), [(0, 0), (1.02, 0), (1.02, 0.14), (0.94, 0.24), (0, 0.24)], segs=36, name='HipHousing')
    bolt_ring(P, (s * 1.33, 0, hz), (s, 0, 0), 0.98, 14, 0.04)
# front apron: a pointed shield with a centre keel
ap = [[(-0.95, 1.06, hz + 0.85), (0, 1.3, hz + 0.95), (0.95, 1.06, hz + 0.85), (0.95, 0.9, hz + 0.85), (0, 0.9, hz + 0.95), (-0.95, 0.9, hz + 0.85)],
      [(-1.0, 1.2, hz + 0.25), (0, 1.62, hz + 0.3), (1.0, 1.2, hz + 0.25), (1.0, 0.9, hz + 0.25), (0, 0.9, hz + 0.3), (-1.0, 0.9, hz + 0.25)],
      [(-0.62, 1.12, hz - 0.62), (0, 1.5, hz - 0.78), (0.62, 1.12, hz - 0.62), (0.62, 0.9, hz - 0.62), (0, 0.9, hz - 0.7), (-0.62, 0.9, hz - 0.62)],
      [(-0.3, 1.0, hz - 1.0), (0, 1.22, hz - 1.12), (0.3, 1.0, hz - 1.0), (0.3, 0.86, hz - 1.0), (0, 0.86, hz - 1.05), (-0.3, 0.86, hz - 1.0)]]
shell(P, 'Primary', ap, bevel=0.045, name='Apron', cuts=[slot((0, 0, hz - 0.1), (0, 0.2, 1)), slot((0.48, 0, 0), (1, 0, 0.12)), slot((-0.48, 0, 0), (-1, 0, 0.12))])
for s in (-1, 1):
    light(P, Mx((s * 0.74, 1.3, hz + 0.52), (0, 0, -s * 23)), 0.26, 0.08)
    lifting_eye(P, (s * 0.72, 1.12, hz + 0.9), (0, 0.3, 1), 0.8)
# rear: transmission cover with louvres and the hip-ram lug bases
shell(P, 'Secondary', [ps(-0.8, -1.02, -1.42, hz + 0.8, hz - 0.5, 0.12), ps(0.8, -1.02, -1.42, hz + 0.8, hz - 0.5, 0.12)], bevel=0.04, name='RearCover',
      cuts=[box(Mx((0, -1.42, hz + 0.2)), (1.0, 0.16, 0.6))])
louvres(P, Mx((0, -1.4, hz + 0.2), (0, 0, 180)), 0.96, 0.56, n=6, depth=0.06)
chevrons(P, Mx((0, -1.425, hz - 0.3), (0, 0, 180)), 1.3, 0.16, n=7)
for s in (-1, 1):
    cable(P, [(s * 0.5, -1.2, hz + 0.9), (s * 0.95, -1.3, hz + 0.3), (s * 1.05, -0.9, hz - 0.5)], 0.06)
# slewing ring: fixed race, exposed gear teeth, bolt circle
rr = 1.42
rz = hz + 1.0
lathe(P, 'Dark', (0, 0, rz), (0, 0, 1), [(0, 0), (rr * 1.04, 0), (rr * 1.04, 0.1), (rr, 0.16), (rr, 0.3), (rr * 0.9, 0.34), (0, 0.34)], segs=48, name='RingBase')
gear(P, (0, 0, rz + 0.42), (0, 0, 1), rr * 0.86, 0.14, teeth=44, mat='Metal')
bolt_ring(P, (0, 0, rz + 0.1), (0, 0, 1), rr * 0.98, 20, 0.035)
R.rigid('Hull', (0, 0, STAND), 'Root')
ring_top = rz + 0.5

# =====================================================================================
# UPPER BODY
# =====================================================================================
T = 'Torso'
# waist: rotating race, then a deep faceted collar (this is what stops the body "floating")
lathe(T, 'Metal', (0, 0, ring_top), (0, 0, 1), [(0, 0), (1.34, 0), (1.4, 0.05), (1.4, 0.2), (1.3, 0.26), (0, 0.26)], segs=44, name='RingTop')
shell(T, 'Secondary', [zring(ring_top + 0.24, oct(1.38, 1.3, 0.5)), zring(ring_top + 0.62, oct(1.46, 1.36, 0.52)), zring(ring_top + 1.25, oct(1.22, 1.18, 0.44), cy=0.05)],
      bevel=0.05, name='WaistCollar', cuts=[slot((0, 0, ring_top + 0.62), (0, 0, 1)), slot((0, 0, 0), (1, 1, 0)), slot((0, 0, 0), (1, -1, 0))])
bolt_ring(T, (0, 0, ring_top + 0.26), (0, 0, 1), 1.34, 16, 0.035, phase=0.5)
# core frame behind the armour
shell(T, 'Dark', [zring(9.9, oct(1.2, 1.0, 0.35), cy=-0.1), zring(11.2, oct(1.55, 1.25, 0.45), cy=-0.1), zring(12.5, oct(1.5, 1.2, 0.45), cy=-0.15), zring(12.85, oct(1.1, 0.9, 0.35), cy=-0.1)],
      bevel=0.04, segs=1, name='Core')


# prow: a ship's bow. Sections run front to back; each is a keeled hexagon.
def bow(y, w, zt, zb, zm=None, kt=0.55):
    h = zt - zb
    pts = sym([(0, zt), (w * kt, zt - 0.015 * h), (w, zt - 0.31 * h), (w, zb + 0.45 * h), (w * 0.42, zb + 0.04 * h), (0, zb)])
    return [(x, y, z) for x, z in pts]


prow = [bow(-0.55, 1.5, 12.5, 9.72), bow(0.45, 1.46, 12.46, 9.8), bow(1.3, 1.08, 12.2, 10.15), bow(2.05, 0.62, 11.85, 10.6), bow(2.45, 0.34, 11.6, 10.86, kt=0.5)]
shell(T, 'Primary', prow, bevel=0.04, name='Prow',
      cuts=[slot((0, 1.05, 11.0), (0, 1, 0.22)), slot((0, 0, 10.72), (0, -0.2, 1)), slot((0.62, 0, 0), (1, 0.1, 0)), slot((-0.62, 0, 0), (-1, 0.1, 0))])
for s in (-1, 1):
    light(T, Mx((s * 0.84, 1.8, 10.98), (0, 0, -s * 36)), 0.42, 0.07)
    lifting_eye(T, (s * 1.25, -0.3, 12.5), (0, 0, 1), 0.8)
text(T, 'LANCER', Mx((0.0, 0, 0)) @ face_matrix((1.3, 0.98, 10.6), (0.66, 0.75, 0.0)), 0.26)
text(T, UNIT, face_matrix((-1.26, 1.06, 10.6), (-0.66, 0.75, 0.0)), 0.4)
band(T, face_matrix((0, 1.6, 12.18), (0, 0.42, 0.9), (0, 1, 0)), 0.14, 0.9)
# belly: keel fairing under the prow down to the waist collar
def bl(y, w, zt, zb):
    return [(x, y, z) for x, z in sym([(0, zt), (w, zt), (w, zb + 0.22), (w * 0.45, zb), (0, zb)])]


shell(T, 'Secondary', [bl(-0.2, 1.1, 9.98, 9.42), bl(0.75, 0.95, 10.08, 9.55), bl(1.45, 0.5, 10.42, 10.0)], bevel=0.04, name='Belly',
      cuts=[slot((0, 0.5, 0), (0, 1, 0))])

# shoulder yokes
for s in (-1, 1):
    shell(T, 'Dark', [xring(s * 1.6, oct(0.75, 0.8, 0.25), 0.1, 11.6), xring(s * 2.02, oct(0.62, 0.66, 0.22), 0.1, 11.6)], bevel=0.04, segs=1, name='Yoke')
    gear(T, (s * 2.1, 0.1, 11.6), (1, 0, 0), 0.5, 0.1)
    shell(T, 'Dark', [xring(s * 1.0, oct(0.3, 0.36, 0.08), -0.5, 10.32), xring(s * 2.02, oct(0.2, 0.22, 0.06), -0.56, 10.18)], bevel=0.025, name='ShBracket')
    for xs in (-1, 1):
        plate(T, 'Dark', [(-0.4, 10.34), (-0.72, 10.34), (-0.8, 10.12), (-0.6, 9.98), (-0.4, 10.06)], 0.06, Mx((s * 2.2 + xs * 0.14, 0, 0), (0, 0, 90)), bevel=0.015, name='ShClevis')
    cyl(T, 'Metal', (s * 2.2, -0.6, 10.15), (1, 0, 0), 0.06, 0.42, ch=0.01, segs=10, name='ShPin')
    def shr(z, yb):
        return [(s * x, y, z) for x, y in ((1.95, -0.35), (1.95, yb + 0.1), (2.05, yb), (2.36, yb), (2.46, yb + 0.1), (2.46, -0.35),
                                           (2.39, -0.35), (2.39, yb + 0.13), (2.33, yb + 0.07), (2.08, yb + 0.07), (2.02, yb + 0.13), (2.02, -0.35))]
    shell(T, 'Secondary', [shr(9.92, -0.88), shr(10.6, -1.02), shr(11.02, -1.1)], bevel=0.025, name='ShShroud')

# collar guards: armour rising either side of the head
for s in (-1, 1):
    rings = [[(s * 0.9, -0.75, 12.45), (s * 1.5, -0.75, 12.45), (s * 1.62, -0.75, 12.95), (s * 1.0, -0.75, 13.3), (s * 0.9, -0.75, 13.2)],
             [(s * 0.9, 0.3, 12.45), (s * 1.5, 0.3, 12.45), (s * 1.6, 0.3, 12.92), (s * 1.05, 0.3, 13.28), (s * 0.9, 0.3, 13.15)],
             [(s * 0.95, 1.2, 12.3), (s * 1.3, 1.2, 12.3), (s * 1.34, 1.2, 12.45), (s * 1.1, 1.2, 12.6), (s * 0.95, 1.2, 12.55)]]
    shell(T, 'Secondary', rings, bevel=0.045, name='CollarGuard', cuts=[slot((0, 0.0, 0), (0, 1, 0.15))])
    rail(T, [(s * 1.08, -0.55, 13.28), (s * 1.08, -0.22, 13.275), (s * 1.08, 0.1, 13.27)], (s * 0.3, 0, 1))

# head: low wedge housing with a visor band; rangefinder scope on its right
H = Vector((0, 0.9, 12.78))
HK = 1.3


def hd(y, w, zt, zb):
    pts = sym([(0, zt), (w * 0.6, zt), (w, zt - 0.2), (w, zb + 0.12), (w * 0.7, zb), (0, zb)])
    return [(x * HK, y * HK, z * HK) for x, z in pts]


shell(T, 'Primary', [hd(-0.7, 0.5, 0.78, 0.0), hd(0.1, 0.6, 0.86, 0.0), hd(0.85, 0.56, 0.74, 0.02), hd(1.3, 0.42, 0.56, 0.12)], Mx(H), bevel=0.04, name='Head',
      cuts=[box(Mx((0, 1.3 * HK, 0.4 * HK)), (0.7 * HK, 0.3, 0.13))])
armour(T, 'Glow', boxpts((0.2, 0.05, 0.05)), Mx(H + Vector((-0.22, 1.2 * HK, 0.4 * HK))), bevel=0, seams=False, groove=None, name='Visor')
def brow(y, w, zt, zb):
    return [(x * HK, y * HK, z * HK) for x, z in sym([(0, zt), (w * 0.6, zt), (w, zt - 0.08), (w, zb), (0, zb)])]


shell(T, 'Secondary', [brow(-0.5, 0.4, 0.92, 0.7), brow(0.3, 0.48, 0.97, 0.76), brow(0.92, 0.42, 0.84, 0.64)], Mx(H), bevel=0.03, name='Brow')
shell(T, 'Dark', [zring(12.4, oct(0.6, 0.7, 0.15), cy=0.75), zring(12.85, oct(0.5, 0.6, 0.12), cy=0.85)], bevel=0.03, segs=1, name='Neck')
# rangefinder scope (right side), with hood and lens
sc = H + Vector((0.98, 0.45, 0.55))
lathe(T, 'Dark', sc, (0, 1, 0), [(0, -0.7), (0.17, -0.7), (0.2, -0.62), (0.2, 0.5), (0.26, 0.56), (0.26, 1.1), (0.22, 1.14), (0.2, 1.0), (0, 1.0)], segs=20, name='Scope')
lathe(T, 'Glow', sc + Vector((0, 0.98, 0)), (0, 1, 0), [(0, 0), (0.19, 0), (0.15, 0.05), (0, 0.07)], segs=20, name='ScopeLens')
lathe(T, 'Metal', sc + Vector((0, -0.2, 0)), (0, 1, 0), [(0.2, 0), (0.23, 0.01), (0.23, 0.12), (0.2, 0.13)], segs=20, name='ScopeRing')
armour(T, 'Dark', boxpts((0.24, 0.5, 0.22), ch=0.05), Mx(sc + Vector((-0.2, 0.0, -0.08))), bevel=0.02, seams=False, groove=None, name='ScopeMount')
# left side: twin short-range sensors
for dz in (0.12, -0.1):
    p = H + Vector((-0.86, 1.1, 0.55 + dz))
    lathe(T, 'Dark', p, (0, 1, 0), [(0, -0.2), (0.1, -0.2), (0.1, 0.2), (0.07, 0.22), (0, 0.22)], segs=10, name='Sensor')
    lathe(T, 'Glow', p + Vector((0, 0.2, 0)), (0, 1, 0), [(0, 0), (0.065, 0), (0, 0.04)], segs=10, name='SensorLens')

# power pack: reactor housing, radiator banks, exhaust stacks, thrusters underneath
def pk(y, w, zt, zb):
    pts = sym([(0, zt), (w * 0.62, zt), (w, zt - 0.4), (w, zb + 0.3), (w * 0.7, zb), (0, zb)])
    return [(x, y, z) for x, z in pts]


shell(T, 'Secondary', [pk(-0.9, 1.2, 12.55, 10.0), pk(-1.6, 1.2, 12.6, 9.95), pk(-2.2, 0.92, 12.25, 10.3), pk(-2.5, 0.6, 11.85, 10.7)], bevel=0.05, name='Pack',
      cuts=[slot((0, 0, 11.5), (0, 0.1, 1)), slot((0, -1.62, 0), (0, 1, 0)),
            box(Mx((1.2, -1.25, 11.0)), (0.2, 0.6, 1.0)), box(Mx((-1.2, -1.25, 11.0)), (0.2, 0.6, 1.0))])
for s in (-1, 1):
    louvres(T, Mx((s * 1.15, -1.25, 11.0), (0, 0, -s * 90)), 0.56, 0.96, n=9, depth=0.05)
    tk = Vector((s * 1.12, -2.08, 10.35))
    lathe(T, 'Metal', tk, (0, 0, 1), [(0, 0), (0.2, 0), (0.3, 0.08), (0.3, 1.5), (0.2, 1.6), (0, 1.62)], segs=18, name='Tank')
    for zz in (0.3, 1.25):
        lathe(T, 'Dark', tk + Vector((0, 0, zz)), (0, 0, 1), [(0.3, 0), (0.33, 0.01), (0.33, 0.09), (0.3, 0.1)], segs=18, name='TankStrap')
    cable(T, [tk + Vector((0, 0, 1.6)), tk + Vector((-s * 0.1, 0.2, 1.9)), tk + Vector((-s * 0.3, 0.45, 1.95))], 0.05, clips=False)
    # exhaust stack
    e0 = Vector((s * 0.72, -1.75, 12.45))
    tube(T, 'Metal', [e0, e0 + Vector((0, -0.12, 0.45)), e0 + Vector((0, -0.42, 0.78))], 0.17, segs=14, name='Stack')
    lathe(T, 'Dark', e0 + Vector((0, -0.42, 0.78)), (0, -0.67, 0.74), [(0.17, -0.1), (0.21, -0.1), (0.21, 0.16), (0.15, 0.16)], segs=14, name='StackShroud')
    lathe(T, 'Dark', e0, (0, 0, 1), [(0, -0.05), (0.26, -0.05), (0.26, 0.06), (0.2, 0.1), (0, 0.1)], segs=14, name='StackFlange')
    # thruster under the pack
    pod = Vector((s * 0.78, -1.72, 9.95))
    n = jet(T, pod, (0, -0.3, -1), 0.72)
    R.anchor('Jet' + ('L' if s < 0 else 'R'), n, 'Upper', (0, -0.3, -1))
    # weapon rail for the back mounts
    armour(T, 'Dark', boxpts((0.7, 0.9, 0.14), ch=0.08), Mx((s * 1.5, -1.9, 12.56)), bevel=0.03, seams=False, groove=None, name='BackRail')
    armour(T, 'Dark', boxpts((0.3, 0.5, 0.5), ch=0.08), Mx((s * 1.32, -1.75, 12.3), (0, s * 25, 0)), bevel=0.03, seams=False, groove=None, name='BackRailStrut')
# reactor hatch on the back face
hb = face_matrix((0, -2.38, 11.2), (0, -1, 0.45))
lathe(T, 'Dark', hb.translation, hb.to_3x3() @ Vector((0, 1, 0)), [(0, -0.1), (0.5, -0.1), (0.5, 0.06), (0.42, 0.1), (0.2, 0.1), (0.16, 0.14), (0, 0.14)], segs=24, name='Hatch')
bolt_ring(T, hb.translation + hb.to_3x3() @ Vector((0, 0.06, 0)), hb.to_3x3() @ Vector((0, 1, 0)), 0.46, 10, 0.03)
chevrons(T, face_matrix((0, -2.37, 10.52), (0, -1, -0.75)), 0.8, 0.12, n=5)
for s in (-1, 1):
    cable(T, [(s * 0.5, -0.95, 12.62), (s * 0.62, -1.3, 12.68), (s * 0.7, -1.62, 12.6)], 0.05)
R.rigid('Torso', UPPER, 'Upper')

# cheek plates on the prow flanks (detachable)
for s, nm in ((-1, 'ChestL'), (1, 'ChestR')):
    c = Vector((s * 1.36, 0.6, 11.5))
    n = Vector((s * 0.93, 0.36, 0.0)).normalized()
    Mc = face_matrix(c, n)
    outline = [(-0.9, 0.62), (0.2, 0.74), (0.86, 0.3), (0.86, -0.5), (0.3, -0.92), (-0.6, -0.86), (-0.9, -0.4)]
    plate(nm, 'Primary', outline, 0.12, Mc, bevel=0.03, name='Cheek', holes=[])
    for a, b, k in (((-0.78, 0.5), (0.1, 0.6), 3), ((0.74, 0.2), (0.74, -0.4), 3), ((-0.78, -0.3), (-0.5, -0.74), 2)):
        bolts(nm, Mc @ Vector((a[0], 0.06, a[1])), Mc @ Vector((b[0], 0.06, b[1])), k, n, 0.04)
    band(nm, Mc @ Mx((0.0, 0.065, -0.15)), 1.2, 0.12)
    R.rigid(nm, c, 'Upper')

# =====================================================================================
# ARMS (one rigid group that pitches)
# =====================================================================================
A = 'Arms'
for s in (-1, 1):
    sh, el, m = V((s * 2.55, 0.1, 11.6)), V((s * 2.7, 0.3, 9.95)), V((s * 2.75, 1.4, 9.45))
    drum(A, sh, (1, 0, 0), 0.82, 0.9, bolts=10)
    lathe(A, 'Secondary', sh + Vector((s * 0.45, 0, 0)), (s, 0, 0), [(0.8, 0), (0.8, 0.08), (0.62, 0.18), (0.3, 0.18), (0.26, 0.1), (0, 0.1)], segs=28, name='ShoulderCap')
    # upper arm: boxed strut with a shaped outer shell
    up = (sh - el).normalized()
    Mu = Matrix.Translation(sh.lerp(el, 0.5)) @ Vector((0, 0, 1)).rotation_difference(up).to_matrix().to_4x4()
    ln = (sh - el).length
    shell(A, 'Dark', [zring(-ln / 2 + 0.1, oct(0.36, 0.42, 0.1)), zring(ln / 2 - 0.1, oct(0.4, 0.48, 0.12))], Mu, bevel=0.03, segs=1, name='UpperArm')
    shell(A, 'Primary', [zring(-ln / 2 + 0.5, sym([(0, 0.6), (0.3, 0.52), (0.5, 0.2), (0.5, -0.1), (0, -0.1)])), zring(ln / 2 - 0.55, sym([(0, 0.7), (0.36, 0.6), (0.56, 0.24), (0.56, -0.1), (0, -0.1)]))],
          Mu, bevel=0.035, name='ArmGuard', cuts=[slot((0, 0, 0.05), (0, 0.3, 1))])
    piston(A, sh + Vector((0, -0.6, -0.35)), el + Vector((0, -0.52, 0.3)), 0.11)
    drum(A, el, (1, 0, 0), 0.6, 0.92, bolts=8)
    # forearm: an octagonal gauntlet tapering to the weapon cradle
    def gs(y, w, h, cz=0.0):
        pts = [(w, h * 0.45), (w * 0.55, h), (-w * 0.55, h), (-w, h * 0.45), (-w, -h * 0.5), (-w * 0.5, -h), (w * 0.5, -h), (w, -h * 0.5)]
        return [(el.x + x, y, m.z + cz + z) for x, z in pts]
    y0, y1 = el.y - 0.75, m.y - 0.32
    shell(A, 'Secondary', [gs(y0, 0.5, 0.5, 0.12), gs(y0 + 0.35, 0.7, 0.72, 0.05), gs(y1 - 0.45, 0.72, 0.72), gs(y1, 0.6, 0.6)], bevel=0.045, name='Gauntlet',
          cuts=[slot((0, (y0 + y1) / 2 + 0.1, 0), (0, 1, 0.12)), box(Mx((el.x + s * 0.72, (y0 + y1) / 2 - 0.3, m.z)), (0.16, 0.5, 0.36))])
    louvres(A, Mx((el.x + s * 0.68, (y0 + y1) / 2 - 0.3, m.z), (0, 0, -s * 90)), 0.46, 0.32, n=4, depth=0.05)
    shell(A, 'Primary', [[(el.x + x, y0 + 0.3, m.z + z) for x, z in ((0.42, 0.7), (0, 0.92), (-0.42, 0.7), (-0.42, 0.55), (0.42, 0.55))],
                         [(el.x + x, y1 - 0.15, m.z + z) for x, z in ((0.36, 0.66), (0, 0.84), (-0.36, 0.66), (-0.36, 0.5), (0.36, 0.5))]], bevel=0.03, name='GauntletRidge')
    lathe(A, 'Dark', m + Vector((0, -0.34, 0)), (0, 1, 0), [(0.42, 0), (0.78, 0), (0.82, 0.06), (0.82, 0.34), (0.74, 0.4), (0.42, 0.4)], segs=32, name='Cradle')
    bolt_ring(A, m + Vector((0, 0.05, 0)), (0, 1, 0), 0.68, 8, 0.035)
    band(A, Mx((el.x + s * 0.725, y1 - 0.4, m.z + 0.02), (0, 0, -s * 90)), 0.1, 0.5)
    cable(A, [sh + Vector((-s * 0.3, -0.5, -0.3)), el + Vector((-s * 0.42, -0.55, 0.25)), el + Vector((-s * 0.4, -0.2, -0.5))], 0.06)
    for xs in (-1, 1):
        plate(A, 'Dark', [(-0.35, 11.95), (-0.86, 11.6), (-1.02, 11.36), (-0.92, 11.18), (-0.3, 11.05)], 0.06, Mx((s * 2.2 + xs * 0.14, 0, 0), (0, 0, 90)), bevel=0.015, name='ShHorn')
    cyl(A, 'Metal', (s * 2.2, -0.85, 11.35), (1, 0, 0), 0.06, 0.42, ch=0.01, segs=10, name='ShHornPin')
    R.anchor('Mount' + ('L' if s < 0 else 'R'), m, 'Arms')
R.rigid('Arms', ARMS, 'Arms')
shoulder_rams(R, [((s * 2.2, -0.6, 10.15), (s * 2.2, -0.85, 11.35)) for s in (-1, 1)], k=0.7)

# =====================================================================================
# PAULDRONS: swept shoulder fins (detachable)
# =====================================================================================
for s, nm in ((-1, 'PauldronL'), (1, 'PauldronR')):
    c = Vector((s * 2.75, -0.1, 12.45))
    # a roof plate that sweeps back to a fin tip, with a skirt down the outside
    def pr(y, x0, x1, zt, th, dz=0.0):
        return [(s * x0, y, zt + dz), (s * x1, y, zt - 0.12 + dz), (s * (x1 + 0.1), y, zt - 0.5 + dz), (s * x1, y, zt - 0.5 - th + dz), (s * x0, y, zt - th + dz)]
    rings = [pr(1.3, -0.72, 0.5, 0.2, 0.2, -0.22), pr(0.6, -0.9, 0.72, 0.48, 0.3), pr(-0.9, -0.85, 0.74, 0.55, 0.3), pr(-2.0, -0.4, 0.5, 0.78, 0.18), pr(-2.75, -0.1, 0.2, 0.98, 0.06)]
    shell(nm, 'Primary', rings, Mx(c), bevel=0.05, name='Fin', cuts=[slot((0, -0.95, 0), (0, 1, 0.1)), slot((0, 0.55, 0), (0, 1, -0.1))])
    # outer skirt
    outline = [(-1.5, 0.12), (1.1, 0.12), (1.25, -0.2), (0.95, -0.72), (-0.6, -0.8), (-1.6, -0.4)]
    Ms_ = Mx(c + Vector((s * 0.92, -0.1, -0.1)), (7, 0, s * 90))
    plate(nm, 'Secondary', outline, 0.12, Ms_, bevel=0.03, name='Skirt')
    text(nm, 'LANCER', Ms_ @ Mx((-0.1, -0.065, -0.3), (0, 0, 180)), 0.26)
    band(nm, Ms_ @ Mx((-0.15, -0.065, -0.58)), 1.9, 0.08)
    bolts(nm, Ms_ @ Vector((-1.3, -0.065, 0.0)), Ms_ @ Vector((1.0, -0.065, 0.0)), 6, Ms_.to_3x3() @ Vector((0, -1, 0)), 0.04)
    R.rigid(nm, c, 'Upper')

# =====================================================================================
# SENSOR MAST (detachable)
# =====================================================================================
mast = Vector((-0.95, -1.05, 12.62))
armour('Antenna', 'Dark', boxpts((0.4, 0.4, 0.4), ch=0.08), Mx(mast + Vector((0, 0, 0.2))), bevel=0.03, seams=False, groove=None, name='MastBase')
lathe('Antenna', 'Dark', mast, (0, 0, 1), [(0.08, 0.4), (0.055, 2.5), (0.0, 2.6)], segs=8, name='Mast')
armour('Antenna', 'Secondary', boxpts((0.5, 0.08, 0.8), ch=0.06), Mx(mast + Vector((0, 0.1, 1.5)), (8, 0, 0)), bevel=0.02, seams=False, groove=None, name='Panel')
for kk in range(2):
    armour('Antenna', 'Metal', boxpts((0.5 - kk * 0.15, 0.04, 0.04)), Mx(mast + Vector((0, 0, 2.1 + kk * 0.22))), bevel=0, seams=False, groove=None, name='Spar')
lathe('Antenna', 'Glow', mast + Vector((0, 0, 2.55)), (0, 0, 1), [(0, 0), (0.06, 0), (0, 0.1)], segs=8, name='Tip')
R.rigid('Antenna', mast, 'Upper')

R.anchor('BackL', (-1.5, -1.9, 12.65), 'Upper')
R.anchor('BackR', (1.5, -1.9, 12.65), 'Upper')
R.anchor('Shoulder', (-2.75, -0.2, 13.2), 'Arms')
R.anchor('Smoke', (0, -1.0, 11.3), 'Upper')

for s in (-1, 1):
    leg(s)

R.extra.update({'thigh': THIGH, 'shin': SHIN, 'ankle': ANKLE_Z, 'footOut': FOOT_OUT, 'upper': list(U(UPPER)), 'arms': list(U(ARMS))})
if __name__ == '__main__':
    run(R, '/tmp/lancer2', 7.2, 44)
