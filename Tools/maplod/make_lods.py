"""Builds the lighter copies of each map's scattered rocks, walls, pebbles and trunks
(Assets/Resources/MapLods/<Name>.bytes) with the quadric simplifier in this folder.
The map files stay as they are; the game reads these index lists next to them and only
draws a copy where its measured error is under a screen pixel (MapScatter).
Run again after re-exporting a map: a kind whose vertex/index counts changed is skipped
by the game until then.

usage: python3 Tools/maplod/make_lods.py [Coast Flood Mine Valley]

File format (little endian): b'WLOD', u32 version 1, u32 kinds; per kind: u8 name length,
name, u32 vc, u32 ic (of the exported mesh), u8 levels; per level: f32 error (m), u32 index
count, then the indices into the exported mesh's vertices (u16 when vc <= 65535, else u32).
"""
import json, os, struct, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAPS = os.path.join(ROOT, 'Assets', 'StreamingAssets', 'Maps')
OUT = os.path.join(ROOT, 'Assets', 'Resources', 'MapLods')


def load(path):
    raw = open(path, 'rb').read()
    assert raw[:4] == b'WMP1'
    jl = struct.unpack('<I', raw[4:8])[0]
    J = json.loads(raw[8:8 + jl])
    base = 8 + jl
    base += (-base) % 4
    return J, (lambda b: raw[base + b[0]:base + b[0] + b[1]])


def positions(mj, blob):
    V = np.frombuffer(blob(mj['v']), np.uint8).reshape(mj['vc'], mj['stride'])
    q = V[:, :6].copy().view(np.uint16).reshape(-1, 3).astype(np.float32)
    bs = np.array(mj['bsize'], np.float32) / np.float32(65535)
    return np.array(mj['bmin'], np.float32) + q * bs


def indices(mj, blob):
    return np.frombuffer(blob(mj['i']), np.uint32 if mj['wide'] else np.uint16).astype(np.int32)


def seams_alike(mj, blob):
    """Whether the vertices that share a position also share their looks (normal, colour,
    texture coordinates), apart from a few: then welding them for the folding changes nothing."""
    V = np.frombuffer(blob(mj['v']), np.uint8).reshape(mj['vc'], mj['stride'])
    key = np.ascontiguousarray(V[:, :6]).view('V6').ravel()
    _, first, inv = np.unique(key, return_index=True, return_inverse=True)
    f = first[inv]
    n = V[:, 6:9].view(np.int8).astype(float)
    dot = (n * n[f]).sum(1) / (np.linalg.norm(n, axis=1) * np.linalg.norm(n[f], axis=1) + 1e-9)
    col = np.abs(V[:, 10:14].astype(int) - V[f, 10:14].astype(int)).max(1)
    rest = (V[:, 14:22] != V[f, 14:22]).any(1)
    differ = (dot < 0.95) | (col > 6) | rest
    return differ.sum() <= 0.03 * mj['vc']


def main(names):
    subprocess.run(['dotnet', 'build', '-c', 'Release', '-v', 'q', os.path.join(HERE, 'maplod.csproj')], check=True)
    exe = os.path.join(HERE, 'bin', 'Release', 'net8.0', 'maplod.dll')
    os.makedirs(OUT, exist_ok=True)
    for name in names:
        J, blob = load(os.path.join(MAPS, name + '.bytes'))
        tmp = tempfile.mkdtemp()
        kinds = []
        for s in J.get('scatter', []):
            mj = s['mesh']
            subs = mj['subs']
            leafy = any(subs[q] == 2 for q in range(0, len(subs), 3))
            if leafy or len(subs) != 3 or s['n'] < 20 or not seams_alike(mj, blob):
                continue
            P = positions(mj, blob)
            I = indices(mj, blob)
            f = os.path.join(tmp, s['name'] + '.bin')
            with open(f, 'wb') as fh:
                fh.write(struct.pack('<ii', len(P), len(I)))
                fh.write(P.astype('<f4').tobytes())
                fh.write(I.astype('<i4').tobytes())
            kinds.append((s['name'], mj['vc'], mj['ic'], f))
        if kinds:
            subprocess.run(['dotnet', exe] + [k[3] for k in kinds], check=True)
        out = bytearray(b'WLOD') + struct.pack('<II', 1, 0)
        n = 0
        for nm, vc, ic, f in kinds:
            raw = open(f + '.lod', 'rb').read()
            levels = struct.unpack('<i', raw[:4])[0]
            if levels == 0:
                continue
            o = 4
            lv = []
            for _ in range(levels):
                err, cnt = struct.unpack('<fi', raw[o:o + 8]); o += 8
                idx = np.frombuffer(raw[o:o + cnt * 4], '<i4'); o += cnt * 4
                lv.append((err, idx))
            nb = nm.encode()
            out += struct.pack('<B', len(nb)) + nb + struct.pack('<IIB', vc, ic, len(lv))
            for err, idx in lv:
                out += struct.pack('<fI', err, len(idx))
                out += idx.astype('<u2' if vc <= 65535 else '<u4').tobytes()
            n += 1
        struct.pack_into('<I', out, 8, n)
        path = os.path.join(OUT, name + '.bytes')
        if n == 0:
            if os.path.exists(path):
                os.remove(path)
            print(name, 'nothing to simplify')
            continue
        open(path, 'wb').write(out)
        print(name, n, 'kinds,', len(out) // 1024, 'KB ->', path)


if __name__ == '__main__':
    main(sys.argv[1:] or ['Coast', 'Flood', 'Mine', 'Valley'])
