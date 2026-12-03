"""Top-down design sheet for map 2 (flooded downtown). Usage: python sheet_flood.py out.png"""
import sys
import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle, Polygon, FancyArrowPatch
from matplotlib import patheffects as pe
import flood as F

xs, X, Z, H = F.grid(2.0)
img = np.zeros(H.shape + (3,))
deep = np.array([0.12, 0.20, 0.22])
shallow = np.array([0.28, 0.36, 0.36])
dry = np.array([0.50, 0.50, 0.48])
t = np.clip((H - F.RIVER_BED) / (F.STREET - F.RIVER_BED), 0, 1)[..., None]
img[:] = deep * (1 - t) + shallow * t
img[H > 0.2] = dry
# street markings on dry terraces
img = np.clip(img * (0.92 + 0.08 * np.sin(X * 0.05)[..., None] * np.sin(Z * 0.05)[..., None]), 0, 1)

BG, INK, TEAL, RED, BLUE, GOLD = "#14181b", "#e8e4dc", "#3fd0c0", "#e0574a", "#4aa3e0", "#f0c14a"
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


cmap = plt.cm.bone
for b in sorted(F.buildings(), key=lambda b: b.h):
    if b.kind == "rubble":
        ax.add_patch(Rectangle((b.x - b.w / 2, b.z - b.d / 2), b.w, b.d, fc="#6b6258", ec="#3d3833", lw=0.6, hatch="..", zorder=3))
        continue
    s = b.h * 0.12   # shadow offset
    ax.add_patch(Rectangle((b.x - b.w / 2 + s * 0.7, b.z - b.d / 2 - s), b.w, b.d, fc="#00000055", ec="none", zorder=2))
    c = cmap(0.45 + 0.5 * min(1, b.h / 170))
    ec = "#ffb347" if b.kind == "leaning" else "#20252a"
    ax.add_patch(Rectangle((b.x - b.w / 2, b.z - b.d / 2), b.w, b.d, fc=c, ec=ec, lw=1.6 if b.kind == "leaning" else 0.6, zorder=4))

# fallen tower across the river
f = F.FALLEN
dx, dz = f["x1"] - f["x0"], f["z1"] - f["z0"]
L = math.hypot(dx, dz)
nx, nz = -dz / L * f["w"] / 2, dx / L * f["w"] / 2
ax.add_patch(Polygon([(f["x0"] + nx, f["z0"] + nz), (f["x1"] + nx, f["z1"] + nz), (f["x1"] - nx, f["z1"] - nz), (f["x0"] - nx, f["z0"] - nz)],
                     fc="#9aa3a8", ec="#ffb347", lw=2, zorder=5))
for k in range(1, 12):
    t_ = k / 12
    ax.plot([f["x0"] + dx * t_ + nx, f["x0"] + dx * t_ - nx], [f["z0"] + dz * t_ + nz, f["z0"] + dz * t_ - nz], color="#5d666b", lw=1, zorder=6)

# motorway (west) and rail viaduct (east)
for z0, z1, broken in F.motorway_spans():
    if broken:
        ax.add_patch(Rectangle((F.MOTORWAY_X - 15, z0), 30, z1 - z0, fc="none", ec="#ffb347", lw=1.5, ls="--", zorder=6))
        continue
    ax.add_patch(Rectangle((F.MOTORWAY_X - 15, z0), 30, z1 - z0, fc="#8d9196", ec="#2a2e32", lw=0.8, zorder=6))
    ax.plot([F.MOTORWAY_X, F.MOTORWAY_X], [z0 + 3, z1 - 3], color="#e8e4dc", lw=0.8, ls=(0, (4, 4)), zorder=7)
for z0, z1 in F.rail_spans():
    ax.add_patch(Rectangle((F.RAIL_X - 9, z0), 18, z1 - z0, fc="#5b4b42", ec="#2a2e32", lw=0.6, zorder=6))
    for sx in (-4, 4):
        ax.plot([F.RAIL_X + sx, F.RAIL_X + sx], [z0, z1], color="#c0c4c8", lw=0.8, zorder=7)
zr = float(F.river_z(F.RAIL_X))
ax.add_patch(Rectangle((F.RAIL_X - 11, zr - 70), 22, 140, fc="none", ec="#c87c4a", lw=3, zorder=8))

# routes
def route(pts, c, lw=4):
    pts = np.array(pts, float)
    ax.plot(pts[:, 0], pts[:, 1], color=c, lw=lw, alpha=0.9, solid_capstyle="round", zorder=12,
            path_effects=[pe.withStroke(linewidth=lw + 3, foreground="#000000a0")])
    for i in (len(pts) // 3, 2 * len(pts) // 3):
        ax.add_patch(FancyArrowPatch(pts[i - 1], pts[i], arrowstyle="-|>", mutation_scale=24, color=c, lw=0, zorder=13))


route([(-30, -470), (-250, -470), (-400, -420), (-400, -200), (-400, 0), (-400, 200), (-400, 420), (-250, 470), (-30, 470)], GOLD)
route([(0, -470), (0, -350), (-50, -280), (-50, -170), (-24, -120), (18, 118), (50, 170), (50, 280), (0, 350), (0, 470)], TEAL)
route([(30, -470), (250, -470), (395, -420), (395, -200), (395, 0), (395, 200), (395, 420), (250, 470), (30, 470)], "#d98cf0")
label(-520, 280, "WEST\nMOTORWAY\nhigh deck, 15 m up,\ntwo spans collapsed", c=GOLD, size=11)
label(-150, 330, "DOWNTOWN\nflooded streets\nbetween towers", c=TEAL, size=11)
label(520, -280, "EAST\nRAIL VIADUCT\nnarrow steel\nbridge, exposed", c="#d98cf0", size=11)

for x, z, name in F.ZONES():
    ax.add_patch(Circle((x, z), 31, fc="#ffffff22", ec=INK, lw=2.5, zorder=14))
    label(x + (90 if x < -100 else -90 if x > 100 else 75), z + 12, name, size=11)

ally, enemy, ra, re = F.bases()
for pts, c, name, off in ((ally, BLUE, "YOUR BASE\nhill district, dry ground", -1), (enemy, RED, "ENEMY BASE\nstation plaza, dry ground", 1)):
    for x, z in pts:
        ax.add_patch(Circle((x, z), 9, fc=c, ec="white", lw=1.2, zorder=15))
    label(pts[0][0], pts[0][1] + off * 60, name, c=c, size=11)
for pts, c in ((ra, BLUE), (re, RED)):
    for x, z in pts:
        ax.add_patch(Rectangle((x - 10, z - 10), 20, 20, fc=c, ec="white", lw=1.2, zorder=15))

lx, lz = F.LEANING[0], F.LEANING[1]
label(lx + 90, lz - 40, "LEANING TOWER\n170 m, tilted 9°", c="#ffd27a", size=10)
label(-150, -10, "THE RIVER\n14 m deep, impassable", c="#9fd6d6", size=10)
label(80, 60, "FALLEN TOWER\nlies across the river:\nwalk along its side", c="#ffd27a", size=10)
label(0, -380, "flood edge: streets\n2.5 m under water", c="#bfe0e0", size=9)

ax.add_patch(Rectangle((-F.HALF, -F.HALF), 2 * F.HALF, 2 * F.HALF, fill=False, ec=INK, lw=1.2, ls=(0, (6, 4)), alpha=0.7, zorder=16))
label(0, -F.HALF - 22, "BATTLEFIELD EDGE  1.2 km x 1.2 km", size=11)
ax.annotate("", xy=(600, 620), xytext=(600, 560), arrowprops=dict(arrowstyle="-|>", color=INK, lw=2), zorder=20)
label(600, 535, "N", size=12)
ax.plot([-600, -400], [-620, -620], color=INK, lw=4, zorder=20)
label(-500, -600, "200 m", size=11)

fig.text(0.04, 0.975, "MAP 2  ·  FLOODED DOWNTOWN  ·  layout design v1", color=INK, fontsize=26, weight="bold")
fig.text(0.04, 0.962, "Rain, low cloud, grey light. A river burst its banks: every street is under 2.5 m of water, the old river channel is 14 m deep.",
         color="#aab2b8", fontsize=14)

# cross-section north-south at x = -60 (downtown)
ax2 = fig.add_axes([0.07, 0.05, 0.86, 0.17], facecolor=BG)
j = np.argmin(np.abs(xs - (-60)))
prof = H[:, j]
ax2.fill_between(xs, -30, prof, color="#5a5550")
ax2.fill_between(xs, prof, np.maximum(prof, 0), color="#3b7f86", alpha=0.8)
for b in F.buildings():
    if abs(b.x - (-60)) < b.w / 2:
        ax2.add_patch(Rectangle((b.z - b.d / 2, F.STREET if abs(b.z) < F.TERRACE_EDGE else F.TERRACE), b.d, b.h if b.kind != 'rubble' else b.h, fc="#7d858b", ec="#2a2e32", lw=0.6))
for zz in (-520, -250, 250, 520):
    hz = max(np.interp(zz, xs, prof), F.STREET)
    ax2.add_patch(Rectangle((zz - 5, hz), 10, 13, fc=TEAL, zorder=5))
ax2.text(-520, 30, "robot (13 m)", color=TEAL, ha="center", fontsize=10)
ax2.set_xlim(-640, 640)
ax2.set_ylim(-30, 180)
ax2.set_title("North-south cross-section through downtown (south = your base on the left). Water in teal.", color=INK, fontsize=13, loc="left")
ax2.tick_params(colors="#aab2b8")
ax2.set_xlabel("metres (south -> north)", color="#aab2b8")
ax2.set_ylabel("height (m)", color="#aab2b8")
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "flood_sheet.png", dpi=90, facecolor=BG)
