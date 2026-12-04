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
    /// cards beyond it (MapImpostors).
    /// </summary>
    public class MapScatter : MonoBehaviour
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
            public readonly Dictionary<int, List<Matrix4x4>> cells = new Dictionary<int, List<Matrix4x4>>();
        }

        readonly List<Kind> kinds = new List<Kind>();
        readonly Matrix4x4[] batch = new Matrix4x4[1023];
        readonly Plane[] planes = new Plane[6];
        bool instancing;

        /// <summary>How far the 3D trees are drawn (the cards take over beyond).</summary>
        public static float TreeFar = 130f;

        void Awake()
        {
            instancing = SystemInfo.supportsInstancing;
        }

        public void Add(Mesh mesh, Material[] mats, Matrix4x4[] inst, float far, bool tree, Vector3 centre, Vector3 size)
        {
            var k = new Kind { mesh = mesh, mats = mats, far = far, tree = tree, centre = centre, size = size };
            foreach (var m in inst)
            {
                Vector3 p = m.GetColumn(3);
                int key = CellKey(p.x, p.z);
                if (!k.cells.TryGetValue(key, out var list)) k.cells[key] = list = new List<Matrix4x4>();
                list.Add(m);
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
            foreach (var k in kinds)
            {
                float far = (k.tree ? TreeFar : k.far) * (k.far > 500f ? 1f : q);
                float far2 = far * far;
                int ci0 = Mathf.Clamp(Mathf.FloorToInt((cp.x - far - Origin) / Cell), 0, Grid - 1);
                int ci1 = Mathf.Clamp(Mathf.FloorToInt((cp.x + far - Origin) / Cell), 0, Grid - 1);
                int cj0 = Mathf.Clamp(Mathf.FloorToInt((cp.z - far - Origin) / Cell), 0, Grid - 1);
                int cj1 = Mathf.Clamp(Mathf.FloorToInt((cp.z + far - Origin) / Cell), 0, Grid - 1);
                int count = 0;
                float pad = Mathf.Max(k.size.x, k.size.y, k.size.z) * 1.5f + 4f;
                for (int j = cj0; j <= cj1; j++)
                for (int i = ci0; i <= ci1; i++)
                {
                    if (!k.cells.TryGetValue(j * Grid + i, out var list)) continue;
                    var b = new Bounds(new Vector3(Origin + (i + 0.5f) * Cell, cp.y, Origin + (j + 0.5f) * Cell), new Vector3(Cell + pad, 2000f, Cell + pad));
                    if (!GeometryUtility.TestPlanesAABB(planes, b)) continue;
                    foreach (var m in list)
                    {
                        float dx = m.m03 - cp.x, dz = m.m23 - cp.z;
                        if (dx * dx + dz * dz > far2) continue;
                        batch[count++] = m;
                        if (count == batch.Length) { Draw(k, count); count = 0; }
                    }
                }
                if (count > 0) Draw(k, count);
            }
        }

        void Draw(Kind k, int count)
        {
            bool shadows = !Performance.IsPhone || !k.tree;
            for (int s = 0; s < k.mats.Length && s < k.mesh.subMeshCount; s++)
            {
                if (instancing)
                    Graphics.DrawMeshInstanced(k.mesh, s, k.mats[s], batch, count, null,
                        shadows ? ShadowCastingMode.On : ShadowCastingMode.Off, true, 0);
                else
                    for (int i = 0; i < count && i < 120; i++) Graphics.DrawMesh(k.mesh, batch[i], k.mats[s], 0);
            }
        }
    }
}
