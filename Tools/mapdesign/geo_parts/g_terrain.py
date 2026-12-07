# =========================================================== terrain: caldera floor
t0 = time.time()
STEP = 2.0
xs = np.arange(-R.HALF - 200, R.HALF + 200 + 0.1, STEP)
X, Z = np.meshgrid(xs, xs)
H = R.ground(X, Z)
n = len(xs)
gz, gx = np.gradient(H, STEP)
slope = np.hypot(gx, gz)
A = np.abs(Z)


def poly_dist(P_):
    return C._poly_dist(X, Z, np.asarray(P_, float)[:, :2])


paved = np.zeros_like(H)
dirt = np.zeros_like(H)
for name, p in R.roads():
    d = poly_dist(p)
    if name in ('plant', 'main'):
        paved = np.maximum(paved, 1 - C.smooth(3.6, 4.6, d))
    dirt = np.maximum(dirt, 1 - C.smooth(4.5 if name != 'track' else 3.0, 7.0 if name != 'track' else 5.0, d))
dirt = dirt * (1 - paved)
FN = C.noise(X, Z, 0.02, 4.2)
# ash and gravel: the plant compound, the base flats, the well pads
ash = 1 - C.smooth(110.0, 135.0, np.hypot(X, Z * 0.75) + 12 * FN)
ash = np.maximum(ash, 1 - C.smooth(70.0, 100.0, np.hypot(X, A - R.BASE_Z) + 12 * FN))
for x_, z_, k_ in R.wellpads():
    ash = np.maximum(ash, 1 - C.smooth(34.0, 46.0, np.hypot(X - x_, Z - z_) + 6 * FN))
ash = ash * (1 - paved)
# young lava: the plateau west of the flow front, and the fissure ramparts
fx_ = R.flow_front(Z)
young = C.smooth(fx_ + 2.0, fx_ - 6.0, X)
for p in R.FISSURES:
    for sg in (1, -1):
        young = np.maximum(young, 1 - C.smooth(10.0, 22.0, C._poly_dist(X, Z, np.array([(x, sg * z) for x, z in p]))))
young = young * (1 - ash) * (1 - dirt)
# scoria on the cones
scoria = np.zeros_like(H)
for cx, cz, cr, ch in R.CONES:
    scoria = np.maximum(scoria, 1 - C.smooth(cr * 0.85, cr * 1.05, np.hypot(X - cx, Z - cz) + 8 * FN))
# silica sinter terraces round the lake (also the lake bed, stained green underwater)
DL = np.hypot(X - R.LAKE[0], Z - R.LAKE[1]) / R.LAKE[2] + 0.06 * C.noise(X, Z, 0.02, 7.1)
sinter = (1 - C.smooth(1.12, 1.32, DL + 0.1 * FN))
# moss on the old lava, thinning on ridges and steep ground
moss = C.smooth(-0.2, 0.2, C.noise(X, Z, 0.008, 2.6)) * (1 - C.smooth(0.5, 1.0, slope)) * (1 - ash) * (1 - young) * (1 - sinter) * (1 - dirt)
rock = np.clip((slope - 0.75) / 0.45, 0, 1)
crag = rock * (1.8 * C.noise(X, Z, 0.07, 8.8, 3) + 0.7 * C.noise(X, Z, 0.25, 9.4, 2))
# blocky young lava: rough broken surface
crag = crag + young * (0.5 * np.abs(C.noise(X, Z, 0.18, 3.1, 2)) + 0.25 * C.noise(X, Z, 0.6, 5.2, 1))
co = np.stack([X.ravel(), Z.ravel(), (H - paved * 0.06 + crag).ravel()], 1).astype(np.float32)
i = np.arange(n - 1)
a = (i[None, :] + i[:, None] * n).ravel()
quads = np.stack([a, a + 1, a + n + 1, a + n], 1).astype(np.int32)
me = bpy.data.meshes.new('ground')
me.vertices.add(n * n)
me.vertices.foreach_set('co', co.ravel())
me.loops.add(quads.size)
me.loops.foreach_set('vertex_index', quads.ravel())
me.polygons.add(len(quads))
me.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype=np.int32))
me.polygons.foreach_set('loop_total', np.full(len(quads), 4, dtype=np.int32))
me.update(calc_edges=True)
me.polygons.foreach_set('use_smooth', np.ones(len(quads), dtype=bool))
at = me.color_attributes.new('Mask', 'FLOAT_COLOR', 'POINT')
at.data.foreach_set('color', np.stack([paved.ravel(), rock.ravel(), ash.ravel(), young.ravel()], 1).astype(np.float32).ravel())
at2 = me.color_attributes.new('Mask2', 'FLOAT_COLOR', 'POINT')
at2.data.foreach_set('color', np.stack([moss.ravel(), dirt.ravel(), sinter.ravel(), scoria.ravel()], 1).astype(np.float32).ravel())
g = link(bpy.data.objects.new('ground', me))


def terrain_mat(name='terrain', far=False):
    m, N, L, b = node_mat(name)
    tc = N.new('ShaderNodeTexCoord')
    sp = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Object'], sp.inputs[0])

    def tex(nm, scale):
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (1 / scale,) * 3
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        t = N.new('ShaderNodeTexImage')
        t.image = img(nm)
        L.new(mp.outputs['Vector'], t.inputs['Vector'])
        return t
    gravt = tex('terrain_gravel_albedo.jpg', 4)
    rockt = tex('terrain_rock_albedo.jpg', 7)
    asph = tex('terrain_asphalt_albedo.jpg', 6)
    rubt = tex('terrain_rubble_albedo.jpg', 3)
    cliff = N.new('ShaderNodeTexImage')
    cliff.image = img('terrain_cliff_albedo.jpg')
    cliff.projection = 'BOX'
    cliff.projection_blend = 0.35
    mpc = N.new('ShaderNodeMapping')
    mpc.inputs['Scale'].default_value = (1 / 12.0, 1 / 12.0, 1 / 7.0)
    L.new(tc.outputs['Object'], mpc.inputs['Vector'])
    L.new(mpc.outputs['Vector'], cliff.inputs['Vector'])
    mk = N.new('ShaderNodeVertexColor')
    mk.layer_name = 'Mask'
    s1 = N.new('ShaderNodeSeparateColor')
    L.new(mk.outputs['Color'], s1.inputs[0])
    mk2 = N.new('ShaderNodeVertexColor')
    mk2.layer_name = 'Mask2'
    s2 = N.new('ShaderNodeSeparateColor')
    L.new(mk2.outputs['Color'], s2.inputs[0])
    nz = N.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 0.025
    nz.inputs['Detail'].default_value = 8
    L.new(tc.outputs['Object'], nz.inputs['Vector'])
    fine = N.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value = 0.8
    fine.inputs['Detail'].default_value = 8
    L.new(tc.outputs['Object'], fine.inputs['Vector'])
    # old weathered lava: dark grey-brown basalt rubble
    bas = mixc(N, L, rubt.outputs['Color'], (0.026, 0.024, 0.022), 0.86)
    bas = mixc(N, L, bas, (0.06, 0.045, 0.035), rng_map(N, L, nz.outputs['Fac'], 0.4, 0.7, 0.0, 0.5))
    c = bas
    # woolly grey-green moss carpet
    ms = mixc(N, L, (0.06, 0.075, 0.04), (0.12, 0.135, 0.08), rng_map(N, L, fine.outputs['Fac'], 0.4, 0.65))
    ms = mixc(N, L, ms, (0.06, 0.075, 0.04), rng_map(N, L, nz.outputs['Fac'], 0.55, 0.7, 0.0, 0.6))
    c = mixc(N, L, c, ms, math_op(N, L, 'MULTIPLY', s2.outputs['Red'], rng_map(N, L, fine.outputs['Fac'], 0.3, 0.45, 0.4, 1.0)))
    # young lava: near-black glassy clinker
    yl = mixc(N, L, rockt.outputs['Color'], (0.012, 0.011, 0.011), 0.9)
    c = mixc(N, L, c, yl, mk.outputs['Alpha'])
    # red-brown scoria on the cones
    sc = mixc(N, L, gravt.outputs['Color'], (0.13, 0.04, 0.02), 0.9)
    sc = mixc(N, L, sc, (0.08, 0.05, 0.04), rng_map(N, L, nz.outputs['Fac'], 0.45, 0.65, 0.0, 0.7))
    c = mixc(N, L, c, sc, mk2.outputs['Alpha'])
    # ash and gravel flats: pale grey tephra, darker tyre ruts
    ac = mixc(N, L, gravt.outputs['Color'], (0.085, 0.08, 0.076), 0.8)
    ac = mixc(N, L, ac, (0.05, 0.047, 0.045), rng_map(N, L, fine.outputs['Fac'], 0.58, 0.7, 0.0, 0.5))
    c = mixc(N, L, c, ac, s1.outputs['Blue'])
    c = mixc(N, L, c, mixc(N, L, gravt.outputs['Color'], (0.1, 0.085, 0.07), 0.75), s2.outputs['Green'])
    # silica sinter: white crust with orange and green microbial mats, dark wet lake bed
    sn = mixc(N, L, (0.25, 0.24, 0.22), (0.24, 0.13, 0.05), rng_map(N, L, nz.outputs['Fac'], 0.5, 0.6))
    sn = mixc(N, L, sn, (0.13, 0.17, 0.07), math_op(N, L, 'MULTIPLY', rng_map(N, L, fine.outputs['Fac'], 0.6, 0.7), 0.6))
    sn = mixc(N, L, sn, (0.16, 0.21, 0.18), rng_map(N, L, sp.outputs['Z'], -0.7, -1.4))
    c = mixc(N, L, c, sn, s2.outputs['Blue'])
    # crags
    rk = mixc(N, L, cliff.outputs['Color'], (0.03, 0.028, 0.026), 0.82)
    c = mixc(N, L, c, rk, rng_map(N, L, math_op(N, L, 'ADD', s1.outputs['Green'], rng_map(N, L, nz.outputs['Fac'], 0.4, 0.6, -0.2, 0.2)), 0.35, 0.65))
    rd = mixc(N, L, asph.outputs['Color'], (0.08, 0.08, 0.08), 0.6)
    c = mixc(N, L, c, rd, rng_map(N, L, s1.outputs['Red'], 0.3, 0.8))
    if far:
        hz = sp.outputs['Z']
        c = mixc(N, L, c, (0.03, 0.028, 0.026), rng_map(N, L, hz, 150, 300))
        c = mixc(N, L, c, mixc(N, L, (0.09, 0.05, 0.035), (0.05, 0.045, 0.042), rng_map(N, L, nz.outputs['Fac'], 0.45, 0.6)), rng_map(N, L, hz, 900, 1300))
        snow = rng_map(N, L, math_op(N, L, 'ADD', hz, math_op(N, L, 'MULTIPLY', nz.outputs['Fac'], 400.0)), 2100, 2300)
        c = mixc(N, L, c, (0.8, 0.82, 0.85), snow)
    L.new(c, b.inputs['Base Color'])
    if os.environ.get('TERRDBG') == '1':
        L.new(mk.outputs['Color'], b.inputs['Base Color'])
    if os.environ.get('TERRDBG') == '2':
        L.new(mk2.outputs['Color'], b.inputs['Base Color'])
    if os.environ.get('TERRDBG') == '3':
        L.new(bas, b.inputs['Base Color'])
    if os.environ.get('TERRDBG') == '4':
        for l_ in list(b.inputs['Base Color'].links):
            L.remove(l_)
        b.inputs['Base Color'].default_value = (0.026, 0.024, 0.022, 1)
    L.new(rng_map(N, L, mk.outputs['Alpha'], 0.0, 1.0, 0.96, 0.6), b.inputs['Roughness'])
    b.inputs['Specular IOR Level'].default_value = 0.12
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.5
    L.new(fine.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


TERRM = terrain_mat()
g.data.materials.append(TERRM)

# far land: the caldera wall and beyond it a broad volcanic upland with a big active volcano to the north-east
fx = np.concatenate([np.linspace(-16000, -2100, 46), np.linspace(-2000, 2000, 201), np.linspace(2100, 16000, 46)])
FX, FZ = np.meshgrid(fx, fx)
FH = R.ground(np.clip(FX, -1000, 1000), np.clip(FZ, -1000, 1000))
rd_ = R.rim_d(FX, FZ)
ridged = 1 - np.abs(C.noise(FX, FZ, 0.0004, 3.1, 5))
FH = FH + C.smooth(1000, 4000, rd_) * (150 + 900 * ridged ** 2.0) * (0.6 + 0.4 * C.noise(FX, FZ, 0.00025, 4.4, 2))
VOLC = (3600.0, 5200.0)
dv = np.hypot(FX - VOLC[0], FZ - VOLC[1])
FH = np.maximum(FH, 2300.0 * np.clip(1 - dv / 3200.0, 0, 1) ** 1.5 - 260.0 * C.smooth(380.0, 0.0, dv))
FH = np.where((np.abs(FX) < R.HALF + 190) & (np.abs(FZ) < R.HALF + 190), FH - 80.0, FH)
fn_ = len(fx)
fgz, fgx = np.gradient(FH, fx, fx)
frock = np.clip((np.hypot(fgx, fgz) - 0.6) / 0.4, 0, 1)
fco = np.stack([FX.ravel(), FZ.ravel(), FH.ravel()], 1).astype(np.float32)
fi = np.arange(fn_ - 1)
fa = (fi[None, :] + fi[:, None] * fn_).ravel()
fq = np.stack([fa, fa + 1, fa + fn_ + 1, fa + fn_], 1).astype(np.int32)
fme = bpy.data.meshes.new('far')
fme.vertices.add(fn_ * fn_)
fme.vertices.foreach_set('co', fco.ravel())
fme.loops.add(fq.size)
fme.loops.foreach_set('vertex_index', fq.ravel())
fme.polygons.add(len(fq))
fme.polygons.foreach_set('loop_start', np.arange(0, fq.size, 4, dtype=np.int32))
fme.polygons.foreach_set('loop_total', np.full(len(fq), 4, dtype=np.int32))
fme.update(calc_edges=True)
fme.polygons.foreach_set('use_smooth', np.ones(len(fq), dtype=bool))
z0_ = np.zeros(fn_ * fn_)
fmoss = (C.smooth(-0.3, 0.2, C.noise(FX, FZ, 0.002, 2.6)) * (1 - frock) * C.smooth(900, 400, FH)).ravel()
fat = fme.color_attributes.new('Mask', 'FLOAT_COLOR', 'POINT')
fat.data.foreach_set('color', np.stack([z0_, frock.ravel(), z0_, z0_], 1).astype(np.float32).ravel())
fat2 = fme.color_attributes.new('Mask2', 'FLOAT_COLOR', 'POINT')
fat2.data.foreach_set('color', np.stack([fmoss, z0_, z0_, (C.smooth(1500, 1000, dv)).ravel()], 1).astype(np.float32).ravel())
fo = link(bpy.data.objects.new('far', fme))
fo.data.materials.append(terrain_mat('terrain_far', far=True))
FARH = (fx, FH)

# =========================================================== crater lake: warm milky-blue water over sinter
WL = R.WL
SEAM, SEAV = sea_mats()
SEAM.name = 'lake'
for nd in SEAV.node_tree.nodes:
    if nd.type == 'PRINCIPLED_VOLUME':
        nd.inputs['Color'].default_value = (0.32, 0.62, 0.64, 1)
        nd.inputs['Density'].default_value = 0.4
        nd.inputs['Absorption Color'].default_value = (0.35, 0.8, 0.85, 1)
lx_ = np.arange(R.LAKE[0] - R.LAKE[2] * 1.2, R.LAKE[0] + R.LAKE[2] * 1.2 + 0.1, 2.0)
LX, LZ = np.meshgrid(lx_, lx_ - R.LAKE[0])
LH = R.ground(LX, LZ)
dep = np.clip(WL - LH, 0, 10)
ny_, nx_ = LX.shape
sco = np.stack([LX.ravel(), LZ.ravel(), np.full(LX.size, WL)], 1).astype(np.float32)
ii, jj = np.meshgrid(np.arange(nx_ - 1), np.arange(ny_ - 1))
sa = (ii + jj * nx_).ravel()
sq_ = np.stack([sa, sa + 1, sa + nx_ + 1, sa + nx_], 1).astype(np.int32)
hv = LH.ravel()
keep = (hv[sa] < WL + 0.3) | (hv[sa + 1] < WL + 0.3) | (hv[sa + nx_] < WL + 0.3) | (hv[sa + nx_ + 1] < WL + 0.3)
sq_ = sq_[keep]
sme = bpy.data.meshes.new('lake')
sme.vertices.add(LX.size)
sme.vertices.foreach_set('co', sco.ravel())
sme.loops.add(sq_.size)
sme.loops.foreach_set('vertex_index', sq_.ravel())
sme.polygons.add(len(sq_))
sme.polygons.foreach_set('loop_start', np.arange(0, sq_.size, 4, dtype=np.int32))
sme.polygons.foreach_set('loop_total', np.full(len(sq_), 4, dtype=np.int32))
sme.update(calc_edges=True)
sme.polygons.foreach_set('use_smooth', np.ones(len(sq_), dtype=bool))
sat = sme.color_attributes.new('Depth', 'FLOAT_COLOR', 'POINT')
sat.data.foreach_set('color', np.stack([dep.ravel() + 2.0, np.zeros(LX.size), np.zeros(LX.size), np.ones(LX.size)], 1).astype(np.float32).ravel())
lk = link(bpy.data.objects.new('lake', sme))
lk.data.materials.append(SEAM)
lk.visible_shadow = False
bpy.ops.mesh.primitive_cylinder_add(radius=R.LAKE[2] * 1.05, depth=abs(WL - 0.03 + 6.0), location=(R.LAKE[0], R.LAKE[1], (WL - 0.03 - 6.0) / 2), vertices=64)
wb = bpy.context.object
wb.data.materials.append(SEAV)
print('terrain+lake', round(time.time() - t0, 1), flush=True)
