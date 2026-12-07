# =========================================================== geothermal plant, pipelines, well pads, lake, fumaroles
t0 = time.time()
ALUM = wmat('alum', (0.6, 0.61, 0.6), 0.32, metal=0.85, streak=True, var=0.3)
CLAD = wmat('clad', (0.56, 0.6, 0.6), 0.55, metal=0.3, var=0.4)
CLADB = wmat('cladblue', (0.08, 0.2, 0.3), 0.5, metal=0.3, var=0.4)
SULF = wmat('sulphur', (0.75, 0.6, 0.08), 0.85, streak=False, var=0.6)
OCHRE = wmat('ochre', (0.5, 0.25, 0.08), 0.9, streak=False, var=0.6)
BASALT = wmat('basalt', (0.06, 0.055, 0.05), 0.9, streak=False, var=0.5, bumpst=0.6)
GREENT = wmat('transformer', (0.12, 0.2, 0.14), 0.5, metal=0.3, var=0.4)
STEAMS = []


def foot_min(x, z, r):
    """Lowest ground under a rock's footprint, so nothing overhangs a slope in mid-air."""
    a_ = np.linspace(0, 2 * np.pi, 9)[:-1]
    return float(min(gh(x, z), np.min(R.ground(x + r * np.cos(a_), z + r * np.sin(a_)))))




def steam_mat(name, dens):
    m, N, L, b = node_mat(name)
    N.remove(b)
    tc = N.new('ShaderNodeTexCoord')
    vp = N.new('ShaderNodeVolumePrincipled')
    vp.inputs['Color'].default_value = (0.92, 0.93, 0.95, 1)
    ln = N.new('ShaderNodeVectorMath')
    ln.operation = 'LENGTH'
    L.new(tc.outputs['Object'], ln.inputs[0])
    nz_ = N.new('ShaderNodeTexNoise')
    nz_.inputs['Scale'].default_value = 1.6
    nz_.inputs['Detail'].default_value = 5
    nz_.inputs['Roughness'].default_value = 0.6
    L.new(tc.outputs['Object'], nz_.inputs['Vector'])
    fall = rng_map(N, L, ln.outputs['Value'], 0.35, 1.0, 1.0, 0.0)
    puff = rng_map(N, L, nz_.outputs['Fac'], 0.42, 0.68, 0.0, 1.0)
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Object'], sep.inputs[0])
    thin = rng_map(N, L, sep.outputs['Z'], -0.6, 1.0, 1.0, 0.25)            # thinner as it rises
    dn = math_op(N, L, 'MULTIPLY', math_op(N, L, 'MULTIPLY', fall, puff), math_op(N, L, 'MULTIPLY', thin, dens))
    if os.environ.get('STEAMH'):
        vp.inputs['Density'].default_value = dens * 0.3
    else:
        L.new(dn, vp.inputs['Density'])
    L.new(vp.outputs[0], N['Material Output'].inputs['Volume'])
    return m


STEAMV = steam_mat('steam', 0.35)
STEAMT = steam_mat('steamthin', 0.08)
STEAMF = steam_mat('steamfar', 0.004)


_SHELL_MATS = {}
_LUMPS = []


def _shell_mat(dens):
    """Constant-density steam (Cycles pre-scans textured volumes, which cost minutes per view)."""
    key = round(dens, 6)
    if key not in _SHELL_MATS:
        m, N, L, b = node_mat('steamh%g' % key)
        N.remove(b)
        vp = N.new('ShaderNodeVolumePrincipled')
        vp.inputs['Color'].default_value = (0.92, 0.93, 0.95, 1)
        vp.inputs['Density'].default_value = dens
        L.new(vp.outputs[0], N['Material Output'].inputs['Volume'])
        _SHELL_MATS[key] = m
    return _SHELL_MATS[key]


def _lump(k):
    """Lumpy unit ball: an ico sphere pushed in and out by a few smooth waves (a billow outline)."""
    while len(_LUMPS) <= k:
        rr = random.Random(4100 + len(_LUMPS))
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.0)
        o = bpy.context.object
        me = o.data
        waves = [(Vector((rr.gauss(0, 1), rr.gauss(0, 1), rr.gauss(0, 1))).normalized() * rr.uniform(2.0, 4.5), rr.uniform(0, 6.28), rr.uniform(0.05, 0.11)) for _ in range(6)]
        for v in me.vertices:
            p = v.co.normalized()
            v.co = p * (1.0 + sum(a * math.sin(w.dot(p) + ph) for w, ph, a in waves))
        bpy.data.objects.remove(o)
        me.materials.append(_shell_mat(0.01))   # a slot; each object links its own density over it
        _LUMPS.append(me)
    return _LUMPS[k]


def steam(x, z, h0, r, rise, seed, thin=False, lean=(0.0, 0.0), mat=None):
    """A billowing plume: stacked, drifting blobs, each three nested shells of thin constant density
    so the edges fade instead of ending hard; thinner as it rises."""
    if os.environ.get('NOSTEAM'):
        return
    base = 0.0012 if mat is STEAMF else (0.03 if thin else 0.16)
    rr = random.Random(seed)
    n = max(1, int(rise / (r * 2.0)))
    for k in range(n):
        t = (k + 0.5) / n
        rad = r * (1.0 + 1.6 * t) * rr.uniform(0.85, 1.15)
        loc = (x + lean[0] * t * rise + rr.uniform(-r, r) * 0.3, z + lean[1] * t * rise + rr.uniform(-r, r) * 0.3, h0 + t * rise)
        rot = (rr.uniform(0, 6.28), rr.uniform(0, 6.28), rr.uniform(0, 6.28))
        sq = rr.uniform(0.8, 1.1)
        fade = round(1.0 - 0.65 * t, 1)
        lump = rr.randrange(4)
        for sh, part in ((1.0, 0.22), (0.78, 0.3), (0.55, 0.48)):
            o = link(bpy.data.objects.new('steam', _lump(lump)))
            o.location = loc
            o.rotation_euler = rot
            o.scale = (rad * sh, rad * sh, rad * sh * sq)
            o.visible_shadow = False
            o['far'] = mat is STEAMF
            o['mat'] = _shell_mat(base * fade * part).name
            STEAMS.append(o)


def _apply_steam_mats():
    for o in STEAMS:
        if not o.material_slots:
            continue
        o.material_slots[0].link = 'OBJECT'
        o.material_slots[0].material = bpy.data.materials[o['mat']]


def smooth1(v, k=4):
    out = np.copy(v)
    for i in range(len(v)):
        out[i] = np.mean(v[max(0, i - k):i + k + 1])
    return out


GATES = R.pipe_gates()


def pipeline(P, d):
    """Insulated steam line on concrete stands; lifts to 16 m on portals where it crosses a road."""
    xs_, zs_, _, yaw = resample(P, 4.0)
    if len(xs_) < 2:
        return
    gl = R.ground(xs_, zs_)
    r = d / 2
    hp = smooth1(gl, 3) + 2.0 + r
    hp = np.maximum(hp, gl + 1.4 + r)
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(xs_), np.diff(zs_)))])
    for gx_, gz_ in GATES:
        dg = np.hypot(xs_ - gx_, zs_ - gz_)
        if dg.min() > 3.0:
            continue
        sg_ = s[np.argmin(dg)]
        lift = np.clip((20.0 - np.abs(s - sg_)) / 6.0, 0, 1)
        hp = np.maximum(hp, gl + (16.0 + r) * lift + (hp - gl) * (1 - lift))
        for e in (-1, 1):                                        # portal frames either side of the road
            ss = sg_ + e * 13.0
            k = int(np.argmin(np.abs(s - ss)))
            nx_, nz_ = -math.sin(yaw[k]), math.cos(yaw[k])
            for w in (-1, 1):
                cyl(STEEL, (xs_[k] + nx_ * w * 2.2, zs_[k] + nz_ * w * 2.2, gl[k] - 0.3), (xs_[k] + nx_ * w * 2.2, zs_[k] + nz_ * w * 2.2, hp[k] - r - 0.2), 0.3, 6)
            cube((xs_[k], zs_[k], hp[k] - r - 0.35), (0.6, 5.2, 0.5), STEEL, rot=(0, 0, yaw[k]))
            cube((xs_[k], zs_[k], gl[k] - 0.1), (1.6, 6.0, 0.6), CONC, rot=(0, 0, yaw[k]))
    for k in range(len(xs_) - 1):
        p_ = (xs_[k], zs_[k], hp[k])
        q_ = (xs_[k + 1], zs_[k + 1], hp[k + 1])
        cyl(ALUM, p_, q_, r, 14, caps=False)
        if not LITE:
            cyl(ALUM, p_, (p_[0] + (q_[0] - p_[0]) * 0.03, p_[1] + (q_[1] - p_[1]) * 0.03, p_[2] + (q_[2] - p_[2]) * 0.03), r + 0.03, 14)
        if k % 2 == 0 and hp[k] - gl[k] < 6.0:
            cube((xs_[k], zs_[k], (gl[k] - 0.3 + hp[k] - r - 0.15) / 2), (0.55, 0.9, hp[k] - r - gl[k] + 0.15), CONC, rot=(0, 0, yaw[k]))
            cube((xs_[k], zs_[k], hp[k] - r - 0.1), (0.4, d + 0.4, 0.2), STEEL, rot=(0, 0, yaw[k]))
    for kk in (0, len(xs_) - 1):
        cyl(ALUM, (xs_[kk], zs_[kk], hp[kk] - r), (xs_[kk], zs_[kk], hp[kk] + r * 0.2), r * 1.02, 14)


npipe = 0
for P_, d_ in R.pipelines():
    pipeline(P_, d_)
    npipe += 1


# ---- the power plant
def ribbed(T, cx, cy, cz, sx, sy, sz, mat, pitch=0.9):
    box_l(T, mat, (cx, cy, cz), (sx, sy, sz))
    if LITE:
        return
    for t in np.arange(-sy / 2 + 0.4, sy / 2 - 0.2, pitch):
        for e in (-1, 1):
            box_l(T, mat, (cx + e * (sx / 2 + 0.04), cy + t, cz), (0.08, 0.14, sz - 0.1))
    for t in np.arange(-sx / 2 + 0.4, sx / 2 - 0.2, pitch):
        for e in (-1, 1):
            box_l(T, mat, (cx + t, cy + e * (sy / 2 + 0.04), cz), (0.14, 0.08, sz - 0.1))


g0 = gh(0.0, 0.0)
T = T_of(0.0, 0.0, 0.0)
ribbed(T, 0, 0, g0 + 11.0, 34.0, 72.0, 22.0, CLAD)
box_l(T, CLADB, (0, 0, g0 + 3.0), (34.3, 72.3, 6.0))
for e in (-1, 1):
    box_l(T, GLASS, (e * 17.15, 0, g0 + 18.5), (0.06, 66.0, 2.2))
    for t in np.arange(-30.0, 31.0, 10.0):
        box_l(T, DARK, (e * 17.2, t, g0 + 2.9), (0.08, 6.0, 5.6))       # roller doors
gable_roof(T, 34.0, 72.0, g0 + 22.0, 3.0, GALV, CLAD, ov=0.4)
for t in (-20.0, 0.0, 20.0):
    cyl_l(T, GALV, (8.0, t, g0 + 24.0), (8.0, t, g0 + 30.0), 1.3, 12)
    steam(8.0, t, g0 + 31.0, 2.0, 18.0, int(t) + 90, thin=True, lean=(0.4, 0.3))
# control building and its link bridge
building(-42.0, 0.0, 22.0, 18.0, 10.0, 501, wall=CREAM, roof=GALV, pitch=0.12, floors=3, chimneys=False, quoins=False, dormers=False)
# cooling cells: six fan cells on a louvred box, each with its plume
gc_ = gh(62.0, 0.0)
T = T_of(62.0, 0.0, 0.0)
box_l(T, CONC, (0, 0, gc_ + 1.0), (18.4, 96.4, 2.0))
box_l(T, CLAD, (0, 0, gc_ + 9.0), (18.0, 96.0, 14.0))
for j in range(6):
    cyj = -40.0 + j * 16.0
    if not LITE:
        for hh_ in np.arange(gc_ + 2.6, gc_ + 9.5, 0.55):
            for e in (-1, 1):
                box_l(T, DARK, (e * 9.08, cyj, hh_), (0.12, 14.6, 0.32), rot=(e * 0.0, e * 0.5, 0))
    cyl_l(T, GALV, (0, cyj, gc_ + 16.0), (0, cyj, gc_ + 20.5), 5.2, 24, r2=6.0, caps=False)
    cyl_l(T, DARK, (0, cyj, gc_ + 17.0), (0, cyj, gc_ + 17.2), 5.0, 24)
    box_l(T, CLAD, (0, cyj + 7.95, gc_ + 9.0), (18.0, 0.1, 14.0))
    steam(62.0, cyj, gc_ + 23.0, 5.5, 46.0, 200 + j, lean=(0.5, 0.25))
for k in range(28):
    box_l(T, GALV, (9.6 + 0.3, -47.0 + k * 0.3, gc_ + 0.2 + k * 0.56), (1.0, 0.3, 0.06))
# switchyard, transformers, separators, tanks, workshop
for sg in (1, -1):
    x, z = 0.0, sg * 62.0
    g_ = gh(x, z)
    for i in range(3):
        tx = x - 12.0 + i * 12.0
        cube((tx, z - sg * 6.0, g_ + 2.4), (6.0, 4.0, 4.6), GREENT)
        if not LITE:
            for t in np.arange(-2.6, 2.7, 0.5):
                cube((tx + t, z - sg * 8.3, g_ + 2.4), (0.12, 0.6, 3.6), GREENT)
        for b_ in (-1.6, 0.0, 1.6):
            cyl(CREAM, (tx + b_, z - sg * 6.0, g_ + 4.7), (tx + b_, z - sg * 6.0, g_ + 7.0), 0.22, 8, r2=0.12)
    for i in range(4):
        px_ = x - 18.0 + i * 12.0
        for zz_ in (z + sg * 2.0, z + sg * 10.0):
            cyl(GALV, (px_, zz_, g_ - 0.2), (px_, zz_, g_ + 12.0), 0.25, 6)
    for zz_ in (z + sg * 2.0, z + sg * 10.0):
        cube((x, zz_, g_ + 12.0), (38.0, 0.6, 0.8), GALV)
        for i in range(10):
            cyl(CREAM, (x - 17 + i * 3.8, zz_, g_ + 11.6), (x - 17 + i * 3.8, zz_, g_ + 9.8), 0.15, 6)
    for e in range(28):
        a_ = e / 28.0
        wx_ = x - 21.0 + 42.0 * a_
        for zz_ in (z - sg * 12.0, z + sg * 14.0):
            cyl(GALV, (wx_, zz_, g_ - 0.2), (wx_, zz_, g_ + 2.4), 0.04, 4)
            cube((wx_ + 0.75, zz_, g_ + 1.2), (1.5, 0.02, 2.2), MESH)
    # tall separators and their silencers
    for (sx_, sz_, hh_) in ((-60.0, 60.0, 26.0), (-160.0, 160.0, 24.0), (60.0, 160.0, 24.0)):
        z_ = sg * sz_
        g_ = gh(sx_, z_)
        cyl(CONC, (sx_, z_, g_ - 0.3), (sx_, z_, g_ + 3.0), 4.6, 20)
        cyl(ALUM, (sx_, z_, g_ + 3.0), (sx_, z_, g_ + hh_ - 3.0), 3.8, 24)
        cyl(ALUM, (sx_, z_, g_ + hh_ - 3.0), (sx_, z_, g_ + hh_), 3.8, 24, r2=1.2)
        cyl(ALUM, (sx_, z_, g_ + 3.0), (sx_, z_, g_ + 1.0), 3.8, 24, r2=1.5)
        for t in np.arange(g_ + 3.6, g_ + hh_ - 3.0, 3.0):
            cyl(DARK, (sx_, z_, t), (sx_, z_, t + 0.12), 3.86, 24)
        cyl(DARK, (sx_, z_, g_ + hh_ - 4.0), (sx_, z_, g_ + hh_ - 3.8), 5.0, 24)        # top platform
        for k in range(int(hh_ / 0.35)):
            cube((sx_ + 4.0, z_, g_ + 0.3 + k * 0.35), (0.06, 0.55, 0.04), GALV)
        cyl(GALV, (sx_ + 4.0, z_ - 0.3, g_), (sx_ + 4.0, z_ - 0.3, g_ + hh_ - 3.8), 0.04, 4)
        cyl(GALV, (sx_ + 4.0, z_ + 0.3, g_), (sx_ + 4.0, z_ + 0.3, g_ + hh_ - 3.8), 0.04, 4)
    # condensate tank and the workshop
    x, z = 90.0, sg * 70.0
    g_ = gh(x, z)
    cyl(WHITE, (x, z, g_ - 0.2), (x, z, g_ + 12.0), 7.0, 32)
    cyl(WHITE, (x, z, g_ + 12.0), (x, z, g_ + 13.2), 7.05, 32, r2=1.0)
    for k in range(40):
        a_ = k * 0.16
        cube((x + math.cos(a_) * 7.4, z + math.sin(a_) * 7.4, g_ + 0.3 + k * 0.3), (0.9, 0.35, 0.06), GALV, rot=(0, 0, a_ + math.pi / 2))
    shed(-90.0, sg * 45.0, 26.0, 14.0, 7.0, 2.0, CLAD, GALV, 77 + (sg > 0), doors=((-sg, -5.0, 5.0, 5.0), (-sg, 5.0, 5.0, 5.0)))
    # plant roads: lamps and parked vehicles
    for t in np.arange(-110.0, 111.0, 27.5):
        lamp(t, sg * 95.0, 7.0)
    for k in range(3):
        car(-72.0 + k * 3.2, sg * 18.0, math.pi / 2, 600 + k + (sg > 0) * 5)
    van(110.0, sg * 30.0, math.pi / 2, 620 + (sg > 0))
    haul_truck(-118.0, sg * 70.0, math.pi / 2 * sg, 630 + (sg > 0))
print('plant', npipe, round(time.time() - t0, 1), flush=True)

# ---- well pads, silencers and the drilling rig
t0 = time.time()


def silencer(x, z, seed, vent=True):
    g_ = gh(x, z)
    for dx in (-4.0, 4.0):
        cyl(RUSTM, (x + dx, z, g_ - 0.3), (x + dx, z, g_ + 13.0), 3.2, 20, caps=False)
        cyl(DARK, (x + dx, z, g_ + 12.6), (x + dx, z, g_ + 12.8), 3.0, 20)
        for t in (3.0, 7.0, 11.0):
            cyl(DARK, (x + dx, z, g_ + t), (x + dx, z, g_ + t + 0.2), 3.26, 20)
        if vent:
            steam(x + dx, z, g_ + 16.0, 2.6, 22.0, seed + int(dx), thin=True, lean=(0.5, 0.2))
    cyl(RUSTM, (x - 4.0, z, g_ + 4.0), (x + 4.0, z, g_ + 4.0), 1.0, 12)
    cube((x, z, g_ + 0.3), (16.0, 8.0, 0.8), CONC)


def wellhead(x, z, seed):
    g_ = gh(x, z)
    cube((x, z, g_ + 0.05), (3.4, 3.4, 0.3), CONC)
    cyl(STEEL, (x, z, g_ + 0.2), (x, z, g_ + 1.4), 0.55, 12)
    for k, hh_ in enumerate((1.4, 2.2, 3.0)):
        cyl(RED if k == 1 else STEEL, (x, z, g_ + hh_), (x, z, g_ + hh_ + 0.6), 0.42, 12)
        cyl(DARK, (x, z - 0.5, g_ + hh_ + 0.3), (x, z - 0.65, g_ + hh_ + 0.3), 0.32, 12)
    cyl(ALUM, (x, z, g_ + 2.0), (x + 6.0, z, g_ + 2.0), 0.35, 10)
    cyl(ALUM, (x + 6.0, z, g_ + 2.0), (x + 6.0, z + 6.0, g_ + 2.0), 0.35, 10)


def derrick(x, z, g_):
    """Land drilling rig: substructure, drill floor, a 45 m mast, doghouse, pipe rack, mud tanks."""
    for ex in (-1, 1):
        for ez in (-1, 1):
            cube((x + ex * 5.0, z + ez * 5.0, g_ + 4.0), (1.0, 1.0, 8.0), RED)
        cyl(RED, (x + ex * 5.0, z - 5.0, g_ + 0.5), (x + ex * 5.0, z + 5.0, g_ + 7.5), 0.18, 4)
    cube((x, z, g_ + 8.3), (13.0, 13.0, 0.6), RED)
    b0, b1, H_ = 9.0, 2.6, 45.0
    Pp = lambda c, t: (x + c[0] * (b0 + (b1 - b0) * t) / 2, z + c[1] * (b0 + (b1 - b0) * t) / 2, g_ + 8.6 + t * H_)
    cs_ = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for c in cs_:
        cyl(RED, Pp(c, 0.0), Pp(c, 1.0), 0.22, 6)
    for kk in range(12):
        ta, tb = kk / 12, (kk + 1) / 12
        for i in range(4):
            a_, b_ = cs_[i], cs_[(i + 1) % 4]
            if i == 0 and kk < 2:
                continue                                         # V-door opening
            cyl(RED, Pp(a_, ta), Pp(b_, tb), 0.08, 4)
            cyl(RED, Pp(a_, tb), Pp(b_, tb), 0.09, 4)
    cube((x, z, g_ + 8.6 + H_ + 1.2), (3.6, 3.6, 2.4), YELLOW)
    cube((x, z, g_ + 8.6 + H_ * 0.55), (2.0, 1.6, 3.4), YELLOW)       # travelling block
    cyl(STEEL, (x, z, g_ + 8.6 + H_ * 0.55 - 1.7), (x, z, g_ + 8.6), 0.15, 6)
    cube((x + 8.5, z + 3.0, g_ + 10.2), (4.0, 7.0, 3.2), WHITE)       # doghouse
    cube((x + 6.5, z + 3.0, g_ + 10.6), (0.05, 2.0, 1.0), GLASS)
    prof_solid(GALV, [(-6.5, 0.0), (-24.0, 0.0), (-24.0, 1.2), (-6.5, 8.6)], 2.4, lambda v: np.asarray(v, np.float32) + np.array([x, z - 4.0, g_], np.float32))   # catwalk
    for k in range(5):
        for j in range(8):
            cyl(STEEL, (x - 32.0, z - 6.0 + j * 0.42, g_ + 0.6 + k * 0.42), (x - 22.0 - 2.0, z - 6.0 + j * 0.42, g_ + 0.6 + k * 0.42), 0.18, 8)
    for e in (-1, 1):
        cube((x - 28.0, z - 4.5 + e * 3.0, g_ + 0.35), (12.0, 0.4, 0.7), WOODG)
    T = _xf((x, z, g_), (0, 0, 0.0), (1, 1, 1))
    containers(x - 6.0, z - 26.0, 0, 1, 811)


nwell = 0
for (x, z, kind) in R.wellpads():
    if kind == 'rig':
        g_ = gh(x, z)
        derrick(x, z, g_)
        steam(x + 18.0, z - 18.0, g_ + 2.0, 3.0, 14.0, 77, thin=True)
        continue
    rr = random.Random(int(abs(x) + abs(z) * 3))
    for j in range(3):
        wellhead(x - 10.0 + j * 10.0, z, rr.randrange(999))
        nwell += 1
    silencer(x + 2.0, z + (16.0 if z > 0 else -16.0), int(abs(x) + abs(z)))
    cube((x - 18.0, z - 10.0, gh(x - 18.0, z - 10.0) + 1.3), (5.0, 3.0, 2.6), CREAM)
    for k in range(30):
        a_ = k / 30.0 * 2 * math.pi
        px_, pz_ = x + math.cos(a_) * 32.0, z + math.sin(a_) * 32.0
        if abs(math.sin(a_)) < 0.3 and math.cos(a_) > 0:
            continue
        cyl(GALV, (px_, pz_, gh(px_, pz_) - 0.2), (px_, pz_, gh(px_, pz_) + 2.0), 0.05, 4)
for k, (x, z, w, d, h, kind) in enumerate(R.buildings()):
    if kind == 'rigcamp':
        offices(x, z, 0, 900 + k)
    elif kind == 'mudtanks':
        g_ = gh(x, z)
        for j in range(3):
            cube((x, z - 10.0 + j * 10.0, g_ + 1.6), (8.0, 9.0, 3.2), GREENP if j % 2 else DARK)
            cube((x, z - 10.0 + j * 10.0, g_ + 3.3), (8.2, 9.2, 0.15), GALV)
        cube((x - 10.0, z, g_ - 0.15), (8.0, 26.0, 0.4), OCHRE)
    elif kind == 'hut':
        hut(x, z, 90, 950 + k)
    elif kind == 'bathhouse':
        building(x, z, w, d, h, 951, rot=0.0, wall=FIELDST, roof=SLATE2, pitch=0.55, floors=2, quoins=True)
        steam(x + 2.0, z + 6.0, gh(x, z) + h + 4.0, 1.4, 8.0, 952, thin=True)
        # boardwalk out over the sinter to the water
        for t in np.arange(x + w / 2, x + w / 2 + 52.0, 2.0):
            gg = max(gh(t, z), R.WL)
            cube((t + 1.0, z, gg + 0.9), (2.05, 3.0, 0.12), WOODG)
            for e in (-1, 1):
                cyl(WOODG, (t, z + e * 1.4, gg - 0.6), (t, z + e * 1.4, gg + 1.9), 0.08, 5)
            cyl(WOODG, (t, z + 1.4, gg + 1.85), (t + 2.0, z + 1.4, gg + 1.85), 0.04, 4)
            cyl(WOODG, (t, z - 1.4, gg + 1.85), (t + 2.0, z - 1.4, gg + 1.85), 0.04, 4)
print('wells', nwell, round(time.time() - t0, 1), flush=True)

# ---- fumaroles, mud pots and steam over the lake
t0 = time.time()
for k, (x, z, s) in enumerate(R.fumaroles()):
    g_ = gh(x, z)
    rr = random.Random(k + 400)
    for j in range(5):
        blob(rr.choice((SULF, SULF, OCHRE, WHITE)), (x + rr.uniform(-3, 3) * s, z + rr.uniform(-3, 3) * s, g_ - 0.2), (rr.uniform(1.0, 2.6) * s, rr.uniform(1.0, 2.6) * s, rr.uniform(0.3, 0.9) * s), k * 11 + j, sub=1, amp=0.4, flat=0.0)
    if k % 2 == 0:
        steam(x, z, g_ + 2.5 * s, 1.6 * s, 14.0 * s, 500 + k, thin=(k % 4 != 0), lean=(0.5, 0.2))
LX0, LZ0, LR = R.LAKE
for k in range(9):
    a_ = k / 9 * 2 * math.pi
    rad = LR * (0.3 + 0.4 * (k % 3) / 2)
    steam(LX0 + math.cos(a_) * rad, LZ0 + math.sin(a_) * rad, R.WL + 4.0, 9.0, 12.0, 700 + k, thin=True, lean=(0.6, 0.2))
print('steam', len(STEAMS), round(time.time() - t0, 1), flush=True)

# ---- high-voltage line from the switchyard out over the caldera wall, both ways
t0 = time.time()
for sg in (1, -1):
    pyl = [(-30.0, sg * 110.0), (-90.0, sg * 220.0), (-160.0, sg * 350.0), (-230.0, sg * 480.0), (-300.0, sg * 610.0), (-370.0, sg * 740.0)]
    for (x_, z_) in pyl:
        g_ = gh(x_, z_)
        b0, b1, H_ = 8.0, 1.8, 34.0
        Pp = lambda c, t: (x_ + c[0] * (b0 + (b1 - b0) * t) / 2, z_ + c[1] * (b0 + (b1 - b0) * t) / 2, g_ + t * H_)
        cs_ = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        for c in cs_:
            cyl(GALV, Pp(c, -0.02), Pp(c, 1.0), 0.16, 5)
        for kk in range(8):
            ta, tb = kk / 8, (kk + 1) / 8
            for i in range(4):
                a_, b_ = cs_[i], cs_[(i + 1) % 4]
                cyl(GALV, Pp(a_, ta), Pp(b_, tb), 0.06, 4)
                cyl(GALV, Pp(b_, ta), Pp(a_, tb), 0.06, 4)
        cube((x_, z_, g_ + 0.8 * H_), (14.0, 0.6, 0.6), GALV)
        cube((x_, z_, g_ + 0.95 * H_), (10.0, 0.6, 0.6), GALV)
    for (a_, b_) in zip(pyl[:-1], pyl[1:]):
        for e, hh_ in ((-6.5, 0.8), (6.5, 0.8), (-4.6, 0.95), (4.6, 0.95)):
            wire((a_[0] + e, a_[1], gh(*a_) + hh_ * 34 - 2.4), (b_[0] + e, b_[1], gh(*b_) + hh_ * 34 - 2.4), 5.0, 0.035, 10)
print('pylons', round(time.time() - t0, 1), flush=True)

# ---- cover and base kit
t0 = time.time()


def pipe_stack(x, z, rot, seed):
    g_ = gh(x, z)
    T = _xf((x, z, g_), (0, 0, math.radians(rot)), (1, 1, 1))
    for lay in range(3):
        for i in range(4 - lay):
            y_ = -2.1 + i * 1.4 + lay * 0.7
            cyl_l(T, ALUM if (i + lay) % 2 else RUSTM, (-6.0, y_, 0.7 + lay * 1.2), (6.0, y_, 0.7 + lay * 1.2), 0.65, 12)
    for t in (-4.0, 0.0, 4.0):
        box_l(T, WOODG, (t, 0, 0.1), (0.3, 6.0, 0.25))


def block_wall(x, z, rot, seed):
    rr = random.Random(seed)
    g_ = gh(x, z)
    T = _xf((x, z, g_ - 0.1), (0, 0, math.radians(rot)), (1, 1, 1))
    for row in range(7):
        off = 0.8 if row % 2 else 0.0
        for i in range(12):
            t = -9.6 + off + i * 1.6
            if t > 9.6:
                continue
            box_l(T, CONC, (t, 0, 0.4 + row * 0.8), (1.58, 0.8, 0.78), rot=(0, 0, rr.uniform(-0.01, 0.01)))
    for e in (-1, 1):
        for row in range(5):
            box_l(T, CONC, (e * 10.0, 1.6, 0.4 + row * 0.8), (0.8, 2.4, 0.78))


for k, (kind, x, z, rot, s) in enumerate(R.covers()):
    sd = 9000 + k * 17
    rr = random.Random(sd)
    if kind == 'wreck':
        truck(x, z, rot, sd)
        blob(DARK, (x, z, gh(x, z) - 0.3), (6.0, 3.0, 0.15), sd, sub=1, amp=0.3)
    elif kind == 'pipes':
        pipe_stack(x, z, rot, sd)
    elif kind == 'silencer':
        silencer(x, z, sd, vent=(k % 2 == 0))
    elif kind == 'blocks':
        block_wall(x, z, rot, sd)
    elif kind == 'container':
        containers(x, z, rot, 2, sd)
    elif kind == 'boulders':
        for j in range(5):
            bx_, bz_, bs_ = x + rr.uniform(-9, 9), z + rr.uniform(-9, 9), rr.uniform(1.4, 2.2)
            place_tree(ROCKC[rr.randrange(6)], bx_, bz_, bs_, rr.uniform(0, 6.28), (rr.uniform(-0.1, 0.1), rr.uniform(-0.1, 0.1)), sink=0.8 * bs_, base=foot_min(bx_, bz_, 2.2 * bs_))
ally, enemy, ra, re = R.bases()
for sg, pts in ((-1, ally), (1, enemy)):
    containers(-52.0, sg * 548.0, 90 if sg < 0 else -90, 2, 41 + (sg > 0))
    containers(56.0, sg * 552.0, 90 if sg < 0 else -90, 2, 43 + (sg > 0))
    fuel_tanks(95.0, sg * 540.0, 3, 45 + (sg > 0))
    lattice_mast(-92.0, sg * 556.0, 34.0, 47)
    for (bx, bz) in pts[1:]:
        hesco_ring(bx, bz + sg * 14.0, 6.0, int(bx * 3 + bz))
print('covers', round(time.time() - t0, 1), flush=True)

# ---- lava field: basalt boulders on the ridges, moss hummocks, a few dwarf birches and grass by the warm ground
t0 = time.time()
MOSSB = [tree_objects('mossb%d' % k, lambda k=k: TR.bush(860 + k, s=1.2 + 0.2 * k, tint=(0.36, 0.4, 0.26))) for k in range(3)]
BIRCH = [tree_objects('birch%d' % k, lambda k=k: TR.bush(880 + k, s=2.0 + 0.3 * k, tint=(0.3, 0.38, 0.16))) for k in range(3)]
lr = np.random.default_rng(17)


pts = lr.uniform(-640, 640, (26000 if not LITE else 6000, 2))
px, pz = pts[:, 0], pts[:, 1]
hh = R.ground(px, pz)
e = 1.5
sl_ = np.hypot(R.ground(px + e, pz) - R.ground(px - e, pz), R.ground(px, pz + e) - R.ground(px, pz - e)) / (2 * e)
inplant = np.hypot(px, pz * 0.75) < 125
inbase = np.hypot(px, np.abs(pz) - R.BASE_Z) < 85
inlake = np.hypot(px - R.LAKE[0], pz - R.LAKE[1]) < R.LAKE[2] * 1.15
nb_, nm_ = 0, 0
for i in range(len(px)):
    if inplant[i] or inbase[i] or inlake[i]:
        continue
    x, z = float(px[i]), float(pz[i])
    if near_road(x, z, 6):
        continue
    u = lr.random()
    if 0.5 < sl_[i] < 1.1 and u < 0.2:
        sc_ = float(lr.uniform(0.45, 1.05))
        place_tree(ROCKC[int(lr.integers(6))], x, z, sc_, float(lr.uniform(0, 6.28)), (float(lr.uniform(-0.15, 0.15)), float(lr.uniform(-0.15, 0.15))), sink=0.9 * sc_, base=foot_min(x, z, 2.2 * sc_))
        nb_ += 1
    elif u < 0.05:
        sc_ = float(lr.uniform(0.35, 0.9))
        place_tree(ROCKW[int(lr.integers(6))], x, z, sc_, float(lr.uniform(0, 6.28)), (float(lr.uniform(-0.15, 0.15)), 0.0), sink=0.4 * sc_, base=foot_min(x, z, 1.2 * sc_))
        nb_ += 1
    elif u < 0.16 and x > R.flow_front(z) + 5:
        place_tree(MOSSB[int(lr.integers(3))], x, z, float(lr.uniform(0.5, 1.0)), float(lr.uniform(0, 6.28)), sink=0.35)
        nm_ += 1
    elif u < 0.175 and x > R.flow_front(z) + 5:
        place_tree(BIRCH[int(lr.integers(3))], x, z, float(lr.uniform(0.6, 1.1)), float(lr.uniform(0, 6.28)), sink=0.3)
        nm_ += 1
print('lava field', nb_, nm_, round(time.time() - t0, 1), flush=True)
# the volcano beyond the rim keeps smoking
steam(VOLC[0], VOLC[1], 2100.0, 160.0, 1400.0, 999, lean=(0.7, 0.1), mat=STEAMF)
_apply_steam_mats()
