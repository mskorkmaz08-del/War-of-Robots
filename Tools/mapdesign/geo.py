"""
Map 6 "Volcanic geothermal plant": the land and layout as data, shared by the design sheet and the
Blender renders (and later the game exporter).

Coordinates: x east, z north, metres, y up. Ally base south, enemy north.
The battlefield is the floor of an old caldera, ringed by dark cliffs. A geothermal power plant stands
in the middle: turbine hall, cooling-tower cells, separators and a switchyard, with steam pipelines on
stands running out to the well pads. West, a young lava flow forms a blocky plateau 16 m high with a
drilling rig on it. East, a steaming crater lake (wadeable) with silica terraces and an old bath house.
The floor between is black lava field: pressure ridges, tumuli and spatter ramparts give natural cover.
Mirror-symmetric about z = 0, so both teams get the same ground.
"""
import math
import random
import numpy as np
from snow import smooth, noise
from coast import _poly_dist_h, _poly_dist

HALF = 600.0
BASE_Z = 520.0
PLANT = (0.0, 0.0)
FLOW_H = 16.0                   # lava plateau height (west)
LAKE = (330.0, 0.0, 105.0)      # crater lake centre and shore radius
LAKE_D = 3.2                    # deepest water: waist-deep for a robot
WL = -1.0                       # lake water level
RIM_D0, RIM_D1, RIM_H = 650.0, 900.0, 230.0
DRILL = (-300.0, 0.0)
ZONES = [(DRILL[0], 0.0, "A  DRILL SITE"), (PLANT[0], 0.0, "B  POWER PLANT"), (LAKE[0], 0.0, "C  CRATER LAKE")]
CONES = [(-380.0, 390.0, 100.0, 52.0), (-380.0, -390.0, 100.0, 52.0)]          # scoria cones on the plateau: x, z, base radius, height
FISSURES = [[(130.0, -330.0), (190.0, -280.0), (250.0, -215.0), (290.0, -160.0)]]  # spatter ramparts along an eruptive fissure (south, mirrored)


def flow_front(z):
    """x of the lava plateau's lobed front edge."""
    a = np.abs(np.asarray(z, float))
    return -175.0 - 28.0 * np.sin(a / 55.0 + 0.7) - 14.0 * np.sin(a / 21.0 + 1.3) - 40.0 * smooth(300.0, 520.0, a)


def rim_d(X, Z):
    return (np.abs(X) ** 4 + np.abs(Z) ** 4) ** 0.25


def lava_field(X, Z):
    """Pressure ridges and tumuli on the floor, 0-9 m: steep-sided, round-shouldered crests
    split along the top by a cooling crack (ridged noise, rounded with a root)."""
    r = 1 - np.abs(noise(X, Z, 0.011, 6.1, 3))
    r2 = 1 - np.abs(noise(X, Z, 0.027, 8.3, 2))
    big = 9.0 * smooth(0.88, 0.975, r) ** 0.55 - 1.6 * smooth(0.99, 0.999, r)
    small = 3.2 * smooth(0.92, 0.985, r2) ** 0.55 - 0.7 * smooth(0.993, 0.9995, r2)
    return big * smooth(-0.2, 0.15, noise(X, Z, 0.006, 3.9)) + small


def ground(X, Z):
    X = np.asarray(X, float)
    Z = np.asarray(Z, float)
    a = np.abs(Z)
    H = 1.2 * noise(X, Z, 0.006, 1.3) + 0.4 * noise(X, Z, 0.05, 2.2)
    # natural cover on the open lava floor, kept off the plant, the bases, the roads and the lake
    keep = (1 - smooth(90.0, 130.0, np.hypot(X - PLANT[0], (Z - PLANT[1]) * 0.75)))
    keep = np.maximum(keep, 1 - smooth(60.0, 110.0, np.hypot(X, a - BASE_Z)))
    keep = np.maximum(keep, 1 - smooth(LAKE[2] + 5.0, LAKE[2] + 35.0, np.hypot(X - LAKE[0], Z - LAKE[1])))
    for name, p in roads():
        keep = np.maximum(keep, 1 - smooth(8.0, 20.0, _poly_dist(X, Z, p)))
    for p, d in pipelines():
        keep = np.maximum(keep, 1 - smooth(4.0, 12.0, _poly_dist(X, Z, np.asarray(p, float))))
    for x, z, k in wellpads():
        keep = np.maximum(keep, 1 - smooth(35.0, 55.0, np.hypot(X - x, Z - z)))
    H = H + lava_field(X, Z) * (1 - keep)
    # west: the young lava flow, a 16 m plateau with a blocky front
    fx = flow_front(Z)
    plat = FLOW_H * smooth(fx + 4.0, fx - 10.0, X) + 2.5 * noise(X, Z, 0.03, 4.4) * smooth(fx, fx - 20.0, X)
    H = np.maximum(H, plat + 0.6 * lava_field(X * 1.3, Z * 1.3) * smooth(fx - 30.0, fx - 60.0, X))
    # scoria cones on the plateau, each with a summit crater
    for cx, cz, cr, ch in CONES:
        d = np.hypot(X - cx, Z - cz)
        cone = ch * np.clip(1 - d / cr, 0, 1) ** 1.25 - 14.0 * smooth(cr * 0.28, 0.0, d)
        H = np.maximum(H, np.where(d < cr, FLOW_H + cone, -1e9))
    # spatter ramparts along the eruptive fissures: broken walls 6-10 m high with gaps
    for p in FISSURES:
        for sg in (1, -1):
            P = np.array([(x, sg * z) for x, z in p])
            d = _poly_dist(X, Z, P)
            gaps = smooth(-0.25, 0.1, noise(X, Z, 0.02, 9.9 + sg, 2))
            H = np.maximum(H, (8.0 + 3.0 * noise(X, Z, 0.05, 3.3)) * smooth(9.0, 2.0, d) * gaps)
    # well pads: graded flat
    for x, z, k in wellpads():
        w = 1 - smooth(32.0, 46.0, np.hypot(X - x, Z - z))
        H = H * (1 - w) + (FLOW_H if k == 'rig' else 0.3) * w
    # crater lake: a shallow bowl with a raised silica-sinter rim
    dl = np.hypot(X - LAKE[0], Z - LAKE[1]) / LAKE[2] + 0.06 * noise(X, Z, 0.02, 7.1)
    bowl = WL - LAKE_D * smooth(1.0, 0.45, dl) - 0.25
    rimh = 3.0 * smooth(0.9, 1.05, dl) * smooth(1.45, 1.1, dl)
    H = np.where(dl < 1.0, np.minimum(H, bowl + (WL + 0.4 - bowl) * smooth(0.82, 1.0, dl)), H)
    H = H + rimh
    # the caldera wall, outside the battlefield
    rd = rim_d(X, Z)
    H = H + RIM_H * smooth(RIM_D0, RIM_D1, rd) ** 1.6 + 40.0 * noise(X, Z, 0.008, 5.5) * smooth(RIM_D0, RIM_D0 + 120.0, rd)
    # graded roads
    for p in ramps():
        P = np.asarray(p, float)
        dd, hh = _poly_dist_h(X, Z, P)
        w = 1 - smooth(5.0, 12.0, dd)
        H = H * (1 - w) + hh * w
    return H


def ramps():
    """Roads with their own grade (x, z, h), south half, mirrored. The flow-front ramps climb lava channels."""
    south = [
        [(-120.0, -40.0, 0.0), (-160.0, -40.0, 0.3), (-195.0, -60.0, 6.0), (-225.0, -70.0, 15.6), (-250.0, -70.0, 16.0)],
        [(-150.0, -300.0, 0.0), (-185.0, -300.0, 0.5), (-215.0, -290.0, 8.0), (-245.0, -280.0, 16.0), (-270.0, -260.0, 16.0)],
        [(-250.0, -70.0, 16.0), (-300.0, -40.0, 16.0)],
        [(-270.0, -260.0, 16.0), (-300.0, -150.0, 16.0), (-300.0, -40.0, 16.0)],
    ]
    out = []
    for p in south:
        out.append(p)
        out.append([(x, -z, h) for x, z, h in p])
    return out


def roads():
    out = []
    out.append(('plant', np.array([(-120.0, -90.0), (120.0, -90.0), (120.0, 90.0), (-120.0, 90.0), (-120.0, -90.0)])))
    for sg in (1, -1):
        out.append(('main', np.array([(0.0, sg * 90.0), (0.0, sg * 300.0), (-20.0, sg * 420.0), (0.0, sg * 480.0)])))
        out.append(('track', np.array([(120.0, sg * 40.0), (200.0, sg * 40.0), (230.0, sg * 20.0)])))
        out.append(('track', np.array([(120.0, sg * 90.0), (180.0, sg * 160.0), (200.0, sg * 300.0), (150.0, sg * 420.0)])))
        out.append(('track', np.array([(0.0, sg * 300.0), (-150.0, sg * 300.0)])))
        out.append(('track', np.array([(-120.0, sg * 40.0), (-120.0, sg * 90.0)])))
    for k, p in enumerate(ramps()):
        out.append(('ramp', np.array([(x, z) for x, z, h in p])))
    return out


def wellpads():
    """(x, z, kind): 'rig' = active drilling derrick, 'pad' = producing wells with silencers."""
    half = [(-120.0, 330.0, 'pad'), (150.0, 420.0, 'pad'), (230.0, 230.0, 'pad')]
    return [(DRILL[0], DRILL[1], 'rig')] + half + [(x, -z, k) for x, z, k in half]


def buildings():
    """(x, z, w, d, h, kind): w along x, d along z. South half mirrored; 'one' straddles z = 0."""
    one = [(0.0, 0.0, 34.0, 72.0, 24.0, 'turbinehall'), (62.0, 0.0, 18.0, 96.0, 16.0, 'cooling'),
           (-42.0, 0.0, 22.0, 18.0, 10.0, 'control'), (LAKE[0] - 92.0, 0.0, 18.0, 30.0, 9.0, 'bathhouse')]
    half = [
        (0.0, 62.0, 40.0, 26.0, 12.0, 'switchyard'), (-60.0, 60.0, 16.0, 16.0, 26.0, 'separator'), (-90.0, 45.0, 26.0, 14.0, 9.0, 'workshop'),
        (90.0, 70.0, 14.0, 14.0, 12.0, 'tank'), (-160.0, 160.0, 14.0, 14.0, 24.0, 'separator'), (60.0, 160.0, 14.0, 14.0, 24.0, 'separator'),
        (-300.0, 60.0, 24.0, 12.0, 6.0, 'rigcamp'), (-330.0, 30.0, 12.0, 30.0, 4.0, 'mudtanks'), (265.0, 90.0, 12.0, 16.0, 7.0, 'hut'),
        (390.0, 150.0, 10.0, 12.0, 5.0, 'hut'),
    ]
    return one + half + [(x, -z, w, d, h, k) for x, z, w, d, h, k in half]


def pipelines():
    """Steam lines on stands: (polyline (x, z), diameter). Each crosses roads on a raised gate 16 m up."""
    half = [
        ([(-300.0, 20.0), (-230.0, 20.0), (-160.0, 20.0), (-100.0, 25.0), (-60.0, 55.0)], 1.4),
        ([(-120.0, 320.0), (-160.0, 260.0), (-160.0, 170.0)], 1.1),
        ([(-160.0, 150.0), (-100.0, 110.0), (-62.0, 70.0)], 1.4),
        ([(150.0, 405.0), (110.0, 330.0), (60.0, 250.0), (60.0, 170.0)], 1.1),
        ([(230.0, 215.0), (150.0, 190.0), (72.0, 165.0)], 1.1),
        ([(60.0, 150.0), (40.0, 100.0), (15.0, 40.0)], 1.4),
        ([(-52.0, 58.0), (-20.0, 38.0)], 1.4),
    ]
    out = []
    for p, d in half:
        out.append((p, d))
        out.append(([(x, -z) for x, z in p], d))
    return out


def pipe_gates():
    """Points where a pipeline lifts over a road (robots walk under): (x, z)."""
    pts = []
    for p, d in pipelines():
        P = np.asarray(p, float)
        for name, r in roads():
            for a_, b_ in zip(P[:-1], P[1:]):
                for c_, d_ in zip(r[:-1], r[1:]):
                    den = (b_[0] - a_[0]) * (d_[1] - c_[1]) - (b_[1] - a_[1]) * (d_[0] - c_[0])
                    if abs(den) < 1e-9:
                        continue
                    t = ((c_[0] - a_[0]) * (d_[1] - c_[1]) - (c_[1] - a_[1]) * (d_[0] - c_[0])) / den
                    u = ((c_[0] - a_[0]) * (b_[1] - a_[1]) - (c_[1] - a_[1]) * (b_[0] - a_[0])) / den
                    if 0 <= t <= 1 and 0 <= u <= 1:
                        pts.append((a_[0] + t * (b_[0] - a_[0]), a_[1] + t * (b_[1] - a_[1])))
    return pts


def fumaroles():
    rnd = random.Random(31)
    half = []
    for k in range(26):
        a_ = rnd.uniform(-1.4, 1.4)
        r_ = LAKE[2] * rnd.uniform(1.1, 1.6)
        half.append((LAKE[0] + r_ * math.cos(a_), abs(LAKE[1] + r_ * math.sin(a_)), rnd.uniform(0.6, 1.6)))
    for x, z in ((-210.0, 120.0), (-60.0, 230.0), (170.0, 300.0), (-250.0, 200.0), (90.0, 260.0)):
        half.append((x, z, rnd.uniform(0.8, 1.5)))
    return half + [(x, -z, s) for x, z, s in half]


def bases():
    ally = [(0.0, -BASE_Z), (-34.0, -BASE_Z - 6), (34.0, -BASE_Z - 6), (-68.0, -BASE_Z - 16), (68.0, -BASE_Z - 16)]
    enemy = [(x, -z) for x, z in ally]
    ra = [(-200.0, -480.0), (200.0, -480.0)]
    re = [(x, -z) for x, z in ra]
    return ally, enemy, ra, re


def covers():
    """Extra cover (south half, mirrored): (kind, x, z, rot, size)."""
    half = [
        ('wreck', -60.0, -400.0, 30, 1), ('wreck', 90.0, -330.0, -20, 1), ('pipes', 40.0, -430.0, 0, 1), ('pipes', -90.0, -470.0, 90, 1),
        ('silencer', 150.0, -420.0, 0, 1), ('silencer', 230.0, -230.0, 0, 1), ('silencer', -120.0, -330.0, 0, 1),
        ('blocks', 130.0, -250.0, 0, 1), ('blocks', -60.0, -200.0, 90, 1), ('container', 100.0, -140.0, 90, 1), ('container', -110.0, -130.0, 0, 1),
        ('boulders', 200.0, -360.0, 0, 1), ('boulders', -200.0, -420.0, 0, 1), ('boulders', 260.0, -120.0, 0, 1),
    ]
    return half + [(k, x, -z, -r, s) for k, x, z, r, s in half]


def grid(step=4.0, half=HALF + 40):
    xs = np.arange(-half, half + 0.1, step)
    X, Z = np.meshgrid(xs, xs)
    return xs, X, Z, ground(X, Z)
