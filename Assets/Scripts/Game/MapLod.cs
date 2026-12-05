using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace RobotArena
{
    /// <summary>
    /// Distance detail levels for the new maps, chosen so the picture does not change:
    /// a lighter version of a ground chunk or a 160 m tile is only drawn once its largest
    /// difference from the full one (in metres, measured when it is made) shrinks below
    /// one screen pixel at that distance. Phones draw far fewer vertices for the far half
    /// of the map; up close everything is the full mesh. The distance is the camera's
    /// nearest point of the chunk's box, and zooming in (narrower field of view) brings
    /// the full meshes back further out.
    /// </summary>
    public class MapLod : MonoBehaviour
    {
        /// <summary>Largest allowed difference on screen, in pixels.</summary>
        public const float PixelTolerance = 1f;
        /// <summary>Nothing closer than this ever uses a lighter level.</summary>
        public const float MinDistance = 60f;

        class Entry
        {
            public Renderer[] levels;
            public float[] err;
            public Bounds bounds;
            public int current;
        }

        readonly List<Entry> entries = new List<Entry>();

        /// <summary>Registers one thing drawn at several levels: levels[0] is the full mesh, err[i] the metres level i may be off by.</summary>
        public void Add(Bounds bounds, Renderer[] levels, float[] err)
        {
            if (levels == null || levels.Length < 2) return;
            var e = new Entry { levels = levels, err = err, bounds = bounds, current = 0 };
            for (int i = 1; i < levels.Length; i++) levels[i].enabled = false;
            entries.Add(e);
        }

        public int Count => entries.Count;

        /// <summary>For the ?perf readout: how many chunks/tiles are drawn at each level, as "a/b/c".</summary>
        public string LevelCounts()
        {
            int[] c = new int[3];
            foreach (var e in entries) c[Mathf.Min(e.current, 2)]++;
            return c[0] + "/" + c[1] + "/" + c[2];
        }

        void LateUpdate()
        {
            var cam = Camera.main;
            if (cam == null) return;
            Vector3 cp = cam.transform.position;
            float focal = cam.pixelHeight * 0.5f / Mathf.Tan(Mathf.Max(cam.fieldOfView, 1f) * 0.5f * Mathf.Deg2Rad);
            float k = focal / PixelTolerance;
            for (int n = 0; n < entries.Count; n++)
            {
                var e = entries[n];
                float d = Mathf.Sqrt(e.bounds.SqrDistance(cp));
                int lv = 0;
                if (d > MinDistance)
                    for (int i = e.levels.Length - 1; i > 0; i--)
                        if (e.err[i] * k <= d) { lv = i; break; }
                if (lv == e.current) continue;
                e.levels[e.current].enabled = false;
                e.levels[lv].enabled = true;
                e.current = lv;
            }
        }

        // ---------------------------------------------------------------------
        // Vertex clustering (tiles and scattered things)
        // ---------------------------------------------------------------------

        static int Dir(Vector3 n)
        {
            float ax = Mathf.Abs(n.x), ay = Mathf.Abs(n.y), az = Mathf.Abs(n.z);
            if (ax >= ay && ax >= az) return n.x >= 0f ? 0 : 1;
            if (ay >= az) return n.y >= 0f ? 2 : 3;
            return n.z >= 0f ? 4 : 5;
        }

        static int Find(int[] parent, int x)
        {
            while (parent[x] != x) { parent[x] = parent[parent[x]]; x = parent[x]; }
            return x;
        }

        /// <summary>
        /// A lighter copy of a merged map mesh: vertices that fall in the same cell (and face
        /// the same way, so corners stay sharp) become one at their average; triangles that
        /// collapse are dropped. Separate pieces smaller than dropSize (pebbles of debris,
        /// bolts) are left out: at the distance this copy is used they are under a pixel.
        /// error = the furthest any kept vertex moved, or the size of the largest piece left out.
        /// Returns null when it saves little.
        /// </summary>
        public static Mesh Cluster(MapData.Vtx[] vs, int[] idx, int[] subs, float cell, float dropSize, string name, out float error, float minSaving = 0.2f)
        {
            error = 0f;
            int nv = vs.Length;
            if (nv < 64 || idx == null || idx.Length < 3) return null;

            // Which triangles to keep: pieces (joined by shared positions) at least dropSize across.
            bool[] dropTri = null;
            if (dropSize > 0f)
            {
                var parent = new int[nv];
                for (int i = 0; i < nv; i++) parent[i] = i;
                // Vertices split at hard edges share a position: join them first.
                var samePos = new Dictionary<Vector3, int>(nv);
                for (int i = 0; i < nv; i++)
                {
                    if (samePos.TryGetValue(vs[i].p, out int o)) { int a = Find(parent, i), b = Find(parent, o); if (a != b) parent[a] = b; }
                    else samePos[vs[i].p] = i;
                }
                for (int t = 0; t + 2 < idx.Length; t += 3)
                {
                    int a = Find(parent, idx[t]), b = Find(parent, idx[t + 1]), c = Find(parent, idx[t + 2]);
                    if (a != b) parent[a] = b;
                    c = Find(parent, c); b = Find(parent, b);
                    if (c != b) parent[c] = b;
                }
                var lo = new Vector3[nv];
                var hi = new Vector3[nv];
                var seen = new bool[nv];
                for (int i = 0; i < nv; i++)
                {
                    int r = Find(parent, i);
                    if (!seen[r]) { seen[r] = true; lo[r] = hi[r] = vs[i].p; }
                    else { lo[r] = Vector3.Min(lo[r], vs[i].p); hi[r] = Vector3.Max(hi[r], vs[i].p); }
                }
                dropTri = new bool[idx.Length / 3];
                float d2 = dropSize * dropSize;
                for (int t = 0; t < dropTri.Length; t++)
                {
                    int r = Find(parent, idx[t * 3]);
                    dropTri[t] = (hi[r] - lo[r]).sqrMagnitude < d2;
                }
            }

            // Cells.
            float inv = 1f / cell;
            var map = new int[nv];
            var keys = new Dictionary<long, int>(nv / 2);
            var sumP = new List<Vector3>(nv / 2);
            var sumN = new List<Vector3>(nv / 2);
            var sumC = new List<Vector4>(nv / 2);
            var sumX = new List<Vector4>(nv / 2);
            var sumU = new List<Vector2>(nv / 2);
            var cnt = new List<int>(nv / 2);
            for (int i = 0; i < nv; i++)
            {
                var v = vs[i];
                long cx = Mathf.FloorToInt(v.p.x * inv) + 524288L, cy = Mathf.FloorToInt(v.p.y * inv) + 524288L, cz = Mathf.FloorToInt(v.p.z * inv) + 524288L;
                long key = (((cx << 20) | cy) << 20 | cz) * 6 + Dir(v.n);
                if (!keys.TryGetValue(key, out int c))
                {
                    c = cnt.Count;
                    keys[key] = c;
                    sumP.Add(Vector3.zero); sumN.Add(Vector3.zero); sumC.Add(Vector4.zero); sumX.Add(Vector4.zero); sumU.Add(Vector2.zero); cnt.Add(0);
                }
                map[i] = c;
                sumP[c] += v.p;
                sumN[c] += v.n;
                sumC[c] += new Vector4(v.c.r, v.c.g, v.c.b, v.c.a);
                sumX[c] += new Vector4(v.x.r, v.x.g, v.x.b, v.x.a);
                sumU[c] += new Vector2(Mathf.HalfToFloat(v.u0), Mathf.HalfToFloat(v.u1));
                cnt[c]++;
            }

            // Triangles, submesh by submesh.
            int subCount = subs.Length / 3;
            var tris = new List<int>[subCount];
            var used = new HashSet<long>();
            int kept = 0;
            for (int s = 0; s < subCount; s++)
            {
                tris[s] = new List<int>();
                int start = subs[s * 3 + 1], count = subs[s * 3 + 2];
                for (int t = start; t + 2 < start + count; t += 3)
                {
                    if (dropTri != null && dropTri[t / 3]) continue;
                    int a = map[idx[t]], b = map[idx[t + 1]], c = map[idx[t + 2]];
                    if (a == b || b == c || a == c) continue;
                    // The same triangle twice (either winding) is drawn once.
                    int x0 = Mathf.Min(a, Mathf.Min(b, c)), x2 = Mathf.Max(a, Mathf.Max(b, c)), x1 = a + b + c - x0 - x2;
                    long tk = ((long)x0 << 42) | ((long)x1 << 21) | (long)x2;
                    tk = tk * 2 + s;
                    if (!used.Add(tk)) continue;
                    tris[s].Add(a); tris[s].Add(b); tris[s].Add(c);
                    kept += 3;
                }
            }
            if (kept > idx.Length * (1f - minSaving)) return null;

            int nc = cnt.Count;
            var outV = new MapData.Vtx[nc];
            for (int c = 0; c < nc; c++)
            {
                float k = 1f / cnt[c];
                Vector3 nn = sumN[c];
                Vector4 cc = sumC[c] * k, xx = sumX[c] * k;
                Vector2 uu = sumU[c] * k;
                MapData.Vtx o;
                o.p = sumP[c] * k;
                o.n = nn.sqrMagnitude > 1e-8f ? nn.normalized : Vector3.up;
                o.c = new Color32((byte)Mathf.RoundToInt(cc.x), (byte)Mathf.RoundToInt(cc.y), (byte)Mathf.RoundToInt(cc.z), (byte)Mathf.RoundToInt(cc.w));
                o.x = new Color32((byte)Mathf.RoundToInt(xx.x), (byte)Mathf.RoundToInt(xx.y), (byte)Mathf.RoundToInt(xx.z), (byte)Mathf.RoundToInt(xx.w));
                o.u0 = Mathf.FloatToHalf(uu.x);
                o.u1 = Mathf.FloatToHalf(uu.y);
                outV[c] = o;
            }

            // How far the copy is off: the furthest a kept vertex moved, or a left-out piece's size.
            float err2 = 0f;
            for (int t = 0; t + 2 < idx.Length; t += 3)
            {
                if (dropTri != null && dropTri[t / 3]) continue;
                for (int q = 0; q < 3; q++)
                {
                    int i = idx[t + q];
                    float e = (vs[i].p - outV[map[i]].p).sqrMagnitude;
                    if (e > err2) err2 = e;
                }
            }
            error = Mathf.Max(Mathf.Sqrt(err2), dropTri != null ? dropSize : 0f);

            var mesh = new Mesh { name = name };
            mesh.SetVertexBufferParams(nc, MapData.Layout);
            mesh.SetVertexBufferData(outV, 0, 0, nc, 0, MapData.Quiet);
            var all = new int[kept];
            int at = 0;
            var starts = new int[subCount];
            for (int s = 0; s < subCount; s++) { starts[s] = at; tris[s].CopyTo(all, at); at += tris[s].Count; }
            var fmt = nc > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16;
            mesh.SetIndexBufferParams(kept, fmt);
            if (fmt == IndexFormat.UInt16)
            {
                var sh = new ushort[kept];
                for (int i = 0; i < kept; i++) sh[i] = (ushort)all[i];
                mesh.SetIndexBufferData(sh, 0, 0, kept, MapData.Quiet);
            }
            else mesh.SetIndexBufferData(all, 0, 0, kept, MapData.Quiet);
            mesh.subMeshCount = subCount;
            for (int s = 0; s < subCount; s++)
                mesh.SetSubMesh(s, new SubMeshDescriptor(starts[s], tris[s].Count), MapData.SubFlags);
            mesh.RecalculateBounds();
            return mesh;
        }
    }
}
