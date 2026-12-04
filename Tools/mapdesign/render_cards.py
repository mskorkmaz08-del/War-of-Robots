"""
Tree cards for the snow valley: each spruce and dead-tree variant the valley scene uses,
rendered side-on (orthographic, flat albedo, transparent background) into one atlas,
Assets/Textures/Maps/TreeCards.png. Far away the game draws a tree as two crossed cards
with its picture instead of the full 3D tree (MapData / MapScatter).

Usage: python render_cards.py <foliage atlas png> [out.png]
Cells: 8 across, 256 x 512 px each, in this order: spr0..spr5, dead0, dead1.
"""
import sys, os, math
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'props'))
import proplib as P
import trees as TR

ATLAS = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, '..', '..', 'Assets', 'Textures', 'Maps', 'TreeCards.png')
CW, CH = 256, 512

VARIANTS = [('spr%d' % k, lambda k=k: TR.spruce(100 + k, h=17.0 + k * 1.2, snow=True)) for k in range(6)]
VARIANTS += [('dead%d' % k, lambda k=k: TR.dead_tree(200 + k, h=13.0, burnt=False)) for k in range(2)]


def flat(mat):
    """Albedo only: whatever drives Base Color is shown as emission, no lighting."""
    nt = mat.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
    src = b.inputs['Base Color'].links[0].from_socket if b.inputs['Base Color'].links else None
    alpha = b.inputs['Alpha'].links[0].from_socket if b.inputs['Alpha'].links else None
    em = nt.nodes.new('ShaderNodeEmission')
    if src is not None:
        nt.links.new(src, em.inputs['Color'])
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mix = nt.nodes.new('ShaderNodeMixShader')
    out = next(n for n in nt.nodes if n.bl_idname == 'ShaderNodeOutputMaterial')
    if alpha is not None:
        nt.links.new(alpha, mix.inputs['Fac'])
    else:
        mix.inputs['Fac'].default_value = 1.0
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])


cells = []
for name, build in VARIANTS:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    P._VC = None           # proplib caches its materials; the reset above removed them
    P._LEAF.clear()
    sc = bpy.context.scene
    wood, leaves = build()
    wf = P.finalize(wood, rays=6, dist=3.0)
    obs = [P.to_blender(name + '_w', wf)]
    if leaves is not None:
        obs.append(P.to_blender(name + '_l', leaves, atlas=ATLAS))
    done = set()
    for o in obs:
        for s in o.material_slots:
            if s.material.name not in done:
                flat(s.material)
                done.add(s.material.name)
    co = np.concatenate([np.array([v.co[:] for v in o.data.vertices]) for o in obs])
    lo, hi = co.min(0), co.max(0)
    h = hi[2] - lo[2]
    w = max(hi[0] - lo[0], hi[1] - lo[1])
    cam_d = bpy.data.cameras.new('c')
    cam_d.type = 'ORTHO'
    cam_d.ortho_scale = max(h, w * 2) * 1.02
    cam = bpy.data.objects.new('c', cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (0, -200, lo[2] + h / 2)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    cam_d.clip_end = 1000
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 16
    sc.cycles.device = 'CPU'
    sc.render.resolution_x, sc.render.resolution_y = CW, CH
    sc.render.film_transparent = True
    sc.view_settings.view_transform = 'Standard'
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    path = '/tmp/card_%s.png' % name
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    cells.append(path)
    print('card', name, 'h', round(h, 1), 'w', round(w, 1), flush=True)

from PIL import Image
sheet = Image.new('RGBA', (CW * len(cells), CH), (0, 0, 0, 0))
for i, p in enumerate(cells):
    im = Image.open(p).convert('RGBA')
    # Bleed colour into the transparent pixels so mip levels don't fringe dark.
    a = np.asarray(im).astype(np.float32)
    rgb, al = a[..., :3], a[..., 3:] / 255.0
    from scipy.ndimage import gaussian_filter
    num = np.stack([gaussian_filter(rgb[..., c] * al[..., 0], 6) for c in range(3)], -1)
    den = gaussian_filter(al[..., 0], 6)[..., None]
    fill = num / np.maximum(den, 1e-4)
    out = np.where(al > 0.02, rgb, fill)
    a[..., :3] = out
    sheet.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), (i * CW, 0))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
sheet.save(OUT)
print('wrote', OUT, sheet.size)
