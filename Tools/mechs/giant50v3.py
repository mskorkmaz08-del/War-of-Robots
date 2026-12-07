"""
50 m six-legged fortress (December 2026). Not exported to the game. Real metres.

Mustafa's direction after two rejected concept rounds: the fortress idea is right, it shall
have SIX legs and a body made for them; legs neither thin nor thick and a lot more
detailed; no animal look, no humanoid arms.

Layout: a long armoured hull like a warship's citadel. Three leg stations per side, each a
sponson with a vertical slewing ring (the leg swings fore and aft on it). Each leg has three
segments: an upper arm rising out to a high knee, a long shank coming down and out to the
ankle, and a short near-vertical lower leg onto a wide sprung foot. Walks three legs at a
time (front and rear of one side with the middle of the other), so it always stands on a tripod.
"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('CONCEPT', 'H')
exec(open(os.path.join(HERE, 'giant50.py')).read().split("ARM = (")[0])   # shared helpers (foot, turret, mast, doors, catwalks...)
R = Rig('GiantHex', 25.0)
ARM = ('FootBody', 'Instep', 'ToeShoe', 'HeelShoe', 'Upper', 'Shank', 'Lower', 'Hull', 'Tower', 'GunHouse', 'Sponson', 'Citadel', 'Deckhouse', 'Coxa')
Z = Vector((0, 0, 1))


def seg(a, b, wa, wb, da, db, swell=1.0, at=0.35, front=(0, 1, 0), name='Shank', rear=(0.24, 0.76), mat='Primary', collars=(0.2, 0.5, 0.8), ladder_side=0):
    """
    One leg segment a->b with real machine detail: a dark structural bone, a shaped front armour
    shell, a separate rear plate clear of both joints, bolted collar bands, an armoured conduit
    down the back, and an access ladder up one side.
    """
    def k(t):
        return 1 + (swell - 1) * math.exp(-((t - at) / 0.26) ** 2)
    def w(t): return (wa + (wb - wa) * t) * k(t)
    def d(t): return (da + (db - da) * t) * k(t)
    M, L = frame(a, b, front)
    limb('Dark', a, b, [(0.02, hx(wa * 0.6, da * 0.6, wa * 0.16)), (0.98, hx(wb * 0.62, db * 0.62, wb * 0.18))], front=front, name=name + 'Bone')
    secs = []
    for t in (0.1, 0.24, 0.42, 0.62, 0.8, 0.9):
        ww, dd = w(t), d(t)
        secs.append((t, [(0, dd * 1.16), (ww * 0.5, dd * 1.0), (ww, dd * 0.45), (ww, -dd * 0.18), (ww * 0.8, -dd * 0.32), (0, -dd * 0.32)]))
    limb(mat, a, b, secs, front=front, bevel=0.1, name=name)
    secs = []
    for t in (rear[0], (rear[0] + rear[1]) / 2, rear[1]):
        ww, dd = w(t) * 0.9, d(t)
        secs.append((t, [(0, -dd * 0.36), (ww, -dd * 0.36), (ww, -dd * 0.7), (ww * 0.55, -dd * 1.0), (0, -dd * 1.06)]))
    limb('Secondary', a, b, secs, front=front, bevel=0.08, name=name + 'Rear')
    # collar bands: bolted flanges where the armour sections join
    for t in collars:
        ww, dd = w(t) * 1.07, d(t)
        out = sym([(0, dd * 1.26), (ww * 0.52, dd * 1.1), (ww, dd * 0.52), (ww, -dd * 0.5), (ww * 0.62, -dd * 1.1), (0, -dd * 1.14)])
        shell(P, 'Secondary', [zring(t * L - 0.28, out), zring(t * L + 0.28, out)], M, bevel=0.05, name='Collar')
    # armoured conduit down the back (power and hydraulics run inside it, not in the open)
    dd0, dd1 = d(0.14), d(0.86)
    tube(P, 'Dark', [M @ Vector((0, -dd0 * 1.12, 0.14 * L)), M @ Vector((0, -d(0.5) * 1.16, 0.5 * L)), M @ Vector((0, -dd1 * 1.12, 0.86 * L))], 0.34, segs=8, name='Conduit')
    for t in (0.3, 0.5, 0.7):
        armour(P, 'Secondary', boxpts((1.1, 0.5, 0.5), ch=0.08), M @ Mx((0, -d(t) * 1.16, t * L)), bevel=0.02, seams=False, groove=None, name='ConduitClamp')
    # access ladder with a safety cage hoop every few metres
    if ladder_side:
        n = int(L * 0.7 / 0.32)
        for i in range(n):
            t = 0.15 + 0.7 * i / max(1, n - 1)
            p = M @ Vector((ladder_side * (w(t) + 0.02), d(t) * 0.12, t * L))
            rung(P, p, M.to_3x3() @ Vector((0, 1, 0)), M.to_3x3() @ Vector((ladder_side, 0, 0)), w=0.5, d=0.18, r=0.02)
    return M, L


def kneecap(c, r, w, fwd, up=Z):
    c = V(c)
    M = face_matrix(c, V(fwd).normalized(), up)
    out = sym([(0, r * 1.0), (w * 0.34, r * 0.92), (w * 0.5, r * 0.3), (w * 0.4, -r * 0.8), (0, -r * 1.05)])
    shell(P, 'Primary', [[(x, r * 0.55, z) for x, z in out], [(x * 0.8, r * 1.22, z * 0.8) for x, z in out]], M, bevel=0.08, name='KneeCap')


def leg(s, y0, yaw, hx_):
    """One leg at side s (+-1), hull station y0, splayed by yaw degrees (front +, rear -)."""
    a = math.radians(yaw)
    out = Vector((s * math.cos(a), math.sin(a), 0))
    ax = out.cross(Z).normalized()
    base = Vector((s * hx_, y0, 25.0))
    # sponson and vertical slewing ring (coxa): the leg swings fore/aft here
    cx = base + out * 2.6
    lathe(P, 'Dark', cx - Z * 3.0, Z, [(0, 0), (2.9, 0), (3.1, 0.4), (3.1, 5.6), (2.9, 6.0), (0, 6.0)], segs=40, name='CoxaRing')
    lathe(P, 'Secondary', cx + Z * 3.0, Z, [(0, 0), (3.2, 0), (3.2, 0.5), (2.6, 1.1), (0, 1.1)], segs=40, name='CoxaCap')
    lathe(P, 'Secondary', cx - Z * 3.0, -Z, [(0, 0), (3.2, 0), (3.2, 0.4), (2.4, 0.9), (0, 0.9)], segs=40, name='CoxaBase')
    lathe(P, 'Metal', cx + Z * 2.4, Z, [(3.1, 0), (3.3, 0.05), (3.3, 0.45), (3.1, 0.5)], segs=40, name='CoxaGear')
    T = base + out * 6.2
    K = base + out * 11.0 + Z * 3.6
    A = base + out * 14.0 - Z * 12.8
    F = base + out * 14.5 - Z * 22.2
    # yoke carrying the lift trunnion
    for sd in (-1, 1):
        shell(P, 'Secondary', [[cx + ax * sd * q + out * o + Z * z for o, z in [(1.6, -2.4), (5.6, -1.6), (5.9, 0.4), (4.6, 2.2), (1.6, 2.6)]] for q in (1.75, 2.45)], bevel=0.08, name='Yoke')
    joint(T, ax, 2.25, 3.4)
    seg(T, K, 1.75, 1.6, 2.1, 1.8, swell=1.08, front=Z, name='Upper', collars=(0.3, 0.7), rear=(0.3, 0.7))
    joint(K, ax, 2.05, 4.3)
    kneecap(K, 2.05, 3.9, (out + Z * 0.9))
    seg(K, A, 1.8, 1.35, 2.1, 1.5, swell=1.14, at=0.3, front=out, name='Shank', collars=(0.16, 0.4, 0.62, 0.84), ladder_side=s)
    joint(A, ax, 1.7, 3.5)
    kneecap(A, 1.7, 3.2, out)
    seg(A, F, 1.3, 1.2, 1.5, 1.35, swell=1.04, front=out, name='Lower', collars=(0.3, 0.7), rear=(0.3, 0.7), mat='Secondary')
    foot(F, L=9.6, W=6.6, H=2.5, yaw=math.degrees(math.atan2(-out.x, out.y)), pads=3, side=s)
    # crew scale on the leg: knee service platform with a door, flood lights on the shank
    sa = ax * s   # same physical side on both sides of the machine
    catwalk(K + sa * 2.2 - out * 1.6 - Z * 0.4, K + sa * 2.2 + out * 1.6 - Z * 0.4, sa, w=1.0)
    door(K + sa * 2.18 - Z * 0.35, sa)
    flood(K + (A - K) * 0.55 + out * 2.4, out * 0.6 - Z)
    flood(A + out * 1.9 - Z * 1.0, out * 0.5 - Z)


# ---------------- hull: long citadel with three leg stations a side ----------------
hullp = sym([(0, 24.0), (4.4, 22.0), (9.6, 15.0), (10.6, 0), (9.6, -15.0), (5.6, -22.0), (0, -22.0)])
shell(P, 'Secondary', [zring(16.6, hullp, k=0.42), zring(18.4, hullp, k=0.7), zring(21.6, hullp, k=0.95), zring(27.4, hullp), zring(29.0, hullp, k=0.95)], bevel=0.16, name='Hull')
# armour belt along the sides
for s in (-1, 1):
    for y0, y1 in ((-11.6, -3.4), (3.4, 11.6)):
        plate(P, 'Primary', [(-(y1 - y0) / 2, 1.7), ((y1 - y0) / 2, 1.7), ((y1 - y0) / 2 - 0.5, -1.7), (-(y1 - y0) / 2 + 0.5, -1.7)], 0.45, Mx((s * 10.72, (y0 + y1) / 2, 24.8), (0, 0, s * 90)), bevel=0.08, name='Citadel')
        windows((s * 10.62, (y0 + y1) / 2, 27.9), (s, 0, 0), y1 - y0 - 1.5, h=0.5)
STATIONS = ((15.0, 34.0, 9.6), (0.0, 0.0, 10.6), (-15.0, -34.0, 9.6))
for s in (-1, 1):
    for y0, yaw, hx_ in STATIONS:
        bx('Secondary', (5.2, 7.6, 6.6), (s * (hx_ + 0.6), y0, 25.0), rot=(0, 0, s * yaw * 0.5), ch=1.0, name='Sponson')
        leg(s, y0, yaw, hx_)
    turret((s * 7.4, 6.4, 30.4), yaw=-s * 20, k=0.5, guns=2, L=12.0, elev=6)
    rail(P, [(s * x, y, 29.0) for x, y in [(4.0, 22.0), (9.1, 14.8), (10.05, 0), (9.1, -14.8), (5.2, -21.3)]], (0, 0, 1), d=1.1, r=0.03)
    rail(P, [(s * x, y, 29.55) for x, y in [(4.0, 22.0), (9.1, 14.8), (10.05, 0), (9.1, -14.8), (5.2, -21.3)]], (0, 0, 1), d=0.0, r=0.02, posts=False)
    stack((s * 3.0, -9.6, 31.4), h=7.0, r=1.1)
    ciws((s * 7.6, -4.0, 29.0)); ciws((s * 6.4, -16.4, 29.0))
    stairs((s * 7.4, -7.6, 29.0), (s * 5.45, -7.6, 32.4), (s, 0, 0))
# deckhouse under the tower, main and aft turrets
dh = sym([(0, 6.0), (4.2, 6.0), (5.4, 4.4), (5.4, -8.6), (4.0, -10.0), (0, -10.0)])
shell(P, 'Primary', [zring(29.0, dh), zring(32.4, dh, k=0.96)], bevel=0.14, name='Deckhouse')
for s in (-1, 1):
    windows((s * 5.3, -2.0, 30.9), (s, 0, 0), 9.0, h=0.6)
    door((s * 5.32, 3.0, 29.05), (s, 0, 0))
bx('Dark', (8.6, 8.6, 2.0), (0, 14.0, 30.0), ch=1.6, name='BarbetteDeck')
turret((0, 14.0, 32.8), k=1.15, guns=3, L=15.0, elev=5)
turret((0, -16.0, 30.8), yaw=180, k=0.85, guns=2, L=12.0, elev=10)
tw = sym([(0, 3.2), (2.4, 3.2), (3.6, 1.7), (3.6, -2.5), (2.3, -3.4), (0, -3.4)])
shell(P, 'Secondary', [zring(32.2, tw, k=1.1), zring(37.0, tw), zring(41.6, tw, k=0.86), zring(43.6, tw, k=0.62, cy=-0.3)], Mx((0, 1.0, 0)), bevel=0.14, name='Tower')
windows((0, 3.78, 40.2), (0, 1, 0), 4.0, h=0.8)
windows((0, 4.22, 36.6), (0, 1, 0), 4.4, h=0.7)
for s in (-1, 1):
    windows((s * 3.25, 1.0, 40.2), (s, 0, 0), 3.4, h=0.8)
    flood((s * 2.8, 3.6, 42.2), (s * 0.3, 1, -0.7))
    ciws((s * 2.6, -5.2, 32.4))
catwalk((-2.7, 4.25, 38.6), (2.7, 4.25, 38.6), (0, 1, 0), w=1.0)
mast((0, 0.2, 43.4), h=6.4)
bx('Dark', (6.0, 3.6, 1.0), (0, -6.4, 32.9), ch=0.3, name='CellBlock')
for i in range(3):
    for j in range(2):
        armour(P, 'Secondary', boxpts((1.3, 1.4, 0.16), ch=0.1), Mx((-1.7 + i * 1.7, -7.1 + j * 1.5, 33.45)), bevel=0.02, seams=False, groove=None, name='CellHatch')

dress_symmetric(ARM, seed=23, armour_kw=dict(min_area=5.0, height=(0.1, 0.16), tile=3.0, greeble=0.4, split_area=1e9), mech=False)
if os.environ.get('SCALE', '1') == '1':
    building((-40, 30))
