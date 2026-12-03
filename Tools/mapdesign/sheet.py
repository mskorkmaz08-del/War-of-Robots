"""Top-down design sheet for map 1 (open-pit mine): shaded terrain, routes,
bases, capture points, landmarks and a north-south cross-section.
Usage: python sheet.py out.png"""
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Ellipse, FancyArrowPatch, Rectangle, Polygon
from matplotlib import patheffects as pe
import mine

xs, X, Z, H, roads = mine.grid(2.0)
step = xs[1] - xs[0]

# ---- colour the land ------------------------------------------------------
gz, gx = np.gradient(H, step)
slope = np.hypot(gx, gz)
inpit = mine.rho(X, Z) < 1.0

dust = np.array([0.64, 0.52, 0.39])
strata = [np.array(c) for c in ([0.66, 0.46, 0.33], [0.58, 0.52, 0.46], [0.70, 0.52, 0.36],
                                 [0.50, 0.44, 0.40], [0.62, 0.42, 0.30], [0.46, 0.42, 0.40], [0.40, 0.38, 0.36])]
col = np.zeros(H.shape + (3,))
col[:] = dust
lvl = np.clip(np.floor(-H / 12.0 + 0.3), 0, 6).astype(int)
for i, c in enumerate(strata):
    m = inpit & (lvl == i)
    col[m] = c
# steep faces: bare darker rock
face = np.clip((slope - 0.5) / 0.8, 0, 1)[..., None]
col = col * (1 - face) + np.array([0.36, 0.31, 0.28]) * face
# spoil heaps: grey-brown waste rock
sp = mine.spoil(X, Z) > 1.0
col[sp] = col[sp] * 0.4 + np.array([0.55, 0.50, 0.45]) * 0.6
# haul roads: pale compacted gravel
for team in (0, 1):
    pts, hs = mine.ramp_path(team)
    _, d = mine._apply_road(H.copy(), X, Z, pts, hs, mine.RAMP_W)
    m = d < mine.RAMP_W * 0.42
    col[m] = col[m] * 0.3 + np.array([0.80, 0.74, 0.64]) * 0.7
# sump lake
cx, cz, rx, rz = mine.SUMP
lake = ((X - cx) / rx) ** 2 + ((Z - cz) / rz) ** 2 < 1.0
lake &= H <= -mine.DEPTH + 0.5
col[lake] = np.array([0.30, 0.52, 0.50])

np.savez_compressed(sys.argv[2] if len(sys.argv) > 2 else "land.npz", xs=xs, H=H, col=col)

# hillshade
az, alt = np.radians(315), np.radians(38)
lx, ly, lz = np.cos(alt) * np.cos(az), np.sin(alt), np.cos(alt) * np.sin(az)
nx, ny, nz = -gx, np.ones_like(H), -gz
nl = np.sqrt(nx * nx + ny * ny + nz * nz)
shade = np.clip((nx * lx + ny * ly + nz * lz) / nl, 0, 1)
# ambient occlusion-ish darkening with depth
depth_dark = 1.0 - 0.25 * np.clip(-H / mine.DEPTH, 0, 1)
img = col * (0.35 + 0.75 * shade[..., None]) * depth_dark[..., None]
img = np.clip(img, 0, 1)

# ---- figure ---------------------------------------------------------------
BG = "#14181b"
INK = "#e8e4dc"
TEAL = "#3fd0c0"
RED = "#e0574a"
BLUE = "#4aa3e0"
GOLD = "#f0c14a"

fig = plt.figure(figsize=(16, 20), facecolor=BG)
ax = fig.add_axes([0.04, 0.27, 0.92, 0.69])
ax.set_facecolor(BG)
ext = [xs[0], xs[-1], xs[0], xs[-1]]
ax.imshow(img, origin="lower", extent=ext, interpolation="bilinear")
ax.set_xlim(-640, 640)
ax.set_ylim(-640, 640)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color("#39424a")

halo = [pe.withStroke(linewidth=4, foreground="#000000c0")]


def label(x, z, text, c=INK, size=13, **kw):
    ax.text(x, z, text, color=c, fontsize=size, ha="center", va="center", weight="bold",
            path_effects=halo, **kw)


# battlefield edge
ax.add_patch(Rectangle((-mine.HALF, -mine.HALF), 2 * mine.HALF, 2 * mine.HALF, fill=False,
                       ec=INK, lw=1.2, ls=(0, (6, 4)), alpha=0.7))
label(0, -mine.HALF - 22, "BATTLEFIELD EDGE  1.2 km x 1.2 km", size=11, alpha=0.8)

# routes
def route(pts, c, text, tx, tz, lw=5):
    pts = np.array(pts, float)
    ax.plot(pts[:, 0], pts[:, 1], color=c, lw=lw, alpha=0.85, solid_capstyle="round",
            path_effects=[pe.withStroke(linewidth=lw + 3, foreground="#000000a0")])
    for i in (len(pts) // 3, 2 * len(pts) // 3):
        a, b = pts[i - 1], pts[i]
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=26, color=c, lw=0))
    label(tx, tz, text, c=c, size=13)


# West: rim road through the plant (long, high ground)
west = [(-40, -470), (-330, -470), (-470, -330), (-505, -150), (-505, 150), (-470, 330), (-330, 470), (-40, 470)]
route(west, GOLD, "WEST RIM ROAD\nlong, high ground,\nplant cover", -560, 230, lw=4)
# Centre: haul ramps down to the floor and up the other side
r0 = mine.ramp_path(0)[0][::25]
r1 = mine.ramp_path(1)[0][::25]
cpts = np.array([(-40, -470), (60, -330)] + [tuple(p) for p in r0] + [(-20, 10)])
route(cpts, TEAL, "", 0, 0, lw=4)
cpts2 = np.array([(40, 470), (-60, 330)] + [tuple(p) for p in r1] + [(20, -10)])
route(cpts2, TEAL, "", 0, 0, lw=4)
label(-150, 200, "THE DIVE\nhaul ramps 72 m down\nto the pit floor", c=TEAL, size=12)
# East: across the Saddle
east = [(40, -470), (230, -380), (230, -240), (230, 0), (230, 240), (230, 380), (-40, 470)]
route(east, "#d98cf0", "THE SADDLE\nrock spine across\nthe pit, 26 m down", 420, -150, lw=4)

# capture points
for x, z, name in mine.ZONES:
    ax.add_patch(Circle((x, z), 31, fc="#ffffff22", ec=INK, lw=2.5))
    label(x, z - 52, name, size=12)

# bases
ally, enemy, ra, re = mine.bases()
for pts, c, name, off in ((ally, BLUE, "YOUR BASE\nmine workshops", -1), (enemy, RED, "ENEMY BASE\nmine workshops", 1)):
    for x, z in pts:
        ax.add_patch(Circle((x, z), 9, fc=c, ec="white", lw=1.2))
    label(pts[0][0], pts[0][1] + off * 55, name, c=c, size=12)
for pts, c in ((ra, BLUE), (re, RED)):
    for x, z in pts:
        ax.add_patch(Rectangle((x - 10, z - 10), 20, 20, fc=c, ec="white", lw=1.2))
label(-420, -515, "reserve", c=BLUE, size=10)
label(420, -515, "reserve", c=BLUE, size=10)
label(420, 515, "reserve", c=RED, size=10)
label(-420, 515, "reserve", c=RED, size=10)

# landmarks
ex, ez, hd = mine.EXCAVATOR
a = np.radians(hd)
ax.add_patch(Rectangle((ex - 22, ez - 18), 44, 36, angle=hd, rotation_point="center", fc="#d8a23a", ec="black", lw=1.5))
ax.plot([ex, ex + np.cos(a) * 110], [ez, ez + np.sin(a) * 110], color="#d8a23a", lw=5,
        path_effects=[pe.withStroke(linewidth=8, foreground="black")])
ax.add_patch(Circle((ex + np.cos(a) * 118, ez + np.sin(a) * 118), 14, fc="none", ec="#d8a23a", lw=4))
label(ex - 10, ez + 70, "BUCKET-WHEEL EXCAVATOR\n95 m tall, 220 m long", c="#ffd27a", size=11)
# conveyor: excavator -> plant -> off-map
cv = np.array([(ex - 10, ez - 10), (-360, 20), (mine.PLANT[0] + 20, mine.PLANT[1] + 10), (-560, 160), (-640, 230)])
ax.plot(cv[:, 0], cv[:, 1], color="#9aa0a6", lw=3, ls=(0, (2, 1)))
label(-590, 120, "conveyor", c="#c8ccd0", size=9)
px, pz = mine.PLANT
for dx, dz, w, h in ((-10, -40, 60, 50), (-40, 30, 28, 28), (5, 40, 28, 28), (40, -5, 22, 70)):
    ax.add_patch(Rectangle((px + dx - w / 2, pz + dz - h / 2), w, h, fc="#7b8288", ec="black", lw=1))
label(px - 10, pz + 95, "CRUSHER PLANT\nsilos, ore bins", size=10)
# sump
label(mine.SUMP[0], mine.SUMP[1], "flooded\nsump", c="#bfeee8", size=9)
# haul trucks / drill rigs (small marks)
rng = np.random.default_rng(4)
for x, z in ((-120, -60), (-60, 80), (40, 70), (120, 40), (-150, 30), (170, -120), (-170, 120), (100, -170)):
    ax.add_patch(Rectangle((x - 6, z - 4), 12, 8, angle=rng.uniform(0, 180), fc="#e8b830", ec="black", lw=0.8))
label(-90, -120, "parked haul trucks\n(cover, crushable)", size=9)
# explosive magazines (mission depots)
for x, z in ((-300, 300), (380, 260), (40, 360)):
    ax.add_patch(Polygon([(x - 9, z - 7), (x + 9, z - 7), (x, z + 9)], fc="#ff6b3d", ec="black"))
label(380, 225, "explosives store", size=9, c="#ffb090")
# spoil heaps
label(-250, -400, "spoil heap", size=10, c="#d8d0c4")
label(250, 400, "spoil heap", size=10, c="#d8d0c4")
label(-480, -250, "spoil", size=9, c="#d8d0c4")

# north arrow + scale bar
ax.annotate("", xy=(600, 620), xytext=(600, 560), arrowprops=dict(arrowstyle="-|>", color=INK, lw=2))
label(600, 535, "N", size=12)
ax.plot([-600, -400], [-620, -620], color=INK, lw=4)
label(-500, -600, "200 m", size=11)

fig.text(0.04, 0.975, "MAP 1  ·  OPEN-PIT MINE  ·  layout design v1", color=INK, fontsize=26, weight="bold")
fig.text(0.04, 0.962, "Team Battle / Domination layout. Late afternoon, dusty haze. Pit 720 m x 600 m, 72 m deep in six 12 m benches.",
         color="#aab2b8", fontsize=14)

# ---- cross-section --------------------------------------------------------
ax2 = fig.add_axes([0.07, 0.05, 0.86, 0.17], facecolor=BG)
j = np.argmin(np.abs(xs - (-40)))
prof = H[:, j]
ax2.fill_between(xs, -100, prof, color="#8a6a50")
ax2.plot(xs, prof, color=INK, lw=1.5)
j2 = np.argmin(np.abs(xs - mine.SPINE_X))
ax2.plot(xs, H[:, j2], color="#d98cf0", lw=2, ls="--", label="along the Saddle (x = 230)")
# robot for scale: ~13 m tall at BattleScale 1.4
for zz in (-520, -40, 520):
    hz = np.interp(zz, xs, prof)
    ax2.add_patch(Rectangle((zz - 5, hz), 10, 13, fc=TEAL))
ax2.text(-520, 35, "robot\n(13 m)", color=TEAL, ha="center", fontsize=10)
ax2.set_xlim(-640, 640)
ax2.set_ylim(-100, 80)
ax2.set_title("North-south cross-section through the centre (south = your base on the left).  Heights drawn about x2.",
              color=INK, fontsize=13, loc="left")
ax2.tick_params(colors="#aab2b8")
for s in ax2.spines.values():
    s.set_color("#39424a")
ax2.set_xlabel("metres (south -> north)", color="#aab2b8")
ax2.set_ylabel("height (m)", color="#aab2b8")
ax2.legend(facecolor=BG, edgecolor="#39424a", labelcolor=INK, loc="upper center")

fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "sheet.png", dpi=90, facecolor=BG)
