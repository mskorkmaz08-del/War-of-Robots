"""
Bakes Blender's real AgX view transform into 32x32x32 colour lookup tables for the
game's final screen pass (Assets/Shaders/RobotArenaPost.shader, PostFx.cs).

Run:  /home/user/blendenv/bin/python Tools/post/bake_agx_lut.py
Out:  Assets/Resources/Post/agx_mhc.bytes     (AgX, look "AgX - Medium High Contrast")
      Assets/Resources/Post/agx_punchy.bytes  (AgX, look "AgX - Punchy")
      Assets/Resources/Post/agx_base.bytes    (AgX, look "AgX - Base Contrast": softer shadows)
      Tools/post/agx_*.png                   (the same strips, to look at)

Layout (matches Unity's 2D-strip LUT convention, Texture2D 1024x32 RGBA32, row 0 = bottom):
  x = blue_slice * 32 + red, y = green.
Input encoding (the "shaper"), per channel u in [0,1]:
  scene-linear = 0.18 * 2^(-10 + 16.5 * u)     (AgX's own range: 10 stops under to 6.5 over mid grey)
The shader inverts it: u = saturate((log2(lin / 0.18) + 10) / 16.5).
Output: sRGB display-encoded 8-bit, exactly what Blender writes for "Save as Render".
"""
import os
import sys
import bpy
import numpy as np

N = 32
LO, HI = -10.0, 6.5
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "Assets", "Resources", "Post")
PREV = os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT, exist_ok=True)


def identity():
    u = np.arange(N, dtype=np.float64) / (N - 1)
    lin = 0.18 * np.exp2(LO + (HI - LO) * u)
    img = np.zeros((N, N * N, 4), dtype=np.float32)  # rows (green), cols (blue*32+red)
    for b in range(N):
        for g in range(N):
            img[g, b * N:(b + 1) * N, 0] = lin
            img[g, b * N:(b + 1) * N, 1] = lin[g]
            img[g, b * N:(b + 1) * N, 2] = lin[b]
    img[..., 3] = 1.0
    return img


def bake(look, name):
    sc = bpy.context.scene
    sc.display_settings.display_device = "sRGB"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = look
    sc.view_settings.exposure = 0.0
    sc.view_settings.gamma = 1.0
    sc.view_settings.use_curve_mapping = False
    sc.sequencer_colorspace_settings.name = "sRGB"
    s = sc.render.image_settings
    s.file_format = "PNG"
    s.color_mode = "RGBA"
    s.color_depth = "16"
    try:
        s.color_management = "FOLLOW_SCENE"
    except Exception:
        pass

    src = bpy.data.images.new("lut_in_" + name, N * N, N, alpha=True, float_buffer=True)
    src.colorspace_settings.name = "Linear Rec.709"
    src.pixels.foreach_set(identity().ravel())
    tmp = os.path.join(PREV, "agx_%s_16.png" % name)
    src.save_render(tmp, scene=sc)

    back = bpy.data.images.load(tmp)
    back.colorspace_settings.name = "Non-Color"
    px = np.empty(N * N * N * 4, dtype=np.float32)
    back.pixels.foreach_get(px)
    px = px.reshape(N, N * N, 4)
    q = np.clip(np.round(px * 255.0), 0, 255).astype(np.uint8)
    q[..., 3] = 255
    with open(os.path.join(OUT, "agx_%s.bytes" % name), "wb") as f:
        f.write(q.tobytes())  # row 0 first = bottom row, as Texture2D.LoadRawTextureData expects

    # 8-bit preview for people.
    prev = bpy.data.images.new("lut_prev_" + name, N * N, N, alpha=True)
    prev.colorspace_settings.name = "Non-Color"
    prev.pixels.foreach_set((q.astype(np.float32) / 255.0).ravel())
    prev.filepath_raw = os.path.join(PREV, "agx_%s.png" % name)
    prev.file_format = "PNG"
    prev.save()
    os.remove(tmp)

    # Mid grey and a few reference points, for the report.
    def at(lin):
        u = (np.log2(lin / 0.18) - LO) / (HI - LO) * (N - 1)
        i = int(np.clip(np.floor(u), 0, N - 2)); t = u - i
        a = px[i, i * N + i, 0]; b = px[i + 1, (i + 1) * N + i + 1, 0]
        return a + (b - a) * t
    print(name, " ".join("%.3f->%.3f" % (v, at(v)) for v in (0.01, 0.05, 0.18, 0.5, 1.0, 2.0, 4.0, 8.0)))


bake("AgX - Medium High Contrast", "mhc")
bake("AgX - Punchy", "punchy")
bake("AgX - Base Contrast", "base")
print("done", OUT)
