"""
Builds the foliage card atlas (Assets/Resources/Props/FoliageAtlas.png, RGBA, 1024 px)
from CC0 ambientCG leaf scans: LeafSet024 (beech-like leaves) and LeafSet019 (fir twigs).
Quadrants (u, v from the bottom-left, like Unity):
  0 (0,0)-(.5,.5)   broadleaf twig cluster          2 (0,.5)-(.5,1)  small-leaf cluster (scrub, hedges)
  1 (.5,0)-(1,.5)   fir/spruce branch spray          3 (.5,.5)-(1,1)  pine needle tuft
Usage: python foliage_atlas.py <leaves_dir> [out.png]
"""
import sys, os, math, random
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

SRC = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Assets', 'Resources', 'Props', 'FoliageAtlas.png')
Q = 512
rnd = random.Random(7)


def load(set_id):
    c = Image.open(os.path.join(SRC, set_id, set_id + '_1K-PNG_Color.png')).convert('RGB')
    a = Image.open(os.path.join(SRC, set_id, set_id + '_1K-PNG_Opacity.png')).convert('L')
    c.putalpha(a)
    return c


def cells(img, nx, ny, crop=None):
    W, H = img.size
    out = []
    for j in range(ny):
        for i in range(nx):
            box = (i * W // nx, j * H // ny, (i + 1) * W // nx, (j + 1) * H // ny)
            t = img.crop(box)
            bb = t.getchannel('A').point(lambda v: 255 if v > 40 else 0).getbbox()
            if bb:
                out.append(t.crop(bb))
    return out


def shade(im, k):
    rgb = ImageEnhance.Brightness(im.convert('RGB')).enhance(k)
    rgb.putalpha(im.getchannel('A'))
    return rgb


def twig_cluster(leaves, n, leaf_px, stem=(70, 55, 40), spread=0.42, seed=1):
    """Leaves arranged along a forked twig, viewed from above; deeper leaves darker."""
    r = random.Random(seed)
    tile = Image.new('RGBA', (Q, Q), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    cx, cy = Q / 2, Q / 2
    # twig skeleton: a main stem with side shoots
    shoots = []
    base = (cx, Q * 0.98)
    tip = (cx + r.uniform(-30, 30), Q * 0.08)
    d.line([base, tip], fill=stem + (255,), width=7)
    for k in range(7):
        t = 0.2 + 0.7 * k / 6
        p = (base[0] + (tip[0] - base[0]) * t, base[1] + (tip[1] - base[1]) * t)
        side = -1 if k % 2 else 1
        q = (p[0] + side * Q * spread * (1 - t * 0.5), p[1] - Q * 0.12)
        d.line([p, q], fill=stem + (255,), width=4)
        shoots.append((p, q))
    places = []
    for k in range(n):
        p, q = r.choice(shoots)
        t = r.uniform(0.2, 1.0)
        x = p[0] + (q[0] - p[0]) * t + r.uniform(-20, 20)
        y = p[1] + (q[1] - p[1]) * t + r.uniform(-20, 20)
        ang = math.degrees(math.atan2(q[0] - p[0], -(q[1] - p[1]))) + r.uniform(-50, 50)
        places.append((r.random(), x, y, ang))
    places.sort()
    for depth, x, y, ang in places:
        lf = r.choice(leaves)
        s = leaf_px * r.uniform(0.75, 1.15) / max(lf.size)
        im = lf.resize((max(1, int(lf.size[0] * s)), max(1, int(lf.size[1] * s))), Image.LANCZOS)
        im = im.rotate(-ang + 180, expand=True, resample=Image.BICUBIC)
        im = shade(im, 0.62 + 0.5 * depth)
        tile.alpha_composite(im, (int(x - im.size[0] / 2), int(y - im.size[1] / 2)))
    return tile


def spray(twigs, n, seed=2, radial=False):
    r = random.Random(seed)
    tile = Image.new('RGBA', (Q, Q), (0, 0, 0, 0))
    for k in range(n):
        tw = r.choice(twigs)
        s = Q * r.uniform(0.55, 0.85) / max(tw.size)
        im = tw.resize((int(tw.size[0] * s), int(tw.size[1] * s)), Image.LANCZOS)
        if radial:
            ang = k * 360 / n + r.uniform(-15, 15)
        else:
            ang = -38 + 76 * k / max(1, n - 1) + r.uniform(-6, 6)
        im = im.rotate(ang, expand=True, resample=Image.BICUBIC)
        im = shade(im, 0.7 + 0.45 * k / n)
        if radial:
            ox = Q / 2 + math.cos(math.radians(-ang)) * Q * 0.18 - im.size[0] / 2
            oy = Q / 2 + math.sin(math.radians(-ang)) * Q * 0.18 - im.size[1] / 2
        else:
            # fan out from the bottom centre (the branch's attachment point)
            ox = Q / 2 - math.sin(math.radians(ang)) * Q * 0.28 - im.size[0] / 2
            oy = Q * 0.95 - math.cos(math.radians(ang)) * Q * 0.3 - im.size[1] / 2 - Q * 0.12
        tile.alpha_composite(im, (int(ox), int(oy)))
    return tile


beech = cells(load('LeafSet024'), 3, 3)
fir = cells(load('LeafSet019'), 1, 3)
fir = [f for f in fir if f.size[0] > 100]
fir = [f.rotate(90, expand=True) for f in fir]  # twigs pointing up

atlas = Image.new('RGBA', (2 * Q, 2 * Q), (0, 0, 0, 0))
q0 = twig_cluster(beech, 72, 92, seed=1)
q2 = twig_cluster(beech, 120, 56, stem=(80, 70, 55), spread=0.45, seed=3)
q1 = spray(fir, 8, seed=2)
q3 = spray(fir, 9, seed=4, radial=True)
# PIL rows go top-down; Unity v goes bottom-up: quadrant v<0.5 is the lower half of the image.
atlas.paste(q0, (0, Q)); atlas.paste(q1, (Q, Q)); atlas.paste(q2, (0, 0)); atlas.paste(q3, (Q, 0))
# Bleed colour into transparent texels so mipmaps don't go black at the leaf edges.
rgb = atlas.convert('RGB')
a = atlas.getchannel('A')
blur = atlas.filter(ImageFilter.GaussianBlur(6))
fill = Image.new('RGB', atlas.size, (60, 80, 40))
fill.paste(blur.convert('RGB'), mask=blur.getchannel('A'))
fill.paste(rgb, mask=a)
fill.putalpha(a)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fill.save(OUT, optimize=True)
print('wrote', OUT, fill.size)
