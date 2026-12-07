using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Lighter copies of the scattered rocks, walls and trunks that keep their shape: edges
    /// are folded away one at a time, flattest first (quadric error), each onto one of its
    /// own ends, so every vertex left keeps its exact position, colour and texture
    /// coordinates. Smooth rocks lose most of their triangles before their outline moves
    /// by a few centimetres. The copy reports how far it is off (the furthest any original
    /// vertex lies from the simpler surface), and MapScatter only draws it where that is
    /// under a pixel on screen, so the picture doesn't change.
    /// Runs offline (make_lods.py): the game only reads the resulting index lists.
    /// </summary>
    public static class MapSimplify
    {
        struct Edge
        {
            public float cost;
            public int from, to, vf, vt;
        }

        /// <summary>The folding itself, on positions: the kept triangles (as indices into rep, the
        /// first original vertex at each welded position) and how far they are off.</summary>
        public static bool Reduce(Vector3[] vs, int[] idx, float keep, out List<int> outTris, out List<int> rep, out float error)
        {
            error = 0f;
            outTris = null;
            int nt0 = idx.Length / 3;
            rep = new List<int>(vs.Length);
            if (nt0 < 200) return false;

            // Weld split vertices (seams) by position: one point per position, its first vertex's looks.
            var weld = new Dictionary<Vector3, int>(vs.Length);
            var wOf = new int[vs.Length];
            for (int i = 0; i < vs.Length; i++)
            {
                if (!weld.TryGetValue(vs[i], out int w)) { w = rep.Count; weld[vs[i]] = w; rep.Add(i); }
                wOf[i] = w;
            }
            int nw = rep.Count;
            // (make_lods.py only sends meshes whose split vertices all look alike, so welding them changes nothing.)
            var P = new Vector3[nw];
            for (int w = 0; w < nw; w++) P[w] = vs[rep[w]];

            var T = new int[nt0 * 3];
            var alive = new bool[nt0];
            int live = 0;
            for (int t = 0; t < nt0; t++)
            {
                int a = wOf[idx[t * 3]], b = wOf[idx[t * 3 + 1]], c = wOf[idx[t * 3 + 2]];
                T[t * 3] = a; T[t * 3 + 1] = b; T[t * 3 + 2] = c;
                alive[t] = a != b && b != c && a != c;
                if (alive[t]) live++;
            }
            var adj = new List<int>[nw];
            for (int w = 0; w < nw; w++) adj[w] = new List<int>(8);
            for (int t = 0; t < nt0; t++)
                if (alive[t]) { adj[T[t * 3]].Add(t); adj[T[t * 3 + 1]].Add(t); adj[T[t * 3 + 2]].Add(t); }

            // Quadrics: the planes of the faces round each point, weighted by area.
            var Q = new double[nw * 10];
            var edgeCount = new Dictionary<long, int>();
            for (int t = 0; t < nt0; t++)
            {
                if (!alive[t]) continue;
                int a = T[t * 3], b = T[t * 3 + 1], c = T[t * 3 + 2];
                Vector3 n = Vector3.Cross(P[b] - P[a], P[c] - P[a]);
                float area = n.magnitude * 0.5f;
                if (area < 1e-9f) continue;
                n /= area * 2f;
                AddPlane(Q, a, n, P[a], area); AddPlane(Q, b, n, P[a], area); AddPlane(Q, c, n, P[a], area);
                Count(edgeCount, a, b); Count(edgeCount, b, c); Count(edgeCount, c, a);
            }
            // Open edges (a rock's cut base, a wall's end) hold their line: a steep plane along them.
            for (int t = 0; t < nt0; t++)
            {
                if (!alive[t]) continue;
                Vector3 n = Vector3.Cross(P[T[t * 3 + 1]] - P[T[t * 3]], P[T[t * 3 + 2]] - P[T[t * 3]]).normalized;
                for (int e = 0; e < 3; e++)
                {
                    int a = T[t * 3 + e], b = T[t * 3 + (e + 1) % 3];
                    if (edgeCount.TryGetValue(Key(a, b), out int cnt) && cnt == 1)
                    {
                        Vector3 along = P[b] - P[a];
                        float len = along.magnitude;
                        if (len < 1e-6f) continue;
                        Vector3 side = Vector3.Cross(along / len, n).normalized;
                        float wgt = len * len * 10f;
                        AddPlane(Q, a, side, P[a], wgt); AddPlane(Q, b, side, P[a], wgt);
                    }
                }
            }

            var version = new int[nw];
            var gone = new bool[nw];
            var heap = new List<Edge>(nt0 * 3);
            foreach (var kv in edgeCount)
            {
                int a = (int)(kv.Key >> 32), b = (int)(kv.Key & 0xffffffff);
                Push(heap, Best(Q, P, a, b, version));
            }

            int target = Mathf.Max(8, Mathf.RoundToInt(nt0 * keep));
            var touched = new List<int>(32);
            while (live > target && heap.Count > 0)
            {
                var e = Pop(heap);
                if (gone[e.from] || gone[e.to] || version[e.from] != e.vf || version[e.to] != e.vt) continue;
                int u = e.from, v = e.to;
                // Never flip a face over.
                bool ok = true;
                foreach (int t in adj[u])
                {
                    if (!alive[t]) continue;
                    int a = T[t * 3], b = T[t * 3 + 1], c = T[t * 3 + 2];
                    if (a == v || b == v || c == v) continue;
                    Vector3 n0 = Vector3.Cross(P[b] - P[a], P[c] - P[a]);
                    Vector3 pa = a == u ? P[v] : P[a], pb = b == u ? P[v] : P[b], pc = c == u ? P[v] : P[c];
                    Vector3 n1 = Vector3.Cross(pb - pa, pc - pa);
                    if (Vector3.Dot(n0.normalized, n1.normalized) < 0.3f) { ok = false; break; }
                }
                if (!ok) continue;
                foreach (int t in adj[u])
                {
                    if (!alive[t]) continue;
                    int a = T[t * 3], b = T[t * 3 + 1], c = T[t * 3 + 2];
                    if (a == v || b == v || c == v) { alive[t] = false; live--; continue; }
                    for (int q = 0; q < 3; q++) if (T[t * 3 + q] == u) T[t * 3 + q] = v;
                    adj[v].Add(t);
                }
                gone[u] = true;
                for (int q = 0; q < 10; q++) Q[v * 10 + q] += Q[u * 10 + q];
                version[v]++;
                touched.Clear();
                foreach (int t in adj[v])
                {
                    if (!alive[t]) continue;
                    for (int q = 0; q < 3; q++) { int w = T[t * 3 + q]; if (w != v && !touched.Contains(w)) touched.Add(w); }
                }
                foreach (int w in touched) Push(heap, Best(Q, P, v, w, version));
            }
            if (live > nt0 * 0.75f) return false;

            // The simpler surface, and how far the original points lie from it.
            outTris = new List<int>(live * 3);
            for (int t = 0; t < nt0; t++)
                if (alive[t]) { outTris.Add(T[t * 3]); outTris.Add(T[t * 3 + 1]); outTris.Add(T[t * 3 + 2]); }
            error = Deviation(P, outTris);
            return true;
        }

        static long Key(int a, int b) => a < b ? ((long)a << 32) | (uint)b : ((long)b << 32) | (uint)a;

        static void Count(Dictionary<long, int> d, int a, int b)
        {
            long k = Key(a, b);
            d.TryGetValue(k, out int c);
            d[k] = c + 1;
        }

        static void AddPlane(double[] Q, int v, Vector3 n, Vector3 p, float w)
        {
            double a = n.x, b = n.y, c = n.z, d = -(n.x * p.x + n.y * p.y + n.z * p.z);
            int o = v * 10;
            Q[o] += w * a * a; Q[o + 1] += w * a * b; Q[o + 2] += w * a * c; Q[o + 3] += w * a * d;
            Q[o + 4] += w * b * b; Q[o + 5] += w * b * c; Q[o + 6] += w * b * d;
            Q[o + 7] += w * c * c; Q[o + 8] += w * c * d;
            Q[o + 9] += w * d * d;
        }

        static double Err(double[] Q, int a, int b, Vector3 p)
        {
            int oa = a * 10, ob = b * 10;
            double x = p.x, y = p.y, z = p.z;
            double q0 = Q[oa] + Q[ob], q1 = Q[oa + 1] + Q[ob + 1], q2 = Q[oa + 2] + Q[ob + 2], q3 = Q[oa + 3] + Q[ob + 3];
            double q4 = Q[oa + 4] + Q[ob + 4], q5 = Q[oa + 5] + Q[ob + 5], q6 = Q[oa + 6] + Q[ob + 6];
            double q7 = Q[oa + 7] + Q[ob + 7], q8 = Q[oa + 8] + Q[ob + 8], q9 = Q[oa + 9] + Q[ob + 9];
            return q0 * x * x + 2 * q1 * x * y + 2 * q2 * x * z + 2 * q3 * x
                 + q4 * y * y + 2 * q5 * y * z + 2 * q6 * y
                 + q7 * z * z + 2 * q8 * z + q9;
        }

        static Edge Best(double[] Q, Vector3[] P, int a, int b, int[] version)
        {
            double ab = Err(Q, a, b, P[b]), ba = Err(Q, a, b, P[a]);
            return ab <= ba
                ? new Edge { cost = (float)ab, from = a, to = b, vf = version[a], vt = version[b] }
                : new Edge { cost = (float)ba, from = b, to = a, vf = version[b], vt = version[a] };
        }

        // A plain binary heap on cost.
        static void Push(List<Edge> h, Edge e)
        {
            h.Add(e);
            int i = h.Count - 1;
            while (i > 0)
            {
                int p = (i - 1) >> 1;
                if (h[p].cost <= h[i].cost) break;
                (h[p], h[i]) = (h[i], h[p]);
                i = p;
            }
        }

        static Edge Pop(List<Edge> h)
        {
            var top = h[0];
            int last = h.Count - 1;
            h[0] = h[last];
            h.RemoveAt(last);
            int i = 0, n = h.Count;
            while (true)
            {
                int l = i * 2 + 1, r = l + 1, m = i;
                if (l < n && h[l].cost < h[m].cost) m = l;
                if (r < n && h[r].cost < h[m].cost) m = r;
                if (m == i) break;
                (h[m], h[i]) = (h[i], h[m]);
                i = m;
            }
            return top;
        }

        /// <summary>The furthest any of the points lies from the triangles.</summary>
        static float Deviation(Vector3[] P, List<int> tris)
        {
            int nt = tris.Count / 3;
            var c = new Vector3[nt];
            var r = new float[nt];
            for (int t = 0; t < nt; t++)
            {
                Vector3 a = P[tris[t * 3]], b = P[tris[t * 3 + 1]], d = P[tris[t * 3 + 2]];
                c[t] = (a + b + d) / 3f;
                r[t] = Mathf.Sqrt(Mathf.Max((a - c[t]).sqrMagnitude, Mathf.Max((b - c[t]).sqrMagnitude, (d - c[t]).sqrMagnitude)));
            }
            float worst = 0f;
            int hint = 0;
            for (int i = 0; i < P.Length; i++)
            {
                Vector3 p = P[i];
                // Start from the triangle that was nearest the last point (neighbours are close).
                float best = PointTri(p, P[tris[hint * 3]], P[tris[hint * 3 + 1]], P[tris[hint * 3 + 2]]);
                for (int t = 0; t < nt && best > 1e-6f; t++)
                {
                    float lb = (p - c[t]).magnitude - r[t];
                    if (lb >= best) continue;
                    float d = PointTri(p, P[tris[t * 3]], P[tris[t * 3 + 1]], P[tris[t * 3 + 2]]);
                    if (d < best) { best = d; hint = t; }
                }
                if (best > worst) worst = best;
            }
            return worst;
        }

        /// <summary>Distance from p to the triangle abc.</summary>
        static float PointTri(Vector3 p, Vector3 a, Vector3 b, Vector3 c)
        {
            Vector3 ab = b - a, ac = c - a, ap = p - a;
            float d1 = Vector3.Dot(ab, ap), d2 = Vector3.Dot(ac, ap);
            if (d1 <= 0f && d2 <= 0f) return ap.magnitude;
            Vector3 bp = p - b;
            float d3 = Vector3.Dot(ab, bp), d4 = Vector3.Dot(ac, bp);
            if (d3 >= 0f && d4 <= d3) return bp.magnitude;
            float vc = d1 * d4 - d3 * d2;
            if (vc <= 0f && d1 >= 0f && d3 <= 0f) return (p - (a + ab * (d1 / (d1 - d3)))).magnitude;
            Vector3 cp = p - c;
            float d5 = Vector3.Dot(ab, cp), d6 = Vector3.Dot(ac, cp);
            if (d6 >= 0f && d5 <= d6) return cp.magnitude;
            float vb = d5 * d2 - d1 * d6;
            if (vb <= 0f && d2 >= 0f && d6 <= 0f) return (p - (a + ac * (d2 / (d2 - d6)))).magnitude;
            float va = d3 * d6 - d5 * d4;
            if (va <= 0f && (d4 - d3) >= 0f && (d5 - d6) >= 0f)
                return (p - (b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6))))).magnitude;
            float denom = 1f / (va + vb + vc);
            return (p - (a + ab * (vb * denom) + ac * (vc * denom))).magnitude;
        }
    }
}
