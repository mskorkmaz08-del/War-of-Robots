using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace RobotArena
{
    /// <summary>
    /// Draws the new maps' repeated things (rocks, berms, shrubs, pebbles, trees) with GPU
    /// instancing: thousands of copies of a few detailed meshes cost a few draw calls.
    /// Instances are bucketed in 80 m cells; each frame only the cells in front of the
    /// camera and within each kind's draw distance are drawn. Small things (pebbles,
    /// shrubs) and the 3D trees stop at a short distance; the trees carry on as flat
    /// cards beyond it (MapImpostors). Rocks and pebbles switch to a lighter copy where
    /// the difference is under a pixel (MapLod.Cluster).
    /// </summary>
    public partial class MapScatter : MonoBehaviour
    {
        const float Cell = 80f;
        const float Origin = -2400f;
        const int Grid = 60;

        class Kind
        {
            public Mesh mesh;
            public Material[] mats;
            public float far;
            public bool tree;
            public Vector3 centre, size;
            /// <summary>Lighter copies, closest to the full mesh first, and how far each is off (m).</summary>
            public Mesh[] lods;
            public float[] lodErr;
            public readonly Dictionary<int, Matrix4x4[]> cells = new Dictionary<int, Matrix4x4[]>();
            public readonly Dictionary<int, float[]> scale2 = new Dictionary<int, float[]>();
            /// <summary>Trees that can be knocked over (wood and leaves of a variant share one).</summary>
            public TreeGroup group;
        }

        readonly List<Kind> kinds = new List<Kind>();
        const int MaxLevels = 6;
        readonly Matrix4x4[][] batch = NewBatches();
        readonly Matrix4x4[][] shadowBatch = NewBatches();
        readonly int[] count = new int[MaxLevels], shadowCount = new int[MaxLevels];
        readonly float[] lodD2 = new float[MaxLevels];

        static Matrix4x4[][] NewBatches()
        {
            var b = new Matrix4x4[MaxLevels][];
            for (int i = 0; i < MaxLevels; i++) b[i] = new Matrix4x4[1023];
            return b;
        }
        readonly Plane[] planes = new Plane[6];
        bool instancing;

        /// <summary>Last frame's counts for the ?perf readout: instances and triangles drawn (shadow-casting, plain, far copies).</summary>
        public static int StatShadowInst, StatPlainInst, StatFarInst;
        public static long StatTris;

        /// <summary>How far the 3D trees are drawn (the cards take over beyond).</summary>
        public static float TreeFar = 130f;

        void Awake()
        {
            instancing = SystemInfo.supportsInstancing;
        }

        public void Add(Mesh mesh, Material[] mats, Matrix4x4[] inst, float far, bool tree, Vector3 centre, Vector3 size, Mesh[] lods = null, float[] lodErr = null,
            string fellGroup = null, Color32[] palette = null, bool leaves = false)
        {
            if (lods != null && lods.Length > MaxLevels - 1)
            {
                System.Array.Resize(ref lods, MaxLevels - 1);
                System.Array.Resize(ref lodErr, MaxLevels - 1);
            }
            var k = new Kind { mesh = mesh, mats = mats, far = far, tree = tree, centre = centre, size = size, lods = lods, lodErr = lodErr };
            var lists = new Dictionary<int, List<Matrix4x4>>();
            var index = fellGroup != null ? new Dictionary<int, List<int>>() : null;
            for (int q = 0; q < inst.Length; q++)
            {
                var m = inst[q];
                Vector3 p = m.GetColumn(3);
                int key = CellKey(p.x, p.z);
                if (!lists.TryGetValue(key, out var list)) lists[key] = list = new List<Matrix4x4>();
                list.Add(m);
                if (index != null)
                {
                    if (!index.TryGetValue(key, out var il)) index[key] = il = new List<int>();
                    il.Add(q);
                }
            }
            if (fellGroup != null) JoinGroup(k, fellGroup, inst.Length, index, centre - size * 0.5f, centre + size * 0.5f, palette, leaves);
            foreach (var kv in lists)
            {
                var arr = kv.Value.ToArray();
                var s2 = new float[arr.Length];
                for (int i = 0; i < arr.Length; i++)
                {
                    float sc = Mathf.Max(((Vector3)arr[i].GetColumn(0)).sqrMagnitude, Mathf.Max(((Vector3)arr[i].GetColumn(1)).sqrMagnitude, ((Vector3)arr[i].GetColumn(2)).sqrMagnitude));
                    s2[i] = sc;
                }
                k.cells[kv.Key] = arr;
                k.scale2[kv.Key] = s2;
            }
            kinds.Add(k);
        }

        static int CellKey(float x, float z)
        {
            int i = Mathf.Clamp(Mathf.FloorToInt((x - Origin) / Cell), 0, Grid - 1);
            int j = Mathf.Clamp(Mathf.FloorToInt((z - Origin) / Cell), 0, Grid - 1);
            return j * Grid + i;
        }

        void LateUpdate()
        {
            var cam = Camera.main;
            if (cam == null) return;
            Vector3 cp = cam.transform.position;
            GeometryUtility.CalculateFrustumPlanes(cam, planes);
            // Phones draw the small things and 3D trees a little less far.
            float q = Performance.IsPhone ? 0.8f : 1f;
            // Pixels per metre at 1 m: the lighter copy is used where it is off by under MapLod.PixelTolerance.
            StatShadowInst = StatPlainInst = StatFarInst = 0;
            StatTris = 0;
            bool shadowsOn = QualitySettings.shadows != ShadowQuality.Disable;
            float shadowRange = QualitySettings.shadowDistance + 30f;
            float focal = cam.pixelHeight * 0.5f / Mathf.Tan(Mathf.Max(cam.fieldOfView, 1f) * 0.5f * Mathf.Deg2Rad);
            foreach (var k in kinds)
            {
                float far = (k.tree ? TreeFar : k.far) * (k.far > 500f ? 1f : q);
                float far2 = far * far;
                // A lighter copy is drawn from where it is off by under MapLod.PixelTolerance.
                int levels = k.lods != null ? k.lods.Length : 0;
                for (int l = 0; l < levels; l++)
                {
                    float d = Mathf.Max(k.lodErr[l] * focal / MapLod.PixelTolerance, MapLod.MinDistance);
                    lodD2[l + 1] = d * d;
                }
                int ci0 = Mathf.Clamp(Mathf.FloorToInt((cp.x - far - Origin) / Cell), 0, Grid - 1);
                int ci1 = Mathf.Clamp(Mathf.FloorToInt((cp.x + far - Origin) / Cell), 0, Grid - 1);
                int cj0 = Mathf.Clamp(Mathf.FloorToInt((cp.z - far - Origin) / Cell), 0, Grid - 1);
                int cj1 = Mathf.Clamp(Mathf.FloorToInt((cp.z + far - Origin) / Cell), 0, Grid - 1);
                for (int l = 0; l <= levels; l++) count[l] = shadowCount[l] = 0;
                // Only things inside the shadow range go into the shadow map: an instanced batch
                // can't be culled thing by thing there, so a batch that casts shadows draws every
                // rock in it into the shadow map, even ones hundreds of metres away.
                bool casts = shadowsOn && (!Performance.IsPhone || !k.tree);
                float sr = shadowRange + Mathf.Max(k.size.x, Mathf.Max(k.size.y, k.size.z)) * 2f;
                float sr2 = casts ? sr * sr : -1f;
                float pad = Mathf.Max(k.size.x, k.size.y, k.size.z) * 1.5f + 4f;
                for (int j = cj0; j <= cj1; j++)
                for (int i = ci0; i <= ci1; i++)
                {
                    int key = j * Grid + i;
                    if (!k.cells.TryGetValue(key, out var list)) continue;
                    var b = new Bounds(new Vector3(Origin + (i + 0.5f) * Cell, cp.y, Origin + (j + 0.5f) * Cell), new Vector3(Cell + pad, 2000f, Cell + pad));
                    if (!GeometryUtility.TestPlanesAABB(planes, b)) continue;
                    float[] s2 = levels > 0 ? k.scale2[key] : null;
                    // Trees knocked over are drawn by the fall animation instead.
                    bool[] down = null;
                    if (k.group != null) k.group.down.TryGetValue(key, out down);
                    for (int n = 0; n < list.Length; n++)
                    {
                        if (down != null && down[n]) continue;
                        float dx = list[n].m03 - cp.x, dz = list[n].m23 - cp.z;
                        float d2 = dx * dx + dz * dz;
                        if (d2 > far2) continue;
                        int l = 0;
                        for (int t = levels; t >= 1; t--)
                            if (d2 > lodD2[t] * s2[n]) { l = t; break; }
                        if (d2 <= sr2)
                        {
                            shadowBatch[l][shadowCount[l]++] = list[n];
                            if (shadowCount[l] == 1023) { Draw(k, l, shadowBatch[l], 1023, true); shadowCount[l] = 0; }
                        }
                        else
                        {
                            batch[l][count[l]++] = list[n];
                            if (count[l] == 1023) { Draw(k, l, batch[l], 1023, false); count[l] = 0; }
                        }
                    }
                }
                for (int l = 0; l <= levels; l++)
                {
                    if (count[l] > 0) Draw(k, l, batch[l], count[l], false);
                    if (shadowCount[l] > 0) Draw(k, l, shadowBatch[l], shadowCount[l], true);
                }
            }
            DrawFallen(cp, shadowsOn, shadowRange);
        }

        void Draw(Kind k, int level, Matrix4x4[] list, int count, bool shadows) =>
            Draw(k, level == 0 ? k.mesh : k.lods[level - 1], list, count, shadows);

        void Draw(Kind k, Mesh mesh, Matrix4x4[] list, int count, bool shadows)
        {
            if (PerfStats.On)
            {
                if (shadows) StatShadowInst += count; else if (mesh == k.mesh) StatPlainInst += count; else StatFarInst += count;
                for (int s = 0; s < mesh.subMeshCount; s++) StatTris += (long)mesh.GetIndexCount(s) / 3 * count;
            }
            for (int s = 0; s < k.mats.Length && s < mesh.subMeshCount; s++)
            {
                if (instancing)
                    Graphics.DrawMeshInstanced(mesh, s, k.mats[s], list, count, null,
                        shadows ? ShadowCastingMode.On : ShadowCastingMode.Off, true, 0);
                else
                    for (int i = 0; i < count && i < 120; i++) Graphics.DrawMesh(mesh, list[i], k.mats[s], 0);
            }
        }
    }
}
