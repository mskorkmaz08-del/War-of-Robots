"""
Battle-worn steel shader for review renders (Cycles).

Layers, bottom to top: rolled steel plate under the paint (mottling), paint with per-panel
tone, rust bleed, chipped paint at edges and in patches (red-oxide primer ring, bare
steel inside), long scratches, shell impact dents with scorch rings, soot blotches,
dust on the legs, grime in recesses. Bump from chip edges, scratches and dents.

Photo textures are CC0 from ambientCG (https://ambientcg.com): Metal032 (bare steel),
Metal046B (plate mottling), Metal053B (rust bleed), PaintedMetal009 (chip pattern),
Scratches004, Smear004. Put the unzipped 2K-JPG folders in $TEXDIR.
"""
import os, bpy

TEX = os.environ.get('TEXDIR', '/home/user/scratchpad/tex')
_imgs = {}

# Wear profile. 'kept' (default, Mustafa 2026-12-07): a cared-for battle robot, battle marks
# (dents, chips, scratches) but no rust, soot or mud. 'field' = the heavy, dirty first version.
PROFILES = {
    'kept':  dict(RUST=0.0, SOOT=0.0, DUST=0.25, DUST_Z=1.2, SCORCH_R=1.9, SCORCH=0.55, PATCH=0.62, SMALL_CHIPS=0.53,
                  PRIMER=(0.15, 0.16, 0.16, 1), FILM=0.93, STEEL=(0.72, 0.72, 0.73, 1), AO=0.6),
    'field': dict(RUST=0.75, SOOT=0.8, DUST=0.85, DUST_Z=4.2, SCORCH_R=3.2, SCORCH=0.85, PATCH=0.8, SMALL_CHIPS=0.56,
                  PRIMER=(0.2, 0.075, 0.05, 1), FILM=0.7, STEEL=(0.45, 0.45, 0.46, 1), AO=0.85),
}
globals().update(PROFILES[os.environ.get('WEAR_PROFILE', 'kept')])
# per-render overrides, e.g. WEAR_SET="PATCH=0.72,SCORCH=0.7"
for _kv in filter(None, os.environ.get('WEAR_SET', '').split(',')):
    _k, _v = _kv.split('=')
    globals()[_k.strip()] = float(_v)
HITS = 1.0 - float(os.environ.get('WEAR_HITS', '0.5'))   # share of ~1 m cells that carry a shell hit
# Size of every mark relative to the 20 m robots. A 50 m machine is hit by bigger guns and its plates are
# thicker, so WEAR_SCALE=2.5 makes dents, chips, scratches and plate mottling 2.5x larger.
WS = float(os.environ.get('WEAR_SCALE', '1.0'))


def _img(name, kind, colour=False):
    key = (name, kind)
    if key not in _imgs:
        im = bpy.data.images.load(os.path.join(TEX, name, '%s_2K-JPG_%s.jpg' % (name, kind)))
        im.colorspace_settings.name = 'sRGB' if colour else 'Non-Color'
        _imgs[key] = im
    return _imgs[key]


def _sock(node, ident):
    return next(i for i in node.inputs if i.identifier == ident)


class G:
    """Tiny node-graph helper."""
    def __init__(self, nt):
        self.nt = nt

    def n(self, kind, **inputs):
        node = self.nt.nodes.new(kind)
        for k, v in inputs.items():
            if k.startswith('_'):
                setattr(node, k[1:], v)
            elif hasattr(v, 'is_linked') or hasattr(v, 'links'):
                self.nt.links.new(v, node.inputs[k])
            else:
                node.inputs[k].default_value = v
        return node

    def l(self, a, b):
        self.nt.links.new(a, b)

    def math(self, op, a, b=None, clamp=False):
        m = self.nt.nodes.new('ShaderNodeMath'); m.operation = op; m.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                self.l(v, m.inputs[i])
        return m.outputs[0]

    def ramp(self, v, a, b, lo=0.0, hi=1.0):
        r = self.nt.nodes.new('ShaderNodeMapRange'); r.clamp = True
        r.inputs['From Min'].default_value = a; r.inputs['From Max'].default_value = b
        r.inputs['To Min'].default_value = lo; r.inputs['To Max'].default_value = hi
        self.l(v, r.inputs['Value'])
        return r.outputs['Result']

    def mix(self, fac, a, b, blend='MIX'):
        m = self.nt.nodes.new('ShaderNodeMix'); m.data_type = 'RGBA'; m.blend_type = blend; m.clamp_result = True
        for sock, v in (('Factor_Float', fac), ('A_Color', a), ('B_Color', b)):
            inp = _sock(m, sock)
            if isinstance(v, (int, float, tuple)):
                inp.default_value = v
            else:
                self.l(v, inp)
        return m.outputs['Result']

    def fmix(self, fac, a, b):
        m = self.nt.nodes.new('ShaderNodeMix'); m.data_type = 'FLOAT'; m.clamp_factor = True
        for sock, v in (('Factor_Float', fac), ('A_Float', a), ('B_Float', b)):
            inp = _sock(m, sock)
            if isinstance(v, (int, float)):
                inp.default_value = v
            else:
                self.l(v, inp)
        return m.outputs['Result']

    def tex(self, vec, name, kind, colour=False, scale=1.0):
        mp = self.n('ShaderNodeMapping', Vector=vec); mp.inputs['Scale'].default_value = (scale, scale, scale)
        t = self.nt.nodes.new('ShaderNodeTexImage'); t.image = _img(name, kind, colour)
        t.projection = 'BOX'; t.projection_blend = 0.25
        self.l(mp.outputs['Vector'], t.inputs['Vector'])
        return t

    def noise(self, vec, scale, detail=4.0, rough=0.5):
        t = self.n('ShaderNodeTexNoise', Vector=vec, Scale=scale, Detail=detail, Roughness=rough)
        return t.outputs['Fac']


def battle(mname, chips=True, steel_frame=False):
    mat = bpy.data.materials[mname]
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    col = tuple(bsdf.inputs['Base Color'].default_value)
    g = G(nt)
    tc = g.n('ShaderNodeTexCoord')
    obj = tc.outputs['Object']
    geo = g.n('ShaderNodeNewGeometry')
    wpos = geo.outputs['Position']
    if WS != 1.0:
        obj = g.n('ShaderNodeVectorMath', _operation='SCALE', Vector=obj, Scale=1.0 / WS).outputs['Vector']
        wpos = g.n('ShaderNodeVectorMath', _operation='SCALE', Vector=wpos, Scale=1.0 / WS).outputs['Vector']
    oi = g.n('ShaderNodeObjectInfo')

    # --- paint over rolled steel: per-panel tone and plate mottling
    tone = g.ramp(oi.outputs['Random'], 0, 1, 0.86, 1.08)
    mott = g.tex(obj, 'Metal046B', 'Color', colour=True, scale=0.35)
    mott_v = g.ramp(mott.outputs['Color'], 0.08, 0.4, 0.84, 1.06)
    k = g.math('MULTIPLY', tone, mott_v)
    paint = g.mix(1.0, col, g.n('ShaderNodeCombineColor', Red=k, Green=k, Blue=k).outputs['Color'], 'MULTIPLY')

    # --- rust bleed from the plate seams, only on some panels
    rb = g.tex(obj, 'Metal053B', 'Color', colour=True, scale=0.3)
    sep = g.n('ShaderNodeSeparateColor', Color=rb.outputs['Color'])
    rust_m = g.ramp(g.math('SUBTRACT', sep.outputs['Red'], sep.outputs['Blue']), 0.06, 0.25)
    where = g.ramp(g.noise(wpos, 0.35, 2), 0.46, 0.6)
    rust_m = g.math('MULTIPLY', rust_m, where)
    rust_c = g.tex(obj, 'Rust004', 'Color', colour=True, scale=0.5).outputs['Color']
    paint = g.mix(g.math('MULTIPLY', rust_m, RUST), paint, rust_c)

    # --- soot blotches from fire and blasts
    soot = g.ramp(g.noise(wpos, 0.45, 6, 0.6), 0.49, 0.66, 0.0, SOOT)

    # --- dust and dried mud on the lower legs (world height)
    sepz = g.n('ShaderNodeSeparateXYZ', Vector=wpos)
    dust = g.math('MULTIPLY', g.ramp(sepz.outputs['Z'], DUST_Z, 0.1), g.ramp(g.noise(wpos, 1.6, 6, 0.65), 0.35, 0.65))
    dust = g.math('MULTIPLY', dust, DUST)

    # --- impacts: sparse dents with a scorched ring and bare metal at the centre
    vor = g.n('ShaderNodeTexVoronoi', Vector=wpos, Scale=0.9)
    vor.feature = 'F1'
    sepv = g.n('ShaderNodeSeparateColor', Color=vor.outputs['Color'])
    live = g.ramp(sepv.outputs['Red'], HITS, HITS + 0.01)  # ~50% of cells (about 1 m across) carry a hit
    rad = g.ramp(sepv.outputs['Green'], 0, 1, 0.08, 0.2)  # 11-28 cm craters at battle scale
    d = vor.outputs['Distance']
    dent = g.math('MULTIPLY', live, g.ramp(g.math('DIVIDE', d, rad), 1.0, 0.0))            # 1 at the centre
    ring = g.math('MULTIPLY', live, g.ramp(g.math('DIVIDE', d, rad), SCORCH_R, 1.0))       # scorch ring around the dent
    core = g.math('MULTIPLY', live, g.ramp(g.math('DIVIDE', d, rad), 0.55, 0.4))           # bare torn metal

    # --- chips: worn edges + patchy chips from a real chipped-paint pattern
    steel = g.tex(obj, 'Metal032', 'Color', colour=True, scale=0.5).outputs['Color']
    steel = g.mix(1.0, steel, STEEL, 'MULTIPLY')
    chip = None
    if chips:
        bev = g.n('ShaderNodeBevel', Radius=0.07 * WS); bev.samples = 8
        dp = g.n('ShaderNodeVectorMath', _operation='DOT_PRODUCT')
        g.l(bev.outputs['Normal'], dp.inputs[0]); g.l(geo.outputs['Normal'], dp.inputs[1])
        edge = g.ramp(dp.outputs['Value'], 0.995, 0.9)
        pm = g.tex(obj, 'PaintedMetal009', 'Color', colour=True, scale=1.1)
        sp = g.n('ShaderNodeSeparateColor', Color=pm.outputs['Color'])
        patt = g.ramp(g.math('SUBTRACT', sp.outputs['Red'], sp.outputs['Green']), -0.05, 0.25)   # rust areas of the pattern
        n3 = g.noise(wpos, 9, 10, 0.7)
        chipv = g.math('ADD', g.math('MULTIPLY', edge, g.math('ADD', n3, 0.15)),
                       g.math('MULTIPLY', patt, g.ramp(g.noise(wpos, 0.5, 2), 0.4, 0.56, 0.0, PATCH)))
        chipv = g.math('ADD', chipv, g.math('MULTIPLY', ring, 0.35))
        # small stone and shrapnel chips everywhere (2-6 cm), so no panel is factory clean
        pm2 = g.tex(obj, 'PaintedMetal009', 'Color', colour=True, scale=3.2)
        sp2 = g.n('ShaderNodeSeparateColor', Color=pm2.outputs['Color'])
        chipv = g.math('MAXIMUM', chipv, g.ramp(g.math('SUBTRACT', sp2.outputs['Red'], sp2.outputs['Green']), 0.12, 0.3, 0.0, SMALL_CHIPS))
        primer = g.ramp(chipv, 0.42, 0.46)
        chip = g.ramp(chipv, 0.5, 0.54)
        chip = g.math('MAXIMUM', chip, core)
        paint = g.mix(primer, paint, PRIMER)
        paint = g.mix(chip, paint, steel)
    else:
        chip = core
        paint = g.mix(core, paint, steel)

    # --- scratches: long gouges through the paint, in patches
    sc = g.tex(obj, 'Scratches004', 'Color', scale=0.45)
    scr = g.math('MULTIPLY', g.ramp(sc.outputs['Color'], 0.22, 0.5), g.ramp(g.noise(wpos, 0.8, 3), 0.4, 0.56))
    paint = g.mix(g.math('MULTIPLY', scr, 0.8), paint, g.mix(0.5, steel, paint))

    # --- scorch, soot and dust over everything
    paint = g.mix(g.math('MAXIMUM', g.math('MULTIPLY', ring, SCORCH), soot), paint, (0.018, 0.016, 0.015, 1))
    paint = g.mix(dust, paint, (0.3, 0.255, 0.2, 1))

    # --- a film of dirt and smears over every panel
    sm0 = g.tex(obj, 'Smear004', 'Color', scale=0.25)
    film = g.ramp(sm0.outputs['Color'], 0.0, 0.6, 1.0, FILM)
    paint = g.mix(1.0, paint, g.n('ShaderNodeCombineColor', Red=film, Green=film, Blue=film).outputs['Color'], 'MULTIPLY')
    # --- grime in recesses
    ao = g.n('ShaderNodeAmbientOcclusion', Distance=0.5); ao.samples = 8
    paint = g.mix(AO, paint, ao.outputs['Color'], 'MULTIPLY')
    g.l(paint, bsdf.inputs['Base Color'])

    # --- roughness and metal
    sm = g.tex(obj, 'Smear004', 'Color', scale=0.4)
    r = g.ramp(sm.outputs['Color'], 0.0, 0.5, 0.5, 0.66)
    r = g.fmix(chip, r, 0.32)
    r = g.fmix(g.math('MAXIMUM', soot, dust), r, 0.85)
    r = g.fmix(g.math('MULTIPLY', rust_m, RUST), r, 0.9)
    g.l(r, bsdf.inputs['Roughness'])
    g.l(g.math('MULTIPLY', chip, g.math('SUBTRACT', 1.0, dust)), bsdf.inputs['Metallic'])
    bsdf.inputs['Specular IOR Level'].default_value = 0.4

    # --- bump: paint lip around chips, scratches, dents
    h = g.math('ADD', g.math('MULTIPLY', chip if chip is not None else 0.0, -0.4), g.math('MULTIPLY', scr, -0.25))
    h = g.math('ADD', h, g.math('MULTIPLY', dent, -1.0))
    b1 = g.n('ShaderNodeBump', Strength=0.6, Distance=0.04 * WS, Height=h)
    nm = g.tex(obj, 'Metal046B', 'NormalGL', scale=0.35)
    nmap = g.n('ShaderNodeNormalMap', Color=nm.outputs['Color'], Strength=0.4)
    g.l(nmap.outputs['Normal'], b1.inputs['Normal'])
    g.l(b1.outputs['Normal'], bsdf.inputs['Normal'])
