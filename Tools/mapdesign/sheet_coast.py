"""Top-down design sheet for map 4 (cliff harbour). Usage: python sheet_coast.py out.png"""
import sys
import math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle, FancyArrowPatch, Polygon
from matplotlib import patheffects as pe
import coast as C

xs, X, Z, H = C.grid(2.0)
step = xs[1] - xs[0]
gz, gx = np.gradient(H, step)
slope = np.hypot(gx, gz)

# ---- colours: sea by depth, sand, cliff rock, coastal grass with field patchwork
grass = np.array([0.42, 0.50, 0.30])
img = np.zeros(H.shape + (3,))
img[:] = grass
fn = C.noise(X, Z, 0.006, 4.2)
patch = np.floor((X + 600) / 110.0) + np.floor((Z + 600) / 95.0) * 3
tone = (np.sin(patch * 12.9898) * 43758.5453) % 1.0
img = img * (0.85 + 0.25 * tone[..., None]) + np.array([0.05, 0.03, -0.02]) * (tone[..., None] > 0.6)
img = img * (0.92 + 0.12 * fn[..., None])
sand = (H < 4.0) & (H > -0.3)
img[sand] = np.array([0.80, 0.74, 0.58])
rock = np.clip((slope - 0.6) / 0.6, 0, 1)[..., None]
img = img * (1 - rock) + np.array([0.48, 0.46, 0.43]) * rock
sea = H < 0.0
depth = np.clip(-H / C.WADE, 0, 1)
seac = np.array([0.50, 0.74, 0.72])[None, None, :] * (1 - depth[..., None]) + np.array([0.24, 0.52, 0.60])[None, None, :] * depth[..., None]
deep = np.clip((-H - C.WADE - 1.0) / 10.0, 0, 1)[..., None]
seac = seac * (1 - deep) + np.array([0.08, 0.20, 0.33]) * deep
img[sea] = seac[sea]
surf = (H > -1.2) & (H < 0.0)
img[surf] = np.array([0.82, 0.88, 0.88])

az, alt = np.radians(315), np.radians(35)
lx, ly, lz = np.cos(alt) * np.cos(az), np.sin(alt), np.cos(alt) * np.sin(az)
nx, ny, nz = -gx, np.ones_like(H), -gz
nl = np.sqrt(nx * nx + ny * ny + nz * nz)
shade = np.clip((nx * lx + ny * ly + nz * lz) / nl, 0, 1)
land = ~sea
img[land] = np.clip(img[land] * (0.45 + 0.6 * shade[land][..., None]), 0, 1)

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


# dry-stone field walls and hedges
for p in C.field_walls():
    p = np.array(p)
    ax.plot(p[:, 0], p[:, 1], color="#5c574e", lw=2.2, zorder=5)
    ax.plot(p[:, 0], p[:, 1], color="#a59c8a", lw=0.9, zorder=5)
# windbreak trees and scrub on the plateau
rnd = np.random.default_rng(5)
pts = rnd.uniform(-600, 260, (4000, 2))
hgt = C.ground(pts[:, 0], pts[:, 1])
ok = (hgt > 40) & (C.noise(pts[:, 0], pts[:, 1], 0.01, 6.6) > 0.35) & (np.abs(pts[:, 1]) > 60)
tp = pts[ok]
r_ = rnd.uniform(2.5, 4.5, len(tp))
ax.scatter(tp[:, 0] + 1.5, tp[:, 1] - 1.5, s=r_ ** 2, c="#00000040", lw=0, zorder=4)
ax.scatter(tp[:, 0], tp[:, 1], s=r_ ** 2, c="#2f4a26", lw=0, zorder=4)

# roads and streets
for name, p in C.roads():
    lw = 5.0 if name in ('coast', 'cliff') else 3.6
    ax.plot(p[:, 0], p[:, 1], color="#55524e", lw=lw, solid_capstyle="round", zorder=6)
    ax.plot(p[:, 0], p[:, 1], color="#8e8a82", lw=lw * 0.45, solid_capstyle="round", zorder=6)
# breakwaters and harbour lights
for p in C.breakwaters():
    p = np.array(p)
    ax.plot(p[:, 0], p[:, 1], color="#6f6c66", lw=9, solid_capstyle="round", zorder=7)
    ax.plot(p[:, 0], p[:, 1], color="#a8a49c", lw=4, solid_capstyle="round", zorder=7)
    ax.add_patch(Circle(p[-1], 4, fc="#f2f0e8", ec="#c03a30" if p[-1][1] < 0 else "#2f8a3a", lw=2.5, zorder=8))
# quay edge
ax.plot([131, 131], [-C.TOWN_Z + 20, C.TOWN_Z - 20], color="#c9c4b8", lw=3, zorder=7)
# moored boats
for z in np.arange(-120, 121, 22):
    if abs(z) < 12:
        continue
    ax.add_patch(Polygon([(136, z - 3), (156, z - 3), (160, z), (156, z + 3), (136, z + 3)], fc="#d8d2c4", ec="#3a3a3a", lw=0.6, zorder=8))

# buildings (shadow, wall, roof)
ROOF = {'house': ["#b0553a", "#9a4a35", "#5d6670", "#c06a45"], 'warehouse': ["#6b737a"], 'market': ["#7c8a90"], 'church': ["#4f5860"], 'tower': ["#8a8478"],
        'farmhouse': ["#9a4a35"], 'barn': ["#7a3b2e"], 'windmill': ["#d8d0c0"], 'silo': ["#a8a8a8"]}
rr = np.random.default_rng(9)
for x, z, w, d, h, k in C.town_buildings() + C.farm_buildings():
    ax.add_patch(Rectangle((x - w / 2 + h * 0.12, z - d / 2 - h * 0.12), w, d, fc="#00000055", ec="none", zorder=8))
    if k in ('windmill', 'silo'):
        ax.add_patch(Circle((x, z), w / 2, fc=ROOF[k][0], ec="#20252a", lw=0.8, zorder=9))
        if k == 'windmill':
            for a in (0.4, 0.4 + math.pi / 2):
                ax.plot([x - 14 * math.cos(a), x + 14 * math.cos(a)], [z - 14 * math.sin(a), z + 14 * math.sin(a)], color="#d8d0c0", lw=2, zorder=10)
        continue
    ax.add_patch(Rectangle((x - w / 2, z - d / 2), w, d, fc=ROOF[k][rr.integers(len(ROOF[k]))], ec="#20252a", lw=0.7, zorder=9))
    if k in ('house', 'farmhouse', 'barn', 'church', 'warehouse', 'market'):
        if w >= d:
            ax.plot([x - w / 2, x + w / 2], [z, z], color="#00000055", lw=1, zorder=9)
        else:
            ax.plot([x, x], [z - d / 2, z + d / 2], color="#00000055", lw=1, zorder=9)
# shore village: cottages square to the coast, the sea wall and the slipways
for x, z, w, d, h, k, r in C.shore_buildings():
    cs, sn = math.cos(r), math.sin(r)
    corners = [(x + cs * px - sn * pz, z + sn * px + cs * pz) for px, pz in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
    ax.add_patch(Polygon([(cx_ + h * 0.12, cz_ - h * 0.12) for cx_, cz_ in corners], fc="#00000055", ec="none", zorder=8))
    ax.add_patch(Polygon(corners, fc=ROOF['house'][rr.integers(4)], ec="#20252a", lw=0.7, zorder=9))
for sg in (1, -1):
    zz_ = np.linspace(C.VILLAGE_Z[0] - 5, C.VILLAGE_Z[1] - 15, 60) * sg
    ax.plot(C.coast_x(zz_) - C.SEAWALL, zz_, color="#d8d2c4", lw=2.2, zorder=7)
    for sl in C.SLIPS:
        zs_ = sl * sg
        xs_ = float(C.coast_x(zs_))
        ax.plot([xs_ - C.SEAWALL - 2, xs_ + 1], [zs_, zs_], color="#bdb6a6", lw=4, zorder=7)
    # terrace retaining walls following the contours, and the public stair straight up the hill
    zz2 = np.linspace(C.VILLAGE_Z[0] - 4, C.VILLAGE_Z[1] - 8, 80) * sg
    for dw in C.hill_levels():
        ax.plot(C.coast_x(zz2) - dw, zz2, color="#e8e2d2", lw=1.3, zorder=7, alpha=0.85)
    zst = C.STAIRS_Z * sg
    ax.plot([float(C.coast_x(zst)) - C.HILL_D0 - C.HILL_RUN, float(C.coast_x(zst)) - C.SEAWALL], [zst, zst], color="#f2ecdc", lw=2.4, ls=(0, (1, 1)), zorder=10)
# cover outside the town: hard cover (tors, ruins, pillboxes, containers, wrecks) and light cover
COV = {'tor': ('o', "#8b8a84", 15), 'ruin': ('s', "#a49a86", 11), 'chapel': ('s', "#c2b8a2", 15), 'pillbox': ('h', "#bdb8ac", 11),
       'containers': ('s', "#b5532f", 11), 'tanks': ('o', "#c8ccce", 9), 'sandbags': ('o', "#8a7a5a", 10), 'mast': ('^', "#d8dde0", 10),
       'watertower': ('^', "#bdb8ac", 10), 'haystack': ('s', "#d9b862", 8), 'truck': ('s', "#7a5a3c", 7), 'teeth': ('|', "#e2ded4", 9),
       'wreck': ('D', "#8e4a2c", 14), 'dutchbarn': ('s', "#8f9aa0", 13), 'shed': ('s', "#6d747a", 12), 'slurry': ('o', "#a9a49a", 12), 'balewall': ('s', "#d9b862", 9), 'wreck2': ('D', "#8e4a2c", 11), 'lcraft': ('D', "#6c4a32", 10), 'hedgehogs': ('x', "#e0d6c8", 8)}
for kind, x, z, r, s_ in C.covers():
    m_, c_, ms = COV[kind]
    if kind == 'teeth':
        a_ = math.radians(r)
        L_ = s_ * 1.3
        ax.plot([x - math.cos(a_) * L_, x + math.cos(a_) * L_], [z - math.sin(a_) * L_, z + math.sin(a_) * L_], color=c_, lw=3, ls=(0, (1, 0.6)), zorder=11)
        continue
    ax.plot([x], [z], marker=m_, ms=ms, mfc=c_, mec="#1d2125", mew=1.2, zorder=11, ls='none')
from matplotlib.lines import Line2D
leg = [Line2D([], [], marker=m_, ms=9, mfc=c_, mec="#1d2125", ls='none', label=lab) for lab, (m_, c_, _) in
       (("granite tor", COV['tor']), ("ruined cottage / chapel", COV['ruin']), ("pillbox", COV['pillbox']), ("container stack", COV['containers']),
        ("hay stack / bale wall / lorry", COV['haystack']), ("hay barn / byre / slurry tank", COV['dutchbarn']), ("wrecked trawler / landing craft", COV['wreck']), ("anti-landing hedgehogs", COV['hedgehogs']))]
leg.append(Line2D([], [], color="#e2ded4", lw=3, ls=(0, (1, 0.6)), label="dragon's teeth"))
lg_ = ax.legend(handles=leg, loc='lower left', bbox_to_anchor=(0.005, 0.035), fontsize=10, facecolor="#1d2125", edgecolor="#3a4046", labelcolor="#dde3e8", title="COVER", title_fontsize=11)
lg_.get_title().set_color("#dde3e8")
lg_.set_zorder(30)
# church square paving
ax.add_patch(Rectangle((C.CHURCH[0] + 8, -22), 22, 44, fc="#bdb6a6", ec="#6a6458", lw=1, zorder=7, alpha=0.9))
# coastal batteries on the headlands
for s in (1, -1):
    bx, bz = C.BATT[0], C.BATT[1] * s
    for (dx, dz) in ((-10, -14), (6, 0), (-10, 16)):
        ax.add_patch(Circle((bx + dx, bz + dz), 7, fc="#8c8c84", ec="#3a3a36", lw=1.2, zorder=9))
        ax.plot([bx + dx, bx + dx + 14], [bz + dz, bz + dz + 3 * s], color="#3a3a36", lw=2.5, zorder=10)
    ax.add_patch(Rectangle((bx - 40, bz - 8), 16, 16, fc="#7a7a72", ec="#3a3a36", lw=1, zorder=9))


# routes
def route(p, c, lw=4):
    p = np.array(p, float)
    ax.plot(p[:, 0], p[:, 1], color=c, lw=lw, alpha=0.9, solid_capstyle="round", zorder=12,
            path_effects=[pe.withStroke(linewidth=lw + 3, foreground="#000000a0")])
    for i in (len(p) // 3, 2 * len(p) // 3):
        ax.add_patch(FancyArrowPatch(p[i - 1], p[i], arrowstyle="-|>", mutation_scale=24, color=c, lw=0, zorder=13))


west = [(-70, -480), (-260, -430), (-400, -340), (-460, -220), (-440, -80), (-390, 0), (-440, 80), (-460, 220), (-400, 340), (-260, 430), (-70, 480)]
mid = [(-15, -470), (-70, -380), (-90, -250), (-60, -150), (-20, -78), (40, -40), (40, 40), (-20, 78), (-60, 150), (-90, 250), (-70, 380), (-15, 470)]
shore = [(50, -490), (120, -470), (240, -440), (255, -380), (290, -300), (300, -220), (240, -175), (150, -130), (122, -60), (122, 60), (150, 130), (240, 175), (300, 220), (290, 300), (255, 380), (240, 440), (120, 470), (50, 490)]
route(west, GOLD)
route(mid, TEAL)
route(shore, PURP)
label(-520, 300, "PLATEAU\nopen fields,\nstone walls for\nhull-down cover", c=GOLD, size=11)
label(-30, 330, "TOWN\nterraced streets,\nramps and alleys,\nclose fighting", c=TEAL, size=11)
label(470, -175, "HILLSIDE VILLAGE\nno cliff here: terraces climb\nsmoothly to the plateau,\nhouses on every terrace,\nlanes, a public stair", c=PURP, size=11)

for x, z, name in C.ZONES:
    ax.add_patch(Circle((x, z), 30, fc="#ffffff22", ec=INK, lw=2.5, zorder=14))
    label(x, z + 46, name, size=11)

ally, enemy, ra, re = C.bases()
for p, c, name, off in ((ally, BLUE, "YOUR BASE\nplateau, south", -1), (enemy, RED, "ENEMY BASE\nplateau, north", 1)):
    for x, z in p:
        ax.add_patch(Circle((x, z), 9, fc=c, ec="white", lw=1.2, zorder=15))
    label(p[0][0], p[0][1] + off * 62, name, c=c, size=11)
for p, c in ((ra, BLUE), (re, RED)):
    for x, z in p:
        ax.add_patch(Rectangle((x - 10, z - 10), 20, 20, fc=c, ec="white", lw=1.2, zorder=15))

label(470, 380, "HEADLAND\nold gun battery", c="#d8d4c8", size=10)
label(470, -380, "HEADLAND\nold gun battery", c="#d8d4c8", size=10)
label(225, 0, "HARBOUR\nbreakwaters,\nmoored boats", c="#cfe8ee", size=10)
label(C.CHURCH[0] - 30, 62, "church + bell tower", c="#ffd27a", size=10)
label(C.FARM[0] + 10, C.FARM[1] - 62, "farm + windmill", c=GOLD, size=10)
label(430, 120, "SHALLOWS\nrobots wade in\nleg-deep (max 4.5 m)", c="#e8fbff", size=11)
ax.plot([C.DROP_X, C.DROP_X], [-C.HALF, C.HALF], color="#e8fbff", lw=1.5, ls=(0, (2, 3)), alpha=0.8, zorder=11)
label(560, 0, "DROP-OFF\ndeep sea\nbeyond", c="#cfe8ee", size=10)

ax.add_patch(Rectangle((-C.HALF, -C.HALF), 2 * C.HALF, 2 * C.HALF, fill=False, ec=INK, lw=1.2, ls=(0, (6, 4)), alpha=0.7, zorder=16))
label(0, -C.HALF - 22, "BATTLEFIELD EDGE  1.2 km x 1.2 km", size=11)
ax.annotate("", xy=(-600, 620), xytext=(-600, 560), arrowprops=dict(arrowstyle="-|>", color=INK, lw=2), zorder=20)
label(-600, 535, "N", size=12)
ax.plot([400, 600], [-620, -620], color=INK, lw=4, zorder=20)
label(500, -600, "200 m", size=11)

fig.text(0.04, 0.975, "MAP 4  ·  CLIFF HARBOUR  ·  layout design v7", color=INK, fontsize=26, weight="bold")
fig.text(0.04, 0.962, "Morning, sea wind. A fishing town climbing from its harbour to a church on the cliff top, fields above, beaches below.",
         color="#aab2b8", fontsize=14)

# west-east cross-section through the ramp street (z = -78)
ax2 = fig.add_axes([0.07, 0.05, 0.86, 0.17], facecolor=BG)
for zc, col, lab in ((-78.0, "#c9c0ad", "ramp street (z = -78)"), (-40.0, "#8e8778", "through the terraces (z = -40)"), (-232.0, "#d9a066", "hillside village (z = -232)")):
    j = np.argmin(np.abs(xs - zc))
    prof = H[j, :]
    ax2.plot(xs, prof, color=col, lw=2, label=lab)
j = np.argmin(np.abs(xs + 40.0))
prof = H[j, :]
ax2.fill_between(xs, -24, prof, color="#4a4740")
ax2.fill_between(xs, prof, 0, where=prof < 0, color="#3f8fa8", alpha=0.75, zorder=6)
for x, z, w, d, h, k in C.town_buildings():
    if abs(z + 40.0) < d / 2:
        y0 = float(np.interp(x, xs, prof))
        ax2.add_patch(Rectangle((x - w / 2, y0), w, h, fc="#b0553a", ec="#20252a", lw=0.6, zorder=4))
ax2.axhline(0, color="#9fd0dc", lw=1, alpha=0.8)
for x in (-300, 30, 420):
    y0 = float(np.interp(x, xs, prof))
    ax2.add_patch(Rectangle((x - 5, y0), 10, 13, fc=TEAL, zorder=3))
ax2.text(420, 17, "robot wading", color=TEAL, ha="center", fontsize=10)
ax2.text(-300, 64, "robot (13 m)", color=TEAL, ha="center", fontsize=10)
ax2.text(240, 5, "harbour basin, 1-5 m deep", color="#cfe8ee", ha="center", fontsize=10)
ax2.text(-40, 58, "terraces with retaining walls", color=INK, ha="center", fontsize=10)
ax2.set_xlim(-640, 640)
ax2.set_ylim(-24, 75)
ax2.legend(loc="upper right", facecolor=BG, labelcolor=INK, fontsize=10)
ax2.set_title("West-east cross-section through the town (sea on the right). Terraces step 8-9 m; the ramp streets climb steadily. The sea stays leg-deep (max 4.5 m) out to the drop-off.", color=INK, fontsize=13, loc="left")
ax2.tick_params(colors="#aab2b8")
ax2.set_xlabel("metres (west -> east)", color="#aab2b8")
ax2.set_ylabel("height (m)", color="#aab2b8")
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "coast_sheet.png", dpi=90, facecolor=BG)
