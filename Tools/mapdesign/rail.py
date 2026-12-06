"""
Map 5 "Mountain rail yard": the land and layout as data, shared by the design sheet and the
Blender renders (and later the game exporter).

Coordinates: x east, z north, metres, y up. Ally base south, enemy north.
An alpine valley runs north-south. Its flat floor is a big freight yard: two main lines on
the west side running into tunnels at both ends, a fan of sidings full of parked wagons,
and a roundhouse with a turntable in the middle. West of the yard a retaining wall holds up a
bench where the station village stands; east of the yard a mountain river runs in a stony
channel (wadeable), and above it a gravel works is cut into benches on the east slope.
Pine forest and rock climb both sides to the ridges. Late summer, snow only on the far peaks.
Mirror-symmetric about z = 0, so both teams get the same ground.
"""
import math
import random
import numpy as np
from snow import smooth, noise
from coast import _poly_dist_h, _poly_dist

HALF = 600.0
BASE_Z = 520.0
YARD_W = (-170.0, 170.0)        # graded valley floor (x range), height 0
BENCH_W = (-390.0, -232.0)      # west bench: station village, 30 m up behind a retaining wall
BENCH_H = 30.0
WALL_X = -205.0                 # retaining wall face below the bench
RIVER_X = 222.0                 # river centre line (meanders a little)
RIVER_W = 20.0
RIVER_D = 2.6                   # water depth: knee-deep for robots
QUARRY = (255.0, 440.0)         # east benches of the gravel works (x range)
QUARRY_H = (16.0, 42.0)         # lower and upper bench heights
MAIN_X = (-128.0, -123.0)       # the two main-line tracks
SIDING_X = [-104.0 + 5.0 * k for k in range(5)] + [-64.0 + 5.0 * k for k in range(5)] + [-25.0 + 5.0 * k for k in range(15)] + [80.0 + 5.0 * k for k in range(5)]   # four bundles of sidings, service roads between
YARD_Z = 330.0                  # sidings run between z = -330 and 330, then ladder into the throats
TUNNEL_Z = 585.0
ROUNDHOUSE = (12.0, 0.0, 48.0)  # centre and outer radius
TURNTABLE_R = 13.0
STATION = (-150.0, 0.0)
VILLAGE = (-310.0, 0.0)
WORKS = (345.0, 0.0)
ZONES = [(VILLAGE[0] + 30.0, 0.0, "A  STATION VILLAGE"), (ROUNDHOUSE[0], 0.0, "B  ROUNDHOUSE"), (WORKS[0], 0.0, "C  GRAVEL WORKS")]


def river_x(z):
    a = np.abs(np.asarray(z, float))
    return RIVER_X + 9.0 * np.sin(a / 70.0 + 0.6) + 4.0 * np.sin(a / 23.0)


def ground(X, Z):
    X = np.asarray(X, float)
    Z = np.asarray(Z, float)
    a = np.abs(Z)
    # west side: retaining wall up to the village bench, then forested slope to the ridge
    west = BENCH_H * smooth(WALL_X + 3.0, WALL_X - 3.0, X)
    west = west + 95.0 * smooth(BENCH_W[0] + 10.0, -600.0, X) ** 1.3
    west = west + 2.0 * noise(X, Z, 0.02, 1.7) * smooth(WALL_X, WALL_X - 20.0, X)
    # east side: river channel, then the works benches cut into the slope, then the ridge
    rx = river_x(Z)
    dr = np.abs(X - rx)
    chan = -RIVER_D - 1.2 + (RIVER_D + 1.2) * smooth(RIVER_W * 0.35, RIVER_W * 0.75, dr)
    bank = 4.0 * smooth(rx + RIVER_W * 0.6, rx + RIVER_W * 1.6, X)
    benches = QUARRY_H[0] * smooth(268.0, 280.0, X) + (QUARRY_H[1] - QUARRY_H[0]) * smooth(352.0, 362.0, X)
    east = np.maximum(bank, benches) + 85.0 * smooth(445.0, 640.0, X) ** 1.2 + 2.5 * noise(X, Z, 0.02, 2.9) * smooth(445.0, 470.0, X)
    east = east * smooth(rx, rx + RIVER_W, X)
    H = np.where(X < 0, west, east)
    H = np.where(dr < RIVER_W, np.minimum(H, chan), H)
    # the valley closes in at both ends: rock spurs either side of the tunnel mouths and the bases
    spur = 70.0 * smooth(470.0, 600.0, a) * (smooth(-60.0, -150.0, X) + smooth(150.0, 260.0, X))
    spur = spur * smooth(RIVER_W * 0.7, RIVER_W * 1.8, dr)                # the river leaves through a gorge
    H = H + np.maximum(spur - np.maximum(H, 0.0), 0.0)
    # the main lines run through a rock cutting into the spur up to the tunnel portals
    dm = np.abs(X - 0.5 * (MAIN_X[0] + MAIN_X[1]))
    cut = np.maximum(dm - 8.0, 0.0) * 1.5 + 400.0 * smooth(TUNNEL_Z - 21.0, TUNNEL_Z - 17.0, a)
    H = np.minimum(H, np.maximum(cut, np.minimum(H, 0.0)))
    # graded roads: blend the ground to each road's own grade (except over the river, where the bridges are)
    for p in ramps() + rail_grades():
        P = np.asarray(p, float)
        dd, hh = _poly_dist_h(X, Z, P)
        w = (1 - smooth(5.0, 12.0, dd)) * smooth(RIVER_W * 0.8, RIVER_W * 1.0, dr)
        H = H * (1 - w) + hh * w
    # base pads: a little raised on the valley floor
    H = H + 0.3 * noise(X, Z, 0.05, 5.5) * smooth(4.0, 10.0, H)
    return H


def sidings():
    """(x, z0, z1) of each siding; the roundhouse and its yard interrupt the middle bundle."""
    out = []
    rx, rz, rr = ROUNDHOUSE
    for x in SIDING_X:
        z1 = YARD_Z - abs(x) * 0.25
        if -30.0 < x < 60.0:
            out.append((x, -z1, -(rr + 30.0)))
            out.append((x, rr + 30.0, z1))
        else:
            out.append((x, -z1, z1))
    return out


def container_stacks():
    """Container terminal on the east side of the yard: (x, z, tiers) of 40 ft stacks, south half mirrored.
    Two and three high: the only full-height cover on the yard floor besides the buildings."""
    rnd = random.Random(77)
    half = []
    for row, x in enumerate((122.0, 131.0, 151.0, 160.0)):
        z = 40.0 + rnd.uniform(0, 8)
        while z < 290.0:
            n = rnd.randint(2, 5)
            for i in range(n):
                half.append((x, z + 6.1, rnd.choice((2, 2, 3, 3, 1))))
                z += 12.6
            z += rnd.uniform(16, 30)
    return half + [(x, -z, t) for x, z, t in half]


def ladders():
    """Point-to-point lines fanning the sidings into the main lines at each throat."""
    out = []
    for sg in (1, -1):
        for x, z0, z1 in sidings():
            ze = z1 if sg > 0 else z0
            if (sg > 0 and ze < 0) or (sg < 0 and ze > 0):
                continue
            zt = sg * (YARD_Z + 70.0 + (x + 104.0) * 0.4)
            out.append([(x, ze), (MAIN_X[1] + 6.0, zt)])
    return out


def wagons():
    """Rakes of parked wagons on the sidings: (x, z, length, kind). Gaps between rakes are the alleys."""
    rnd = random.Random(55)
    half = []
    kinds = ['box', 'box', 'tank', 'hopper', 'flat', 'container', 'gondola']
    for x, z0, z1 in sidings():
        if z1 < 0:
            continue
        z = max(z0, 0.0) + rnd.uniform(4, 20)
        while z < z1 - 8:
            n = rnd.randint(3, 9)
            k = rnd.choice(kinds)
            for i in range(n):
                L = 15.0 if k in ('box', 'tank', 'container', 'flat') else 13.0
                if z + L > z1:
                    break
                half.append((x, z + L / 2, L, k if rnd.random() > 0.15 else rnd.choice(kinds)))
                z += L + 1.2
            z += rnd.uniform(14, 40)        # alley between rakes
    return half + [(x, -z, L, k) for x, z, L, k in half]


def buildings():
    """(x, z, w, d, h, kind): w along x, d along z. South half, mirrored."""
    half = [
        # yard
        (10.0, 150.0, 44.0, 56.0, 14.0, 'engineshed'), (-147.0, 262.0, 16.0, 60.0, 11.0, 'goodsshed'),
        (62.0, 112.0, 12.0, 12.0, 26.0, 'coaling'), (-34.5, 112.0, 8.0, 8.0, 18.0, 'watertower'),
        (-114.0, 345.0, 6.0, 9.0, 9.0, 'signalbox'), (142.0, 335.0, 22.0, 30.0, 10.0, 'workshop'),
        (141.0, 165.0, 50.0, 8.0, 22.0, 'gantry'),
        # station (on the yard floor, west edge) - the building straddles z = 0, so only one
        (-146.0, 45.0, 12.0, 22.0, 10.0, 'stationwing'),
        # village on the bench
        (-262.0, 40.0, 12.0, 14.0, 11.0, 'chalet'), (-262.0, 75.0, 12.0, 14.0, 11.0, 'chalet'), (-290.0, 120.0, 14.0, 12.0, 10.0, 'chalet'),
        (-300.0, 58.0, 16.0, 18.0, 13.0, 'hotel'), (-340.0, 95.0, 12.0, 12.0, 10.0, 'chalet'), (-345.0, 30.0, 12.0, 14.0, 10.0, 'chalet'),
        (-262.0, 165.0, 24.0, 12.0, 8.0, 'sawmill'), (-330.0, 170.0, 12.0, 14.0, 10.0, 'chalet'), (-372.0, 140.0, 10.0, 10.0, 9.0, 'chalet'),
        (-282.0, 200.0, 11.0, 12.0, 9.0, 'chalet'), (-372.0, 75.0, 11.0, 12.0, 9.0, 'chalet'),
        (-355.0, 215.0, 6.0, 8.0, 5.0, 'stadel'), (-385.0, 110.0, 6.0, 8.0, 5.0, 'stadel'), (-318.0, 150.0, 6.0, 8.0, 5.0, 'stadel'),
        (-385.0, 175.0, 6.0, 8.0, 5.0, 'stadel'), (-345.0, 130.0, 6.0, 8.0, 5.0, 'stadel'), (-280.0, 95.0, 6.0, 8.0, 5.0, 'stadel'),
        # works on the east benches
        (300.0, 40.0, 26.0, 20.0, 22.0, 'crusher'), (305.0, 150.0, 18.0, 14.0, 16.0, 'screen'), (266.0, 172.0, 10.0, 40.0, 13.0, 'hoppers'),
        (395.0, 75.0, 30.0, 16.0, 10.0, 'shed'), (302.0, 218.0, 20.0, 14.0, 8.0, 'shed'), (400.0, 170.0, 14.0, 14.0, 14.0, 'silo'),
    ]
    one = [(-146.0, 0.0, 14.0, 46.0, 12.0, 'station'), (-300.0, 0.0, 18.0, 22.0, 24.0, 'church'), (ROUNDHOUSE[0], 0.0, 0, 0, 12.0, 'roundhouse')]
    return one + half + [(x, -z, w, d, h, k) for x, z, w, d, h, k in half]


def ramps():
    """Roads with their own grade as (x, z, h) polylines, south half (each mirrored north).
    The hairpin climbs an embankment along the foot of the retaining wall to the village bench;
    the works roads cross the river on bridges and climb the bench faces at an angle."""
    south = [
        [(-160.0, -70.0, 0.0), (-180.0, -90.0, 0.5), (-192.0, -120.0, 4.0), (-194.0, -280.0, 27.0), (-202.0, -302.0, 29.6), (-224.0, -304.0, 30.0), (-250.0, -270.0, 30.0)],
        [(150.0, 0.0, 0.0), (188.0, 0.0, 0.3), (200.0, 0.0, 2.5), (254.0, 0.0, 2.5), (262.0, -4.0, 4.0), (270.0, -30.0, 8.0), (276.0, -70.0, 15.6), (292.0, -84.0, 16.0)],
        [(150.0, -222.0, 0.0), (188.0, -230.0, 0.3), (198.0, -231.0, 2.5), (258.0, -236.0, 2.5), (266.0, -238.0, 4.5), (275.0, -262.0, 10.0), (282.0, -292.0, 16.0), (298.0, -300.0, 16.0)],
        [(300.0, -100.0, 16.0), (330.0, -110.0, 16.0), (340.0, -150.0, 18.0), (352.0, -220.0, 32.0), (360.0, -270.0, 42.0), (384.0, -286.0, 42.0)],
    ]
    out = []
    for p in south:
        out.append(p)
        out.append([(x, -z, h) for x, z, h in p])
    return out


def rail_grades():
    """Embankments for the works siding: it climbs onto the bridge and runs along the foot of the bench
    to the loading hoppers (north half, mirrored)."""
    half = [(150.0, 140.0, 0.0), (190.0, 120.0, 0.6), (200.0, 120.0, 2.4), (250.0, 120.0, 2.8), (258.0, 121.0, 3.4), (264.0, 135.0, 4.0), (265.0, 150.0, 4.0), (265.0, 205.0, 4.0)]
    return [half, [(x, -z, h) for x, z, h in half]]


def roads():
    """Polylines (x, z) for drawing and the terrain masks."""
    out = []
    out.append(('yard', np.array([(-162.0, -470.0), (-160.0, -360.0), (-160.0, 360.0), (-162.0, 470.0)])))
    out.append(('yard', np.array([(170.0, -300.0), (170.0, 300.0)])))
    for k, p in enumerate(ramps()):
        out.append(('hairpin' if k < 2 else 'works', np.array([(x, z) for x, z, h in p])))
    out.append(('village', np.array([(-250.0, -270.0), (-250.0, 270.0)])))
    out.append(('village', np.array([(-250.0, 0.0), (-380.0, 0.0)])))
    for sg in (1, -1):
        out.append(('works', np.array([(292.0, -84.0 * sg), (300.0, -100.0 * sg)])))
        out.append(('works', np.array([(384.0, -286.0 * sg), (420.0, -200.0 * sg), (425.0, -60.0 * sg), (400.0, 0.0)])))
    return out


def bridges():
    """(x0, z0, x1, z1, kind) over the river."""
    return [(195.0, 0.0, 252.0, 0.0, 'road'), (190.0, 120.0, 262.0, 120.0, 'truss'), (190.0, -120.0, 262.0, -120.0, 'truss'),
            (190.0, 230.0, 262.0, 236.0, 'road'), (190.0, -230.0, 262.0, -236.0, 'road')]


def works_siding():
    """The spur from the yard over the truss bridge to the loading hoppers (south, mirrored)."""
    half = [(102.0, 230.0), (112.0, 186.0), (150.0, 140.0), (190.0, 120.0), (258.0, 121.0), (264.0, 135.0), (265.0, 150.0), (265.0, 205.0)]
    return [half, [(x, -z) for x, z in half]]


def footbridges():
    return [(-140.0, 200.0, 120.0, 200.0), (-140.0, -200.0, 120.0, -200.0)]


def bases():
    ally = [(0.0, -BASE_Z), (-34.0, -BASE_Z - 6), (34.0, -BASE_Z - 6), (-68.0, -BASE_Z - 16), (68.0, -BASE_Z - 16)]
    enemy = [(x, -z) for x, z in ally]
    ra = [(-200.0, -500.0), (200.0, -500.0)]
    re = [(x, -z) for x, z in ra]
    return ally, enemy, ra, re


def covers():
    """Extra cover on open ground (south half, mirrored): (kind, x, z, rot, size)."""
    half = [
        ('rocks', -10.0, -455.0, 0, 1), ('rocks', 120.0, -430.0, 0, 1), ('rocks', -60.0, -482.0, 0, 1),
        ('timber', -230.0, -190.0, 0, 1), ('timber', -290.0, -230.0, 90, 1),
        ('gravel', 330.0, -260.0, 0, 1), ('gravel', 410.0, -40.0, 0, 1), ('gravel', 380.0, -300.0, 0, 1),
        ('sleepers', 40.0, -380.0, 0, 1), ('sleepers', -60.0, -150.0, 0, 1),
        ('boulders', 230.0, -330.0, 0, 1), ('boulders', 215.0, -60.0, 0, 1),
        # detail round 2: full-height cover on the open ends of the valley and in the works
        ('railstack', -80.0, -500.0, 0, 1), ('railstack', 110.0, -470.0, 90, 1), ('railstack', 150.0, -380.0, 90, 1),
        ('hut', 150.0, -420.0, 0, 1), ('hut', -74.0, -60.0, 90, 1), ('hut', 62.0, -300.0, 90, 1), ('hut', -34.5, -300.0, 90, 1),
        ('blocks', 385.0, -220.0, 0, 1), ('blocks', 330.0, -290.0, 90, 1), ('blocks', 20.0, -460.0, 0, 1),
        ('excavator', 432.0, -150.0, 200, 1), ('excavator', 438.0, -30.0, 160, 1), ('loader', 352.0, -96.0, 30, 1),
        ('offices', 316.0, -130.0, 0, 1), ('weighbridge', 315.0, -106.0, -18, 1), ('drillrig', 425.0, -95.0, 0, 1),
    ]
    return half + [(k, x, -z, -r, s) for k, x, z, r, s in half]


def grid(step=4.0, half=HALF + 40):
    xs = np.arange(-half, half + 0.1, step)
    X, Z = np.meshgrid(xs, xs)
    return xs, X, Z, ground(X, Z)
