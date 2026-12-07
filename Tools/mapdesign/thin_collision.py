"""Drops thin pieces (cables, wires, poles, lamp posts) from the collision meshes of an
exported map (.bytes, WMP1), in place. A 20 m war machine should walk through a power
cable, not get stuck on it; the cables stay visible.

A piece is a connected part of a tile's collision mesh (corners shared at 25 cm).
It is thin when its surface area divided by its longest side is under THIN metres
(a 75 m sagging cable is ~0.2, a lamp post ~1.2, a 10 m x 3 m wall ~6) and it is a line,
not a sheet: its second principal spread is under SPREAD metres.

usage: python thin_collision.py Assets/StreamingAssets/Maps/Flood.bytes [...]
"""
import json, struct, sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

THIN = 1.6
SPREAD = 2.0


def load(path):
    raw = open(path, 'rb').read()
    assert raw[:4] == b'WMP1'
    jl = struct.unpack('<I', raw[4:8])[0]
    J = json.loads(raw[8:8 + jl])
    base = 8 + jl
    base += (-base) % 4
    return J, raw, base


def refs(o, out):
    """Every [offset, length] blob reference in the json, with its parent and key."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ('v', 'i', 'm', 'h', 'col', 'mask', 'n') and isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) for x in v):
                out.append((o, k))
            else:
                refs(v, out)
    elif isinstance(o, list):
        for v in o:
            refs(v, out)


def thin_filter(mj, blob):
    V = np.frombuffer(blob(mj['v']), np.uint8).reshape(mj['vc'], mj['stride'])
    q = V[:, :6].copy().view(np.uint16).reshape(-1, 3).astype(float)
    P = np.array(mj['bmin']) + q / 65535 * np.array(mj['bsize'])
    I = np.frombuffer(blob(mj['i']), np.uint32 if mj['wide'] else np.uint16).astype(np.int64)
    T = I.reshape(-1, 3)
    n = len(P)
    g = coo_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), shape=(n, n))
    _, lab = connected_components(g, directed=False)
    tl = lab[T[:, 0]]
    area = 0.5 * np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
    keep = np.ones(len(T), bool)
    dropped = 0
    for c in np.unique(tl):
        sel = tl == c
        pts = P[T[sel].ravel()]
        ext = (pts.max(0) - pts.min(0)).max()
        # Second principal spread: a cable or pole is a line (small), a lattice frame
        # (crane boom, truss) is a sheet (large) and keeps its collision.
        spread = np.sqrt(np.linalg.eigvalsh(np.cov((pts - pts.mean(0)).T))[1]) if len(pts) > 3 else 0.0
        if area[sel].sum() / max(ext, 0.1) < THIN and spread < SPREAD:
            keep[sel] = False
            dropped += 1
    return T[keep], P, dropped


def main(path):
    J, raw, base = load(path)
    blob = lambda b: raw[base + b[0]:base + b[0] + b[1]]
    total = 0
    new_cols = {}
    for t in J['tiles']:
        mj = t.get('col')
        if not mj:
            continue
        T, P, d = thin_filter(mj, blob)
        total += d
        if d:
            new_cols[id(t)] = (T, mj)
    # rebuild the blob area with the filtered collision index buffers
    parts, size = [], 0

    def add(b):
        nonlocal size
        off = size
        parts.append(b)
        size += len(b)
        pad = (-len(b)) % 4
        if pad:
            parts.append(b'\0' * pad)
            size += pad
        return [off, len(b)]

    rs = []
    refs(J, rs)
    skip = {id(mj) for (_, mj) in new_cols.values()}
    covered = 0
    for o, k in rs:
        if id(o) in skip and k == 'i':
            continue
        covered += o[k][1]
        o[k] = add(blob(o[k]))
    for t in J['tiles']:
        if id(t) in new_cols:
            T, mj = new_cols[id(t)]
            I = T.ravel().astype(np.uint32)
            mj['ic'] = int(I.size)
            mj['i'] = add((I if mj['wide'] else I.astype(np.uint16)).tobytes())
            if mj['ic'] == 0:
                del t['col']
    js = json.dumps(J, separators=(',', ':')).encode()
    with open(path, 'wb') as f:
        f.write(b'WMP1')
        f.write(struct.pack('<I', len(js)))
        f.write(js)
        f.write(b'\0' * ((-(8 + len(js))) % 4))
        for p in parts:
            f.write(p)
    print(path, 'thin pieces dropped', total, 'blob refs', len(rs), 'bytes kept', covered, 'of', len(raw) - base)


for p in sys.argv[1:]:
    main(p)
