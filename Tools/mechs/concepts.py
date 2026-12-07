"""
Lancer redesign, concept massing models (December 2026). Not exported to the game.
Three deliberately different directions, built in the same units as the game models
(hangar scale; x1.4 in battle, so ~14.5 m here = ~20 m in battle).

  CONCEPT=A  Frame & armour: a slim inner frame dressed in layered plates, long legs,
             small sensor head, marksman rifle along the right forearm.
  CONCEPT=B  Walking battleship: deep hull-like chest with the armoured bridge in it
             (no separate head), huge forearms with built-in guns, heavy legs.
  CONCEPT=C  Digitigrade stalker: reverse-knee legs, a low armoured hull slung between
             the hips, sensor cluster at the front, long rail rifle on the spine.

Rules kept in all three (Mustafa, Dec 2026): drives inside armoured joint housings,
nothing across the bending side of a joint, no exposed rams, small bolts only, no lettering.
"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mechlib import reset, lathe, tube, V
import mechlib as ml
from mathutils import Vector, Matrix
from hardsurf import Mx, cyl
from kit3 import *
from rig import Rig

reset()
CON = os.environ.get('CONCEPT', 'A')
R = Rig('Concept' + CON, 7.6)
P = 'C'


def frame(a, b, front=(0, 1, 0)):
    a, b = V(a), V(b)
    z = (b - a).normalized()
    f = V(front)
    y = (f - z * f.dot(z))
    if y.length < 1e-4:
        y = Vector((0, 0, 1)) - z * z.z
    y.normalize()
    x = y.cross(z)
    M = Matrix.Identity(4)
    for r in range(3):
        M[r][0], M[r][1], M[r][2] = x[r], y[r], z[r]
    M.translation = a
    return M, (b - a).length


def limb(mat, a, b, secs, front=(0, 1, 0), bevel=0.04, cuts=(), name='Limb'):
    """Shell along a->b through sections [(t 0..1, half outline [(x>=0, y)] from front centre round to back centre)]."""
    M, L = frame(a, b, front)
    rings = [zring(t * L, sym(h)) for t, h in secs]
    Mi = M.inverted()
    loc = []
    for c in cuts:   # cuts are given in world space: bring them into the limb's space
        if c[0] == 'slot':
            loc.append(('slot', Mi @ c[1], (Mi.to_3x3() @ c[2]).normalized(), c[3], c[4]))
        else:
            loc.append(('box', Mi @ c[1], c[2]))
    return shell(P, mat, rings, M, bevel=bevel, cuts=loc, name=name)


def hx(w, d, ch, yo=0.0):
    """Half outline of a chamfered box section: half width w, half depth d."""
    return [(0, yo + d), (w - ch, yo + d), (w, yo + d - ch), (w, yo - d + ch), (w - ch, yo - d), (0, yo - d)]


def hk(w, yf, yb, keel=0.2, ch=0.15):
    """Half outline with a front keel (pointed plate)."""
    return [(0, yf + keel), (w * 0.5, yf), (w, yf - ch * 2), (w, yb + ch), (w - ch, yb), (0, yb)]


def joint(c, axis, r, w, face='Secondary'):
    drum3(P, c, axis, r, w, face=face)


def thruster(p, d, k=1.0):
    d = V(d).normalized()
    lathe(P, 'Dark', p, d, [(0, -0.3 * k), (0.5 * k, -0.3 * k), (0.55 * k, 0.0), (0.42 * k, 0.1 * k)], segs=24, name='JetMount')
    lathe(P, 'Metal', p, d, [(0.38 * k, 0.08 * k), (0.46 * k, 0.08 * k), (0.66 * k, 0.75 * k), (0.6 * k, 0.8 * k), (0.36 * k, 0.22 * k)], segs=28, name='Nozzle')
    lathe(P, 'Black', p, d, [(0, 0.2 * k), (0.36 * k, 0.24 * k), (0, 0.26 * k)], segs=20, name='Throat')


def foot_flat(s, ank, L=3.2, W=1.0, toes=2):
    """Broad armoured foot with split toe plates and an integral heel, drive inside the ankle drum."""
    x0, y0, z0 = ank
    joint((x0, y0, z0), (1, 0, 0), 0.5, 0.9)
    g = 0.0
    def fs(y, w, top):
        return [(x0 + x, y0 + y, z) for x, z in sym([(0, top), (w * 0.6, top), (w, top - 0.25), (w, g + 0.1), (0, g + 0.1)])]
    shell(P, 'Dark', [zring(z0 - 0.75, oct(0.55, 0.65, 0.18), x0, y0), zring(z0 - 0.1, oct(0.36, 0.42, 0.12), x0, y0)], bevel=0.03, name='AnkleBlock')
    shell(P, 'Secondary', [fs(-L * 0.42, W * 0.6, 0.45), fs(-L * 0.3, W * 0.85, 0.62), fs(L * 0.1, W, 0.66), fs(L * 0.3, W * 0.95, 0.5)], bevel=0.045,
          cuts=[slot((x0, y0 - L * 0.05, 0), (0, 1, 0.1))], name='FootBody')
    shell(P, 'Primary', [fs(-L * 0.18, W * 0.62, 0.86), fs(L * 0.12, W * 0.66, 0.84), fs(L * 0.3, W * 0.6, 0.62)], bevel=0.04, name='Instep')
    offs = (-0.5, 0.5) if toes == 2 else (-0.68, 0.0, 0.68)
    for i in offs:
        Mt = Mx((x0 + i * W, y0 + L * 0.3, 0), (0, 0, -i * 12))
        def ts(y, w, top):
            return [(x, y, z) for x, z in sym([(0, top), (w * 0.6, top), (w, top - 0.12), (w, 0.1), (0, 0.1)])]
        shell(P, 'Secondary', [ts(-0.05, 0.34 * W / (1.2 if toes == 3 else 1), 0.46), ts(L * 0.17, 0.33 * W / (1.2 if toes == 3 else 1), 0.4), ts(L * 0.27, 0.22, 0.22)], Mt, bevel=0.035, name='Toe')
        shell(P, 'Primary', [ts(L * 0.08, 0.28 * W / (1.2 if toes == 3 else 1), 0.5), ts(L * 0.24, 0.2, 0.3)], Mt, bevel=0.03, name='ToeCap')
    shell(P, 'Rubber', [fs(-L * 0.42, W * 0.6, 0.12), fs(-L * 0.3, W * 0.85, 0.12), fs(L * 0.1, W, 0.12), fs(L * 0.3, W * 0.95, 0.12)], Mx((0, 0, -0.05)), bevel=0.02, name='Sole')


def figure_note():
    pass


# =====================================================================================
if CON == 'A':
    # ---------------- legs ----------------
    for s in (-1, 1):
        hip, knee, ank = Vector((s * 1.55, 0, 7.6)), Vector((s * 1.72, 0.6, 4.25)), Vector((s * 1.85, 0, 1.05))
        joint(hip, (1, 0, 0), 0.82, 1.1)
        # inner frame: slim dark beam
        limb('Dark', hip, knee, [(0.05, hx(0.34, 0.38, 0.1)), (0.95, hx(0.3, 0.34, 0.1))], name='ThighFrame')
        # front plate (cuisse) and outer plate, layered, leaving the back of the knee open
        limb('Primary', hip, knee, [(0.12, hk(0.6, 0.5, 0.05, 0.12)), (0.45, hk(0.72, 0.68, 0.0, 0.22)), (0.8, hk(0.58, 0.56, 0.05, 0.16)), (0.9, hk(0.42, 0.42, 0.1, 0.08))],
             cuts=[slot(hip.lerp(knee, 0.33), (knee - hip).normalized())], name='Cuisse')
        M, L = frame(hip, knee)
        plate(P, 'Secondary', [(-0.5, -0.2), (0.55, -0.35), (0.65, -2.0), (0.2, -2.8), (-0.45, -2.5)], 0.1, M @ Mx((s * 0.74, 0.05, 0), (0, 0, 90)) @ Mx((0, 0, 0), (180, 0, 0)), bevel=0.025, name='ThighSide')
        joint(knee, (1, 0, 0), 0.58, 1.05)
        # knee cap: front only
        shell(P, 'Primary', [[(knee.x + x, knee.y + y, knee.z + z) for x, y in sym([(0, 0.95), (0.3, 0.88), (0.5, 0.6), (0.5, 0.3), (0, 0.3)])] for z in (0.55, -0.5)], bevel=0.04, name='KneeCap')
        limb('Dark', knee, ank, [(0.08, hx(0.3, 0.34, 0.1)), (0.92, hx(0.26, 0.3, 0.08))], name='ShinFrame')
        # greave: big curved front plate, calf plate on the lower back only
        limb('Primary', knee, ank, [(0.14, hk(0.56, 0.62, 0.0, 0.18)), (0.4, hk(0.64, 0.74, -0.05, 0.25)), (0.75, hk(0.52, 0.58, -0.05, 0.16)), (0.88, hk(0.42, 0.46, 0.0, 0.08))],
             cuts=[slot(knee.lerp(ank, 0.55), (ank - knee).normalized())], name='Greave')
        limb('Secondary', knee, ank, [(0.42, [(0, -0.05), (0.5, -0.05), (0.56, -0.4), (0.35, -0.62), (0, -0.66)]), (0.85, [(0, -0.05), (0.42, -0.05), (0.46, -0.32), (0.3, -0.5), (0, -0.54)])],
             name='Calf')
        foot_flat(s, ank, L=3.3, W=0.95)
    # ---------------- pelvis & waist ----------------
    shell(P, 'Dark', [zring(7.0, oct(1.15, 0.8, 0.3)), zring(8.2, oct(1.25, 0.9, 0.35))], bevel=0.04, name='Pelvis')
    cod = sym([(0, 1.35), (0.5, 1.15), (0.95, 0.85), (0.95, 0.7), (0, 0.7)])
    shell(P, 'Primary', [[(x, y, 8.3) for x, y in cod], [(x * 0.5, y * 0.95, 6.5) for x, y in cod]], bevel=0.04, name='Codpiece')
    for s in (-1, 1):
        plate(P, 'Secondary', [(-0.9, 0.6), (0.9, 0.6), (0.8, -0.6), (0.1, -1.0), (-0.8, -0.7)], 0.1, Mx((s * 1.45, 0.05, 7.95), (-4, 0, s * 90 + s * 8)), bevel=0.025, name='HipSkirt')
    # waist: stacked segments of the inner frame with an armour belt
    for i in range(3):
        lathe(P, 'Dark', (0, 0, 8.25 + i * 0.36), (0, 0, 1), [(0, 0), (0.85 - i * 0.04, 0), (0.85 - i * 0.04, 0.26), (0, 0.26)], segs=24, name='WaistSeg')
    shell(P, 'Secondary', [zring(8.55, oct(0.98, 0.78, 0.3), cy=0.1), zring(9.05, oct(1.02, 0.82, 0.32), cy=0.12)], bevel=0.03, name='Belt')
    # ---------------- chest: V-shaped, plated, cockpit hatch ----------------
    def cs(z, w, yf, yb, k=0.3):
        d = yf - yb
        return zring(z, sym([(0, yf + k), (w * 0.45, yf), (w, yf - 0.35 * d), (w, yb + 0.25 * d), (w * 0.7, yb), (0, yb)]))
    shell(P, 'Dark', [cs(9.3, 1.0, 0.6, -0.8, 0.1), cs(10.4, 1.7, 0.75, -1.0, 0.1), cs(12.3, 1.9, 0.6, -1.0, 0.05), cs(12.8, 1.2, 0.3, -0.8, 0)], bevel=0.03, name='ChestFrame')
    shell(P, 'Primary', [cs(9.6, 1.1, 0.95, 0.2, 0.25), cs(10.6, 1.65, 1.25, 0.1, 0.45), cs(11.9, 1.85, 1.2, 0.1, 0.4), cs(12.55, 1.5, 0.9, 0.2, 0.15)], bevel=0.045,
          cuts=[slot((0, 0, 11.0), (0, -0.2, 1)), slot((0.62, 0, 0), (1, 0.15, 0)), slot((-0.62, 0, 0), (-1, 0.15, 0)), box(Mx((0, 1.7, 11.0), (12, 0, 0)), (0.7, 0.3, 0.5))], name='Breastplate')
    shell(P, 'Secondary', [[(x, y + 1.52, z) for x, y in sym([(0, 0.02), (0.32, 0.02), (0.32, -0.08), (0, -0.08)])] for z in (10.78, 11.22)], bevel=0.015, name='Hatch')
    # collar & head: small, low, forward; a single visor slit and a sensor fin
    shell(P, 'Secondary', [cs(12.6, 1.2, 0.5, -0.7, 0.05), cs(13.05, 0.95, 0.4, -0.6, 0.0)], bevel=0.03, name='Collar')
    def hd(y, w, zt, zb):
        return [(x, y, z) for x, z in sym([(0, zt), (w * 0.6, zt), (w, zt - 0.18), (w, zb + 0.12), (w * 0.6, zb), (0, zb)])]
    shell(P, 'Primary', [hd(-0.5, 0.46, 13.75, 12.95), hd(0.35, 0.5, 13.8, 12.95), hd(0.95, 0.4, 13.6, 13.05), hd(1.2, 0.26, 13.42, 13.15)], bevel=0.035,
          cuts=[box(Mx((0, 1.1, 13.36), (0, 0, 0)), (0.62, 0.4, 0.08))], name='Head')
    armour(P, 'Glow', boxpts((0.56, 0.04, 0.05)), Mx((0, 1.0, 13.36)), bevel=0, seams=False, groove=None, name='Visor')
    shell(P, 'Secondary', [hd(-0.6, 0.56, 13.98, 13.6), hd(0.4, 0.6, 14.02, 13.62), hd(1.25, 0.34, 13.7, 13.5)], bevel=0.03, name='Hood')
    for sx in (-1, 1):
        lathe(P, 'Dark', (sx * 0.62, 0.3, 13.35), (sx, 0, 0), [(0, 0), (0.24, 0), (0.24, 0.12), (0, 0.12)], segs=16, name='EarSensor')
    # ---------------- shoulders & arms ----------------
    for s in (-1, 1):
        sh, el, wr = Vector((s * 2.45, -0.05, 12.0)), Vector((s * 2.62, -0.15, 9.85)), Vector((s * 2.55, 2.4, 9.55))
        joint(sh, (1, 0, 0), 0.72, 0.8)
        # pauldron: a tall curved shell over the shoulder, open underneath
        shell(P, 'Primary', [[(s * x, y, z) for x, z in ((1.9, 12.4), (2.35, 13.25), (2.95, 13.15), (3.3, 12.45), (3.35, 11.2), (3.15, 11.2), (3.1, 12.4), (2.85, 12.95), (2.4, 13.0), (2.05, 12.35))]
                             for y in (0.95, -0.2, -1.05)], bevel=0.04, cuts=[slot((0, 0.4, 0), (0, 1, 0.1))], name='Pauldron')
        limb('Dark', sh, el, [(0.1, hx(0.32, 0.36, 0.1)), (0.9, hx(0.28, 0.32, 0.1))], front=(0, 1, 0), name='UpperArmFrame')
        limb('Secondary', sh, el, [(0.3, [(0, 0.4), (0.3, 0.4), (0.44, 0.1), (0.44, -0.3), (0, -0.3)]), (0.85, [(0, 0.36), (0.26, 0.36), (0.4, 0.08), (0.4, -0.28), (0, -0.28)])],
             front=(s, 0, 0), name='UpperArmPlate')
        joint(el, (1, 0, 0), 0.5, 0.82)
        limb('Secondary', el, wr, [(0.05, hx(0.4, 0.38, 0.12)), (0.3, hx(0.5, 0.5, 0.16)), (0.95, hx(0.42, 0.42, 0.14))], front=(0, 0, 1), name='Forearm')
        limb('Primary', el, wr, [(0.15, [(0, 0.62), (0.3, 0.58), (0.52, 0.3), (0.52, 0.0), (0, 0.0)]), (0.85, [(0, 0.54), (0.26, 0.5), (0.46, 0.26), (0.46, 0.0), (0, 0.0)])],
             front=(0, 0, 1), name='Bracer')
    # marksman rifle along the right forearm
    rx, rz = 2.55, 9.12
    shell(P, 'Dark', [[(rx + x, y, rz + z) for x, z in sym([(0, 0.32), (0.26, 0.32), (0.32, 0.18), (0.32, -0.22), (0, -0.3)])] for y in (0.6, 3.5)], bevel=0.03, name='RifleBody')
    lathe(P, 'Dark', (rx, 3.5, rz + 0.05), (0, 1, 0), [(0, 0), (0.15, 0), (0.15, 3.4), (0.2, 3.45), (0.2, 4.0), (0, 4.0)], segs=16, name='Barrel')
    shell(P, 'Secondary', [[(rx + x, y, rz + 0.42 + z) for x, z in sym([(0, 0.14), (0.14, 0.14), (0.14, -0.08), (0, -0.08)])] for y in (1.0, 2.6)], bevel=0.02, name='Scope')
    # left forearm: armoured bracer shield
    shell(P, 'Secondary', [[(-2.55 + x * 1.0, y, 9.55 + z) for x, z in ((-0.9, 0.6), (-0.95, -0.5), (-0.75, -0.9), (-0.62, -0.9), (-0.8, -0.5), (-0.78, 0.6))] for y in (0.6, 2.9)], bevel=0.03, name='Shield')
    # ---------------- back: reactor spine, twin thruster packs ----------------
    shell(P, 'Secondary', [zring(9.8, oct(0.9, 0.5, 0.2), cy=-1.35), zring(12.3, oct(1.0, 0.6, 0.25), cy=-1.45), zring(12.8, oct(0.7, 0.4, 0.15), cy=-1.3)], bevel=0.04,
          cuts=[slot((0, 0, 11.0), (0, 0, 1))], name='Reactor')
    for s in (-1, 1):
        shell(P, 'Primary', [zring(9.6, oct(0.45, 0.5, 0.15), s * 1.15, -1.75), zring(12.6, oct(0.5, 0.55, 0.18), s * 1.2, -1.85), zring(13.1, oct(0.32, 0.36, 0.1), s * 1.15, -1.8)], bevel=0.04, name='ThrustPack')
        thruster((s * 1.15, -1.75, 9.6), (0, -0.2, -1), 0.8)
        louvres(P, Mx((s * 1.69, -1.8, 11.3), (0, 0, -s * 90)), 0.6, 1.6, n=10, depth=0.05)

# =====================================================================================
elif CON == 'B':
    for s in (-1, 1):
        hip, knee, ank = Vector((s * 1.9, 0, 6.8)), Vector((s * 2.05, 0.7, 3.8)), Vector((s * 2.15, 0, 1.15))
        joint(hip, (1, 0, 0), 1.0, 1.3)
        limb('Dark', hip, knee, [(0.05, hx(0.5, 0.55, 0.14)), (0.95, hx(0.46, 0.5, 0.12))], name='ThighFrame')
        limb('Primary', hip, knee, [(0.1, hx(0.86, 0.7, 0.3, 0.15)), (0.5, hx(0.92, 0.78, 0.32, 0.2)), (0.85, hx(0.78, 0.66, 0.26, 0.2))],
             cuts=[slot(hip.lerp(knee, 0.45), (knee - hip).normalized())], name='ThighArmour')
        joint(knee, (1, 0, 0), 0.75, 1.5)
        shell(P, 'Primary', [[(knee.x + x, knee.y + y, knee.z + z) for x, y in sym([(0, 1.18), (0.4, 1.1), (0.72, 0.8), (0.72, 0.42), (0, 0.42)])] for z in (0.7, -0.6)], bevel=0.05, name='KneeCap')
        limb('Dark', knee, ank, [(0.08, hx(0.46, 0.5, 0.12)), (0.92, hx(0.42, 0.46, 0.12))], name='ShinFrame')
        limb('Primary', knee, ank, [(0.16, hx(0.82, 0.62, 0.28, 0.25)), (0.55, hx(0.9, 0.7, 0.3, 0.28)), (0.9, hx(0.8, 0.6, 0.26, 0.24))],
             cuts=[slot(knee.lerp(ank, 0.5), (ank - knee).normalized())], name='Greave')
        foot_flat(s, ank, L=3.5, W=1.25, toes=3)
    # hull-like lower body with skirts
    shell(P, 'Dark', [zring(6.2, oct(1.4, 1.0, 0.35)), zring(7.6, oct(1.6, 1.15, 0.4))], bevel=0.04, name='Pelvis')
    for s in (-1, 1):
        plate(P, 'Primary', [(-1.1, 0.7), (1.2, 0.7), (1.0, -0.9), (-1.0, -0.9)], 0.12, Mx((s * 1.95, 0.1, 7.15), (-6, 0, s * 90 + s * 6)), bevel=0.03, name='Skirt')
    plate(P, 'Primary', [(-1.0, 0.6), (1.0, 0.6), (0.7, -0.9), (-0.7, -0.9)], 0.12, Mx((0, 1.3, 7.0), (10, 0, 0)), bevel=0.03, name='FrontSkirt')
    lathe(P, 'Dark', (0, 0, 7.6), (0, 0, 1), [(0, 0), (1.5, 0), (1.5, 0.5), (0, 0.5)], segs=40, name='Ring')
    # the hull: a deep, wide chest like a ship's hull, bridge set into its front
    def hs(z, w, yf, yb, bow=0.4):
        return zring(z, sym([(0, yf + bow), (w * 0.62, yf + bow * 0.5), (w, yf - 0.15), (w, yb + 0.25), (w * 0.85, yb), (0, yb)]))
    shell(P, 'Primary', [hs(8.0, 1.7, 0.9, -1.3, 0.1), hs(8.6, 2.3, 2.1, -1.6, 0.25), hs(10.9, 2.5, 2.0, -1.8, 0.3), hs(12.9, 2.3, 0.7, -1.8, 0.1), hs(13.2, 1.7, 0.3, -1.5, 0.0)], bevel=0.05,
          cuts=[slot((0, 0, 10.1), (0, -0.1, 1)), slot((1.3, 0, 0), (1, 0.2, 0)), slot((-1.3, 0, 0), (-1, 0.2, 0)), box(Mx((0, 1.95, 11.6), (-34, 0, 0)), (1.7, 0.6, 0.5))], name='Hull')
    # bridge: armoured glass band behind a visor slit
    armour(P, 'Glow', boxpts((1.5, 0.06, 0.1)), Mx((0, 1.7, 11.62), (-34, 0, 0)), bevel=0, seams=False, groove=None, name='BridgeSlit')
    shell(P, 'Secondary', [hs(13.1, 1.5, 0.2, -1.3, 0.0), hs(13.5, 1.1, 0.0, -1.1, 0.0)], bevel=0.04, name='Deck')
    lathe(P, 'Dark', (0, -0.2, 13.45), (0, 0, 1), [(0, 0), (0.55, 0), (0.55, 0.3), (0.35, 0.5), (0, 0.55)], segs=24, name='SensorDome')
    # shoulders: armoured turret-like housings; forearms are the guns
    for s in (-1, 1):
        sh, el, wr = Vector((s * 3.2, -0.1, 11.7)), Vector((s * 3.45, -0.2, 9.4)), Vector((s * 3.4, 3.4, 9.1))
        joint(sh, (1, 0, 0), 0.95, 1.0)
        shell(P, 'Primary', [[(s * x, y, z) for x, z in ((2.6, 12.3), (3.0, 13.15), (3.9, 13.05), (4.25, 12.3), (4.25, 10.9), (4.0, 10.9), (3.95, 12.2), (3.75, 12.75), (3.05, 12.8), (2.8, 12.25))]
                             for y in (1.2, -0.1, -1.3)], bevel=0.05, cuts=[slot((0, 0.55, 0), (0, 1, 0.1))], name='Pauldron')
        limb('Dark', sh, el, [(0.1, hx(0.45, 0.5, 0.12)), (0.9, hx(0.42, 0.46, 0.12))], name='UpperArm')
        limb('Secondary', sh, el, [(0.25, [(0, 0.55), (0.42, 0.55), (0.6, 0.2), (0.6, -0.4), (0, -0.4)]), (0.85, [(0, 0.5), (0.38, 0.5), (0.55, 0.18), (0.55, -0.36), (0, -0.36)])], front=(s, 0, 0), name='UpperArmPlate')
        joint(el, (1, 0, 0), 0.65, 1.1)
        limb('Primary', el, wr, [(0.02, hx(0.66, 0.66, 0.22)), (0.25, hx(0.82, 0.82, 0.28)), (0.9, hx(0.74, 0.74, 0.26)), (1.0, hx(0.6, 0.6, 0.2))], front=(0, 0, 1),
             cuts=[slot(el.lerp(wr, 0.55), (wr - el).normalized())], name='GunArm')
        for dx in (-0.3, 0.3):
            lathe(P, 'Dark', wr + Vector((dx, 0, 0.0)), (0, 1, 0), [(0, -0.1), (0.2, -0.1), (0.2, 1.3), (0.24, 1.35), (0.24, 1.6), (0, 1.6)], segs=16, name='Barrel')
    # back: twin stacks and radiator banks, thrusters underneath
    shell(P, 'Secondary', [zring(8.6, oct(1.8, 0.6, 0.25), cy=-2.2), zring(12.4, oct(1.9, 0.7, 0.3), cy=-2.35), zring(12.9, oct(1.4, 0.5, 0.2), cy=-2.2)], bevel=0.04, name='PowerPlant')
    for s in (-1, 1):
        tube(P, 'Dark', [(s * 1.1, -2.6, 12.6), (s * 1.15, -2.7, 13.6), (s * 1.2, -2.9, 14.2)], 0.28, segs=16, name='Stack')
        louvres(P, Mx((s * 1.0, -2.98, 10.8), (0, 0, 180)), 1.2, 2.6, n=14, depth=0.05)
        thruster((s * 1.2, -2.3, 8.55), (0, -0.2, -1), 0.95)

# =====================================================================================
else:  # C: digitigrade stalker
    for s in (-1, 1):
        hip, knee, ank, toe = Vector((s * 1.6, -0.3, 8.6)), Vector((s * 1.85, 2.0, 6.1)), Vector((s * 1.95, -0.9, 2.4)), Vector((s * 2.0, 0.4, 0.75))
        joint(hip, (1, 0, 0), 0.9, 1.2)
        limb('Dark', hip, knee, [(0.05, hx(0.4, 0.45, 0.12)), (0.95, hx(0.36, 0.4, 0.1))], front=(0, 0, 1), name='ThighFrame')
        limb('Primary', hip, knee, [(0.1, [(0, 0.75), (0.45, 0.7), (0.7, 0.4), (0.7, -0.1), (0, -0.1)]), (0.6, [(0, 0.85), (0.5, 0.8), (0.75, 0.45), (0.75, -0.1), (0, -0.1)]),
                                   (0.9, [(0, 0.6), (0.36, 0.55), (0.55, 0.3), (0.55, -0.05), (0, -0.05)])], front=(0, 0, 1), cuts=[slot(hip.lerp(knee, 0.5), (knee - hip).normalized())], name='ThighArmour')
        joint(knee, (1, 0, 0), 0.62, 1.1)
        shell(P, 'Primary', [[(knee.x + x, knee.y + y, knee.z + z) for x, y in sym([(0, 1.0), (0.32, 0.92), (0.55, 0.62), (0.55, 0.3), (0, 0.3)])] for z in (0.55, -0.45)], bevel=0.04, name='KneeCap')
        limb('Dark', knee, ank, [(0.08, hx(0.34, 0.38, 0.1)), (0.92, hx(0.3, 0.34, 0.1))], front=(0, 1, 0), name='ShinFrame')
        limb('Secondary', knee, ank, [(0.12, [(0, 0.7), (0.4, 0.65), (0.6, 0.35), (0.6, -0.1), (0, -0.1)]), (0.85, [(0, 0.55), (0.32, 0.5), (0.48, 0.28), (0.48, -0.1), (0, -0.1)])],
             front=(0, 1, 0), name='ShinPlate')
        joint(ank, (1, 0, 0), 0.5, 0.95)
        limb('Dark', ank, toe, [(0.05, hx(0.32, 0.36, 0.1)), (0.95, hx(0.3, 0.32, 0.1))], front=(0, 1, 0), name='Pastern')
        limb('Primary', ank, toe, [(0.1, [(0, 0.6), (0.36, 0.55), (0.5, 0.3), (0.5, -0.05), (0, -0.05)]), (0.85, [(0, 0.5), (0.3, 0.46), (0.44, 0.24), (0.44, -0.05), (0, -0.05)])],
             front=(0, 1, 0), name='PasternPlate')
        joint(toe, (1, 0, 0), 0.42, 1.0)
        for i in (-0.55, 0.0, 0.55):
            Mt = Mx((toe.x + i, toe.y, 0), (0, 0, -i * 22))
            def ts(y, w, top):
                return [(x, y, z) for x, z in sym([(0, top), (w * 0.6, top), (w, top - 0.12), (w, 0.08), (0, 0.08)])]
            shell(P, 'Secondary', [ts(-0.6, 0.3, 0.7), ts(0.4, 0.3, 0.6), ts(1.4, 0.2, 0.3)], Mt, bevel=0.035, name='Toe')
            shell(P, 'Rubber', [ts(-0.6, 0.3, 0.1), ts(1.4, 0.2, 0.1)], Mt @ Mx((0, 0, -0.04)), bevel=0.02, name='ToePad')
        shell(P, 'Secondary', [[(toe.x + x, toe.y + y, z) for x, z in sym([(0, 0.7), (0.32, 0.7), (0.32, 0.08), (0, 0.08)])] for y in (-0.6, -1.7)], bevel=0.03, name='Heel')
    # hull slung between the hips: cockpit forward, sensor cluster in the nose
    def hl(y, w, zt, zb, k=0.0):
        return [(x, y, z) for x, z in sym([(0, zt + k), (w * 0.55, zt), (w, zt - 0.5), (w, zb + 0.4), (w * 0.6, zb), (0, zb)])]
    shell(P, 'Primary', [hl(-2.6, 1.4, 10.4, 8.2), hl(-1.2, 1.9, 10.9, 7.9, 0.15), hl(1.0, 1.85, 10.8, 8.0, 0.15), hl(2.6, 1.3, 10.2, 8.4), hl(3.4, 0.7, 9.7, 8.8)], bevel=0.05,
          cuts=[slot((0, 0.0, 0), (0, 1, 0.05)), slot((0, 0, 9.3), (0, 0, 1))], name='Hull')
    shell(P, 'Dark', [[(x, y, z) for x, z in sym([(0, 9.75), (0.42, 9.7), (0.62, 9.35), (0.62, 9.0), (0, 8.9)])] for y in (2.9, 3.55)], bevel=0.03, name='SensorBay')
    for dx, dz, r in ((0.0, 9.35, 0.2), (-0.32, 9.1, 0.11), (0.32, 9.1, 0.11)):
        lathe(P, 'Glow', (dx, 3.56, dz), (0, 1, 0), [(0, 0), (r, 0), (0, 0.05)], segs=16, name='Lens')
    shell(P, 'Secondary', [hl(-1.0, 1.1, 11.4, 10.6), hl(1.2, 1.0, 11.3, 10.6), hl(1.9, 0.6, 11.0, 10.65)], bevel=0.04, name='Canopy')
    armour(P, 'Glow', boxpts((1.2, 0.04, 0.08)), Mx((0, 1.95, 10.85), (-20, 0, 0)), bevel=0, seams=False, groove=None, name='Slit')
    # rail rifle along the spine, on a slewing mount
    lathe(P, 'Dark', (0, -0.3, 11.3), (0, 0, 1), [(0, 0), (0.9, 0), (0.9, 0.3), (0, 0.3)], segs=32, name='Mount')
    shell(P, 'Secondary', [[(x, y, z) for x, z in sym([(0, 12.4), (0.4, 12.4), (0.55, 12.1), (0.55, 11.6), (0, 11.5)])] for y in (-2.2, 2.0)], bevel=0.035, name='Rifle')
    for dx in (-0.2, 0.2):
        lathe(P, 'Dark', (dx, 2.0, 11.95), (0, 1, 0), [(0, 0), (0.12, 0), (0.12, 4.0), (0, 4.0)], segs=12, name='Rail')
    # short arms with gun pods under the hull sides
    for s in (-1, 1):
        joint((s * 2.05, 0.6, 9.4), (1, 0, 0), 0.5, 0.6)
        shell(P, 'Primary', [[(s * 2.55 + x, y, 9.2 + z) for x, z in sym([(0, 0.5), (0.32, 0.5), (0.45, 0.3), (0.45, -0.35), (0, -0.45)])] for y in (-0.6, 2.4)], bevel=0.04, name='GunPod')
        lathe(P, 'Dark', (s * 2.55, 2.4, 9.15), (0, 1, 0), [(0, 0), (0.16, 0), (0.16, 1.5), (0, 1.5)], segs=12, name='Barrel')
        thruster((s * 1.0, -2.4, 8.4), (0, -0.4, -1), 0.8)
        louvres(P, Mx((s * 1.42, -1.8, 9.4), (0, 0, -s * 90)), 1.4, 0.8, n=6, depth=0.05)
