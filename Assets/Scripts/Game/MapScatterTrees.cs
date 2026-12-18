using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Trees on the new maps give way to the robots: a war machine that walks into a tree
    /// snaps it at the foot and it goes over, slowly at first and then faster, the way a
    /// real trunk falls about its base, and crashes down onto its branches with a burst of
    /// its own leaves and a bounce. Big explosions fell the trees around them too. Fallen
    /// trees stay where they lie for the rest of the battle; nothing about a tree blocks a
    /// robot any more (the old invisible trunk boxes trapped them in the woods).
    /// </summary>
    public partial class MapScatter
    {
        public static MapScatter Instance { get; private set; }

        class TreeGroup
        {
            public string name;
            public int count;
            public readonly List<Kind> kinds = new List<Kind>();
            /// <summary>Per 80 m cell: each tree's index in the exported instance list (for its distance card).</summary>
            public Dictionary<int, List<int>> index;
            /// <summary>Per 80 m cell: which trees are down (made the first time one falls there).</summary>
            public readonly Dictionary<int, bool[]> down = new Dictionary<int, bool[]>();
            public float height, crown;
            public Color32[] bark, leaf;
            public CardSlot[] cards;
        }

        class CardMesh
        {
            public Mesh mesh;
            public Vector3[] v;
            public bool dirty;
        }

        struct CardSlot
        {
            public CardMesh mesh;
            public int start;
        }

        struct TreeRef
        {
            public int group, cell, n;
            public Vector3 pos;
            public float height, trunk;
        }

        class Fall
        {
            public TreeGroup g;
            public Matrix4x4 m0, m;
            public Vector3 pivot, dir, axis;
            public float length, angle, vel, end;
            public int bounces;
            public bool rest;
        }

        const float FineCell = 12f;
        const int FineGrid = 400;

        readonly List<TreeGroup> groups = new List<TreeGroup>();
        readonly Dictionary<string, TreeGroup> groupByName = new Dictionary<string, TreeGroup>();
        TreeRef[] trees;
        readonly Dictionary<int, List<int>> fine = new Dictionary<int, List<int>>();
        readonly List<Fall> falls = new List<Fall>();
        readonly List<CardMesh> cardMeshes = new List<CardMesh>();
        readonly Dictionary<Damageable, Vector2> robotShape = new Dictionary<Damageable, Vector2>();
        float nextTick;

        /// <summary>Trees knocked over this battle (for the ?perf readout and tests).</summary>
        public static int StatFallen;

        void OnEnable() { Instance = this; StatFallen = 0; }
        void OnDisable() { if (Instance == this) Instance = null; }

        void JoinGroup(Kind k, string name, int count, Dictionary<int, List<int>> index, Vector3 lo, Vector3 hi, Color32[] palette, bool leaves)
        {
            string key = name + "#" + count;
            if (!groupByName.TryGetValue(key, out var g))
            {
                g = new TreeGroup { name = name, count = count, index = index };
                groupByName[key] = g;
                groups.Add(g);
            }
            g.kinds.Add(k);
            k.group = g;
            g.height = Mathf.Max(g.height, hi.y);
            g.crown = Mathf.Max(g.crown, Mathf.Max(hi.x - lo.x, hi.z - lo.z) * 0.5f);
            if (palette != null && palette.Length > 0)
            {
                if (leaves) g.leaf = palette;
                else g.bark = palette;
            }
        }

        /// <summary>One tile of distance cards (MapData.BuildCards): which tree each card belongs to
        /// (variant, index in the exported instance list) and its first vertex.</summary>
        public void AddCards(Mesh mesh, Vector3[] verts, List<string> variant, List<int> instance, List<int> start)
        {
            var cm = new CardMesh { mesh = mesh, v = verts };
            cardMeshes.Add(cm);
            for (int i = 0; i < variant.Count; i++)
                foreach (var g in groups)
                {
                    if (g.name != variant[i] || instance[i] < 0 || instance[i] >= g.count) continue;
                    if (g.cards == null) g.cards = new CardSlot[g.count];
                    g.cards[instance[i]] = new CardSlot { mesh = cm, start = start[i] };
                }
        }

        /// <summary>Called once every tree is in: builds the lookup used to find trees around a robot.</summary>
        public void FinishTrees()
        {
            var list = new List<TreeRef>();
            for (int gi = 0; gi < groups.Count; gi++)
            {
                var g = groups[gi];
                if (g.kinds.Count == 0) continue;
                foreach (var kv in g.kinds[0].cells)
                {
                    var arr = kv.Value;
                    for (int n = 0; n < arr.Length; n++)
                    {
                        float sc = ((Vector3)arr[n].GetColumn(0)).magnitude;
                        list.Add(new TreeRef
                        {
                            group = gi, cell = kv.Key, n = n,
                            pos = arr[n].GetColumn(3),
                            height = g.height * sc,
                            trunk = Mathf.Clamp(g.crown * 0.1f, 0.3f, 0.9f) * sc,
                        });
                    }
                }
            }
            trees = list.ToArray();
            fine.Clear();
            for (int t = 0; t < trees.Length; t++)
            {
                int key = FineKey(trees[t].pos.x, trees[t].pos.z);
                if (!fine.TryGetValue(key, out var l)) fine[key] = l = new List<int>();
                l.Add(t);
            }
            Debug.Log("[MapScatter] " + trees.Length + " trees can be knocked over (" + groups.Count + " kinds)");
        }

        static int FineKey(float x, float z)
        {
            int i = Mathf.Clamp(Mathf.FloorToInt((x + 2400f) / FineCell), 0, FineGrid - 1);
            int j = Mathf.Clamp(Mathf.FloorToInt((z + 2400f) / FineCell), 0, FineGrid - 1);
            return j * FineGrid + i;
        }

        void Update()
        {
            if (trees == null || trees.Length == 0) return;
            if (Time.time >= nextTick)
            {
                nextTick = Time.time + 0.05f;
                foreach (var d in Damageable.All)
                {
                    if (d == null || d.IsDead || d.Body == null) continue;
                    if (!robotShape.TryGetValue(d, out var shape)) robotShape[d] = shape = ShapeOf(d);
                    if (shape.x <= 0f) continue;   // not a robot (depots, cores)
                    Vector3 p = d.Body.position;
                    Vector3 v = Compat.GetVelocity(d.Body);
                    Touch(p, shape.x, p.y + shape.y, new Vector3(v.x, 0f, v.z), false);
                }
            }
            Animate(Mathf.Min(Time.deltaTime, 0.05f));
        }

        /// <summary>A robot's reach round its middle (x) and the height of its feet below its body (y); x = 0 for non-robots.</summary>
        static Vector2 ShapeOf(Damageable d)
        {
            if (d.GetComponent<Locomotion>() == null) return Vector2.zero;
            var cols = d.GetComponents<Collider>();
            if (cols.Length == 0) return new Vector2(4f, -8f);
            Bounds b = cols[0].bounds;
            foreach (var c in cols) b.Encapsulate(c.bounds);
            Vector3 p = d.Body.position;
            float r = Mathf.Max(3f, Mathf.Max(b.extents.x, b.extents.z) * 0.9f);
            // Arms and weapon pods reach beyond the hull box: trees give way before they'd pass through them.
            var rs = d.GetComponentsInChildren<Renderer>();
            if (rs.Length > 0)
            {
                Bounds vb = rs[0].bounds;
                foreach (var rr in rs) if (!(rr is ParticleSystemRenderer)) vb.Encapsulate(rr.bounds);
                float vx = Mathf.Max(Mathf.Abs(vb.min.x - p.x), Mathf.Abs(vb.max.x - p.x));
                float vz = Mathf.Max(Mathf.Abs(vb.min.z - p.z), Mathf.Abs(vb.max.z - p.z));
                r = Mathf.Max(r, Mathf.Min(Mathf.Max(vx, vz) * 0.75f, r * 2f));
            }
            // Walkers' hull boxes stop above the knees: the feet are a few metres lower still.
            float feet = b.min.y - p.y - 3f;
            var walker = d.GetComponent<WalkerLocomotion>();
            if (walker != null) feet = Mathf.Min(feet, -walker.standHeight * d.transform.lossyScale.y);
            return new Vector2(r, feet);
        }

        /// <summary>Knocks over the trees within reach of a robot (or a blast) at p.</summary>
        void Touch(Vector3 p, float reach, float feetY, Vector3 push, bool blast)
        {
            float span = reach + 1f;
            int i0 = Mathf.Clamp(Mathf.FloorToInt((p.x - span + 2400f) / FineCell), 0, FineGrid - 1);
            int i1 = Mathf.Clamp(Mathf.FloorToInt((p.x + span + 2400f) / FineCell), 0, FineGrid - 1);
            int j0 = Mathf.Clamp(Mathf.FloorToInt((p.z - span + 2400f) / FineCell), 0, FineGrid - 1);
            int j1 = Mathf.Clamp(Mathf.FloorToInt((p.z + span + 2400f) / FineCell), 0, FineGrid - 1);
            for (int j = j0; j <= j1; j++)
            for (int i = i0; i <= i1; i++)
            {
                if (!fine.TryGetValue(j * FineGrid + i, out var list)) continue;
                for (int q = 0; q < list.Count; q++)
                {
                    ref TreeRef t = ref trees[list[q]];
                    float dx = t.pos.x - p.x, dz = t.pos.z - p.z;
                    float rr = reach + t.trunk;
                    if (dx * dx + dz * dz > rr * rr) continue;
                    // Jumping over the tops doesn't count.
                    if (feetY > t.pos.y + t.height * 0.8f) continue;
                    var g = groups[t.group];
                    if (g.down.TryGetValue(t.cell, out var dn) && dn[t.n]) continue;
                    Vector3 away = new Vector3(dx, 0f, dz);
                    if (away.sqrMagnitude < 0.01f) away = push.sqrMagnitude > 0.01f ? push : Random.insideUnitSphere;
                    away.y = 0f;
                    away.Normalize();
                    // A walking robot shoves the tree the way it is going; a blast throws it straight away.
                    Vector3 dir = away;
                    float speed = push.magnitude;
                    if (!blast && speed > 0.5f) dir = (away + push / speed * 1.5f).normalized;
                    Fell(g, t, dir, blast ? 0.9f : 0.25f + Mathf.Min(speed, 12f) * 0.03f);
                }
            }
        }

        void Fell(TreeGroup g, TreeRef t, Vector3 dir, float kick)
        {
            if (!g.down.TryGetValue(t.cell, out var dn))
                g.down[t.cell] = dn = new bool[g.kinds[0].cells[t.cell].Length];
            dn[t.n] = true;
            StatFallen++;
            var m0 = g.kinds[0].cells[t.cell][t.n];
            float sc = ((Vector3)m0.GetColumn(0)).magnitude;
            var f = new Fall
            {
                g = g, m0 = m0, m = m0, dir = dir,
                axis = Vector3.Cross(Vector3.up, dir).normalized,
                pivot = t.pos + Vector3.up * 0.4f * sc,
                length = Mathf.Max(3f, t.height),
                angle = 3f * Mathf.Deg2Rad,
                vel = kick,
            };
            // It comes to rest on its branches where the ground ahead catches the crown.
            float reachAt = f.length * 0.75f;
            Vector3 at = t.pos + dir * reachAt;
            float rise = BattleGround.HeightAt(at.x, at.z) - t.pos.y + g.crown * sc * 0.45f;
            f.end = Mathf.Acos(Mathf.Clamp(rise / reachAt, -0.55f, 0.6f));
            falls.Add(f);

            // Hide its distance card (if it has one): it is drawn lying down from now on.
            if (g.cards != null && g.index != null && g.index.TryGetValue(t.cell, out var idx) && t.n < idx.Count)
            {
                var slot = g.cards[idx[t.n]];
                if (slot.mesh != null)
                {
                    var v = slot.mesh.v;
                    for (int k = 1; k < 8 && slot.start + k < v.Length; k++) v[slot.start + k] = v[slot.start];
                    slot.mesh.dirty = true;
                }
            }

            // The trunk snaps at the foot: splinters of its own bark, a crack.
            Vector3 foot = t.pos + Vector3.up * sc;
            if (g.bark != null)
                Rubble.Burst(Rubble.Shape.Splinter, foot, new Vector3(0.6f, 0.6f, 0.6f) * sc, 6, g.bark, g.bark.Length, 0.4f * sc, 1.2f * sc, 4f, dir * 2f);
            GameAudio.Play(Sfx.TreeSnap, foot, 0.4f, Random.Range(1.15f, 1.35f));
        }

        void Animate(float dt)
        {
            if (falls.Count == 0) return;
            float h = dt * 0.5f;
            foreach (var f in falls)
            {
                if (f.rest) continue;
                for (int s = 0; s < 2; s++)
                {
                    // A rod swinging down about its foot: slow to start, quick at the end.
                    f.vel += 1.5f * 9.81f / f.length * Mathf.Sin(f.angle) * h;
                    f.angle += f.vel * h;
                    if (f.angle < 0f) { f.angle = 0f; f.vel = Mathf.Abs(f.vel); }
                    if (f.angle >= f.end && f.vel > 0f)
                    {
                        f.angle = f.end;
                        if (f.bounces == 0) Landed(f);
                        f.bounces++;
                        // The crown springs it back up a little, twice, and it settles.
                        f.vel = f.bounces < 3 ? -f.vel * (f.bounces == 1 ? 0.2f : 0.12f) : 0f;
                        if (f.bounces >= 3) { f.rest = true; break; }
                    }
                }
                var rot = Quaternion.AngleAxis(f.angle * Mathf.Rad2Deg, f.axis);
                f.m = Matrix4x4.TRS(f.pivot, rot, Vector3.one) * Matrix4x4.Translate(-f.pivot) * f.m0;
            }
        }

        void Landed(Fall f)
        {
            Vector3 down = Quaternion.AngleAxis(f.end * Mathf.Rad2Deg, f.axis) * Vector3.up;
            Vector3 crown = f.pivot + down * f.length * 0.65f;
            var g = f.g;
            var pal = g.leaf ?? g.bark;
            if (pal != null)
                Rubble.Burst(g.leaf != null ? Rubble.Shape.Leaf : Rubble.Shape.Splinter, crown + Vector3.up, new Vector3(3f, 1.5f, 3f), 18, pal, pal.Length, 0.25f, 0.6f, 5f, Vector3.up * 2f, 0.8f);
            Fx.Dust(crown, 1.4f + f.length * 0.05f);
            GameAudio.Play(Sfx.TreeFall, crown, 0.7f, Random.Range(0.7f, 0.85f));
            FollowCamera.Shake(0.04f, crown, 60f);
        }

        /// <summary>A big explosion fells the trees close round it.</summary>
        public static void Blast(Vector3 pos, float radius)
        {
            var s = Instance;
            if (s == null || s.trees == null || radius < 2.5f) return;
            s.Touch(pos, radius * 0.6f, pos.y - 4f, Vector3.zero, true);
        }

        readonly Matrix4x4[] fallNear = new Matrix4x4[256];
        readonly Matrix4x4[] fallFar = new Matrix4x4[256];

        void DrawFallen(Vector3 cp, bool shadowsOn, float shadowRange)
        {
            foreach (var cm in cardMeshes)
                if (cm.dirty) { cm.dirty = false; cm.mesh.SetVertices(cm.v); }
            if (falls.Count == 0) return;
            float sr2 = shadowRange * shadowRange;
            foreach (var g in groups)
            {
                int near = 0, far = 0;
                foreach (var f in falls)
                {
                    if (f.g != g) continue;
                    float dx = f.pivot.x - cp.x, dz = f.pivot.z - cp.z;
                    float d2 = dx * dx + dz * dz;
                    if (d2 > 900f * 900f) continue;
                    if (shadowsOn && d2 < sr2 && near < fallNear.Length) fallNear[near++] = f.m;
                    else if (far < fallFar.Length) fallFar[far++] = f.m;
                }
                if (near + far == 0) continue;
                foreach (var k in g.kinds)
                {
                    if (near > 0) Draw(k, k.mesh, fallNear, near, true);
                    if (far > 0) Draw(k, k.mesh, fallFar, far, false);
                }
            }
        }
    }
}
