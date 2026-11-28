using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// DRY SEA: dunes on a dried-up seabed. A tanker that broke its back lies across the
    /// middle of the map; the gap between its two halves is the centre point. Stranded
    /// freighters and an old fallen war machine give cover on the flanks, with open sand
    /// lanes between them. Wreck models come from Tools/mechs/wrecks.py.
    /// </summary>
    public static partial class MapBuilder
    {
        static Material[] WreckPalette(Material sand)
        {
            var a = A;
            return new[]
            {
                a.Paint(new Color(0.42f, 0.24f, 0.15f), 0.35f, 0.22f, true),    // rusted hull plating
                a.Paint(new Color(0.46f, 0.16f, 0.11f), 0.25f, 0.25f, true),    // faded antifouling red
                a.Paint(new Color(0.17f, 0.1f, 0.07f), 0.45f, 0.2f, true),      // burnt, rusted steelwork
                a.Paint(new Color(0.4f, 0.36f, 0.32f), 0.6f, 0.3f, false),      // bare weathered steel
                a.Paint(new Color(0.5f, 0.46f, 0.42f), 0.7f, 0.35f, false),
                a.Paint(new Color(0.74f, 0.7f, 0.6f), 0.15f, 0.25f, true),      // sun-bleached superstructure paint
                a.Glow(new Color(1f, 0.6f, 0.3f), 0.6f),
                a.Paint(new Color(0.03f, 0.025f, 0.02f), 0.1f, 0.1f, false),    // holes, windows, the dark inside
                a.Paint(new Color(0.08f, 0.07f, 0.06f), 0f, 0.15f, false),
                sand,
            };
        }

        static readonly HashSet<Mesh> sandPainted = new HashSet<Mesh>();

        /// <summary>
        /// The terrain shader reads vertex colours (red = patchiness, green = rock on steep
        /// slopes). Model meshes have none, so give the sand drifts plain sand.
        /// </summary>
        static void PaintSand(Transform t, Material sand)
        {
            if (sand == null) return;
            foreach (var r in t.GetComponentsInChildren<MeshRenderer>())
            {
                bool usesSand = false;
                foreach (var m in r.sharedMaterials) if (m == sand) { usesSand = true; break; }
                if (!usesSand) continue;
                var mesh = r.GetComponent<MeshFilter>().sharedMesh;
                if (mesh == null || !sandPainted.Add(mesh)) continue;
                var v = mesh.vertices;
                var c = new Color[v.Length];
                for (int i = 0; i < v.Length; i++)
                    c[i] = new Color(Mathf.PerlinNoise(v[i].x * 0.05f + 3.1f, v[i].z * 0.05f + 7.7f), 0f, 1f, 1f);
                mesh.colors = c;
            }
        }

        static void Wreck(Transform root, string name, Vector3 pos, float yaw, Material[] mats, Material sand, Vector3 fallback)
        {
            var t = Landmark(root, name, pos, yaw, mats, true, 1f, fallback);
            PaintSand(t, sand);
        }

        static void BuildDrySea(Transform root, MapLayout l)
        {
            var a = A;
            var sandTerrain = BattleGround.Mat(MapId.DrySea);
            var sandPaint = a.Paint(new Color(0.78f, 0.64f, 0.46f), 0f, 0.08f, false);
            var sand = sandTerrain != null ? sandTerrain : sandPaint;
            var rust = WreckPalette(sand);

            // The broken tanker across the middle. Its two halves leave a 40 m gap at the
            // centre point: the only way straight through, so the fight for B happens there.
            Wreck(root, "TankerStern", new Vector3(-56f, 0f, 2f), 90f, rust, sand, new Vector3(21f, 14f, 72f));
            Wreck(root, "TankerBow", new Vector3(42f, 0f, -3f), 90f, rust, sand, new Vector3(21f, 12f, 46f));

            // Stranded freighters and the fallen war machine guard the flanks, placed
            // point-symmetrically so both teams get the same cover on the way to A and C.
            Wreck(root, "Freighter", new Vector3(-232f, 0f, 104f), 14f, rust, sand, new Vector3(13f, 9f, 78f));
            Wreck(root, "Freighter", new Vector3(232f, 0f, -104f), 194f, rust, sand, new Vector3(13f, 9f, 78f));
            Wreck(root, "FallenWalker", new Vector3(-178f, 0f, -92f), 35f, rust, sand, new Vector3(18f, 10f, 30f));
            Wreck(root, "FallenWalker", new Vector3(178f, 0f, 92f), 215f, rust, sand, new Vector3(18f, 10f, 30f));
            // A capsized midship section on each flank lane: a 96 m steel tunnel, keel up,
            // that the fight walks straight through, lit only through the rust holes.
            Wreck(root, "CapsizedHull", new Vector3(-180f, 0f, 190f), 6f, rust, sand, new Vector3(47f, 30f, 96f));
            Wreck(root, "CapsizedHull", new Vector3(180f, 0f, -190f), 186f, rust, sand, new Vector3(47f, 30f, 96f));

            // Low cover between the wrecks: torn hull plates, buoys, drums and sandstone.
            var rnd = new System.Random(911);
            float R() => (float)rnd.NextDouble();
            var sandstone = a.Tinted(a.wallMat, new Color(0.74f, 0.58f, 0.42f));
            var sandstoneDark = a.Tinted(a.wallMat, new Color(0.56f, 0.42f, 0.3f));
            int placed = 0;
            for (int tries = 0; tries < 400 && placed < 46; tries++)
            {
                Vector3 p = new Vector3((R() * 2f - 1f) * 300f, 0f, (R() * 2f - 1f) * 330f);
                if (!Frontier.Clear(p, l, 26f)) continue;
                if (Physics.CheckSphere(p + Vector3.up * 3f, 12f)) continue;
                float yaw = R() * 360f;
                Quaternion q = Quaternion.Euler(0f, yaw, 0f);
                switch (placed % 4)
                {
                    case 0:
                        // A torn hull plate standing on edge in the sand, with its frame showing.
                        Prim(PrimitiveType.Cube, root, p + Vector3.up * 3.2f, yaw, new Vector3(11f, 7.5f, 0.5f), rust[0], R() * 30f - 15f, R() * 16f - 8f);
                        Prim(PrimitiveType.Cube, root, p + q * new Vector3(0f, 2.2f, 0.6f), yaw, new Vector3(0.5f, 5f, 0.9f), rust[2], 0f, R() * 10f - 5f);
                        break;
                    case 1:
                        // A navigation buoy fallen on its side, and a rusted mooring drum.
                        Prim(PrimitiveType.Cylinder, root, p + Vector3.up * 2.2f, yaw, new Vector3(4.4f, 2.6f, 4.4f), rust[1], 0f, 90f + R() * 10f);
                        Prim(PrimitiveType.Cylinder, root, p + q * new Vector3(6f, 1.4f, 2f), yaw, new Vector3(2.8f, 1.4f, 2.8f), rust[0]);
                        break;
                    case 2:
                        // Sandstone outcrop
                        for (int k = 0; k < 3; k++)
                        {
                            Vector3 off = new Vector3(R() * 2f - 1f, 0f, R() * 2f - 1f) * 6f;
                            float h = 5f + R() * 7f;
                            Prim(PrimitiveType.Cube, root, p + off + Vector3.up * h * 0.4f, R() * 360f,
                                new Vector3(8f + R() * 6f, h, 7f + R() * 5f), k % 2 == 0 ? sandstone : sandstoneDark, R() * 14f - 7f, R() * 14f - 7f);
                        }
                        break;
                    default:
                        // A spilled row of cargo drums
                        for (int k = 0; k < 4; k++)
                            Prim(PrimitiveType.Cylinder, root, p + q * new Vector3((k - 1.5f) * 2.6f, 1.1f, R() * 2f), yaw, new Vector3(2.2f, 1.2f, 2.2f), k % 2 == 0 ? rust[1] : rust[3], R() < 0.5f ? 90f : 0f, 0f);
                        break;
                }
                placed++;
            }

            // Hot, hazy afternoon: high sun, bleached sky, warm dust in the air.
            Lighting(new Color(1f, 0.9f, 0.74f), 1.55f, Quaternion.Euler(48f, -40f, 0f),
                new Color(0.8f, 0.7f, 0.56f), 120f, 900f,
                new Color(0.66f, 0.66f, 0.68f), new Color(0.66f, 0.55f, 0.42f));
        }
    }
}
