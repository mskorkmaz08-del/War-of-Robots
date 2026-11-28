"""
Wrecks for the Dry Sea map (2026-11-28): ships stranded on a dried-up seabed and an old
war machine half buried in the sand. Same format and conventions as structures.py
(Struct<Name>.bytes, metres, +Y = front, +Z = up, Col* parts are physics hulls).

Material slots used here (the map passes its own palette):
  Primary    rusted hull plating        Secondary  faded antifouling red below the old waterline
  Dark       burnt/rusted steelwork     Metal      bare weathered steel
  Accent     faded superstructure paint Black      holes, windows, the dark inside of the hull
  Hot        drifted sand (the map gives this slot its terrain material); the drifts are
             the WalkSand part, which gets its own collider in the game

Usage: python wrecks.py [Names...] [--render] [-- out_dir]
"""
import sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mechlib as ml
from mechlib import lathe, tube, loft
from mathutils import Vector, Matrix
from hardsurf import *
from structures import beam, ibeam, railing, ladder, col_box, col_cyl, save, box, B, D, C

SAND = 'Hot'
# Sand drifts are their own part: the game gives them a walkable collider, so robots climb
# the drifts instead of wading through them (and the AI doesn't treat them as walls).
W = 'WalkSand'


def preview_colours():
    """Rust and sand colours for the Blender previews only (the game uses its own paints)."""
    import bpy
    cols = {'Primary': ((0.2, 0.085, 0.04), 0.4, 0.8), 'Secondary': ((0.3, 0.06, 0.04), 0.2, 0.75),
            'Dark': ((0.08, 0.045, 0.03), 0.5, 0.8), 'Accent': ((0.55, 0.52, 0.45), 0.1, 0.7),
            'Hot': ((0.6, 0.45, 0.28), 0.0, 0.95)}
    for name, (c, met, rough) in cols.items():
        b = bpy.data.materials[name].node_tree.nodes.get('Principled BSDF')
        b.inputs['Base Color'].default_value = (*c, 1)
        b.inputs['Metallic'].default_value = met
        b.inputs['Roughness'].default_value = rough
        if name == 'Hot':
            b.inputs['Emission Strength'].default_value = 0.0


def all_parts_transform(M):
    for part in list(ml.PARTS.keys()):
        transform_new(part, 0, M)


def drift(cx, cy, rx, ry, h, yaw=0.0, z=0.0, segs=20):
    """A low sand mound (elliptical, rx by ry, h high) that buries whatever it covers."""
    start = count(W)
    # Concave slopes like wind-blown sand: steep near the top, a long tail at the foot.
    prof = [(0.0, h)] + [(r, h * (1 - r ** 1.15) ** 1.7) for r in (0.15, 0.3, 0.45, 0.6, 0.75, 0.88, 1.0)] + [(1.06, -0.6), (0.0, -0.6)]
    lathe(W, SAND, (0, 0, 0), (0, 0, 1), prof, segs=segs, name='Sand')
    transform_new(W, start, Mx((cx, cy, z), (0, 0, yaw), (rx, ry, 1.0)))


# ------------------------------------------------------------------ ship hulls

class Hull:
    """
    A ship hull described by stations along its length. Each station is a convex
    section: flat bottom (keel_z, half width wb), bilge knuckle (half width ws at
    keel_z + bilge), deck edge (half width wd at deck_z). Pieces between stations are
    convex, faceted plates with weld seams; the old waterline splits the red bottom paint
    from the rusted topsides.
    """

    def __init__(self, length, beam, depth, bilge=1.8, bow_rise=4.0, stern_rise=3.2, sheer=1.6, wl=3.4):
        self.L, self.Bm, self.D = length, beam, depth
        self.bilge, self.bow_rise, self.stern_rise, self.sheer, self.wl = bilge, bow_rise, stern_rise, sheer, wl

    def section(self, y):
        L, hb = self.L, self.Bm / 2
        t = y / L + 0.5          # 0 at the transom, 1 at the stem
        wd, wb, kz, dz = hb, hb - self.bilge * 0.9, 0.0, self.D
        if t < 0.14:             # stern counter: bottom sweeps up, deck stays wide
            u = (0.14 - t) / 0.14
            kz = self.stern_rise * u ** 1.4
            wb = (hb - self.bilge) * (1 - 0.75 * u) + 0.4
            wd = hb * (1 - 0.2 * u ** 2)
            dz = self.D + 0.25 * u
        if t > 0.72:             # bow: narrows to the stem, bottom rakes up, deck rises and flares
            u = (t - 0.72) / 0.28
            wd = hb * (1 - u ** 2.1) + 0.18
            wb = (hb - self.bilge) * max(0.0, 1 - u ** 1.15) + 0.12
            kz = self.bow_rise * u ** 2.4
            dz = self.D + self.sheer * u ** 1.8
        ws = min(wd, wb + self.bilge * 0.9)
        return wd, ws, wb, kz, dz

    def width_at(self, y, z):
        wd, ws, wb, kz, dz = self.section(y)
        zb = kz + self.bilge
        if z <= kz:
            return wb
        if z <= zb:
            return wb + (ws - wb) * (z - kz) / max(1e-3, zb - kz)
        return ws + (wd - ws) * (z - zb) / max(1e-3, dz - zb)

    def ring(self, y, z0=None, z1=None):
        """Section outline points between heights z0..z1 (clipped), both sides."""
        wd, ws, wb, kz, dz = self.section(y)
        zs = [kz, kz + self.bilge, dz]
        lo = kz if z0 is None else max(kz, z0)
        hi = dz if z1 is None else min(dz, z1)
        if hi - lo < 0.05:
            return []
        pts = []
        for z in [lo] + [z for z in zs if lo < z < hi] + [hi]:
            w = self.width_at(y, z)
            pts += [(-w, y, z), (w, y, z)]
        return pts

    def plates(self, ys, part=B, stripe=True):
        for a, b in zip(ys, ys[1:]):
            if stripe:
                lo = self.ring(a, None, self.wl) + self.ring(b, None, self.wl)
                hi = self.ring(a, self.wl, None) + self.ring(b, self.wl, None)
                if len(lo) >= 6:
                    armour(part, 'Secondary', lo, bevel=0.05, seams=True, seam_min=6.0, seam_w=0.3, name='HullLow')
                if len(hi) >= 6:
                    armour(part, 'Primary', hi, bevel=0.06, seams=True, seam_min=6.0, seam_w=0.3, name='Hull')
            else:
                armour(part, 'Primary', self.ring(a) + self.ring(b), bevel=0.06, seams=True, seam_min=6.0, seam_w=0.3, name='Hull')

    def deck_z(self, y):
        return self.section(y)[4]

    def col(self, y0, y1, n=4):
        """Physics hull: a few boxes following the hull's plan shape."""
        step = (y1 - y0) / n
        for k in range(n):
            a, b = y0 + k * step, y0 + (k + 1) * step
            m = (a + b) / 2
            wd, ws, wb, kz, dz = self.section(m)
            w = min(self.section(a)[0], self.section(b)[0], wd) * 2 - 0.4
            col_box((max(1.0, w), step, dz - kz), Mx((0, m, (dz + kz) / 2)))

    def rust_holes(self, rnd, y0, y1, n, side_only=True):
        """Dark torn patches on the topsides where the plating has rotted through."""
        for _ in range(n):
            y = rnd.uniform(y0, y1)
            z = rnd.uniform(self.wl + 0.6, self.deck_z(y) - 1.2)
            s = rnd.choice((-1, 1))
            w = self.width_at(y, z) + 0.03
            r = rnd.uniform(0.5, 1.4)
            pts = []
            for k in range(7):
                a = 2 * math.pi * k / 7 + rnd.uniform(-0.3, 0.3)
                rr = r * rnd.uniform(0.6, 1.0)
                pts.append((s * w, y + math.cos(a) * rr * 1.4, z + math.sin(a) * rr))
                pts.append((s * (w - 0.04), y + math.cos(a) * rr * 1.4, z + math.sin(a) * rr))
            armour(D, 'Black', pts, bevel=0.0, seams=False, groove=None, name='Hole')

    def bulwark(self, y0, y1, h=1.1, step=4.0, gap=None):
        """Low steel wall along the deck edge, with freeing ports."""
        ys = [y0 + (y1 - y0) * k / max(1, int((y1 - y0) / step)) for k in range(int((y1 - y0) / step) + 1)]
        for a, b in zip(ys, ys[1:]):
            if gap and gap[0] < (a + b) / 2 < gap[1]:
                continue
            for s in (-1, 1):
                za, zb = self.deck_z(a), self.deck_z(b)
                wa, wb_ = self.section(a)[0], self.section(b)[0]
                pts = [(s * (wa - e), a, za + q) for e in (0, 0.14) for q in (0, h)] + [(s * (wb_ - e), b, zb + q) for e in (0, 0.14) for q in (0, h)]
                armour(D, 'Primary', pts, bevel=0.02, seams=False, groove=None, name='Bulwark')

    def frames_at(self, y, part=D, mat='Dark', w=0.35):
        """Exposed transverse frame: a rib following the section outline plus a deck beam."""
        wd, ws, wb, kz, dz = self.section(y)
        pts = [(-wb, kz), (-ws, kz + self.bilge), (-wd, dz), (wd, dz), (ws, kz + self.bilge), (wb, kz)]
        for (x0, z0), (x1, z1) in zip(pts, pts[1:] + pts[:1]):
            beam(part, mat, (x0 * 0.97, y, z0 + 0.1), (x1 * 0.97, y, z1 + 0.1), w, 0.9, up=(0, 1, 0), name='Frame')

    def torn_end(self, y, dirn, rnd, length=4.0, strips=10):
        """
        A ragged broken end: the plating continues past the last solid piece in strips of
        random length, with frames showing between them and the dark hollow inside.
        dirn = +1 if the break faces +Y.
        """
        wd, ws, wb, kz, dz = self.section(y)
        # Dark inside: a cap just behind the break so you look into a hollow hull.
        armour(D, 'Black', [(x * 0.96, y + dirn * 0.08, z) for x, z in ((-wb, kz + 0.2), (wb, kz + 0.2), (ws, kz + self.bilge), (wd, dz - 0.2), (-wd, dz - 0.2), (-ws, kz + self.bilge))]
               + [(x * 0.96, y + dirn * 0.12, z) for x, z in ((-wb, kz + 0.2), (wb, kz + 0.2))], bevel=0, seams=False, groove=None, name='Inside')
        outline = [(-wb, kz), (-ws, kz + self.bilge), (-wd, dz), (wd, dz), (ws, kz + self.bilge), (wb, kz)]
        perim = list(zip(outline, outline[1:] + outline[:1]))
        for (x0, z0), (x1, z1) in perim:
            seg = math.hypot(x1 - x0, z1 - z0)
            n = max(1, int(seg / 2.2))
            for k in range(n):
                u0, u1 = k / n, (k + 1) / n
                pa = (x0 + (x1 - x0) * u0, z0 + (z1 - z0) * u0)
                pb = (x0 + (x1 - x0) * u1, z0 + (z1 - z0) * u1)
                la, lb = rnd.uniform(0.3, length), rnd.uniform(0.3, length)
                # Plates bend outward a little where they tore.
                cx, cz = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
                nx, nz = (pb[1] - pa[1]), -(pb[0] - pa[0])
                nl = math.hypot(nx, nz) or 1.0
                nx, nz = nx / nl, nz / nl
                if nx * cx + nz * (cz - (kz + dz) / 2) < 0:
                    nx, nz = -nx, -nz
                bend = rnd.uniform(0.0, 0.6)
                mat = 'Secondary' if cz < self.wl else 'Primary'
                pts = []
                for (px, pz), ll in ((pa, la), (pb, lb)):
                    for e in (0.0, -0.14):
                        pts.append((px + nx * e, y, pz + nz * e))
                        pts.append((px + nx * (e + bend), y + dirn * ll, pz + nz * (e + bend)))
                armour(B, mat, pts, bevel=0.0, seams=False, groove=None, name='Torn')
        for k in range(1, int(length / 1.4) + 1):
            self.frames_at(y + dirn * k * 1.4 - dirn * 0.3, w=0.28)


def superstructure(y0, y1, deck, width, tiers=4, tier_h=2.9, rnd=None, funnel=True):
    """
    The accommodation block of a freighter: stacked decks stepping back, a bridge with
    wings across the top, windows, doors, ladders, a funnel and a mast.
    """
    z = deck
    w = width
    for k in range(tiers):
        yb = y0 + k * 0.8
        box(B, 'Accent', ((0, (yb + y1) / 2, z + tier_h / 2)), (w, y1 - yb, tier_h), ch=0.15, seams=True, seam_min=4.0, name='House')
        # Window strip on the front and both sides
        for s in (-1, 1):
            for wy in range(int(yb + 1.5), int(y1 - 1), 3):
                box(D, 'Black', (s * (w / 2 + 0.02), wy, z + tier_h * 0.58), (0.06, 1.2, 0.9), bevel=0, name='Window')
        for wx in range(-int(w / 2) + 1, int(w / 2), 2):
            box(D, 'Black', (wx, y1 + 0.02, z + tier_h * 0.58), (1.1, 0.06, 0.95 if k == tiers - 1 else 0.8), bevel=0, name='Window')
        # Deck edge and rails around the step
        box(D, 'Dark', (0, (yb + y1) / 2, z + tier_h + 0.08), (w + 0.3, y1 - yb + 0.3, 0.16), bevel=0.02, name='DeckEdge')
        z += tier_h
        w -= 0.9 if k < tiers - 2 else 0.0
    # Bridge wings reaching out to the ship's side
    zb = z - tier_h
    box(B, 'Accent', (0, y1 - 1.4, zb + tier_h * 0.5), (w + 6.0, 2.8, tier_h * 0.9), ch=0.1, seams=False, name='Wing')
    box(D, 'Black', (0, y1 + 0.03, zb + tier_h * 0.62), (w + 5.6, 0.06, 0.9), bevel=0, name='BridgeWindows')
    box(B, 'Dark', (0, (y0 + y1) / 2 + 0.8, z + 0.2), (w + 0.2, y1 - y0 - 1.0, 0.4), ch=0.1, name='Roof')
    # Mast with radar and lights
    mx = (y0 + y1) / 2 + 1.0
    beam(B, 'Metal', (0, mx, z + 0.4), (0, mx, z + 6.5), 0.32, name='Mast')
    beam(D, 'Metal', (-2.4, mx, z + 4.8), (2.4, mx, z + 4.8), 0.18, name='Yard')
    box(D, 'Dark', (0, mx + 0.9, z + 6.9), (3.4, 0.35, 0.18), bevel=0.02, name='Radar')
    beam(D, 'Dark', (0, mx, z + 6.5), (0, mx + 0.9, z + 6.8), 0.12, name='RadarPost')
    railing(D, [(-w / 2, y1, z), (w / 2, y1, z)], h=1.0, post=1.8, r=0.04, mat='Metal')
    if funnel:
        fy = y0 + 1.6
        armour(B, 'Primary', [(x * s, fy + yy, z + zz) for s in (-1, 1) for x, yy, zz in ((1.5, 1.3, 0), (1.5, -1.5, 0), (1.2, 1.0, 4.6), (1.2, -2.3, 4.6))],
               bevel=0.05, seams=True, seam_min=2.0, name='Funnel')
        box(D, 'Black', (0, fy - 0.6, z + 4.65), (2.0, 2.6, 0.12), bevel=0, name='FunnelTop')
        box(D, 'Secondary', (0, fy - 0.2, z + 3.2), (3.06, 3.0, 0.7), bevel=0, name='FunnelBand')
    # Outside ladders down the back of the block
    for s in (-1, 1):
        ladder(D, (s * (width / 2 - 1.2), y0 - 0.3, deck), z - deck, (0, -1, 0), cage=False)
    return z


def deck_crane(y, deck, yaw, jib_pitch, broken=False):
    """A ship's crane: round pedestal, cab and a lattice-free box jib."""
    start = count(B)
    startd = count(D)
    lathe(B, 'Accent', (0, 0, deck), (0, 0, 1), [(0, 0), (1.3, 0), (1.3, 3.2), (1.0, 3.5), (0, 3.5)], segs=16, name='Pedestal')
    box(B, 'Accent', (0, -0.4, deck + 4.6), (2.6, 3.4, 2.2), ch=0.2, seams=True, seam_min=2.0, name='Cab')
    box(D, 'Black', (0, 1.32, deck + 4.9), (1.8, 0.06, 0.8), bevel=0, name='CabWindow')
    L = 14.0 if not broken else 8.5
    p0 = Vector((0, 0.6, deck + 4.2))
    d = Vector((0, math.cos(math.radians(jib_pitch)), math.sin(math.radians(jib_pitch))))
    p1 = p0 + d * L
    beam(B, 'Accent', p0, p1, 0.9, 0.7, name='Jib')
    beam(D, 'Metal', p0 + Vector((0, -0.6, 2.2)), p1 + Vector((0, 0, 0.2)), 0.08, name='Stay')
    if not broken:
        tube(D, 'Dark', [p1, p1 + Vector((0, 0.2, -3)), p1 + Vector((0, 0.3, -6.5))], 0.05, segs=5, name='Cable')
        box(D, 'Dark', tuple(p1 + Vector((0, 0.3, -7.0))), (0.8, 0.5, 0.9), bevel=0.05, name='Hook')
    else:
        # The rest of the jib lies on the deck where it fell.
        q = Vector((1.5, 9.0, deck + 0.5))
        beam(B, 'Accent', q, q + Vector((2.0, 5.5, 0.1)), 0.9, 0.7, name='JibFallen')
    M = Mx((0, y, 0), (0, 0, yaw))
    transform_new(B, start, M)
    transform_new(D, startd, M)


def hatch(y0, y1, deck, w):
    box(B, 'Dark', (0, (y0 + y1) / 2, deck + 0.7), (w, y1 - y0, 1.4), ch=0.1, seams=False, name='Coaming')
    n = max(2, int((y1 - y0) / 3.2))
    for k in range(n):
        a = y0 + (y1 - y0) * k / n
        b = y0 + (y1 - y0) * (k + 1) / n
        box(B, 'Primary', (0, (a + b) / 2, deck + 1.55), (w - 0.3, b - a - 0.12, 0.3), ch=0.0, bevel=0.03, seams=False, name='HatchPanel')


def bollards(hull, ys):
    for y in ys:
        for s in (-1, 1):
            x = s * (hull.section(y)[0] - 1.2)
            for o in (-0.45, 0.45):
                cyl(D, 'Dark', (x, y + o, hull.deck_z(y) + 0.45), (0, 0, 1), 0.22, 0.9, ch=0.04, segs=10, name='Bollard')


# ------------------------------------------------------------------ models

def freighter():
    """
    A small coastal freighter (78 m) stranded upright on the dry seabed, listing to port,
    its bottom buried. Accommodation aft, two cargo holds, two ship's cranes (one broken).
    """
    preview_colours()
    rnd = random.Random(7)
    H = Hull(78.0, 13.0, 7.2, bilge=1.7, bow_rise=4.2, stern_rise=3.4, sheer=1.8, wl=3.2)
    ys = [-39, -37, -34, -30, -24, -16, -8, 0, 8, 16, 22, 26, 29.5, 32.5, 35, 37, 38.4, 39]
    H.plates(ys)
    dz = H.D
    # Forecastle deck raised at the bow, poop deck at the stern
    fc = [(x, y, z) for y in (27, 39) for x, z in ((-H.section(y)[0] + 0.05, H.deck_z(y)), (H.section(y)[0] - 0.05, H.deck_z(y)), (-H.section(y)[0] + 0.05, H.deck_z(y) + 2.2), (H.section(y)[0] - 0.05, H.deck_z(y) + 2.2))]
    armour(B, 'Primary', fc, bevel=0.06, seams=True, seam_min=6.0, seam_w=0.3, name='Forecastle')
    H.bulwark(-24, 26, gap=(-1, 1))
    hatch(-18, -3, dz, 9.0)
    hatch(3, 20, dz, 9.0)
    deck_crane(0.0, dz, 0.0, 30.0)
    deck_crane(22.5, dz, 160.0, 4.0, broken=True)
    superstructure(-37.0, -26.0, dz, 11.0, tiers=4, rnd=rnd)
    bollards(H, (-20, 24, 34))
    # Anchor hawse and windlass on the forecastle
    for s in (-1, 1):
        cyl(D, 'Black', (s * (H.width_at(35.0, dz - 0.6) - 0.05), 35.0, dz - 0.6), (s, 0.3, 0), 0.55, 0.3, ch=0, segs=12, name='Hawse')
        cyl(B, 'Dark', (s * 1.6, 33.0, dz + 2.9 + 0.7), (1, 0, 0), 0.7, 1.4, ch=0.08, segs=14, name='Windlass')
    # Anchor chain running out of the hawse and down into the sand
    hx = H.width_at(35.0, dz - 0.6)
    tube(D, 'Dark', [(hx, 35.0, dz - 0.6), (hx + 1.2, 36.5, dz - 3.0), (hx + 2.6, 39.0, 1.0), (hx + 3.2, 43.0, 0.1)], 0.2, segs=6, name='Chain')
    H.rust_holes(rnd, -20, 30, 16)
    # Lifeboat davits (empty) and a fallen lifeboat in the sand
    for s in (-1, 1):
        for y in (-31.5, -28.0):
            beam(D, 'Metal', (s * 5.2, y, dz + 3.0), (s * 6.9, y, dz + 5.4), 0.18, name='Davit')
    loft(B, 'Accent', [((-12.0, -30.5, 0.2), 0.2, 0.2, 2.4), ((-12.2, -28.5, 0.6), 1.2, 0.8, 2.6), ((-12.4, -25.0, 0.6), 1.3, 0.85, 2.6), ((-12.5, -22.5, 0.3), 0.2, 0.25, 2.4)],
         axis_up=(0, 0, 1), segs=14, sub=2, name='Lifeboat')
    H.col(-39, 39, 5)
    col_box((10.5, 11.0, 12.0), Mx((0, -31.5, dz + 6.0)))
    # Stranded: sunk 1.8 m, listing 8 degrees to port and trimmed a little by the head.
    all_parts_transform(Mx((0, 0, -1.8), (1.4, -8.0, 0)))
    # Sand piled against the hull, deepest on the low (port) side, and drifted round the bow.
    for y, rx, ry, h in ((-30, 10, 13, 4.2), (-10, 11, 17, 4.6), (12, 10, 16, 4.2), (30, 8, 10, 4.0)):
        drift(-5.5, y, rx, ry, h)
    for y, rx, ry, h in ((-26, 8, 12, 2.6), (2, 8, 20, 3.0), (24, 7, 12, 2.6)):
        drift(5.0, y, rx, ry, h)
    drift(1.0, 42.0, 8.0, 7.0, 2.6)
    drift(-1.0, -42.0, 9.0, 6.0, 2.2)


def tanker_bow():
    """
    The forward 46 m of a large tanker that broke its back when the sea dried out:
    the bow is pitched up, the broken end shows torn plating and bare frames.
    """
    preview_colours()
    rnd = random.Random(11)
    H = Hull(132.0, 21.0, 11.5, bilge=2.4, bow_rise=6.0, stern_rise=4.0, sheer=2.2, wl=5.0)
    yb = 20.0                       # the break, in the whole ship's frame
    ys = [yb + 3.5, 26, 32, 38, 44, 50, 55, 59, 62, 64.4, 65.6, 66]
    H.plates(ys)
    H.torn_end(yb + 3.5, -1, rnd, length=4.5)
    dz = H.deck_z(40)
    # Raised forecastle, windlass, anchor gear
    fc = [(x, y, z) for y in (50, 66) for x, z in ((-H.section(y)[0] + 0.05, H.deck_z(y)), (H.section(y)[0] - 0.05, H.deck_z(y)), (-H.section(y)[0] + 0.05, H.deck_z(y) + 2.6), (H.section(y)[0] - 0.05, H.deck_z(y) + 2.6))]
    armour(B, 'Primary', fc, bevel=0.06, seams=True, seam_min=6.0, seam_w=0.3, name='Forecastle')
    for s in (-1, 1):
        cyl(B, 'Dark', (s * 2.4, 57.0, H.deck_z(57) + 3.4), (1, 0, 0), 0.9, 1.8, ch=0.1, segs=14, name='Windlass')
        cyl(D, 'Black', (s * (H.width_at(58.0, H.deck_z(58) - 1.0) - 0.05), 58.0, H.deck_z(58) - 1.0), (s, 0.3, 0), 0.75, 0.3, ch=0, segs=12, name='Hawse')
    # Tanker deck: a central pipe run on stools, catwalk, manifold
    for x in (-1.8, -0.6, 0.6, 1.8):
        beam(D, 'Metal', (x, yb + 1.0, dz + 1.0), (x, 49.0, H.deck_z(49) + 1.0), 0.5, name='Pipe')
    for y in range(int(yb + 3), 49, 5):
        box(D, 'Dark', (0, y, H.deck_z(y) + 0.4), (5.0, 0.4, 0.8), bevel=0.02, name='Stool')
    beam(D, 'Accent', (0, yb + 1.0, dz + 2.6), (0, 49.0, H.deck_z(49) + 2.6), 1.6, 0.12, name='Catwalk')
    railing(D, [(-0.8, yb + 1.5, dz + 2.66), (-0.8, 48.5, H.deck_z(48.5) + 2.66)], h=1.0, post=3.0, r=0.04, mat='Metal')
    H.bulwark(yb + 4, 50)
    bollards(H, (30, 44))
    H.rust_holes(rnd, yb + 4, 58, 14)
    # A huge hole torn in the side below the break
    tube(D, 'Dark', [(-6.0, yb + 2.0, dz - 1.0), (-7.5, yb - 1.5, dz - 4.0), (-7.0, yb - 4.0, 0.8)], 0.22, segs=6, name='DanglingPipe')
    tube(D, 'Dark', [(4.0, yb + 2.0, dz + 0.4), (5.0, yb - 2.5, dz - 2.0), (6.5, yb - 5.0, 0.5)], 0.16, segs=6, name='DanglingCable')
    H.col(yb + 3.5, 66, 4)
    # Pitched up 9 degrees about the break (the bow lifted as the back broke), sunk 3 m,
    # then moved so the model's origin sits at its middle.
    all_parts_transform(Mx((0, -(yb + 66) / 2, 0)) @ Matrix.Translation(Vector((0, yb, -3.2))) @ Matrix.Rotation(math.radians(9.0), 4, 'X') @ Matrix.Translation(Vector((0, -yb, 0))))
    all_parts_transform(Mx((0, 0, 0), (0, 4.0, 0)))
    for y, rx, ry, h in ((-17, 12, 10, 5.0), (-1, 12, 13, 4.2), (15, 9, 9, 3.4)):
        drift(-6.0, y, rx, ry, h)
        drift(6.0, y + 3, rx * 0.8, ry, h * 0.8)
    drift(0.0, -25.0, 12.0, 5.0, 2.6)


def tanker_stern():
    """
    The after 70 m of the same tanker: engine room and accommodation, the back sagging
    where it broke. Its ragged end faces the bow section across a gap you can walk through.
    """
    preview_colours()
    rnd = random.Random(13)
    H = Hull(132.0, 21.0, 11.5, bilge=2.4, bow_rise=6.0, stern_rise=4.0, sheer=2.2, wl=5.0)
    yb = 6.0
    ys = [-66, -64.5, -61, -56, -50, -42, -32, -22, -12, -3, yb - 3.5]
    H.plates(ys)
    H.torn_end(yb - 3.5, 1, rnd, length=5.0)
    dz = H.D
    superstructure(-63.0, -48.0, dz, 18.0, tiers=5, tier_h=3.0, rnd=rnd)
    for x in (-1.8, -0.6, 0.6, 1.8):
        beam(D, 'Metal', (x, -46.0, dz + 1.0), (x, yb - 1.0, dz + 1.0), 0.5, name='Pipe')
    for y in range(-45, int(yb - 2), 5):
        box(D, 'Dark', (0, y, dz + 0.4), (5.0, 0.4, 0.8), bevel=0.02, name='Stool')
    beam(D, 'Accent', (0, -46.0, dz + 2.6), (0, yb - 1.0, dz + 2.6), 1.6, 0.12, name='Catwalk')
    # Manifold crane amidships and the cargo manifold
    deck_crane(-24.0, dz, 90.0, 20.0)
    for s in (-1, 1):
        for k in range(4):
            beam(D, 'Metal', (s * 1.8, -12 - k * 1.6, dz + 1.0), (s * 8.5, -12 - k * 1.6, dz + 1.0), 0.45, name='Manifold')
            cyl(D, 'Secondary', (s * 8.7, -12 - k * 1.6, dz + 1.0), (1, 0, 0), 0.5, 0.25, ch=0.05, segs=10, name='Flange')
    H.bulwark(-47, yb - 4)
    bollards(H, (-58, -40, -20))
    H.rust_holes(rnd, -58, yb - 4, 18)
    # Rudder and propeller hub showing above the sand at the stern
    box(B, 'Secondary', (0, -66.6, 3.6), (0.9, 5.0, 6.0), ch=0.3, name='Rudder')
    lathe(B, 'Metal', (0, -64.5, 2.8), (0, -1, 0), [(0, 0), (1.0, 0), (1.1, 0.8), (0.6, 1.8), (0, 2.0)], segs=16, name='Hub')
    for k in range(4):
        a = math.radians(45 + k * 90)
        start = count(B)
        armour(B, 'Metal', [(0.0, -0.2, 0.2), (0.0, 0.2, 0.2), (0.4, -0.5, 3.0), (0.2, 0.5, 3.2), (0.0, 0.0, 3.4)], bevel=0.02, seams=False, groove=None, name='Blade')
        transform_new(B, start, Mx((0, -65.4, 2.8), (0, math.degrees(a), 0)))
    H.col(-66, yb - 3.5, 5)
    col_box((16.0, 15.0, 16.0), Mx((0, -55.5, dz + 8.0)))
    # Sagging: the broken end has dropped 6 degrees and the whole stern is sunk 2.4 m.
    all_parts_transform(Mx((0, -(-66 + yb) / 2, 0)) @ Matrix.Translation(Vector((0, yb, -2.4))) @ Matrix.Rotation(math.radians(-6.0), 4, 'X') @ Matrix.Translation(Vector((0, -yb, 0))))
    all_parts_transform(Mx((0, 0, 0), (0, -5.0, 0)))
    # Sand: the stern is buried deep, with a long drift along the windward side.
    for y, rx, ry, h in ((-32, 13, 12, 5.2), (-14, 13, 15, 4.4), (8, 13, 15, 4.0), (26, 12, 10, 4.2)):
        drift(-7.0, y, rx, ry, h)
        drift(7.5, y + 4, rx * 0.75, ry * 0.9, h * 0.75)
    drift(0.0, -40.0, 14.0, 7.0, 3.2)


def fallen_walker():
    """
    An old giant walker from an earlier war, fallen forward and half buried: armoured
    torso with a cockpit block, one shoulder and arm stretched out along the sand, a
    knee jutting out behind. About three times the size of today's machines.
    Machine forms only: plates, drums, rams and cables.
    """
    preview_colours()
    rnd = random.Random(17)
    # Torso: a broad armoured box with a sloped glacis, lying tipped 28 degrees forward.
    start, startd = count(B), count(D)
    armour(B, 'Primary', boxpts((14.0, 10.0, 12.0), ch=1.6, taper=(0.86, 0.8), endch=0.6), Mx((0, 0, 6.0)), bevel=0.12, seams=True, seam_min=4.0, seam_w=0.45, name='Torso')
    # Glacis plate and chest armour layers
    armour(B, 'Primary', [(x, y, z) for x in (-6.2, 6.2) for y, z in ((5.6, 1.0), (5.6, 7.0), (4.2, 10.5), (6.4, 1.0), (6.4, 7.0), (5.0, 10.6))], bevel=0.1, seams=True, seam_min=3.0, name='Glacis')
    armour(B, 'Accent', [(x, y, z) for x in (-6.25, 6.25) for y, z in ((6.42, 3.0), (6.42, 4.2), (6.5, 3.0), (6.5, 4.2))], bevel=0, seams=False, groove=None, name='Stripe')
    # Cockpit block on top, its armoured viewport slit blacked out
    armour(B, 'Primary', boxpts((6.0, 5.4, 3.4), ch=0.8, taper=(0.8, 0.75), endch=0.3), Mx((0, 1.2, 13.6)), bevel=0.08, seams=True, seam_min=2.0, name='Cockpit')
    box(D, 'Black', (0, 3.85, 13.9), (4.4, 0.12, 0.7), bevel=0.02, name='Viewport')
    box(D, 'Dark', (0, 0.0, 15.5), (3.6, 1.0, 0.4), bevel=0.04, name='SensorBar')
    # Back power pack with radiator louvres
    armour(B, 'Dark', boxpts((11.0, 4.6, 9.0), ch=0.8), Mx((0, -6.6, 6.5)), bevel=0.1, seams=True, seam_min=4.0, name='PowerPack')
    for k in range(7):
        box(D, 'Black', (0, -8.95, 3.2 + k * 1.05), (9.4, 0.14, 0.5), bevel=0, name='Louvre')
    # Exposed frame and a torn-open side panel with cables hanging out
    for k in range(3):
        beam(D, 'Dark', (-7.1, -3 + k * 3, 2.0), (-7.1, -3 + k * 3, 10.0), 0.5, name='Rib')
    for k in range(4):
        tube(D, 'Black', [(-6.8, -2 + k * 1.5, 8.5), (-8.5, -1.5 + k * 1.4, 5.0), (-9.6, -1 + k * 1.2, 0.3)], 0.22, segs=6, name='Cable')
    # Right shoulder: a heavy drum joint and the arm stretched forward along the sand
    drum(B, (7.6, 0.5, 9.0), (1, 0, 0), 3.0, 2.4, bolts=10)
    armour(B, 'Primary', boxpts((4.2, 6.0, 5.0), ch=0.8, endch=0.4), Mx((9.6, 0.8, 10.4), (0, -12, 0)), bevel=0.1, seams=True, seam_min=3.0, name='Pauldron')
    # Left shoulder is a broken stump
    drum(B, (-7.6, 0.5, 9.0), (1, 0, 0), 3.0, 2.0, bolts=10)
    for k in range(3):
        beam(D, 'Metal', (-8.8, 0.5 + (k - 1) * 1.2, 9.0), (-10.4 - k * 0.4, 0.8 + (k - 1) * 1.6, 8.0 + k * 0.6), 0.35, name='Stub')
    transform_new(B, start, Mx((0, 0, -3.5), (-28.0, 0, 0)))
    transform_new(D, startd, Mx((0, 0, -3.5), (-28.0, 0, 0)))
    # Arm: upper arm and forearm lying on the ground, reaching forward-right
    upper = [Vector((10.6, 5.5, 4.4)), Vector((13.4, 15.0, 2.4))]
    armour(B, 'Primary', [p + Vector((sx, 0, sz)) for p in upper for sx in (-1.5, 1.5) for sz in (-1.4, 1.4)], bevel=0.1, seams=True, seam_min=3.0, name='UpperArm')
    piston(D, upper[0] + Vector((-1.8, 0, 1.0)), upper[1] + Vector((-1.8, 0, 0.8)), 0.38)
    drum(B, (13.6, 15.6, 2.4), (1, 0, 0), 2.0, 3.4, bolts=8)
    fore = [Vector((13.8, 16.2, 2.0)), Vector((15.2, 27.0, 1.6))]
    armour(B, 'Primary', [p + Vector((sx, 0, sz)) for p in fore for sx in (-1.8, 1.8) for sz in (-1.5, 1.6)], bevel=0.1, seams=True, seam_min=3.0, name='Forearm')
    # The arm's weapon: a twin-barrel cannon pod, barrels bent from the fall
    box(B, 'Dark', (15.4, 29.4, 1.8), (4.6, 4.6, 3.6), ch=0.5, seams=True, seam_min=3.0, name='GunPod')
    for sx in (-1.0, 1.0):
        cyl(B, 'Metal', (15.4 + sx, 34.5, 1.9 + sx * 0.2), (0.05 * sx, 1, 0.04), 0.55, 6.0, ch=0.06, segs=14, name='Barrel')
        cyl(D, 'Black', (15.4 + sx + 0.15 * sx, 37.55, 2.0 + sx * 0.32), (0.05 * sx, 1, 0.04), 0.36, 0.1, ch=0, segs=12, name='Muzzle')
    # A knee sticking out of the sand behind the torso
    drum(B, (-3.0, -13.0, 3.4), (1, 0, 0), 2.4, 3.0, bolts=8)
    armour(B, 'Primary', [p + Vector((sx, 0, sz)) for p in (Vector((-3.0, -12.6, 3.6)), Vector((-3.0, -18.0, -1.0))) for sx in (-1.6, 1.6) for sz in (-1.3, 1.3)], bevel=0.1, seams=True, seam_min=3.0, name='Thigh')
    armour(B, 'Primary', [p + Vector((sx, 0, sz)) for p in (Vector((-3.0, -13.4, 3.4)), Vector((-3.0, -8.0, -1.5))) for sx in (-1.4, 1.4) for sz in (-1.2, 1.2)], bevel=0.1, seams=True, seam_min=3.0, name='Shin')
    piston(D, Vector((-4.8, -13.4, 4.6)), Vector((-4.8, -8.6, 0.2)), 0.32)
    # Sand drifted over the lower half
    drift(0.0, 1.0, 13.0, 12.0, 4.6)
    drift(13.0, 18.0, 6.5, 15.0, 2.6, yaw=-8)
    drift(15.4, 31.0, 5.5, 6.0, 2.4)
    drift(-3.0, -15.0, 7.0, 7.0, 2.4)
    drift(-9.0, 4.0, 6.0, 8.0, 2.2)
    # Physics hull
    col_box((13.0, 11.0, 12.0), Mx((0, 0.5, 3.5), (-28, 0, 0)))
    col_box((4.0, 24.0, 4.2), Mx((13.4, 18.0, 2.0), (0, 0, -7)))
    col_box((4.6, 8.0, 4.0), Mx((15.4, 32.5, 1.9)))
    col_box((4.0, 10.0, 6.0), Mx((-3.0, -13.0, 1.2)))
    all_parts_transform(Mx((-4.0, -8.0, 0.0)))


def capsized_hull():
    """
    The midship section of a big ship that rolled over and broke: the hull lies keel up
    with both ends torn off, a hollow steel tunnel about 96 m long, 47 m wide and 29 m
    high inside. The fight walks straight through it. The old red bottom paint is now the
    roof, the topsides are the walls, and the deck lies buried in the sand that forms the
    floor. Rust holes in the roof let in shafts of light; frames and stringers line the
    inside, sand has drifted along the walls and spills out of both ends.
    """
    preview_colours()
    rnd = random.Random(29)
    L, W, ZS, R, T = 96.0, 23.5, 20.0, 9.0, 0.7
    # Outline from the left foot of the wall, up and over the roof, down to the right foot.
    outline = [(-W, -2.5), (-W, 8.0), (-W, ZS)]
    for k in range(1, 7):
        a = math.pi - math.pi / 2 * k / 6
        outline.append((-(W - R) + math.cos(a) * R, ZS + math.sin(a) * R))
    for x in (-(W - R) / 2, 0.0, (W - R) / 2):
        outline.append((x, ZS + R))
    for k in range(0, 7):
        a = math.pi / 2 - math.pi / 2 * k / 6
        outline.append(((W - R) + math.cos(a) * R, ZS + math.sin(a) * R))
    outline += [(W, 8.0), (W, -2.5)]

    def inward(i):
        """Unit normal pointing into the tunnel at outline segment i."""
        (x0, z0), (x1, z1) = outline[i], outline[i + 1]
        nx, nz = (z1 - z0), -(x1 - x0)
        l = math.hypot(nx, nz) or 1.0
        nx, nz = nx / l, nz / l
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        if nx * (0 - cx) + nz * (12 - cz) < 0:
            nx, nz = -nx, -nz
        return nx, nz

    def slab(i, y0, y1, part, mat, t=T, seams=True, name='Shell'):
        (x0, z0), (x1, z1) = outline[i], outline[i + 1]
        nx, nz = inward(i)
        pts = [(x + nx * e, y, z + nz * e) for (x, z) in ((x0, z0), (x1, z1)) for y in (y0, y1) for e in (0.0, t)]
        return armour(part, mat, pts, bevel=0.04 if seams else 0.0, seams=seams, seam_min=5.0, seam_w=0.3, groove='Black' if seams else None, name=name)

    bays = 16
    ys = [-L / 2 + L * k / bays for k in range(bays + 1)]
    nseg = len(outline) - 1
    holes = set()
    for _ in range(9):
        holes.add((rnd.randrange(8, nseg - 8), rnd.randrange(1, bays - 1)))
    # Shell plating, red where the old bottom (now the roof) was painted
    for i in range(nseg):
        zc = (outline[i][1] + outline[i + 1][1]) / 2
        mat = 'Secondary' if zc > 17.0 else 'Primary'
        for b in range(bays):
            if (i, b) in holes:
                continue
            slab(i, ys[b], ys[b + 1], B, mat)
    # Torn rims round each rust hole, plates bent inward where they gave way
    for (i, b) in holes:
        (x0, z0), (x1, z1) = outline[i], outline[i + 1]
        nx, nz = inward(i)
        for y, d in ((ys[b], 1), (ys[b + 1], -1)):
            for u0 in (0.0, 0.5):
                pa = (x0 + (x1 - x0) * u0, z0 + (z1 - z0) * u0)
                pb = (x0 + (x1 - x0) * (u0 + 0.5), z0 + (z1 - z0) * (u0 + 0.5))
                ll, bend = rnd.uniform(0.6, 2.4), rnd.uniform(0.3, 1.4)
                pts = [(px + nx * (e + bend * f), y + d * ll * f, pz + nz * (e + bend * f)) for (px, pz) in (pa, pb) for e in (0.0, 0.3) for f in (0.0, 1.0)]
                armour(B, 'Secondary', pts, bevel=0.0, seams=False, groove=None, name='Torn')
    # Inside: a transverse frame at every bay, stringers along the walls and roof
    for y in ys[1:-1]:
        for i in range(nseg):
            (x0, z0), (x1, z1) = outline[i], outline[i + 1]
            nx, nz = inward(i)
            d = T + 0.55
            beam(D, 'Dark', (x0 + nx * d, y, z0 + nz * d), (x1 + nx * d, y, z1 + nz * d), 0.5, 1.1, up=(0, 1, 0), name='Frame')
    for i in (1, 3, 6, 9, 13, 17, 20, nseg - 2):
        x, z = outline[i]
        nx, nz = inward(min(i, nseg - 1))
        d = T + 0.35
        beam(D, 'Metal', (x + nx * d, -L / 2 + 0.5, z + nz * d), (x + nx * d, L / 2 - 0.5, z + nz * d), 0.45, 0.6, up=(nx, 0, nz), name='Stringer')
    # Hanging cables and a fallen pipe run inside
    for k in range(6):
        y = rnd.uniform(-L / 2 + 8, L / 2 - 8)
        x = rnd.uniform(-12, 12)
        tube(D, 'Black', [(x, y, ZS + R - 1.2), (x + rnd.uniform(-1, 1), y + rnd.uniform(-2, 2), ZS + R - 6 - rnd.uniform(0, 5)), (x + rnd.uniform(-2, 2), y + rnd.uniform(-3, 3), ZS + R - 10 - rnd.uniform(0, 6))],
             0.18, segs=6, name='Cable')
    cyl(D, 'Dark', (-9.0, 6.0, 0.9), (0.15, 1, 0.02), 1.1, 26.0, ch=0.1, segs=16, name='Pipe')
    # The deck, buried in the sand floor: a hatch coaming and bollards poking out
    box(D, 'Primary', (8.0, -14.0, 0.6), (9.0, 12.0, 1.6), ch=0.3, name='Coaming')
    box(D, 'Black', (8.0, -14.0, 1.42), (8.2, 11.2, 0.05), name='HatchHole')
    for y in (10.0, 13.5):
        cyl(D, 'Metal', (-17.0, y, 0.6), (0, 0, 1), 0.7, 1.6, segs=14, name='Bollard')
    # Outside: the keel along the roof, bilge keels at the turn, rust patches on the walls
    box(B, 'Dark', (0, 0, ZS + R + 0.75), (1.4, L - 1.0, 1.5), ch=0.2, name='Keel')
    for s in (-1, 1):
        a = math.radians(45)
        cx, cz = s * ((W - R) + math.cos(a) * R), ZS + math.sin(a) * R
        armour(D, 'Dark', [(cx + s * math.cos(a) * e + s * -math.sin(a) * w, y, cz + math.sin(a) * e + math.cos(a) * w)
                           for y in (-L / 2 + 10, L / 2 - 10) for e in (0.0, 1.6) for w in (-0.12, 0.12)], bevel=0, seams=False, groove=None, name='BilgeKeel')
        for _ in range(7):
            y = rnd.uniform(-L / 2 + 4, L / 2 - 4)
            z = rnd.uniform(3.0, 16.0)
            r = rnd.uniform(0.8, 2.2)
            pts = []
            for k in range(7):
                ang = 2 * math.pi * k / 7 + rnd.uniform(-0.3, 0.3)
                rr = r * rnd.uniform(0.6, 1.0)
                for e in (0.03, -0.05):
                    pts.append((s * (W + e), y + math.cos(ang) * rr * 1.4, z + math.sin(ang) * rr))
            armour(D, 'Black', pts, bevel=0.0, seams=False, groove=None, name='Rust')
    # Torn ends: plating carries on past the last frame in ragged strips
    for yend, d in ((-L / 2, -1), (L / 2, 1)):
        for i in range(nseg):
            (x0, z0), (x1, z1) = outline[i], outline[i + 1]
            nx, nz = inward(i)
            zc = (z0 + z1) / 2
            for u0 in (0.0, 0.5):
                if rnd.random() < 0.25:
                    continue
                pa = (x0 + (x1 - x0) * u0, z0 + (z1 - z0) * u0)
                pb = (x0 + (x1 - x0) * (u0 + 0.5), z0 + (z1 - z0) * (u0 + 0.5))
                la, lb = rnd.uniform(0.5, 5.0), rnd.uniform(0.5, 5.0)
                bend = -rnd.uniform(0.0, 1.2)
                pts = []
                for (px, pz), ll in ((pa, la), (pb, lb)):
                    for e in (0.0, T * 0.6):
                        pts.append((px + nx * e, yend, pz + nz * e))
                        pts.append((px + nx * (e + bend), yend + d * ll, pz + nz * (e + bend)))
                armour(B, 'Secondary' if zc > 17 else 'Primary', pts, bevel=0.0, seams=False, groove=None, name='Torn')
        for i in range(nseg):
            (x0, z0), (x1, z1) = outline[i], outline[i + 1]
            nx, nz = inward(i)
            beam(D, 'Dark', (x0 + nx * 1.2, yend - d * 0.6, z0 + nz * 1.2), (x1 + nx * 1.2, yend - d * 0.6, z1 + nz * 1.2), 0.6, 1.4, up=(0, 1, 0), name='EndFrame')
    # Sand: drifted against the inside of the walls, and spilling out of both ends
    for s in (-1, 1):
        for y in (-30.0, -4.0, 22.0, 40.0):
            drift(s * (W - 2.5), y + rnd.uniform(-4, 4), rnd.uniform(5.5, 7.5), rnd.uniform(9, 14), rnd.uniform(2.2, 4.0))
        drift(s * (W + 5.0), rnd.uniform(-20, 20), 7.0, 30.0, 4.5)
    drift(-6.0, L / 2 + 4.0, 14.0, 9.0, 2.2)
    drift(9.0, -L / 2 - 3.0, 12.0, 8.0, 1.8)
    # Physics: each wall and roof facet as a solid slab the full length of the tunnel
    for i in range(nseg):
        slab(i, -L / 2, L / 2, C, 'Dark', t=1.2, seams=False, name='Col')


ALL = [('Freighter', freighter, {'view_target': (0, 0, 6), 'dist': 120}),
       ('TankerBow', tanker_bow, {'view_target': (0, 0, 8), 'dist': 110}),
       ('TankerStern', tanker_stern, {'view_target': (0, 0, 10), 'dist': 150}),
       ('FallenWalker', fallen_walker, {'view_target': (0, 0, 5), 'dist': 75}),
       ('CapsizedHull', capsized_hull, {'view_target': (0, 0, 12), 'dist': 160})]

if __name__ == '__main__':
    import structures
    only = [a for a in sys.argv[1:] if a in [n for n, _, _ in ALL]]
    for name, fn, kw in ALL:
        if only and name not in only:
            continue
        structures.build(name, fn, **kw)
        print('built', name)
