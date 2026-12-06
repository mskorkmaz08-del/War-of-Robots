"""Top-down design sheet for map 6 (volcanic geothermal plant). Usage: python sheet_geo.py out.png"""
import sys
import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle, FancyArrowPatch
from matplotlib.lines import Line2D
from matplotlib import patheffects as pe
import geo as G
from snow import noise, smooth

xs, X, Z, H = G.grid(2.0)
step = xs[1] - xs[0]
gz, gx = np.gradient(H, step)
slope = np.hypot(gx, gz)

# ---- colours: old lava under grey-green moss, young black lava on the plateau, red scoria cones,
# pale ash around the plant, white and orange silica sinter round the milky-blue lake
fn = noise(X, Z, 0.01, 4.2)
img = np.zeros(H.shape + (3,))
img[:] = np.array([0.20, 0.19, 0.18])
moss = smooth(-0.15, 0.25, noise(X, Z, 0.008, 2.6)) * (1 - smooth(0.4, 0.9, slope))
img = img * (1 - moss[..., None] * 0.8) + np.array([0.38, 0.41, 0.30]) * (moss[..., None] * 0.8)
img = img * (0.88 + 0.18 * fn[..., None])
young = X < G.flow_front(Z) - 2
img[young] = np.array([0.11, 0.105, 0.10]) * (0.9 + 0.2 * fn[young][..., None])
for cx, cz, cr, ch in G.CONES:
    m = np.hypot(X - cx, Z - cz) < cr
    img[m] = np.array([0.36, 0.17, 0.11]) * (0.85 + 0.25 * fn[m][..., None])
ash = (np.hypot(X, Z * 0.75) < 125) | (np.hypot(X, np.abs(Z) - G.BASE_Z) < 90)
img[ash] = np.array([0.45, 0.42, 0.38]) * (0.93 + 0.1 * fn[ash][..., None])
dl = np.hypot(X - G.LAKE[0], Z - G.LAKE[1]) / G.LAKE[2]
sinter = (dl > 0.95) & (dl < 1.6)
img[sinter] = np.array([0.80, 0.76, 0.66]) * (0.9 + 0.1 * fn[sinter][..., None])
ochre = sinter & (noise(X, Z, 0.04, 3.7) > 0.1)
img[ochre] = np.array([0.72, 0.45, 0.2])
water = H < G.WL - 0.05
img[water] = np.array([0.45, 0.72, 0.76]) * (0.92 + 0.1 * fn[water][..., None])
rock = np.clip((slope - 0.7) / 0.5, 0, 1)[..., None]
img = img * (1 - rock) + np.array([0.16, 0.15, 0.15]) * rock
az, alt = np.radians(315), np.radians(35)
lx, ly, lz = np.cos(alt) * np.cos(az), np.sin(alt), np.cos(alt) * np.sin(az)
nx, ny, nz = -gx, np.ones_like(H), -gz
nl = np.sqrt(nx * nx + ny * ny + nz * nz)
shade = np.clip((nx * lx + ny * ly + nz * lz) / nl, 0, 1)
img = np.clip(img * (0.45 + 0.7 * shade[..., None]), 0, 1)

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


# roads
for name, p in G.roads():
    lw = 4.0 if name in ('plant', 'main', 'ramp') else 2.6
    ax.plot(p[:, 0], p[:, 1], color="#4e4b47", lw=lw, solid_capstyle="round", zorder=6)
    ax.plot(p[:, 0], p[:, 1], color="#9a948a", lw=lw * 0.45, solid_capstyle="round", zorder=6)
# steam pipelines with their raised road gates
for p, d in G.pipelines():
    P = np.array(p)
    ax.plot(P[:, 0], P[:, 1], color="#1a1c1e", lw=d * 3.2 + 1.2, zorder=8, solid_capstyle="butt")
    ax.plot(P[:, 0], P[:, 1], color="#c9ccc8", lw=d * 3.2, zorder=8, solid_capstyle="butt")
for x, z in G.pipe_gates():
    ax.add_patch(Rectangle((x - 5, z - 5), 10, 10, fc="none", ec="#f0c14a", lw=1.8, zorder=9))
# well pads
for x, z, k in G.wellpads():
    ax.add_patch(Circle((x, z), 36, fc="#8a847a40", ec="#a8a296", lw=1.2, ls=(0, (4, 2)), zorder=7))
    if k == 'rig':
        ax.add_patch(Rectangle((x - 6, z - 6), 12, 12, fc="#c84a2a", ec="#20252a", lw=1.0, zorder=11))
    else:
        for j in range(3):
            ax.add_patch(Circle((x - 10 + j * 10, z), 3.5, fc="#d8dad6", ec="#20252a", lw=0.8, zorder=11))
# fumaroles: steam
for x, z, s in G.fumaroles():
    ax.add_patch(Circle((x, z), 6 * s, fc="#ffffff55", ec="none", zorder=10))
    ax.add_patch(Circle((x, z), 2.5 * s, fc="#ffffffaa", ec="none", zorder=10))
# buildings
ROOF = {'turbinehall': "#7d8790", 'cooling': "#5f6a72", 'control': "#a0a6aa", 'bathhouse': "#7a5a40", 'switchyard': "#6a6e66",
        'separator': "#d0d2ce", 'workshop': "#6d747a", 'tank': "#c8cac6", 'rigcamp': "#c8a04a", 'mudtanks': "#5a5f64", 'hut': "#7a7470"}
for x, z, w, d, h, k in G.buildings():
    ax.add_patch(Rectangle((x - w / 2 + h * 0.12, z - d / 2 - h * 0.12), w, d, fc="#00000070", ec="none", zorder=9))
    if k in ('separator', 'tank'):
        ax.add_patch(Circle((x, z), w / 2, fc=ROOF[k], ec="#20252a", lw=0.8, zorder=11))
        continue
    ax.add_patch(Rectangle((x - w / 2, z - d / 2), w, d, fc=ROOF[k], ec="#20252a", lw=0.7, zorder=10))
    if k == 'cooling':
        for j in range(6):
            ax.add_patch(Circle((x, z - d / 2 + d / 12 + j * d / 6), 6, fc="#3a4248", ec="#a0a8ae", lw=1, zorder=11))
    if k == 'switchyard':
        for i in range(4):
            for j in range(3):
                ax.plot([x - 15 + i * 10], [z - 8 + j * 8], marker='+', ms=7, color="#e0e0d8", zorder=11)
# extra cover
COV = {'wreck': ('s', "#8a4a2a", 10), 'pipes': ('s', "#c9ccc8", 9), 'silencer': ('o', "#d8dad6", 11), 'blocks': ('s', "#a8a49a", 9),
       'container': ('s', "#3a6a8a", 9), 'boulders': ('o', "#55524e", 10)}
for k, x, z, r, s_ in G.covers():
    m_, c_, ms = COV[k]
    ax.plot([x], [z], marker=m_, ms=ms, mfc=c_, mec="#1d2125", mew=1.2, zorder=11, ls='none')
leg = [Line2D([], [], color="#c9ccc8", lw=4, label="steam pipelines (3-4 m: hip cover)"),
       Line2D([], [], marker='s', ms=9, mfc="none", mec="#f0c14a", ls='none', label="pipe gate 16 m up: robots walk under"),
       Line2D([], [], marker='o', ms=9, mfc="#55524e", mec="#1d2125", ls='none', label="lava ridges, tumuli, spatter walls (6-10 m)"),
       Line2D([], [], marker='o', ms=9, mfc="#d8dad6", mec="#1d2125", ls='none', label="separators, silencers, tanks (full cover)"),
       Line2D([], [], marker='s', ms=9, mfc="#8a4a2a", mec="#1d2125", ls='none', label="wrecked plant trucks, pipe stacks, blocks"),
       Line2D([], [], marker='o', ms=9, mfc="#ffffffaa", mec="none", ls='none', label="fumaroles (steam hides you)")]
lg_ = ax.legend(handles=leg, loc='lower left', bbox_to_anchor=(0.005, 0.035), fontsize=10, facecolor="#1d2125", edgecolor="#3a4046", labelcolor="#dde3e8", title="COVER", title_fontsize=11)
lg_.get_title().set_color("#dde3e8")
lg_.set_zorder(30)


def route(p, c, lw=4):
    p = np.array(p, float)
    ax.plot(p[:, 0], p[:, 1], color=c, lw=lw, alpha=0.9, solid_capstyle="round", zorder=12,
            path_effects=[pe.withStroke(linewidth=lw + 3, foreground="#000000a0")])
    for i in (len(p) // 3, 2 * len(p) // 3):
        ax.add_patch(FancyArrowPatch(p[i - 1], p[i], arrowstyle="-|>", mutation_scale=24, color=c, lw=0, zorder=13))


west = [(-60, -470), (-160, -400), (-230, -290), (-290, -160), (-320, -60), (-320, 0), (-320, 60), (-290, 160), (-230, 290), (-160, 400), (-60, 470)]
mid = [(0, -470), (-20, -380), (0, -260), (-40, -150), (-130, -60), (-130, 60), (-40, 150), (0, 260), (-20, 380), (0, 470)]
east = [(60, -470), (170, -380), (250, -280), (330, -170), (380, -90), (360, 0), (380, 90), (330, 170), (250, 280), (170, 380), (60, 470)]
route(west, GOLD)
route(mid, TEAL)
route(east, PURP)
label(-470, 220, "WEST\nyoung lava flow, a 16 m\nplateau with a blocky\nfront; two scoria cones;\ndrilling rig on its pad", c=GOLD, size=11)
label(-170, -170, "PLANT\nturbine hall, cooling\ncells, separators,\nswitchyard", c=TEAL, size=11)
label(500, -330, "EAST\nfissure ramparts,\nsteaming crater lake\n(waist-deep), silica\nterraces, bath house", c=PURP, size=11)
for cx, cz, cr, ch in G.CONES:
    label(cx, cz, "scoria\ncone", c="#ffb090", size=9)
label(G.LAKE[0] + 10, 70, "LAKE", c="#d8f2f4", size=10)

for x, z, name in G.ZONES:
    ax.add_patch(Circle((x, z), 30, fc="#ffffff22", ec=INK, lw=2.5, zorder=14))
    label(x, z - 50 if name[0] != 'C' else z - 52, name, size=11)

ally, enemy, ra, re = G.bases()
for p, c, name, off in ((ally, BLUE, "YOUR BASE\nash flat, south", -1), (enemy, RED, "ENEMY BASE\nash flat, north", 1)):
    for x, z in p:
        ax.add_patch(Circle((x, z), 9, fc=c, ec="white", lw=1.2, zorder=15))
    label(p[0][0], p[0][1] + off * 62, name, c=c, size=11)
for p, c in ((ra, BLUE), (re, RED)):
    for x, z in p:
        ax.add_patch(Rectangle((x - 10, z - 10), 20, 20, fc=c, ec="white", lw=1.2, zorder=15))

ax.add_patch(Rectangle((-G.HALF, -G.HALF), 2 * G.HALF, 2 * G.HALF, fill=False, ec=INK, lw=1.2, ls=(0, (6, 4)), alpha=0.7, zorder=16))
label(0, -G.HALF - 22, "BATTLEFIELD EDGE  1.2 km x 1.2 km  (caldera wall beyond)", size=11)
ax.annotate("", xy=(-600, 620), xytext=(-600, 560), arrowprops=dict(arrowstyle="-|>", color=INK, lw=2), zorder=20)
label(-600, 535, "N", size=12)
ax.plot([400, 600], [-620, -620], color=INK, lw=4, zorder=20)
label(500, -600, "200 m", size=11)

fig.text(0.04, 0.975, "MAP 6  ·  VOLCANIC GEOTHERMAL PLANT  ·  layout design v1", color=INK, fontsize=26, weight="bold")
fig.text(0.04, 0.962, "Inside an old caldera. Black lava and grey moss, steam from the vents and the plant; a smoking volcano beyond the rim.",
         color="#aab2b8", fontsize=14)

ax2 = fig.add_axes([0.07, 0.05, 0.86, 0.17], facecolor=BG)
for zc, col, lab in ((0.0, "#c9c0ad", "through A, B and C (z = 0)"), (-280.0, "#8e8778", "through the fissure (z = -280)")):
    j = np.argmin(np.abs(xs - zc))
    ax2.plot(xs, H[j, :], color=col, lw=2, label=lab)
j = np.argmin(np.abs(xs - 0.0))
prof = H[j, :]
ax2.fill_between(xs, -10, prof, color="#3a3836")
ax2.fill_between(xs, prof, G.WL, where=prof < G.WL, color="#6fb6c0", alpha=0.85, zorder=6)
for x, z, w, d, h, k in G.buildings():
    if abs(z) < max(d / 2, 1):
        y0 = float(np.interp(x, xs, prof))
        ax2.add_patch(Rectangle((x - w / 2, y0), w, h, fc=ROOF[k], ec="#20252a", lw=0.6, zorder=4))
ax2.add_patch(Rectangle((G.DRILL[0] - 3, G.FLOW_H), 6, 45, fc="#c84a2a", zorder=4))
for x in (-150, 200, 330):
    y0 = max(float(np.interp(x, xs, prof)), -4)
    ax2.add_patch(Rectangle((x - 5, y0), 10, 13, fc=TEAL, zorder=7))
ax2.text(330, 14, "robot in the lake", color=TEAL, ha="center", fontsize=10)
ax2.text(-150, 17, "robot (13 m)", color=TEAL, ha="center", fontsize=10)
ax2.text(-300, 66, "drilling rig", color=INK, ha="center", fontsize=10)
ax2.text(-470, 26, "lava plateau", color=INK, ha="center", fontsize=10)
ax2.text(0, 30, "turbine hall", color=INK, ha="center", fontsize=10)
ax2.set_xlim(-640, 640)
ax2.set_ylim(-10, 90)
ax2.legend(loc="upper center", fontsize=10, facecolor=BG, edgecolor="#3a4046", labelcolor=INK)
ax2.set_ylabel("height (m)", color="#aab2b8")
ax2.tick_params(colors="#aab2b8")
for sp in ax2.spines.values():
    sp.set_color("#3a4046")
fig.text(0.07, 0.228, "West-east cross-sections. The plant sits on a flat ash floor; the lava plateau is 16 m up with ramps through two lava channels; the lake is waist-deep.",
         color=INK, fontsize=12)
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "geo_sheet.png", dpi=90, facecolor=BG)
