using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Walkers stand on whatever ground is under them, so without help they would stroll
    /// straight up a 12 m quarry face or out of a 14 m deep river channel. Where the new
    /// maps' ground is cliff-steep (a 4 m step over 4 m), an invisible wall follows the
    /// edge, so robots use the haul roads, ramps and bridges like the design intends.
    /// The walls are on the Ignore Raycast layer: shots, the camera and the ground probes
    /// pass through them, and the AI grid sees them as solid.
    /// </summary>
    public static class CliffGuard
    {
        const float Step = 4f;          // sample spacing
        const float Rise = 4.2f;        // height difference over one step that counts as a cliff
        const float Half = 600f;
        const float Tile = 160f;

        public static void Build(MapId map, Transform root)
        {
            Physics.IgnoreLayerCollision(Shell.ShotLayer, 2, true);
            var parent = new GameObject("CliffGuards").transform;
            parent.SetParent(root, false);
            int n = Mathf.RoundToInt(Half * 2f / Step);
            int tiles = Mathf.CeilToInt(Half * 2f / Tile);
            var verts = new List<Vector3>[tiles * tiles];
            var tris = new List<int>[tiles * tiles];
            int count = 0;
            float H(int i, int j) => BattleGround.HeightAt(-Half + i * Step, -Half + j * Step);
            // Steep ground under buildings (a terraced village on a cliff) gets no wall: robots
            // stand on the roofs there, and walls hidden among the houses trapped them.
            Physics.SyncTransforms();
            bool Built(float x, float z, float ground)
            {
                if (!Physics.Raycast(new Vector3(x, ground + 80f, z), Vector3.down, out RaycastHit hit, 90f, ~(1 << 2), QueryTriggerInteraction.Ignore)) return false;
                return hit.point.y > ground + 2f;
            }
            int skipped = 0;
            void Wall(Vector3 a, Vector3 b, float low, float high)
            {
                Vector3 mid = (a + b) * 0.5f;
                int ti = Mathf.Clamp(Mathf.FloorToInt((mid.x + Half) / Tile), 0, tiles - 1);
                int tj = Mathf.Clamp(Mathf.FloorToInt((mid.z + Half) / Tile), 0, tiles - 1);
                int k = tj * tiles + ti;
                if (verts[k] == null) { verts[k] = new List<Vector3>(); tris[k] = new List<int>(); }
                var v = verts[k];
                int s = v.Count;
                v.Add(new Vector3(a.x, low, a.z)); v.Add(new Vector3(b.x, low, b.z));
                v.Add(new Vector3(b.x, high, b.z)); v.Add(new Vector3(a.x, high, a.z));
                // Two-sided: robots are stopped from both sides.
                tris[k].AddRange(new[] { s, s + 1, s + 2, s, s + 2, s + 3, s, s + 2, s + 1, s, s + 3, s + 2 });
                count++;
            }
            for (int j = 0; j < n; j++)
            for (int i = 0; i < n; i++)
            {
                float h00 = H(i, j), h10 = H(i + 1, j), h01 = H(i, j + 1);
                float x = -Half + i * Step, z = -Half + j * Step;
                // Edge between this sample and the one east: the wall runs north-south half way.
                if (Mathf.Abs(h10 - h00) > Rise && (Built(x, z, h00) || Built(x + Step, z, h10))) skipped++;
                else if (Mathf.Abs(h10 - h00) > Rise)
                {
                    float xm = x + Step * 0.5f;
                    float lo = Mathf.Min(h00, h10) - 2f, hi = Mathf.Max(h00, h10) + 22f;
                    Wall(new Vector3(xm, 0f, z - Step * 0.5f), new Vector3(xm, 0f, z + Step * 0.5f), lo, hi);
                }
                if (Mathf.Abs(h01 - h00) > Rise && (Built(x, z, h00) || Built(x, z + Step, h01))) skipped++;
                else if (Mathf.Abs(h01 - h00) > Rise)
                {
                    float zm = z + Step * 0.5f;
                    float lo = Mathf.Min(h00, h01) - 2f, hi = Mathf.Max(h00, h01) + 22f;
                    Wall(new Vector3(x - Step * 0.5f, 0f, zm), new Vector3(x + Step * 0.5f, 0f, zm), lo, hi);
                }
            }
            for (int k = 0; k < verts.Length; k++)
            {
                if (verts[k] == null) continue;
                var mesh = new Mesh { name = "CliffGuard" };
                if (verts[k].Count > 65000) mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
                mesh.SetVertices(verts[k]);
                mesh.SetTriangles(tris[k], 0);
                var go = new GameObject("CliffGuard");
                go.layer = 2;
                go.transform.SetParent(parent, false);
                go.AddComponent<MeshCollider>().sharedMesh = mesh;
            }
            Debug.Log("[CliffGuard] " + count + " wall pieces on " + map + ", " + skipped + " left out under buildings");
        }
    }
}
