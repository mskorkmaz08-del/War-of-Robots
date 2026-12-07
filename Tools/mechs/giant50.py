"""
50 m giant robot, blank-page concept studies (December 2026). Not exported to the game.
Built in real metres. Nothing here comes from the earlier robot designs.

What the research says a 50 m walking war machine has to be (see the design brief sent
with the renders):
  * mass: several thousand tonnes (destroyer class), so it is built like a ship or a
    mining machine: decks, box girders, armour belts, not like a big suit of armour;
  * the whole weight stands on one foot during a step: each foot needs roughly 100 m2 or
    more of sole, split into separately sprung pads (dragline shoes, crawler transporter);
  * legs are thick near-straight columns (elephant / sauropod posture), the knee bends little;
  * joints are slewing bearings several metres across with many drives inside;
  * weight low: machinery in the pelvis, light upper works;
  * crew scale shows everywhere: doors, stairs, railings, catwalks, windows, floodlights;
  * weapons are ship weapons: gun turrets on barbettes, missile cells, point defence, radar.

  CONCEPT=A  Citadel: two-legged walking fortress, armoured citadel torso, gun barbettes
             for shoulders, bridge tower and radar mast.
  CONCEPT=B  Quad fortress: four pillar legs under a deck hull, main turret, command tower.
  CONCEPT=C  Stalker: reverse-knee legs, long hull balanced over the hips, spinal gun,
             counterweight tail housing the power plant.
"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mechlib import reset, lathe, tube, V
import mechlib as ml
from mathutils import Vector, Matrix
from hardsurf import Mx, cyl, boxpts, armour
from kit3 import *
from rig import Rig

reset()
CON = os.environ.get('CONCEPT', 'A')
R = Rig('Giant' + CON, 22.0)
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


def limb(mat, a, b, secs, front=(0, 1, 0), bevel=0.12, name='Limb'):
    """Shell along a->b through sections [(t 0..1, half outline)]."""
    M, L = frame(a, b, front)
    return shell(P, mat, [zring(t * L, sym(h)) for t, h in secs], M, bevel=bevel, name=name)


def hx(w, d, ch, yo=0.0):
    return [(0, yo + d), (w - ch, yo + d), (w, yo + d - ch), (w, yo - d + ch), (w - ch, yo - d), (0, yo - d)]


def hk(w, yf, yb, keel=0.6, ch=0.4):
    return [(0, yf + keel), (w * 0.5, yf), (w, yf - ch * 2), (w, yb + ch), (w - ch, yb), (0, yb)]


def bx(mat, size, pos, rot=(0, 0, 0), ch=0.3, taper=(1, 1), shift=(0, 0), bevel=0.1, name='Block'):
    return blockc(P, mat, size, Mx(pos, rot), ch=ch, bevel=bevel, taper=taper, shift=shift, name=name)


def joint(c, axis, r, w, face='Secondary'):
    drum3(P, c, axis, r, w, face=face)


# ---- crew-scale furniture: this is what tells the eye how big the machine is -------------
def door(p, n, up=(0, 0, 1)):
    """A 2.0 x 0.9 m watertight door with a coaming and a light over it."""
    M = face_matrix(p, n, up)
    armour(P, 'Dark', boxpts((1.1, 0.08, 2.2), ch=0.1), M @ Mx((0, 0.02, 1.1)), bevel=0.02, seams=False, groove=None, name='DoorFrame')
    armour(P, 'Secondary', boxpts((0.9, 0.08, 2.0), ch=0.08), M @ Mx((0, 0.06, 1.1)), bevel=0.02, seams=False, groove=None, name='Door')
    armour(P, 'Glow', boxpts((0.5, 0.06, 0.12)), M @ Mx((0, 0.05, 2.45)), bevel=0, seams=False, groove=None, name='DoorLight')


def catwalk(a, b, n, w=1.2):
    """A grated walkway from a to b standing off a wall with normal n, with a 1.1 m guard rail."""
    a, b, n = V(a), V(b), V(n).normalized()
    d = (b - a); L = d.length; d.normalize()
    mid = (a + b) / 2 + n * w / 2
    M = Matrix.Identity(4)
    up = n.cross(d).normalized()
    if up.z < 0: up = -up
    for r in range(3):
        M[r][0], M[r][1], M[r][2] = d[r], n[r], up[r]
    M.translation = mid
    armour(P, 'Dark', boxpts((L, w, 0.12)), M, bevel=0.01, seams=False, groove=None, name='Catwalk')
    k = max(2, int(L / 1.5))
    pts = [a + n * w + d * (L * i / k) for i in range(k + 1)]
    rail(P, pts, up, d=1.1, r=0.03)
    tube(P, 'Metal', [p + up * 0.55 for p in (pts[0], pts[-1])], 0.02, segs=6, name='MidRail')
    for i in range(k + 1):
        tube(P, 'Dark', [a + d * (L * i / k) - up * 0.9, a + n * w + d * (L * i / k)], 0.05, segs=6, name='Bracket')


def windows(p, n, width, rows=1, h=0.7, up=(0, 0, 1)):
    """Bridge / deck windows: a band of lit panes about 1 m wide."""
    M = face_matrix(p, n, up)
    k = max(1, int(width / 1.15))
    for r in range(rows):
        armour(P, 'Black', boxpts((width + 0.3, 0.1, h + 0.3)), M @ Mx((0, 0.0, r * 3.0)), bevel=0, seams=False, groove=None, name='WinBand')
        for i in range(k):
            x = (i - (k - 1) / 2) * (width / k)
            armour(P, 'Glow', boxpts((width / k - 0.18, 0.08, h)), M @ Mx((x, 0.04, r * 3.0)), bevel=0, seams=False, groove=None, name='Pane')


def stairs(a, b, n, w=1.0):
    """An inclined ladder (ship's stair) from a up to b on a wall with normal n."""
    a, b, n = V(a), V(b), V(n).normalized()
    k = max(3, int((b - a).length / 0.28))
    for s_ in (-1, 1):
        side = n.cross((b - a).normalized()).normalized() * (w / 2) * s_
        tube(P, 'Dark', [a + side + n * 0.4, b + side + n * 0.4], 0.05, segs=6, name='Stringer')
        tube(P, 'Metal', [a + side + n * 0.4 + Vector((0, 0, 1.0)), b + side + n * 0.4 + Vector((0, 0, 1.0))], 0.025, segs=6, name='StairRail')
    side = n.cross((b - a).normalized()).normalized()
    for i in range(k + 1):
        p = a.lerp(b, i / k) + n * 0.4
        tube(P, 'Metal', [p - side * w / 2, p + side * w / 2], 0.03, segs=4, name='Tread')


def flood(p, d):
    d = V(d).normalized()
    lathe(P, 'Dark', p, d, [(0, -0.3), (0.35, -0.3), (0.45, 0.1), (0.4, 0.14), (0, 0.14)], segs=12, name='Flood')
    lathe(P, 'Glow', V(p) + d * 0.15, d, [(0, 0), (0.36, 0), (0, 0.03)], segs=12, name='FloodLens')


def vents(p, n, w, h, rows=8, up=(0, 0, 1)):
    louvres(P, face_matrix(p, n, up), w, h, n=rows, depth=0.35, tilt=35)


def turret(c, yaw=0.0, k=1.0, guns=2, L=13.0, elev=8.0):
    """Ship-class gun house on a barbette. c = centre of the barbette top."""
    c = V(c)
    lathe(P, 'Dark', c - Vector((0, 0, 1.6 * k)), (0, 0, 1), [(0, 0), (3.6 * k, 0), (3.6 * k, 1.3 * k), (3.3 * k, 1.6 * k), (0, 1.6 * k)], segs=40, name='Barbette')
    M = Mx(c, (0, 0, yaw))
    h = sym([(0, 2.6), (2.2, 2.6), (3.0, 1.4), (3.0, -0.4), (1.6, -1.0), (0, -1.0)])
    def ring(y, kx, top, bot=0.0):
        return [(x * kx * k, y * k, (bot + (z + 1.0) / 3.6 * (top - bot)) * k) for x, z in h]
    shell(P, 'Primary', [ring(-4.2, 0.85, 2.6), ring(-1.0, 1.0, 3.3), ring(2.4, 0.95, 3.0), ring(4.4, 0.6, 2.0, 0.5)], M, bevel=0.12, name='GunHouse')
    offs = [0.0] if guns == 1 else ([-1.25, 1.25] if guns == 2 else [-1.7, 0.0, 1.7])
    e = math.radians(elev)
    for o in offs:
        base = M @ Vector((o * k, 3.6 * k, 1.5 * k))
        d = (M.to_3x3() @ Vector((0, math.cos(e), math.sin(e)))).normalized()
        lathe(P, 'Dark', base, d, [(0, -0.6 * k), (0.9 * k, -0.6 * k), (0.9 * k, 1.2 * k), (0.6 * k, 1.8 * k), (0, 1.8 * k)], segs=20, name='Mantlet')
        lathe(P, 'Metal', base, d, [(0, 1.0 * k), (0.48 * k, 1.0 * k), (0.42 * k, L * 0.55 * k), (0.34 * k, L * k), (0.4 * k, L * k + 0.1), (0.4 * k, L * k + 0.8 * k), (0.2 * k, L * k + 0.8 * k), (0, L * k + 0.6 * k)], segs=20, name='Barrel')
    # range finder ears, hatch, rail
    for s_ in (-1, 1):
        lathe(P, 'Dark', M @ Vector((s_ * 3.0 * k, -0.8 * k, 2.4 * k)), M.to_3x3() @ Vector((s_, 0, 0)), [(0, 0), (0.4 * k, 0), (0.4 * k, 0.9 * k), (0.3 * k, 1.0 * k), (0, 1.0 * k)], segs=12, name='RangeFinder')
    door(M @ Vector((0, -4.25 * k, 0.1)), M.to_3x3() @ Vector((0, -1, 0)))


def mast(p, h=8.0):
    p = V(p)
    for i in range(3):
        a = math.radians(i * 120 + 30)
        tube(P, 'Dark', [p + Vector((math.cos(a) * 1.4, math.sin(a) * 1.4, 0)), p + Vector((0, 0, h * 0.8))], 0.12, segs=8, name='MastLeg')
    lathe(P, 'Dark', p, (0, 0, 1), [(0.16, h * 0.5), (0.12, h), (0, h + 0.2)], segs=8, name='MastPole')
    for z, w in ((h * 0.55, 3.2), (h * 0.8, 2.2)):
        armour(P, 'Dark', boxpts((w, 0.14, 0.14)), Mx(p + Vector((0, 0, z))), bevel=0, seams=False, groove=None, name='Yard')
    # air-search radar: a flat panel on a pedestal
    armour(P, 'Secondary', boxpts((3.4, 0.25, 1.9), ch=0.2), Mx(p + Vector((0, 0.5, h * 0.55 + 1.3)), (-12, 0, 0)), bevel=0.03, seams=False, groove=None, name='Radar')
    lathe(P, 'Secondary', p + Vector((0, 0, h * 0.8)), (0, 0, 1), [(0, 0.3), (0.5, 0.3), (0.62, 0.8), (0.4, 1.3), (0, 1.4)], segs=14, name='Dome')
    lathe(P, 'Glow', p + Vector((0, 0, h + 0.2)), (0, 0, 1), [(0, 0), (0.1, 0), (0, 0.2)], segs=8, name='MastLight')


def stack(p, h=6.0, r=1.1, lean=(0, -0.25, 1)):
    d = V(lean).normalized()
    lathe(P, 'Dark', p, d, [(0, 0), (r * 1.25, 0), (r * 1.25, 0.5), (r, 0.9), (r, h), (r * 1.08, h), (r * 1.08, h + 0.5), (r * 0.85, h + 0.5), (r * 0.85, h - 1.0), (0, h - 1.0)], segs=24, name='Stack')
    for z in (h * 0.4, h * 0.7):
        lathe(P, 'Metal', V(p) + d * z, d, [(r, 0), (r + 0.07, 0.02), (r + 0.07, 0.2), (r, 0.22)], segs=24, name='StackBand')


def ciws(p):
    p = V(p)
    lathe(P, 'Dark', p, (0, 0, 1), [(0, 0), (0.9, 0), (0.9, 0.4), (0.6, 0.6), (0, 0.6)], segs=16, name='CiwsBase')
    lathe(P, 'Secondary', p + Vector((0, 0, 0.6)), (0, 0, 1), [(0, 0), (0.55, 0), (0.6, 1.2), (0.45, 2.1), (0, 2.3)], segs=16, name='CiwsDome')
    lathe(P, 'Metal', p + Vector((0, 0.3, 1.2)), (0, 1, 0.15), [(0, 0), (0.16, 0), (0.14, 1.8), (0, 1.8)], segs=8, name='CiwsGun')


def foot(c, L=14.0, W=9.0, H=3.2, yaw=0.0, pads=3, side=1):
    """
    Ground pressure decides this part. One foot carries the whole machine during a step, so the
    sole is ~100 m2, split into separately sprung steel pads so it sits flat on uneven ground.
    c = ankle axis centre. Sole bottom is exactly z = 0.
    """
    c = V(c)
    M = Mx((c.x, c.y, 0), (0, 0, yaw))
    w, l = W / 2, L / 2
    def fs(y, kw, top):
        return [(x, y, z) for x, z in sym([(0, top), (w * kw * 0.62, top), (w * kw, top - 1.0), (w * kw, 0.75), (0, 0.75)])]
    shell(P, 'Secondary', [fs(-l * 0.72, 0.7, H * 0.72), fs(-l * 0.45, 0.95, H), fs(l * 0.25, 1.0, H), fs(l * 0.55, 0.9, H * 0.7)], M, bevel=0.14, name='FootBody')
    shell(P, 'Primary', [fs(-l * 0.3, 0.6, H + 0.9), fs(l * 0.15, 0.62, H + 0.8), fs(l * 0.42, 0.5, H * 0.85)], M, bevel=0.12, name='Instep')
    # ankle: trunnion drum between two cheeks
    joint(M @ Vector((0, 0, c.z)), M.to_3x3() @ Vector((1, 0, 0)), 2.1, W * 0.5)
    for s_ in (-1, 1):
        shell(P, 'Dark', [[(s_ * W * 0.29 + x, y, z) for y, z in [(-2.0, H * 0.6), (2.0, H * 0.6), (1.7, c.z + 0.9), (0, c.z + 1.7), (-1.7, c.z + 0.9)]] for x in (-0.5, 0.5)], M, bevel=0.1, name='AnkleCheek')
    # toe pads at the front, heel pad at the back: each a steel shoe on its own pivot
    xs = [(i - (pads - 1) / 2) * (W / pads) for i in range(pads)]
    for x in xs:
        pw = W / pads * 0.44
        def ts(y, kw, top):
            return [(x + xx, y, z) for xx, z in sym([(0, top), (pw * kw * 0.6, top), (pw * kw, top - 0.4), (pw * kw, 0.0), (0, 0.0)])]
        shell(P, 'Secondary', [ts(l * 0.42, 1.0, 1.9), ts(l * 0.8, 0.95, 1.5), ts(l * 1.0, 0.7, 0.8)], M, bevel=0.1, name='ToeShoe')
        lathe(P, 'Dark', M @ Vector((x, l * 0.47, 1.25)), M.to_3x3() @ Vector((1, 0, 0)), [(0, -pw), (0.55, -pw), (0.55, pw), (0, pw)], segs=16, name='ToePivot')
    def hs(y, kw, top):
        return [(xx, y, z) for xx, z in sym([(0, top), (w * kw * 0.6, top), (w * kw, top - 0.4), (w * kw, 0.0), (0, 0.0)])]
    shell(P, 'Secondary', [hs(-l * 1.0, 0.5, 1.2), hs(-l * 0.8, 0.72, 1.7), hs(-l * 0.6, 0.76, 1.7)], M, bevel=0.1, name='HeelShoe')
    # main sole plate under the body
    shell(P, 'Dark', [hs(-l * 0.58, 0.96, 0.8), hs(l * 0.4, 1.0, 0.8)], M, bevel=0.06, name='Sole')
    # crew scale: a door in the heel, a ladder up the side, rail round the instep, flood lights
    door(M @ Vector((side * W * 0.36, -l * 0.5, 0.8)), M.to_3x3() @ Vector((side, 0, 0)))   # side keeps left and right feet mirrored
    for s_ in (-1, 1):
        flood(M @ Vector((s_ * w * 0.5, l * 0.5, H * 0.75)), M.to_3x3() @ Vector((0, 1, -0.5)))


def building(c, storeys=5, w=14.0, d=10.0):
    """A plain 5-storey block (15 m) to judge the size against."""
    h = storeys * 3.0
    blockc('Scale', 'Metal', (w, d, h), Mx((c[0], c[1], h / 2)), ch=0.0, bevel=0.02, name='Building')
    for f in range(storeys):
        for i in range(int(w / 2.0)):
            x = c[0] - w / 2 + 1.0 + i * 2.0
            for sy in (-1, 1):
                armour('Scale', 'Black', boxpts((1.1, 0.06, 1.4)), Mx((x, c[1] + sy * d / 2, f * 3.0 + 1.7)), bevel=0, seams=False, groove=None, name='Window')
    blockc('Scale', 'Dark', (w + 0.4, d + 0.4, 0.3), Mx((c[0], c[1], h + 0.15)), bevel=0.02, name='Roof')


ARM = ('FootBody', 'Instep', 'ToeShoe', 'HeelShoe', 'Thigh', 'Shin', 'Knee', 'Hull', 'Citadel', 'Tower', 'GunHouse', 'Skirt', 'Glacis', 'Deck', 'Tail', 'Pod', 'Bow')

# =====================================================================================
if CON == 'A':
    HIPZ, HX = 23.0, 8.0
    for s in (-1, 1):
        hip, knee, ank = Vector((s * HX, 0, HIPZ)), Vector((s * (HX + 0.6), 1.6, 12.6)), Vector((s * (HX + 1.0), 0, 3.4))
        joint(hip, (1, 0, 0), 4.0, 6.4)
        limb('Dark', hip, knee, [(0.1, hx(2.2, 2.4, 0.6)), (0.95, hx(2.0, 2.2, 0.6))], name='ThighFrame')
        limb('Primary', hip, knee, [(0.2, hk(3.3, 3.0, -0.5)), (0.5, hk(3.6, 3.6, -0.8)), (0.86, hk(3.0, 3.0, -0.4))], name='Thigh')
        limb('Secondary', hip, knee, [(0.3, [(0, -1.2), (3.2, -1.2), (3.4, -2.6), (2.2, -3.6), (0, -3.8)]), (0.7, [(0, -1.2), (3.0, -1.2), (3.2, -2.4), (2.0, -3.2), (0, -3.4)])], name='ThighRear')
        joint(knee, (1, 0, 0), 3.1, 6.0)
        shell(P, 'Primary', [[(knee.x + x, knee.y + y, knee.z + z) for x, y in sym([(0, 4.6), (1.6, 4.3), (2.7, 3.0), (2.7, 1.6), (0, 1.6)])] for z in (2.8, -2.6)], bevel=0.14, name='KneeGuard')
        limb('Dark', knee, ank, [(0.08, hx(2.0, 2.2, 0.6)), (0.95, hx(1.8, 2.0, 0.5))], name='ShinFrame')
        limb('Primary', knee, ank, [(0.3, hk(3.1, 3.4, -0.6)), (0.6, hk(3.4, 3.8, -0.9)), (0.93, hk(2.7, 3.0, -0.5))], name='Shin')
        limb('Secondary', knee, ank, [(0.42, [(0, -1.2), (3.0, -1.2), (3.2, -2.6), (2.0, -3.6), (0, -3.8)]), (0.88, [(0, -1.2), (2.6, -1.2), (2.8, -2.2), (1.8, -3.0), (0, -3.2)])], name='ShinRear')
        foot(ank, L=15.0, W=9.5, H=3.4, yaw=-s * 5)
        # crew access up the outside of the leg
        catwalk((s * (HX + 4.4), -2.5, 13.2), (s * (HX + 4.4), 2.5, 13.2), (s, 0, 0))
        door((s * (HX + 3.25), 0, 13.3), (s, 0, 0))
        # hip skirt armour hanging from the hull
        plate(P, 'Secondary', [(-4.5, 3.0), (4.5, 3.0), (4.2, -3.0), (1.0, -5.0), (-3.8, -3.6)], 0.5, Mx((s * (HX + 3.9), 0.2, HIPZ + 1.0), (-3, 0, s * 90 + s * 4)), bevel=0.1, name='Skirt')
    # hull (pelvis): the machinery deck. Heaviest part, kept low.
    hullp = sym([(0, 7.2), (6.0, 7.2), (11.2, 4.2), (11.2, -5.0), (7.5, -7.0), (0, -7.0)])
    shell(P, 'Secondary', [zring(20.2, hullp, k=0.82), zring(22.2, hullp), zring(26.6, hullp), zring(27.8, hullp, k=0.9)], bevel=0.16, name='Hull')
    shell(P, 'Primary', [[(x, y, 27.2) for x, y in sym([(0, 9.4), (3.6, 8.6), (6.2, 7.0), (6.2, 6.6), (0, 6.6)])], [(x * 0.45, y * 0.96, 17.6) for x, y in sym([(0, 9.0), (3.6, 8.4), (6.2, 7.0), (6.2, 6.6), (0, 6.6)])]], bevel=0.14, name='Glacis')
    for s in (-1, 1):
        vents((s * 11.25, -1.0, 24.6), (s, 0, 0), 6.0, 2.4)
        catwalk((s * 11.2, -4.6, 22.4), (s * 11.2, 3.8, 22.4), (s, 0, 0))
        door((s * 11.22, 2.4, 22.5), (s, 0, 0))
        stairs((s * 11.2, -4.4, 22.5), (s * 11.2, -1.6, 27.9), (s, 0, 0))
    vents((0, -7.05, 24.4), (0, -1, 0), 9.0, 3.0, rows=10)
    # slewing ring: the whole upper works turn on it
    lathe(P, 'Dark', (0, 0, 27.8), (0, 0, 1), [(0, 0), (7.2, 0), (7.2, 0.5), (6.6, 0.9), (6.6, 1.5), (0, 1.5)], segs=64, name='Ring')
    lathe(P, 'Metal', (0, 0, 28.5), (0, 0, 1), [(6.6, 0), (6.85, 0.05), (6.85, 0.5), (6.6, 0.55)], segs=64, name='RingGear')
    # citadel: armoured box with sloped faces, like a battleship's conning citadel
    cit = sym([(0, 6.6), (6.4, 6.6), (10.0, 3.6), (10.0, -4.2), (7.0, -6.2), (0, -6.2)])
    shell(P, 'Primary', [zring(29.3, cit, k=0.8), zring(31.4, cit), zring(37.6, cit, k=1.04), zring(40.6, cit, k=0.86, cy=-0.3)], bevel=0.18, name='Citadel')
    windows((0, 6.72, 36.2), (0, 1, 0), 10.0, h=0.8)
    catwalk((-6.0, 6.75, 34.2), (6.0, 6.75, 34.2), (0, 1, 0))
    door((2.0, 6.75, 34.3), (0, 1, 0))
    for s in (-1, 1):
        vents((s * 10.2, -1.0, 33.2), (s, 0, 0), 5.0, 2.2)
        flood((s * 6.5, 6.4, 39.4), (s * 0.3, 1, -0.6))
        # shoulder barbettes: the guns are the arms
        bx('Dark', (5.0, 7.0, 3.0), (s * 11.6, -0.4, 37.0), ch=0.6, name='Sponson')
        turret((s * 14.2, -0.4, 39.4), yaw=-s * 0, k=0.92, guns=2, L=14.0, elev=6)
        stack((s * 4.6, -5.6, 40.0), h=6.5, r=1.2)
        ciws((s * 7.4, 3.2, 40.3))
    # bridge tower and mast
    tw = sym([(0, 3.4), (2.4, 3.4), (3.6, 2.0), (3.6, -2.6), (2.2, -3.4), (0, -3.4)])
    shell(P, 'Secondary', [zring(40.3, tw), zring(44.2, tw, k=0.96), zring(46.6, tw, k=0.78, cy=-0.2)], Mx((0, 0.6, 0)), bevel=0.14, name='Tower')
    windows((0, 4.05, 43.4), (0, 1, 0), 4.4, h=0.75)
    for s in (-1, 1):
        windows((s * 3.55, 0.4, 43.4), (s, 0, 0), 3.4, h=0.75)
    catwalk((-2.6, 4.02, 41.9), (2.6, 4.02, 41.9), (0, 1, 0), w=1.0)
    mast((0, -0.6, 46.4), h=3.4)
    R.extra['top'] = 50.0

elif CON == 'B':
    DZ = 22.0   # hull underside
    hullp = sym([(0, 17.0), (5.0, 16.0), (10.5, 10.5), (11.5, 0), (10.5, -11.0), (6.0, -15.0), (0, -15.0)])
    shell(P, 'Secondary', [zring(DZ, hullp, k=0.8), zring(DZ + 2.2, hullp), zring(DZ + 6.4, hullp), zring(DZ + 7.6, hullp, k=0.93)], bevel=0.18, name='Hull')
    for sx in (-1, 1):
        for sy in (-1, 1):
            hip = Vector((sx * 10.6, sy * 9.5, DZ + 3.4))
            knee = Vector((sx * 17.0, sy * 14.5, DZ - 5.0))
            ank = Vector((sx * 18.2, sy * 15.6, 3.4))
            out = Vector((sx * 0.8, sy * 0.6, 0)).normalized()
            joint(hip, (0, 0, 1), 4.2, 5.4)                                  # leg swings on a vertical slewing ring
            joint(hip + out * 4.6, out.cross(Vector((0, 0, 1))), 3.2, 5.0)   # then lifts on a trunnion
            limb('Dark', hip + out * 4.6, knee, [(0.05, hx(1.9, 2.1, 0.5)), (0.95, hx(1.8, 2.0, 0.5))], front=out, name='ThighFrame')
            limb('Primary', hip + out * 4.6, knee, [(0.2, hk(2.9, 2.9, -0.6)), (0.55, hk(3.2, 3.3, -0.9)), (0.88, hk(2.7, 2.8, -0.5))], front=out, name='Thigh')
            joint(knee, out.cross(Vector((0, 0, 1))), 3.0, 5.6)
            limb('Dark', knee, ank, [(0.06, hx(1.9, 2.1, 0.5)), (0.96, hx(1.7, 1.9, 0.5))], front=out, name='ShinFrame')
            limb('Primary', knee, ank, [(0.22, hk(3.0, 3.2, -0.6)), (0.6, hk(3.3, 3.6, -1.0)), (0.94, hk(2.6, 2.9, -0.6))], front=out, name='Shin')
            limb('Secondary', knee, ank, [(0.3, [(0, -1.2), (2.9, -1.2), (3.1, -2.4), (2.0, -3.3), (0, -3.5)]), (0.9, [(0, -1.2), (2.5, -1.2), (2.7, -2.1), (1.7, -2.8), (0, -3.0)])], front=out, name='ShinRear')
            foot(ank, L=11.5, W=9.0, H=3.2, yaw=-math.degrees(math.atan2(out.x, out.y)), pads=3)
            door(knee + out * 3.0 + Vector((0, 0, 0.6)), out)
    for s in (-1, 1):
        vents((s * 11.55, 0, DZ + 4.4), (s, 0, 0), 8.0, 2.6)
        catwalk((s * 11.5, -6.0, DZ + 2.4), (s * 11.5, 6.0, DZ + 2.4), (s, 0, 0))
        door((s * 11.52, 4.0, DZ + 2.5), (s, 0, 0))
        stack((s * 5.2, -11.0, DZ + 7.4), h=8.0, r=1.3)
        ciws((s * 8.0, 9.0, DZ + 7.6))
        ciws((s * 8.6, -8.0, DZ + 7.6))
    # main battery: triple turret forward on a raised barbette, twin aft
    bx('Dark', (9.0, 9.0, 2.4), (0, 8.0, DZ + 8.6), ch=1.6, name='BarbetteDeck')
    turret((0, 8.0, DZ + 11.4), k=1.15, guns=3, L=15.0, elev=5)
    turret((0, -10.5, DZ + 9.2), yaw=180, k=0.8, guns=2, L=12.0, elev=10)
    # command tower amidships
    tw = sym([(0, 4.0), (3.0, 4.0), (4.6, 2.2), (4.6, -3.0), (3.0, -4.2), (0, -4.2)])
    shell(P, 'Primary', [zring(DZ + 7.4, tw, k=1.15), zring(DZ + 13.0, tw), zring(DZ + 19.0, tw, k=0.86), zring(DZ + 21.6, tw, k=0.66, cy=-0.3)], Mx((0, -1.6, 0)), bevel=0.16, name='Tower')
    windows((0, 1.9, DZ + 17.6), (0, 1, 0), 5.2, h=0.8)
    windows((0, 2.25, DZ + 14.6), (0, 1, 0), 5.6, h=0.7)
    for s in (-1, 1):
        windows((s * 4.2, -1.6, DZ + 17.6), (s, 0, 0), 4.2, h=0.8)
        flood((s * 3.6, 1.8, DZ + 19.6), (s * 0.3, 1, -0.7))
    catwalk((-3.4, 2.3, DZ + 16.0), (3.4, 2.3, DZ + 16.0), (0, 1, 0), w=1.0)
    mast((0, -2.4, DZ + 21.4), h=7.0)
    # missile cells aft of the tower
    bx('Dark', (7.0, 4.6, 1.4), (0, -5.6, DZ + 8.2), ch=0.3, name='CellBlock')
    for i in range(4):
        for j in range(2):
            armour(P, 'Secondary', boxpts((1.3, 1.6, 0.16), ch=0.1), Mx((-2.4 + i * 1.6, -6.5 + j * 1.9, DZ + 8.95)), bevel=0.02, seams=False, groove=None, name='CellHatch')
    rail(P, [(x, y, DZ + 7.6) for x, y in [(-6, 15.5), (-10.4, 10.5), (-11.3, 0), (-10.4, -10.8)]], (0, 0, 1), d=1.1, r=0.03)
    rail(P, [(x, y, DZ + 7.6) for x, y in [(6, 15.5), (10.4, 10.5), (11.3, 0), (10.4, -10.8)]], (0, 0, 1), d=1.1, r=0.03)
    R.extra['top'] = 50.0

else:
    HIPZ, HX = 25.0, 7.5
    for s in (-1, 1):
        hip = Vector((s * HX, 0, HIPZ)); knee = Vector((s * (HX + 0.8), -7.5, 16.5)); hock = Vector((s * (HX + 1.2), 3.5, 8.6)); ank = Vector((s * (HX + 1.4), 0.5, 3.4))
        joint(hip, (1, 0, 0), 4.2, 6.0)
        limb('Dark', hip, knee, [(0.08, hx(2.0, 2.4, 0.6)), (0.95, hx(1.8, 2.0, 0.5))], front=(0, 0.7, 0.7), name='ThighFrame')
        limb('Primary', hip, knee, [(0.15, hk(3.2, 3.4, -0.6)), (0.5, hk(3.6, 4.2, -1.0)), (0.9, hk(2.8, 3.0, -0.5))], front=(0, 0.7, 0.7), name='Thigh')
        joint(knee, (1, 0, 0), 3.0, 5.6)
        limb('Dark', knee, hock, [(0.06, hx(1.8, 2.0, 0.5)), (0.95, hx(1.6, 1.8, 0.5))], front=(0, 0.6, 0.8), name='ShinFrame')
        limb('Primary', knee, hock, [(0.2, hk(2.8, 2.8, -0.5)), (0.6, hk(3.0, 3.2, -0.8)), (0.9, hk(2.4, 2.6, -0.5))], front=(0, 0.6, 0.8), name='Shin')
        joint(hock, (1, 0, 0), 2.6, 5.2)
        limb('Dark', hock, ank, [(0.05, hx(1.7, 1.9, 0.5)), (0.95, hx(1.6, 1.8, 0.5))], name='CannonFrame')
        limb('Secondary', hock, ank, [(0.2, hk(2.5, 2.6, -0.4)), (0.9, hk(2.3, 2.4, -0.4))], name='ShinLower')
        foot(ank, L=16.0, W=9.0, H=3.2, yaw=-s * 6, pads=3)
        door((s * (HX + 4.25), 0, HIPZ - 0.6), (s, 0, 0))
        catwalk((s * (HX + 4.2), -3.0, HIPZ - 0.7), (s * (HX + 4.2), 3.0, HIPZ - 0.7), (s, 0, 0))
    # long hull balanced over the hips: bow forward, power plant in the tail
    def hs(y, w, zt, zb, keel=1.2):
        return [(x, y, z) for x, z in sym([(0, zt), (w * 0.6, zt), (w, zt - 1.6), (w, zb + 2.0), (w * 0.5, zb), (0, zb - keel)])]
    shell(P, 'Primary', [hs(-13.0, 4.6, 33.0, 26.0, 0.4), hs(-6.0, 6.6, 35.0, 23.6), hs(4.0, 7.0, 35.6, 23.0), hs(13.0, 5.8, 34.6, 24.6), hs(20.0, 3.6, 32.6, 27.0, 0.5)], bevel=0.2, name='Hull')
    shell(P, 'Secondary', [hs(-26.0, 2.2, 31.0, 28.4, 0.2), hs(-19.0, 3.6, 32.6, 26.8, 0.3), hs(-12.6, 4.5, 33.0, 26.2, 0.4)], bevel=0.16, name='Tail')
    shell(P, 'Secondary', [hs(19.6, 3.5, 32.4, 27.2, 0.5), hs(24.0, 2.6, 31.4, 28.0, 0.4), hs(27.0, 1.5, 30.4, 28.8, 0.2)], bevel=0.14, name='Bow')
    lathe(P, 'Dark', (0, 26.6, 29.6), (0, 1, 0), [(0, 0), (1.3, 0), (1.3, 0.5), (0.9, 1.2), (0, 1.5)], segs=20, name='BowSensor')
    lathe(P, 'Dark', (0, -25.6, 29.7), (0, -1, 0), [(0, 0), (1.9, 0), (1.9, 0.5), (1.5, 0.9), (0, 0.9)], segs=20, name='TailCap')
    for s in (-1, 1):
        windows((s * 3.05, 22.0, 30.6), (s, 0.25, 0), 3.2, h=0.6)
        vents((s * 4.15, -17.0, 30.2), (s, -0.1, 0), 6.0, 2.4)
        vents((s * 7.05, -2.0, 30.0), (s, 0, 0), 6.0, 2.2)
        catwalk((s * 7.0, 2.0, 27.4), (s * 6.6, 11.0, 27.4), (s, 0.05, 0))
        door((s * 6.95, 6.0, 27.5), (s, 0, 0))
        stack((s * 2.4, -15.0, 32.2), h=6.0, r=1.1, lean=(0, -0.45, 1))
        ciws((s * 3.6, 12.0, 35.0))
        turret((s * 8.6, 2.0, 33.4), k=0.6, guns=2, L=12.0, elev=4)
        bx('Dark', (3.4, 5.0, 2.2), (s * 7.2, 2.0, 31.4), ch=0.5, name='Sponson')
    # spinal gun: one very long barrel in a cradle on top of the hull
    bx('Secondary', (5.0, 16.0, 3.0), (0, 0.0, 36.6), ch=0.9, taper=(0.8, 0.94), name='Pod')
    lathe(P, 'Dark', (0, 7.0, 37.0), (0, 1, 0.03), [(0, 0), (1.5, 0), (1.5, 2.0), (1.1, 3.0), (0, 3.0)], segs=24, name='Mantlet')
    lathe(P, 'Metal', (0, 9.0, 37.06), (0, 1, 0.03), [(0, 0), (0.85, 0), (0.75, 14.0), (0.6, 27.0), (0.72, 27.1), (0.72, 29.0), (0.4, 29.0), (0, 28.6)], segs=24, name='Barrel')
    for y in (15.0, 22.0, 29.0):
        lathe(P, 'Dark', (0, y, 37.06 + (y - 9) * 0.03), (0, 1, 0.03), [(0.8, 0), (1.0, 0.05), (1.0, 0.7), (0.8, 0.75)], segs=24, name='BarrelBand')
    tw = sym([(0, 2.6), (1.9, 2.6), (2.8, 1.4), (2.8, -2.0), (1.6, -2.8), (0, -2.8)])
    shell(P, 'Secondary', [zring(37.9, tw), zring(41.4, tw, k=0.92), zring(43.2, tw, k=0.7)], Mx((0, -6.0, 0)), bevel=0.12, name='Tower')
    windows((0, -3.5, 40.6), (0, 1, 0), 3.2, h=0.7)
    mast((0, -7.0, 43.0), h=7.0)
    R.extra['top'] = 50.0

dress_symmetric(ARM, seed=11, armour_kw=dict(min_area=5.0, height=(0.12, 0.2), tile=3.4, greeble=0.35, split_area=1e9), mech=False)

if os.environ.get('SCALE', '1') == '1':
    off = {'A': (-30, 6), 'B': (-52, 2), 'C': (-26, 10)}[CON]
    building(off)
