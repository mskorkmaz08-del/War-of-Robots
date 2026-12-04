"""Top-down design sheet for map 3 (snowy logging valley). Usage: python sheet_snow.py out.png"""
import sys
import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle, Ellipse, FancyArrowPatch, Polygon
from matplotlib import patheffects as pe
import snow as S

xs, X, Z, H = S.grid(2.0)
step = xs[1] - xs[0]
gz, gx = np.gradient(H, step)
slope = np.hypot(gx, gz)

# ---- colours: snow, rock on steep bits, ice, forest, clear-cut, roads
snowc = np.array([0.90, 0.92, 0.95])
img = np.zeros(H.shape + (3,))
img[:] = snowc
rock = np.clip((slope - 0.45) / 0.4, 0, 1)[..., None]
img = img * (1 - rock * 0.5) + np.array([0.45, 0.45, 0.48]) * rock * 0.5
fd = S.forest_density(X, Z)
img = img * (1 - fd[..., None] * 0.15)                       # snow under trees is shaded
river = np.abs(X - S.river_x(Z)) < S.RIVER_W - 2
img[river] = np.array([0.70, 0.82, 0.88])
cx, cz, rx, rz = S.LAKE
lake = (((X - cx) / rx) ** 2 + ((Z - cz) / rz) ** 2 < 1.0)
img[lake] = np.array([0.66, 0.80, 0.88])
# clear-cut: churned snow with stumps (speckle)
q = ((X - S.CAMP[0]) / 160.0) ** 2 + ((Z - S.CAMP[1]) / 230.0) ** 2
cut = (q < 1.0) & (np.abs(X) > S.FLOOR_W + 30)
rng = np.random.default_rng(3)
speck = rng.random(H.shape) < 0.05
img[cut & speck] = np.array([0.42, 0.33, 0.24])
img[cut & ~speck] = img[cut & ~speck] * 0.96 + np.array([0.05, 0.04, 0.02])

# hillshade
az, alt = np.radians(315), np.radians(35)
lx, ly, lz = np.cos(alt) * np.cos(az), np.sin(alt), np.cos(alt) * np.sin(az)
nx, ny, nz = -gx, np.ones_like(H), -gz
nl = np.sqrt(nx * nx + ny * ny + nz * nz)
shade = np.clip((nx * lx + ny * ly + nz * lz) / nl, 0, 1)
img = np.clip(img * (0.45 + 0.6 * shade[..., None]), 0, 1)

BG, INK, TEAL, RED, BLUE, GOLD, PURP = "#14181b", "#e8e4dc", "#3fd0c0", "#e0574a", "#4aa3e0", "#f0c14a", "#d98cf0"
fig = plt.figure(figsize=(16, 20), facecolor=BG)
ax = fig.add_axes([0.04, 0.27, 0.92, 0.69])
ax.imshow(img, origin="lower", extent=[xs[0], xs[-1], xs[0], xs[-1]])
ax.set_xlim(-640, 640)
ax.set_ylim(-640, 640)
ax.set_xticks([])
ax.set_yticks([])
halo = [pe.withStroke(linewidth=4, foreground="#000000c0")]


def label(x, z, text, c=INK, size=12, **kw):
    ax.text(x, z, text, color=c, fontsize=size, ha="center", va="center", weight="bold", path_effects=halo, zorder=20, **kw)


# forest: pine crowns scattered by density
rnd = np.random.default_rng(11)
pts = rnd.uniform(-640, 640, (26000, 2))
dens = S.forest_density(pts[:, 0], pts[:, 1])
keep = rnd.random(len(pts)) < dens
tp = pts[keep]
r_ = rnd.uniform(2.5, 4.5, len(tp))
ax.scatter(tp[:, 0] + 1.5, tp[:, 1] - 1.5, s=r_ ** 2 * 0.9, c="#00000040", lw=0, zorder=3)
ax.scatter(tp[:, 0], tp[:, 1], s=r_ ** 2 * 0.9, c=np.where(rnd.random(len(tp)) < 0.5, "#1f3a2c", "#2a4a36"), lw=0, zorder=4)

# roads (ploughed, brown-grey)
for name, p in S.roads():
    ax.plot(p[:, 0], p[:, 1], color="#6e6258", lw=4.5, solid_capstyle="round", zorder=5)
    ax.plot(p[:, 0], p[:, 1], color="#9a8d80", lw=2.0, solid_capstyle="round", zorder=5)

# sawmill complex, burner, log decks
for x, z, w, d, h, k in S.sawmill_buildings():
    if k == 'burner':
        ax.add_patch(Circle((x, z), w / 2, fc="#5a4136", ec="#20252a", lw=1, zorder=7))
        continue
    if k == 'chimney':
        ax.add_patch(Circle((x, z), 3, fc="#7a5a4a", ec="#20252a", lw=1, zorder=8))
        continue
    ax.add_patch(Rectangle((x + 3, z - d / 2 - 4), w, d, fc="#00000050", ec="none", zorder=6))
    ax.add_patch(Rectangle((x - w / 2, z - d / 2), w, d, fc="#8a7a6c" if k != 'mill' else "#7a3b2e", ec="#20252a", lw=0.8, zorder=7))
    ax.add_patch(Rectangle((x - w / 2 + 1, z - d / 2 + 1), w - 2, d - 2, fc="#f0f2f5", alpha=0.55, ec="none", zorder=7))   # snow on roofs
for x, z, L, rows, hd in S.log_decks():
    a = math.radians(hd)
    dx, dz = math.cos(a) * L / 2, math.sin(a) * L / 2
    ax.plot([x - dx, x + dx], [z - dz, z + dz], color="#5b3f28", lw=rows * 1.6, solid_capstyle="butt", zorder=7)
    ax.plot([x - dx, x + dx], [z - dz, z + dz], color="#b08a5a", lw=rows * 0.5, solid_capstyle="butt", zorder=7, alpha=0.7)

# dam on the lake's west lip, spillway down to the valley
cx, cz, rx, rz = S.LAKE
ax.plot([cx - rx - 4, cx - rx - 4], [cz - 40, cz + 40], color="#9aa0a6", lw=7, zorder=8)
ax.plot([cx - rx - 4, cx - rx - 4], [cz - 40, cz + 40], color="#c8ccd0", lw=3, zorder=8)
ax.plot([cx - rx - 6, 160, 60], [cz, -10, 0], color="#a9c7d6", lw=2.5, ls=(0, (3, 2)), zorder=6)

# cable yarder tower at the log landing
ax.add_patch(Polygon([(S.CAMP[0] - 6, S.CAMP[1] + 40), (S.CAMP[0] + 6, S.CAMP[1] + 40), (S.CAMP[0], S.CAMP[1] + 52)], fc=GOLD, ec="#20252a", zorder=9))


# routes
def route(p, c, lw=4):
    p = np.array(p, float)
    ax.plot(p[:, 0], p[:, 1], color=c, lw=lw, alpha=0.9, solid_capstyle="round", zorder=12,
            path_effects=[pe.withStroke(linewidth=lw + 3, foreground="#000000a0")])
    for i in (len(p) // 3, 2 * len(p) // 3):
        ax.add_patch(FancyArrowPatch(p[i - 1], p[i], arrowstyle="-|>", mutation_scale=24, color=c, lw=0, zorder=13))


west = [(-30, -480), (-170, -470), (-230, -420), (-280, -330), (-335, -220), (-345, -100), (-330, 0), (-345, 100), (-335, 220), (-280, 330), (-230, 420), (-170, 470), (-30, 480)]
mid = [(0, -480), (-40, -380), (-60, -250), (-30, -140), (0, -60), (0, 60), (30, 140), (60, 250), (40, 380), (0, 480)]
east = [(30, -480), (170, -470), (240, -420), (280, -300), (290, -180), (255, -60), (255, 60), (290, 180), (280, 300), (240, 420), (170, 470), (30, 480)]
route(west, GOLD)
route(mid, TEAL)
route(east, PURP)
label(-520, 250, "WEST RIDGE\nclear-cut slope,\nlong sight lines,\nstumps and log piles", c=GOLD, size=11)
label(-150, 330, "VALLEY FLOOR\nfrozen river,\npine groves,\nlog decks", c=TEAL, size=11)
label(520, -280, "EAST RIDGE\ndense forest,\nclose fighting,\ndam over the lake", c=PURP, size=11)

for x, z, name in S.ZONES:
    ax.add_patch(Circle((x, z), 31, fc="#ffffff22", ec=INK, lw=2.5, zorder=14))
    label(x, z + 48, name, size=11)

ally, enemy, ra, re = S.bases()
for p, c, name, off in ((ally, BLUE, "YOUR BASE\nvalley mouth, south", -1), (enemy, RED, "ENEMY BASE\nvalley head, north", 1)):
    for x, z in p:
        ax.add_patch(Circle((x, z), 9, fc=c, ec="white", lw=1.2, zorder=15))
    label(p[0][0], p[0][1] + off * 60, name, c=c, size=11)
for p, c in ((ra, BLUE), (re, RED)):
    for x, z in p:
        ax.add_patch(Rectangle((x - 10, z - 10), 20, 20, fc=c, ec="white", lw=1.2, zorder=15))

label(cx + 10, cz - 125, "FROZEN LAKE\nice holds robots", c="#bfe0f0", size=10)
label(S.river_x(-300) + 70, -300, "FROZEN RIVER\nshallow, ice cracks\nunder robots", c="#bfe0f0", size=10)
label(85, -125, "SAWMILL\nmill hall, kiln,\nwaste burner", c="#ffd27a", size=10)
label(S.CAMP[0], S.CAMP[1] + 75, "cable yarder tower", c=GOLD, size=10)

ax.add_patch(Rectangle((-S.HALF, -S.HALF), 2 * S.HALF, 2 * S.HALF, fill=False, ec=INK, lw=1.2, ls=(0, (6, 4)), alpha=0.7, zorder=16))
label(0, -S.HALF - 22, "BATTLEFIELD EDGE  1.2 km x 1.2 km", size=11)
ax.annotate("", xy=(600, 620), xytext=(600, 560), arrowprops=dict(arrowstyle="-|>", color=INK, lw=2), zorder=20)
label(600, 535, "N", size=12)
ax.plot([-600, -400], [-620, -620], color=INK, lw=4, zorder=20)
label(-500, -600, "200 m", size=11)

fig.text(0.04, 0.975, "MAP 3  ·  LOGGING VALLEY  ·  layout design v1", color=INK, fontsize=26, weight="bold")
fig.text(0.04, 0.962, "Winter, deep snow, clear cold light. A pine valley with an abandoned sawmill, a frozen river and a dammed lake on the ridge.",
         color="#aab2b8", fontsize=14)

# east-west cross-section through the sawmill (z = 0)
ax2 = fig.add_axes([0.07, 0.05, 0.86, 0.17], facecolor=BG)
j = np.argmin(np.abs(xs - 0.0))
prof = H[j, :]
ax2.fill_between(xs, -10, prof, color="#c9d3dc")
for x0 in np.arange(-600, 600, 9):
    if S.forest_density(np.array(x0), np.array(0.0)) > 0.4:
        y0 = float(np.interp(x0, xs, prof))
        ax2.add_patch(Polygon([(x0 - 3.5, y0), (x0 + 3.5, y0), (x0, y0 + 24)], fc="#2a4a36", ec="none"))
for x, z, w, d, h, k in S.sawmill_buildings():
    if abs(z) < d / 2 + 1 or k == 'burner':
        ax2.add_patch(Rectangle((x - w / 2, float(np.interp(x, xs, prof))), w, h, fc="#8a7a6c", ec="#20252a", lw=0.6))
for x in (-330, -150, 150):
    y0 = float(np.interp(x, xs, prof))
    ax2.add_patch(Rectangle((x - 5, y0), 10, 13, fc=TEAL, zorder=5))
ax2.text(-150, 18, "robot (13 m)", color=TEAL, ha="center", fontsize=10)
ax2.text(330, 50, "lake + dam", color="#bfe0f0", ha="center", fontsize=10)
ax2.text(-330, 55, "log landing", color=GOLD, ha="center", fontsize=10)
ax2.set_xlim(-640, 640)
ax2.set_ylim(-10, 90)
ax2.set_title("East-west cross-section through the sawmill (west on the left). Pines are 20 to 28 m tall: they hide a 13 m robot.", color=INK, fontsize=13, loc="left")
ax2.tick_params(colors="#aab2b8")
ax2.set_xlabel("metres (west -> east)", color="#aab2b8")
ax2.set_ylabel("height (m)", color="#aab2b8")
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "snow_sheet.png", dpi=90, facecolor=BG)
