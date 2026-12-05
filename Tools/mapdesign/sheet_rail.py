"""Top-down design sheet for map 5 (mountain rail yard). Usage: python sheet_rail.py out.png"""
import sys
import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle, FancyArrowPatch, Polygon, Wedge
from matplotlib.lines import Line2D
from matplotlib import patheffects as pe
import rail as R
from snow import noise

xs, X, Z, H = R.grid(2.0)
step = xs[1] - xs[0]
gz, gx = np.gradient(H, step)
slope = np.hypot(gx, gz)

# ---- colours: ballast on the yard floor, meadow, pine forest on the slopes, rock, river, quarry gravel
img = np.zeros(H.shape + (3,))
img[:] = np.array([0.45, 0.52, 0.30])
fn = noise(X, Z, 0.01, 4.2)
img = img * (0.9 + 0.15 * fn[..., None])
yard = (X > -175) & (X < 175) & (np.abs(Z) < 470) & (H < 1.0)
img[yard] = np.array([0.52, 0.49, 0.44]) * (0.95 + 0.08 * fn[yard][..., None])
forest = ((H > 34) | ((X < -380) & (H > 25)) | (X > 445)) & (noise(X, Z, 0.012, 7.7) > -0.35)
img[forest] = np.array([0.17, 0.27, 0.15]) * (0.85 + 0.25 * fn[forest][..., None])
quarry = (X > 268) & (X < 445) & (np.abs(Z) < 300) & (H > 10) & (H < 45)
img[quarry] = np.array([0.70, 0.67, 0.60]) * (0.93 + 0.1 * fn[quarry][..., None])
rock = np.clip((slope - 0.55) / 0.5, 0, 1)[..., None]
img = img * (1 - rock) + np.array([0.50, 0.48, 0.45]) * rock
river = H < -0.3
img[river] = np.array([0.30, 0.55, 0.62])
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


# pine trees on the slopes (dots)
rnd = np.random.default_rng(5)
pts = rnd.uniform(-600, 600, (9000, 2))
hgt = R.ground(pts[:, 0], pts[:, 1])
ok = ((hgt > 33) | (pts[:, 0] > 445)) & (noise(pts[:, 0], pts[:, 1], 0.012, 7.7) > -0.35) & ~((pts[:, 0] > 268) & (pts[:, 0] < 445) & (np.abs(pts[:, 1]) < 300))
ok &= ~((pts[:, 0] > -390) & (pts[:, 0] < -232) & (np.abs(pts[:, 1]) < 220))
tp = pts[ok]
r_ = rnd.uniform(2.0, 3.6, len(tp))
ax.scatter(tp[:, 0] + 1.5, tp[:, 1] - 1.5, s=r_ ** 2, c="#00000050", lw=0, zorder=4)
ax.scatter(tp[:, 0], tp[:, 1], s=r_ ** 2, c="#1f3a22", lw=0, zorder=4)

# retaining wall under the village bench
ax.plot([R.WALL_X, R.WALL_X], [-470, 470], color="#c9c2b2", lw=3, zorder=6)
# roads
for name, p in R.roads():
    lw = 4.0
    ax.plot(p[:, 0], p[:, 1], color="#4e4b47", lw=lw, solid_capstyle="round", zorder=6)
    ax.plot(p[:, 0], p[:, 1], color="#8e8a82", lw=lw * 0.45, solid_capstyle="round", zorder=6)
# tracks: main lines run the full length into tunnels, sidings, ladders, the works spur
for x in R.MAIN_X:
    ax.plot([x, x], [-640, 640], color="#2a2622", lw=2.0, zorder=7)
for x, z0, z1 in R.sidings():
    ax.plot([x, x], [z0, z1], color="#2f2a26", lw=1.3, zorder=7)
for p in R.ladders():
    p = np.array(p)
    ax.plot(p[:, 0], p[:, 1], color="#2f2a26", lw=1.0, zorder=7)
for p in R.works_siding():
    p = np.array(p)
    ax.plot(p[:, 0], p[:, 1], color="#2f2a26", lw=1.6, zorder=7)
for s in (1, -1):
    ax.add_patch(Rectangle((-140, s * R.TUNNEL_Z - (0 if s > 0 else 14)), 30, 14, fc="#1a1a1a", ec="#9a958a", lw=2, zorder=9))
# river bridges and footbridges
for x0, z0, x1, z1, k in R.bridges():
    ax.plot([x0, x1], [z0, z1], color="#c8c2b4" if k == 'road' else "#9aa0a4", lw=6 if k == 'road' else 5, zorder=8, solid_capstyle="butt")
    if k == 'truss':
        for t in np.linspace(0, 1, 9):
            ax.plot([x0 + (x1 - x0) * t], [z0 + (z1 - z0) * t], marker='x', ms=5, color="#3a3f42", zorder=9)
for x0, z0, x1, z1 in R.footbridges():
    ax.plot([x0, x1], [z0, z1], color="#d4cfc4", lw=2.2, ls=(0, (3, 1.5)), zorder=10)
# wagons and containers
WC = {'box': "#7a3a28", 'tank': "#2c2f33", 'hopper': "#5c5a50", 'flat': "#8a7454", 'container': "#2f6a8a", 'gondola': "#4a5560"}
for x, z, L, k in R.wagons():
    ax.add_patch(Rectangle((x - 1.5, z - L / 2), 3.0, L, fc=WC[k], ec="#151515", lw=0.4, zorder=9))
TC = {1: "#c27a3a", 2: "#b5532f", 3: "#8e3a22"}
for x, z, t in R.container_stacks():
    ax.add_patch(Rectangle((x - 1.25 + t * 0.4, z - 6.1 - t * 0.4), 2.5, 12.2, fc="#00000060", ec="none", zorder=8))
    ax.add_patch(Rectangle((x - 1.25, z - 6.1), 2.5, 12.2, fc=TC[t], ec="#151515", lw=0.5, zorder=9))
# roundhouse and turntable
rx, rz, rr = R.ROUNDHOUSE
ax.add_patch(Wedge((rx, rz), rr, 200, 520 - 200, width=20, fc="#6a6e72", ec="#20252a", lw=1.0, zorder=9))
for k in range(19):
    a = math.radians(-160 + k * 320 / 18)
    ax.plot([rx + math.cos(a) * R.TURNTABLE_R, rx + math.cos(a) * (rr - 20)], [rz + math.sin(a) * R.TURNTABLE_R, rz + math.sin(a) * (rr - 20)], color="#2f2a26", lw=1.0, zorder=8)
ax.add_patch(Circle((rx, rz), R.TURNTABLE_R, fc="#3d3a36", ec="#b0aaa0", lw=1.5, zorder=9))
ax.plot([rx - R.TURNTABLE_R, rx + R.TURNTABLE_R], [rz, rz], color="#b0aaa0", lw=2, zorder=10)
ax.plot([rx - R.TURNTABLE_R - 40, rx - R.TURNTABLE_R], [rz, rz], color="#2f2a26", lw=1.3, zorder=8)
# buildings
ROOF = {'engineshed': "#5d6268", 'goodsshed': "#6a5a4c", 'coaling': "#8a857a", 'watertower': "#4a4f54", 'signalbox': "#7a3a2e", 'workshop': "#5d6268",
        'gantry': "#d8a23a", 'station': "#7a3a2e", 'stationwing': "#7a3a2e", 'chalet': "#6b4a36", 'hotel': "#5a3f30", 'sawmill': "#5c4a3a",
        'church': "#4f5860", 'crusher': "#7c7a74", 'screen': "#7c7a74", 'hoppers': "#6d6a62", 'stadel': "#5a4a3a", 'shed': "#6d747a", 'silo': "#a8a8a8"}
for x, z, w, d, h, k in R.buildings():
    if k == 'roundhouse':
        continue
    if k == 'gantry':
        for dz in (-4, 4):
            ax.plot([x - w / 2, x + w / 2], [z + dz, z + dz], color=ROOF[k], lw=3, zorder=11)
        continue
    ax.add_patch(Rectangle((x - w / 2 + h * 0.1, z - d / 2 - h * 0.1), w, d, fc="#00000060", ec="none", zorder=8))
    if k in ('watertower', 'silo', 'coaling') and k != 'coaling':
        ax.add_patch(Circle((x, z), w / 2, fc=ROOF[k], ec="#20252a", lw=0.8, zorder=10))
        continue
    ax.add_patch(Rectangle((x - w / 2, z - d / 2), w, d, fc=ROOF[k], ec="#20252a", lw=0.7, zorder=10))
    if k == 'church':
        ax.add_patch(Circle((x - w / 2 + 2, z), 4, fc="#3c454c", ec="#20252a", zorder=11))
# platform at the station
ax.add_patch(Rectangle((-138, -60), 7, 120, fc="#bdb6a6", ec="#6a6458", lw=0.8, zorder=8))
# extra cover
COV = {'rocks': ('o', "#8b8a84", 12), 'boulders': ('o', "#8b8a84", 10), 'timber': ('s', "#a0784a", 10), 'gravel': ('^', "#c9c2b0", 13), 'sleepers': ('s', "#5a4636", 9)}
for k, x, z, r, s_ in R.covers():
    m_, c_, ms = COV[k]
    ax.plot([x], [z], marker=m_, ms=ms, mfc=c_, mec="#1d2125", mew=1.2, zorder=11, ls='none')
leg = [Line2D([], [], marker='s', ms=9, mfc=c, mec="#151515", ls='none', label=lab) for lab, c in
       (("wagon rakes (4-5 m: hip cover)", "#7a3a28"), ("containers 2-3 high (6-9 m: full cover)", "#8e3a22"))]
leg += [Line2D([], [], marker=COV[k][0], ms=9, mfc=COV[k][1], mec="#1d2125", ls='none', label=lab) for k, lab in
        (('rocks', "rock spurs / river boulders"), ('timber', "log piles at the sawmill"), ('gravel', "gravel heaps"), ('sleepers', "stacked sleepers and rails"))]
leg.append(Line2D([], [], color="#d4cfc4", lw=2.2, ls=(0, (3, 1.5)), label="footbridge over the yard"))
lg_ = ax.legend(handles=leg, loc='lower left', bbox_to_anchor=(0.005, 0.035), fontsize=10, facecolor="#1d2125", edgecolor="#3a4046", labelcolor="#dde3e8", title="COVER", title_fontsize=11)
lg_.get_title().set_color("#dde3e8")
lg_.set_zorder(30)


# routes
def route(p, c, lw=4):
    p = np.array(p, float)
    ax.plot(p[:, 0], p[:, 1], color=c, lw=lw, alpha=0.9, solid_capstyle="round", zorder=12,
            path_effects=[pe.withStroke(linewidth=lw + 3, foreground="#000000a0")])
    for i in (len(p) // 3, 2 * len(p) // 3):
        ax.add_patch(FancyArrowPatch(p[i - 1], p[i], arrowstyle="-|>", mutation_scale=24, color=c, lw=0, zorder=13))


west = [(-60, -470), (-160, -420), (-200, -300), (-240, -160), (-280, -60), (-280, 0), (-280, 60), (-240, 160), (-200, 300), (-160, 420), (-60, 470)]
mid = [(0, -470), (-20, -380), (-75, -250), (-75, -110), (-40, -55), (-40, 55), (-75, 110), (-75, 250), (-20, 380), (0, 470)]
east = [(60, -470), (140, -400), (220, -330), (300, -230), (330, -100), (345, 0), (330, 100), (300, 230), (220, 330), (140, 400), (60, 470)]
route(west, GOLD)
route(mid, TEAL)
route(east, PURP)
label(-470, 300, "WEST SLOPE\nstation village on a\nbench 30 m up: chalets,\nhotel, sawmill, church;\nhairpin road from the yard", c=GOLD, size=11)
label(-20, 300, "YARD\nwagon rakes in\nfour bundles, service\nroads between", c=TEAL, size=11)
label(500, -330, "EAST SLOPE\nriver (knee-deep),\ntruss bridges,\ngravel works benches\n16 m and 42 m up", c=PURP, size=11)
label(100, 260, "container\nterminal", c="#ffd9b0", size=10)
label(-300, -40, "church", c="#ffd27a", size=9)
label(R.RIVER_X + 10, 330, "RIVER", c="#cfe8ee", size=10)
for s in (1, -1):
    label(-125, s * (R.TUNNEL_Z - 30), "tunnel", c="#d8d4c8", size=9)
label(-180, 120, "station", c="#ffd27a", size=9)

for x, z, name in R.ZONES:
    ax.add_patch(Circle((x, z), 30, fc="#ffffff22", ec=INK, lw=2.5, zorder=14))
    label(x, z + 46 if name[0] != 'B' else z - 66, name, size=11)

ally, enemy, ra, re = R.bases()
for p, c, name, off in ((ally, BLUE, "YOUR BASE\nvalley floor, south", -1), (enemy, RED, "ENEMY BASE\nvalley floor, north", 1)):
    for x, z in p:
        ax.add_patch(Circle((x, z), 9, fc=c, ec="white", lw=1.2, zorder=15))
    label(p[0][0], p[0][1] + off * 62, name, c=c, size=11)
for p, c in ((ra, BLUE), (re, RED)):
    for x, z in p:
        ax.add_patch(Rectangle((x - 10, z - 10), 20, 20, fc=c, ec="white", lw=1.2, zorder=15))

ax.add_patch(Rectangle((-R.HALF, -R.HALF), 2 * R.HALF, 2 * R.HALF, fill=False, ec=INK, lw=1.2, ls=(0, (6, 4)), alpha=0.7, zorder=16))
label(0, -R.HALF - 22, "BATTLEFIELD EDGE  1.2 km x 1.2 km", size=11)
ax.annotate("", xy=(-600, 620), xytext=(-600, 560), arrowprops=dict(arrowstyle="-|>", color=INK, lw=2), zorder=20)
label(-600, 535, "N", size=12)
ax.plot([400, 600], [-620, -620], color=INK, lw=4, zorder=20)
label(500, -600, "200 m", size=11)

fig.text(0.04, 0.975, "MAP 5  ·  MOUNTAIN RAIL YARD  ·  layout design v2", color=INK, fontsize=26, weight="bold")
fig.text(0.04, 0.962, "Late summer, clear mountain air. A freight yard on a valley floor between pine slopes; snow only on the far peaks.",
         color="#aab2b8", fontsize=14)

# west-east cross-sections
ax2 = fig.add_axes([0.07, 0.05, 0.86, 0.17], facecolor=BG)
for zc, col, lab in ((0.0, "#c9c0ad", "through A, B and C (z = 0)"), (-250.0, "#8e8778", "through the yard (z = -250)")):
    j = np.argmin(np.abs(xs - zc))
    ax2.plot(xs, H[j, :], color=col, lw=2, label=lab)
j = np.argmin(np.abs(xs - 0.0))
prof = H[j, :]
ax2.fill_between(xs, -10, prof, color="#4a4740")
ax2.fill_between(xs, prof, -0.3, where=prof < -0.3, color="#3f8fa8", alpha=0.8, zorder=6)
for x, z, w, d, h, k in R.buildings():
    if abs(z) < max(d / 2, 1) and k not in ('roundhouse',):
        y0 = float(np.interp(x, xs, prof))
        ax2.add_patch(Rectangle((x - w / 2, y0), w, h, fc="#7a3a2e", ec="#20252a", lw=0.6, zorder=4))
ax2.add_patch(Rectangle((R.ROUNDHOUSE[0] - R.ROUNDHOUSE[2], 0), 20, 12, fc="#6a6e72", ec="#20252a", lw=0.6, zorder=4))
ax2.add_patch(Rectangle((R.ROUNDHOUSE[0] + R.ROUNDHOUSE[2] - 20, 0), 20, 12, fc="#6a6e72", ec="#20252a", lw=0.6, zorder=4))
for x in (-80, 222, 400):
    y0 = float(np.interp(x, xs, prof))
    ax2.add_patch(Rectangle((x - 5, y0), 10, 13, fc=TEAL, zorder=7))
ax2.text(222, 17, "robot in the river", color=TEAL, ha="center", fontsize=10)
ax2.text(-80, 17, "robot (13 m)", color=TEAL, ha="center", fontsize=10)
ax2.text(-300, 64, "village bench", color=INK, ha="center", fontsize=10)
ax2.text(400, 58, "works benches", color=INK, ha="center", fontsize=10)
ax2.text(12, 20, "roundhouse", color=INK, ha="center", fontsize=10)
ax2.set_xlim(-640, 640)
ax2.set_ylim(-10, 130)
ax2.legend(loc="upper center", fontsize=10, facecolor=BG, edgecolor="#3a4046", labelcolor=INK)
ax2.set_ylabel("height (m)", color="#aab2b8")
ax2.tick_params(colors="#aab2b8")
for sp in ax2.spines.values():
    sp.set_color("#3a4046")
fig.text(0.07, 0.228, "West-east cross-sections. The yard is flat ballast; a 30 m retaining wall holds up the village bench; the river is knee-deep; the works sit on two benches cut into the east slope.",
         color=INK, fontsize=12)
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "rail_sheet.png", dpi=90, facecolor=BG)
