"""
50 m giant robot, concept round 2 (December 2026). Not exported to the game. Real metres.

Round 1 (giant50.py A/B/C) was rejected: legs too chunky (pillar blocks) and the stalker's
joints bent in an order no animal has. Round 2 rules:
  * legs are lean and tapered with real proportions: thick at the hip, slim at the knee,
    a calf swell, a slim ankle (human / large mammal / bird), never straight blocks;
  * joint order follows anatomy. Bird leg: thigh forward-down to the knee, shin
    back-down to the ankle, long foot bone forward-down to the toes;
  * four-legged: front legs bend like a foreleg (elbow back), hind legs like a hind leg
    (knee forward), set under the hull, not sprawled.

  CONCEPT=D  Colossus-class biped: athletic two-legged giant, narrow waist, broad chest,
             forearm guns, small head, bridge in the chest.
  CONCEPT=E  Fortress: deck hull, main turret and tower on four animal-layout legs.
  CONCEPT=F  Runner: bird-legged hull with a spinal gun and counterweight tail.
"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('CONCEPT', 'D')
exec(open(os.path.join(HERE, 'giant50.py')).read().split("ARM = (")[0])   # shared helpers (foot, turret, mast, doors, catwalks...)
R = Rig('Giant' + CON, 26.0)
ARM = ('FootBody', 'Instep', 'ToeShoe', 'HeelShoe', 'Thigh', 'Shin', 'Meta', 'Hull', 'Chest', 'Pelvis', 'Tower', 'GunHouse', 'Tail', 'Bow', 'Pod', 'Arm', 'Pauldron', 'Head', 'Back')


def seg(a, b, wa, wb, da, db, swell=1.0, at=0.35, front=(0, 1, 0), name='Thigh', rear=(0.26, 0.74), mat='Primary'):
    """
    One lean leg segment a->b: a slim dark structural bone, a shaped front armour shell that
    swells like a muscle (widest at `at`) and tapers into the joints, and a separate rear plate
    that stops well short of both joints so nothing sits on the bending side.
    wa, wb = half widths at a and b; da, db = half depths.
    """
    def w(t):
        base = wa + (wb - wa) * t
        k = 1 + (swell - 1) * math.exp(-((t - at) / 0.26) ** 2)
        return base * k
    def d(t):
        base = da + (db - da) * t
        k = 1 + (swell - 1) * math.exp(-((t - at) / 0.26) ** 2)
        return base * k
    limb('Dark', a, b, [(0.02, hx(wa * 0.55, da * 0.55, wa * 0.16)), (0.98, hx(wb * 0.6, db * 0.6, wb * 0.18))], front=front, name=name + 'Bone')
    secs = []
    for t in (0.1, 0.24, 0.42, 0.62, 0.8, 0.9):
        ww, dd = w(t), d(t)
        secs.append((t, [(0, dd * 1.18), (ww * 0.5, dd * 1.0), (ww, dd * 0.45), (ww, -dd * 0.18), (ww * 0.8, -dd * 0.32), (0, -dd * 0.32)]))
    limb(mat, a, b, secs, front=front, bevel=0.1, name=name)
    secs = []
    for t in (rear[0], (rear[0] + rear[1]) / 2, rear[1]):
        ww, dd = w(t) * 0.9, d(t)
        secs.append((t, [(0, -dd * 0.36), (ww, -dd * 0.36), (ww, -dd * 0.7), (ww * 0.55, -dd * 1.0), (0, -dd * 1.06)]))
    limb('Secondary', a, b, secs, front=front, bevel=0.08, name=name + 'Rear')


def kneecap(c, r, w, fwd=(0, 1, 0), sx=1.0):
    """A small shaped guard on the front of a joint only."""
    c = V(c); f = V(fwd).normalized()
    M = face_matrix(c, f)
    out = sym([(0, r * 1.0), (w * 0.34, r * 0.92), (w * 0.5, r * 0.3), (w * 0.4, -r * 0.8), (0, -r * 1.05)])
    shell(P, 'Primary', [[(x, r * 0.55, z) for x, z in out], [(x * 0.8, r * 1.22, z * 0.8) for x, z in out]], M, bevel=0.08, name='KneeCap')


if CON == 'D':
    # ---------------- legs: 52 % of the height, human proportions ----------------
    for s in (-1, 1):
        hip, knee, ank = Vector((s * 5.0, 0, 26.0)), Vector((s * 5.4, 1.3, 14.6)), Vector((s * 5.8, -0.5, 3.1))
        joint(hip, (1, 0, 0), 2.7, 4.2)
        seg(hip, knee, 2.9, 1.6, 3.1, 1.75, swell=1.14, at=0.3, name='Thigh')
        joint(knee, (1, 0, 0), 1.75, 3.5)
        kneecap(knee, 1.75, 3.2)
        seg(knee, ank, 1.7, 1.05, 1.9, 1.2, swell=1.28, at=0.3, name='Shin')
        foot(ank, L=11.0, W=6.0, H=2.5, yaw=-s * 6, pads=2)
        door((s * 8.05, -0.2, 26.1), (s, 0, 0))
    # ---------------- pelvis: compact machinery block, hips tucked under ----------------
    pv = sym([(0, 3.6), (3.0, 3.6), (7.2, 1.8), (7.2, -2.2), (4.0, -3.6), (0, -3.6)])
    shell(P, 'Secondary', [zring(23.6, pv, k=0.5), zring(25.6, pv, k=0.92), zring(28.6, pv), zring(30.0, pv, k=0.8)], bevel=0.14, name='Pelvis')
    shell(P, 'Primary', [[(x, y, 29.6) for x, y in sym([(0, 4.9), (1.6, 4.5), (2.6, 3.7), (2.6, 3.4), (0, 3.4)])], [(x * 0.4, y * 0.94, 21.8) for x, y in sym([(0, 4.7), (1.6, 4.4), (2.6, 3.7), (2.6, 3.4), (0, 3.4)])]], bevel=0.1, name='Hull')
    for s in (-1, 1):
        catwalk((s * 7.2, -1.8, 28.0), (s * 7.2, 1.6, 28.0), (s, 0, 0), w=1.0)
        plate(P, 'Secondary', [(-2.6, 2.0), (2.6, 2.0), (2.4, -2.4), (0.4, -4.4), (-2.2, -3.0)], 0.35, Mx((s * 7.9, 0.2, 27.6), (-3, 0, s * 90 + s * 5)), bevel=0.08, name='Skirt')
    # ---------------- waist: narrow slewing ring ----------------
    lathe(P, 'Dark', (0, 0, 30.0), (0, 0, 1), [(0, 0), (3.9, 0), (3.9, 0.5), (3.5, 0.8), (3.5, 2.2), (0, 2.2)], segs=48, name='Ring')
    lathe(P, 'Metal', (0, 0, 30.9), (0, 0, 1), [(3.5, 0), (3.7, 0.05), (3.7, 0.5), (3.5, 0.55)], segs=48, name='RingGear')
    # ---------------- chest: V shape, prow front, bridge windows ----------------
    def cs(z, w, yf, yb, keel):
        return [(x, y, z) for x, y in sym([(0, yf + keel), (w * 0.45, yf), (w, yf - 2.2), (w, yb + 1.4), (w * 0.6, yb), (0, yb)])]
    shell(P, 'Primary', [cs(32.0, 4.6, 3.4, -3.4, 0.6), cs(35.0, 6.6, 4.4, -4.0, 1.2), cs(39.6, 9.4, 5.2, -4.6, 1.6), cs(42.2, 9.0, 4.2, -4.4, 0.9), cs(43.2, 6.0, 3.0, -3.8, 0.5)], bevel=0.16, name='Chest')
    windows((0, 6.35, 40.6), (0, 1, 0.25), 5.0, h=0.7)
    for s in (-1, 1):
        vents((s * 7.75, 0.2, 36.6), (s, 0.1, -0.25), 3.6, 2.0)
        flood((s * 5.0, 5.2, 42.4), (s * 0.3, 1, -0.7))
        stack((s * 3.4, -4.4, 42.4), h=4.6, r=0.9, lean=(0, -0.35, 1))
        ciws((s * 6.2, 0.6, 43.1))
        # shoulders, arms with forearm guns
        sh, el, wr = Vector((s * 11.6, 0, 40.4)), Vector((s * 12.8, -0.6, 32.6)), Vector((s * 13.0, 4.6, 27.0))
        joint(sh, (1, 0, 0), 2.3, 3.4)
        shell(P, 'Primary', [[(sh.x + s * x, y, sh.z + z) for y, z in [(3.2, 1.6), (1.6, 3.2), (-2.4, 3.0), (-3.4, 1.0), (-3.0, -1.2), (3.0, -1.0)]] for x in (-1.2, 2.6)], bevel=0.12, name='Pauldron')
        seg(sh, el, 1.7, 1.25, 1.8, 1.35, swell=1.1, name='Arm', rear=(0.3, 0.7))
        joint(el, (1, 0, 0), 1.45, 2.9)
        M, L = frame(el, wr)
        shell(P, 'Primary', [zring(t * L, sym([(0, d_), (w_ * 0.6, d_), (w_, d_ * 0.4), (w_, -d_ * 0.6), (w_ * 0.5, -d_), (0, -d_)])) for t, w_, d_ in ((0.12, 1.5, 1.6), (0.5, 1.9, 2.0), (0.96, 1.7, 1.8))], M, bevel=0.1, name='Arm')
        d = (wr - el).normalized()
        for o in (-0.75, 0.75):
            b0 = wr + Vector((o, 0, 0)) - d * 0.5
            lathe(P, 'Dark', b0, d, [(0, 0), (0.62, 0), (0.62, 1.4), (0.45, 1.9), (0, 1.9)], segs=16, name='Mantlet')
            lathe(P, 'Metal', b0, d, [(0, 1.0), (0.36, 1.0), (0.3, 7.0), (0.36, 7.05), (0.36, 7.8), (0.18, 7.8), (0, 7.6)], segs=16, name='Barrel')
    # back: power pack
    shell(P, 'Secondary', [[(x, y, z) for x, z in sym([(0, 42.4), (3.8, 42.0), (4.4, 39.0), (3.6, 34.6), (0, 34.2)])] for y in (-4.2, -6.6)], bevel=0.12, name='Back')
    vents((0, -6.65, 38.4), (0, -1, 0), 5.0, 3.0, rows=9)
    # head: small, armoured, sensor visor
    hd = sym([(0, 2.5), (1.5, 2.3), (2.1, 1.0), (2.1, -1.4), (1.2, -2.2), (0, -2.2)])
    shell(P, 'Secondary', [zring(43.0, hd, k=0.8), zring(44.6, hd), zring(46.2, hd, k=0.92), zring(47.2, hd, k=0.6, cy=-0.3)], bevel=0.1, name='Head')
    windows((0, 2.42, 45.5), (0, 1, 0.1), 2.6, h=0.5)
    mast((0, -1.0, 47.0), h=3.0)

elif CON == 'E':
    DZ = 23.0
    hullp = sym([(0, 19.0), (3.6, 17.5), (8.6, 11.0), (9.4, 0), (8.6, -11.5), (5.0, -16.0), (0, -16.0)])
    shell(P, 'Secondary', [zring(DZ, hullp, k=0.62), zring(DZ + 2.4, hullp, k=0.96), zring(DZ + 5.4, hullp), zring(DZ + 6.4, hullp, k=0.94)], bevel=0.16, name='Hull')
    for s in (-1, 1):
        # foreleg: shoulder -> elbow (slightly back) -> ankle (forward again), like a horse or elephant foreleg
        sh, el, an = Vector((s * 8.6, 11.0, DZ + 1.6)), Vector((s * 9.4, 9.4, 13.4)), Vector((s * 9.9, 11.4, 3.0))
        joint(sh, (1, 0, 0), 2.7, 4.2)
        seg(sh, el, 2.3, 1.5, 2.6, 1.7, swell=1.12, name='Thigh')
        joint(el, (1, 0, 0), 1.75, 3.5); kneecap(el, 1.75, 3.2)
        seg(el, an, 1.5, 1.0, 1.7, 1.15, swell=1.15, name='Shin')
        foot(an, L=9.0, W=5.8, H=2.4, yaw=-s * 8, pads=2)
        # hind leg: hip -> knee (forward) -> ankle (back): bigger thigh, it is the driving leg
        hp, kn, ak = Vector((s * 8.6, -11.0, DZ + 1.6)), Vector((s * 9.4, -8.2, 13.6)), Vector((s * 9.9, -11.6, 3.0))
        joint(hp, (1, 0, 0), 3.0, 4.4)
        seg(hp, kn, 2.6, 1.6, 3.0, 1.8, swell=1.15, name='Thigh')
        joint(kn, (1, 0, 0), 1.85, 3.6); kneecap(kn, 1.85, 3.3)
        seg(kn, ak, 1.6, 1.0, 1.8, 1.15, swell=1.2, name='Shin')
        foot(ak, L=9.5, W=5.8, H=2.4, yaw=-s * 8, pads=2)
        vents((s * 9.42, 0, DZ + 3.8), (s, 0, 0), 7.0, 2.2)
        catwalk((s * 9.3, -5.5, DZ + 2.5), (s * 9.3, 5.5, DZ + 2.5), (s, 0, 0))
        door((s * 9.35, 3.6, DZ + 2.6), (s, 0, 0))
        stack((s * 3.6, -12.0, DZ + 6.2), h=7.0, r=1.15)
        ciws((s * 6.6, 10.0, DZ + 6.4)); ciws((s * 6.6, -8.4, DZ + 6.4))
    bx('Dark', (8.0, 8.0, 2.2), (0, 8.5, DZ + 7.4), ch=1.5, name='BarbetteDeck')
    turret((0, 8.5, DZ + 10.0), k=1.05, guns=3, L=15.0, elev=5)
    turret((0, -11.0, DZ + 8.0), yaw=180, k=0.72, guns=2, L=12.0, elev=10)
    tw = sym([(0, 3.4), (2.5, 3.4), (3.8, 1.8), (3.8, -2.6), (2.4, -3.6), (0, -3.6)])
    shell(P, 'Primary', [zring(DZ + 6.2, tw, k=1.15), zring(DZ + 12.0, tw), zring(DZ + 18.0, tw, k=0.84), zring(DZ + 20.4, tw, k=0.62, cy=-0.3)], Mx((0, -2.0, 0)), bevel=0.14, name='Tower')
    windows((0, 0.95, DZ + 16.6), (0, 1, 0), 4.2, h=0.8)
    windows((0, 1.3, DZ + 13.6), (0, 1, 0), 4.6, h=0.7)
    for s in (-1, 1):
        windows((s * 3.45, -2.0, DZ + 16.6), (s, 0, 0), 3.6, h=0.8)
        flood((s * 3.0, 0.9, DZ + 18.6), (s * 0.3, 1, -0.7))
    catwalk((-2.8, 1.35, DZ + 15.0), (2.8, 1.35, DZ + 15.0), (0, 1, 0), w=1.0)
    mast((0, -2.8, DZ + 20.2), h=6.6)
    bx('Dark', (6.0, 4.0, 1.2), (0, -6.4, DZ + 7.0), ch=0.3, name='CellBlock')
    for i in range(3):
        for j in range(2):
            armour(P, 'Secondary', boxpts((1.3, 1.5, 0.16), ch=0.1), Mx((-1.7 + i * 1.7, -7.2 + j * 1.7, DZ + 7.65)), bevel=0.02, seams=False, groove=None, name='CellHatch')
    for s in (-1, 1):
        rail(P, [(s * x, y, DZ + 6.4) for x, y in [(4.0, 16.6), (8.4, 10.8), (9.1, 0), (8.4, -11.2)]], (0, 0, 1), d=1.1, r=0.03)

else:
    # ---------------- bird legs: thigh forward-down, shin back-down, long foot bone forward-down ----------------
    for s in (-1, 1):
        hip = Vector((s * 6.0, -1.0, 27.0)); knee = Vector((s * 6.6, 5.6, 20.4)); ank = Vector((s * 7.0, -4.2, 11.2)); toe = Vector((s * 7.2, 0.8, 2.9))
        joint(hip, (1, 0, 0), 3.0, 4.4)
        seg(hip, knee, 2.7, 1.7, 3.3, 1.9, swell=1.15, at=0.3, front=(0, 0.75, 0.66), name='Thigh')
        joint(knee, (1, 0, 0), 1.9, 3.6); kneecap(knee, 1.9, 3.3, fwd=(0, 0.9, -0.2))
        seg(knee, ank, 1.7, 1.05, 2.0, 1.2, swell=1.2, at=0.28, front=(0, 0.72, -0.7), name='Shin')
        joint(ank, (1, 0, 0), 1.55, 3.0)
        seg(ank, toe, 1.1, 0.95, 1.25, 1.1, swell=1.05, front=(0, 0.86, 0.5), name='Meta', rear=(0.3, 0.7), mat='Secondary')
        foot(toe + Vector((0, 1.6, 0)), L=12.5, W=6.4, H=2.4, yaw=-s * 6, pads=3)
        door((s * 9.25, -1.0, 27.1), (s, 0, 0))
    def hs(y, w, zt, zb, keel=1.0):
        return [(x, y, z) for x, z in sym([(0, zt), (w * 0.6, zt), (w, zt - 1.4), (w, zb + 1.8), (w * 0.5, zb), (0, zb - keel)])]
    shell(P, 'Primary', [hs(-11.0, 4.0, 33.6, 27.6, 0.4), hs(-5.0, 5.4, 35.0, 25.6), hs(4.0, 5.8, 35.4, 25.0), hs(12.0, 4.8, 34.4, 26.4), hs(18.0, 3.2, 32.8, 28.0, 0.5)], bevel=0.18, name='Hull')
    shell(P, 'Secondary', [hs(-25.0, 1.3, 32.0, 30.4, 0.15), hs(-18.0, 2.8, 33.0, 28.6, 0.3), hs(-10.6, 3.9, 33.6, 27.8, 0.4)], bevel=0.14, name='Tail')
    shell(P, 'Secondary', [hs(17.6, 3.1, 32.6, 28.2, 0.5), hs(22.0, 2.3, 31.6, 28.8, 0.4), hs(25.0, 1.3, 30.8, 29.4, 0.2)], bevel=0.12, name='Bow')
    bx('Dark', (3.0, 0.8, 2.0), (0, 25.1, 30.05), ch=0.5, name='BowSensor')
    bx('Dark', (3.0, 0.8, 2.4), (0, -25.1, 31.15), ch=0.5, name='TailCap')
    for s in (-1, 1):
        windows((s * 2.75, 20.0, 30.6), (s, 0.22, 0), 3.0, h=0.6)
        vents((s * 3.5, -15.0, 30.8), (s, -0.1, 0), 5.0, 2.0)
        vents((s * 5.85, -3.0, 30.4), (s, 0, 0), 5.0, 2.0)
        catwalk((s * 5.8, 2.0, 28.2), (s * 5.4, 10.0, 28.2), (s, 0.05, 0))
        door((s * 5.75, 6.0, 28.3), (s, 0, 0))
        stack((s * 2.0, -14.0, 32.6), h=5.4, r=1.0, lean=(0, -0.45, 1))
        ciws((s * 3.0, 11.0, 34.9))
        bx('Dark', (3.0, 4.4, 2.0), (s * 6.0, 4.0, 32.0), ch=0.5, name='Sponson')
        turret((s * 7.2, 4.0, 33.8), k=0.52, guns=2, L=12.0, elev=4)
    bx('Secondary', (4.2, 15.0, 2.6), (0, 0.0, 36.3), ch=0.8, taper=(0.8, 0.94), name='Pod')
    lathe(P, 'Dark', (0, 6.6, 36.6), (0, 1, 0.03), [(0, 0), (1.35, 0), (1.35, 2.0), (1.0, 3.0), (0, 3.0)], segs=24, name='Mantlet')
    lathe(P, 'Metal', (0, 8.6, 36.66), (0, 1, 0.03), [(0, 0), (0.78, 0), (0.68, 13.0), (0.55, 25.0), (0.66, 25.1), (0.66, 27.0), (0.36, 27.0), (0, 26.6)], segs=24, name='Barrel')
    for y in (14.0, 21.0, 28.0):
        lathe(P, 'Dark', (0, y, 36.66 + (y - 8.6) * 0.03), (0, 1, 0.03), [(0.72, 0), (0.92, 0.05), (0.92, 0.7), (0.72, 0.75)], segs=24, name='BarrelBand')
    tw = sym([(0, 2.4), (1.7, 2.4), (2.5, 1.3), (2.5, -1.9), (1.5, -2.6), (0, -2.6)])
    shell(P, 'Secondary', [zring(37.4, tw), zring(40.8, tw, k=0.92), zring(42.6, tw, k=0.7)], Mx((0, -6.0, 0)), bevel=0.12, name='Tower')
    windows((0, -3.72, 40.0), (0, 1, 0), 2.8, h=0.7)
    mast((0, -7.0, 42.4), h=7.4)

dress_symmetric(ARM, seed=17, armour_kw=dict(min_area=5.0, height=(0.1, 0.16), tile=3.0, greeble=0.35, split_area=1e9), mech=False)
if os.environ.get('SCALE', '1') == '1':
    building({'D': (-26, 4), 'E': (-34, 2), 'F': (-26, 12)}[CON])
