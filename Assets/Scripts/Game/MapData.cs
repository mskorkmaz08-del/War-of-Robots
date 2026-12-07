using System;
using System.Collections;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Unity.Collections;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.Rendering;

namespace RobotArena
{
    /// <summary>
    /// The new maps (December 2026 redesign): each is the approved Blender scene, turned
    /// into one file by Tools/mapdesign/export_map.py (StreamingAssets/Maps/&lt;Name&gt;.bytes,
    /// format WMP1): the sculpted ground with its paint, every building, machine and rock
    /// merged into 160 m tiles, repeated things (rocks, berms, shrubs, trees) as instances,
    /// and the water. This builds them in the scene.
    /// </summary>
    public static class MapData
    {
        // ---- file layout (JsonUtility mirrors of the exporter's json) ----

        [Serializable] class GridJ { public int n; public float x0, step, hmin, hscale; public int[] h, col, mask; }
        [Serializable] public class MeshJ { public int vc, ic, stride; public bool wide; public float[] bmin, bsize; public int[] subs, v, i; }
        [Serializable] class TileJ { public int i, j; public MeshJ mesh; public MeshJ col; }
        [Serializable] public class ScatterJ { public string name; public MeshJ mesh; public int n; public int[] m; public float[] lo, hi; public bool collide, tree; public float far; }
        [Serializable] class WaterJ { public string kind; public float level; public float[] outline; }
        [Serializable] class MapJ { public string name; public GridJ ground, far; public TileJ[] tiles; public ScatterJ[] scatter; public WaterJ[] water; }

        /// <summary>Which maps are built from a WMP1 file, and the file's name.</summary>
        public static string FileFor(MapId map)
        {
            switch (map)
            {
                case MapId.Mine: return "Mine";
                case MapId.Flood: return "Flood";
                case MapId.Valley: return "Valley";
                case MapId.Coast: return "Coast";
                default: return null;
            }
        }

        public static bool IsNew(MapId map) => FileFor(map) != null;

        /// <summary>Weathering recipe of the map's surfaces (MapSurface shader): 1 mine, 2 flood and harbour (grime, moss, water line), 3 snow.</summary>
        public static int Recipe(MapId map) => map == MapId.Mine ? 1 : map == MapId.Flood || map == MapId.Coast ? 2 : 3;

        /// <summary>Flood water level (the flooded city stands in water up to y = 0).</summary>
        public const float FloodLevel = 0f;

        // The map file, read in place from the download (no managed copy: a 40 MB byte[]
        // would stay in the phone's memory for good, the web heap never shrinks). The files
        // live in StreamingAssets, not Resources: everything in Resources sits in the web
        // page's memory for the whole session (all four maps, about 100 MB), while a
        // StreamingAssets file is only fetched for the match that needs it.
        static NativeArray<byte>.ReadOnly data;
        static int blobBase;

        // ---- vertex layout of the merged meshes ----

        [StructLayout(LayoutKind.Sequential)]
        public struct Vtx
        {
            public Vector3 p;
            public Vector3 n;
            public Color32 c;
            public ushort u0, u1;   // half floats
            public Color32 x;       // texcoord1, UNorm8 x4
        }

        public static readonly VertexAttributeDescriptor[] Layout =
        {
            new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float32, 3),
            new VertexAttributeDescriptor(VertexAttribute.Normal, VertexAttributeFormat.Float32, 3),
            new VertexAttributeDescriptor(VertexAttribute.Color, VertexAttributeFormat.UNorm8, 4),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord0, VertexAttributeFormat.Float16, 2),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord1, VertexAttributeFormat.UNorm8, 4),
        };

        public const MeshUpdateFlags Quiet = MeshUpdateFlags.DontValidateIndices | MeshUpdateFlags.DontNotifyMeshUsers | MeshUpdateFlags.DontRecalculateBounds;
        public const MeshUpdateFlags SubFlags = MeshUpdateFlags.DontValidateIndices | MeshUpdateFlags.DontNotifyMeshUsers;

        public static Material SurfMat, FacadeMat, LeafMat, GroundMat, GroundFarMat, WaterMat;

        /// <summary>Colour grade of the ground and trees (saturation, brightness) for the map being built.</summary>
        public static Vector4 Grade = new Vector4(1f, 1f, 0f, 0f);

        /// <summary>
        /// The harbour's grass and trees came out a bright lime green under the game's sun
        /// (Blender's renders tone them down): calmer, slightly darker there. Others unchanged.
        /// A testing switch ?lit=sun,ambient,sky,saturation,brightness overrides it (Frontier.DevLight).
        /// </summary>
        static Vector4 GradeFor(MapId map)
        {
            var g = map == MapId.Coast ? new Vector4(0.72f, 0.92f, 0f, 0f) : new Vector4(1f, 1f, 0f, 0f);
            var dev = Frontier.DevLight();
            if (dev != null) { if (dev[3] > 0f) g.x = dev[3]; if (dev[4] > 0f) g.y = dev[4]; }
            return g;
        }

        /// <summary>Test switch (?fac=...): drawn in place of the facade material when set.</summary>
        static Material DebugFacade;

        /// <summary>Distance detail levels of the map being built (ground chunks, tiles).</summary>
        static MapLod lod;

        // =====================================================================

        // On the web the garbage collector only runs between frames, so everything a map
        // build throws away (decoded vertices, the distance copies' work lists) used to pile
        // up until the end of the one frame that built the whole map: about 300 MB more for
        // the harbour, which made phones run out of memory and reload the page. The build is
        // now cut into steps of about this many vertices, with a frame between them.
        const int StepVertices = 120000;
        static int stepWork;

        /// <summary>True when enough has been built for one frame (the caller then yields a frame).</summary>
        static bool StepDone(int vertices)
        {
            stepWork += vertices;
            if (stepWork < StepVertices) return false;
            stepWork = 0;
            return true;
        }

        /// <summary>Builds the map under root over several frames; done(false) when the file is missing.</summary>
        public static IEnumerator BuildSteps(MapId map, Transform root, Action<bool> done)
        {
            string file = FileFor(map);
            if (file == null) { done?.Invoke(false); yield break; }
            string url = System.IO.Path.Combine(Application.streamingAssetsPath, "Maps", file + ".bytes");
            if (!url.Contains("://")) url = "file://" + url;
            using (var req = UnityWebRequest.Get(url))
            {
                // Cached by the page's offline cache (sw.js) after the first download.
                var op = req.SendWebRequest();
                while (!op.isDone) yield return null;
                if (req.result != UnityWebRequest.Result.Success)
                {
                    Debug.LogWarning("[MapData] could not load " + url + ": " + req.error);
                    done?.Invoke(false);
                    yield break;
                }
                data = req.downloadHandler.nativeData;
                if (data.Length < 8 || data[0] != 'W' || data[1] != 'M' || data[2] != 'P' || data[3] != '1')
                {
                    data = default;
                    done?.Invoke(false);
                    yield break;
                }
                var steps = BuildFrom(map, file, root);
                while (steps.MoveNext()) yield return steps.Current;
                data = default;
            }
            done?.Invoke(true);
        }

        static IEnumerator BuildFrom(MapId map, string file, Transform root)
        {
            int jl = I32(4);
            var jb = new byte[jl];
            for (int k = 0; k < jl; k++) jb[k] = data[8 + k];
            string json = System.Text.Encoding.UTF8.GetString(jb);
            jb = null;
            blobBase = 8 + jl;
            blobBase += (4 - blobBase % 4) % 4;
            var j = JsonUtility.FromJson<MapJ>(json);
            json = null;
            stepWork = 0;

            MakeMaterials(map);
            float t0 = Time.realtimeSinceStartup;
            int frames = 0;
            var lodGo = new GameObject("MapLod");
            lodGo.transform.SetParent(root, false);
            lod = lodGo.AddComponent<MapLod>();
            BuildGround(map, j.ground, root, true);
            yield return null; frames++;
            BuildGround(map, j.far, root, false);
            BuildWater(map, j.water, root);
            yield return null; frames++;
            var tiles = BuildTiles(j.tiles, root);
            while (tiles.MoveNext()) { yield return null; frames++; }
            var scatter = BuildScatter(j.scatter, root, file);
            while (scatter.MoveNext()) { yield return null; frames++; }
            CliffGuard.Build(map, root);
            Debug.Log("[MapData] built " + file + " in " + (Time.realtimeSinceStartup - t0).ToString("0.00") + " s over " + frames + " frames, " + lod.Count + " with distance levels");
            lod = null;
        }

        /// <summary>
        /// Drops the main-memory copy of a mesh that is only drawn (the graphics card keeps
        /// its own): about 40 % of a map's vertex data. Collision meshes keep theirs.
        /// </summary>
        static Mesh DrawOnly(Mesh m)
        {
            if (m != null) m.UploadMeshData(true);
            return m;
        }

        static int I32(int off) => data[off] | (data[off + 1] << 8) | (data[off + 2] << 16) | (data[off + 3] << 24);
        static float F32(int off) => BitConverter.Int32BitsToSingle(I32(off));

        /// <summary>Copies count 32-bit indices starting at byte off.</summary>
        static void CopyInts(int off, int[] dst, int count)
        {
            for (int k = 0; k < count; k++) dst[k] = I32(off + k * 4);
        }

        // ---------------------------------------------------------------------
        // Materials
        // ---------------------------------------------------------------------

        static Texture2D noiseTex;

        /// <summary>Tiling smooth noise (three octaves in R, G, B) shared by the map shaders.</summary>
        public static Texture2D Noise()
        {
            if (noiseTex != null) return noiseTex;
            const int S = 256;
            var px = new Color32[S * S];
            float[] Octave(int cells, int seed)
            {
                var g = new float[cells * cells];
                var r = new System.Random(seed);
                for (int k = 0; k < g.Length; k++) g[k] = (float)r.NextDouble();
                var o = new float[S * S];
                for (int y = 0; y < S; y++)
                for (int x = 0; x < S; x++)
                {
                    float fx = x * cells / (float)S, fy = y * cells / (float)S;
                    int ix = (int)fx, iy = (int)fy;
                    float u = fx - ix, v = fy - iy;
                    u = u * u * (3 - 2 * u); v = v * v * (3 - 2 * v);
                    float a = g[iy * cells + ix], b = g[iy * cells + (ix + 1) % cells];
                    float c = g[((iy + 1) % cells) * cells + ix], d = g[((iy + 1) % cells) * cells + (ix + 1) % cells];
                    o[y * S + x] = Mathf.Lerp(Mathf.Lerp(a, b, u), Mathf.Lerp(c, d, u), v);
                }
                return o;
            }
            // Fractal sums, contrast set so the values spread like Blender's noise (mean 0.5).
            var o1 = Octave(8, 1); var o2 = Octave(16, 2); var o3 = Octave(32, 3); var o4 = Octave(64, 4);
            for (int k = 0; k < px.Length; k++)
            {
                float a = (o1[k] * 0.55f + o2[k] * 0.27f + o3[k] * 0.12f + o4[k] * 0.06f - 0.5f) * 1.5f + 0.5f;
                float b = (o2[k] * 0.6f + o3[k] * 0.4f - 0.5f) * 1.6f + 0.5f;
                float c = (o3[k] * 0.6f + o4[k] * 0.4f - 0.5f) * 1.6f + 0.5f;
                px[k] = new Color32((byte)(Mathf.Clamp01(a) * 255f), (byte)(Mathf.Clamp01(b) * 255f), (byte)(Mathf.Clamp01(c) * 255f), 255);
            }
            noiseTex = new Texture2D(S, S, TextureFormat.RGBA32, true, true) { name = "MapNoise", wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Trilinear };
            noiseTex.SetPixels32(px);
            noiseTex.Apply(true, true);
            return noiseTex;
        }

        static Material FromTemplate(Material template, string shader)
        {
            if (template != null) return new Material(template);
            var s = Shader.Find(shader);
            if (s == null) { Debug.LogWarning("[MapData] shader missing: " + shader); return new Material(GameAssets.Get().buildingMat); }
            return new Material(s);
        }

        static Texture Tex(Material m, string prop) => m != null && m.HasProperty(prop) ? m.GetTexture(prop) : null;

        static void MakeMaterials(MapId map)
        {
            var a = GameAssets.Get();
            Shader.SetGlobalTexture("_MapNoise", Noise());
            var detail = a.wallMat;

            SurfMat = FromTemplate(a.mapSurfaceMat, "RobotArena/MapSurface");
            SurfMat.name = "MapSurface";
            if (detail != null)
            {
                SurfMat.SetTexture("_MainTex", Tex(detail, "_MainTex"));
                SurfMat.SetTexture("_MaskTex", Tex(detail, "_MaskTex"));
            }
            SurfMat.SetFloat("_Weather", Recipe(map));
            SurfMat.SetFloat("_WaterLevel", FloodLevel);
            SurfMat.enableInstancing = true;

            FacadeMat = FromTemplate(a.mapFacadeMat, "RobotArena/MapFacade");
            FacadeMat.name = "MapFacade";
            if (detail != null) FacadeMat.SetTexture("_MainTex", Tex(detail, "_MainTex"));
            FacadeMat.SetFloat("_WaterLevel", FloodLevel);
            // Test switch for the live build: ?fac=surf draws the walls with the plain map
            // material, ?fac=flat with a flat unlit colour.
            DebugFacade = null;
            string url = Application.absoluteURL ?? "";
            if (url.Contains("fac=surf")) DebugFacade = SurfMat;
            else if (url.Contains("fac=flat"))
            {
                var fs = Shader.Find("RobotArena/MapDebugFlat");
                if (fs != null) DebugFacade = new Material(fs);
            }
            if (DebugFacade != null) Debug.Log("[MapData] facade test material " + DebugFacade.shader.name);

            LeafMat = FromTemplate(a.mapFoliageMat, "RobotArena/Foliage");
            LeafMat.name = "MapFoliage";
            LeafMat.enableInstancing = true;
            if (map == MapId.Valley) LeafMat.SetFloat("_Wind", 0.08f);
            Grade = GradeFor(map);
            LeafMat.SetVector("_Grade", Grade);

            // Ground: photo-scanned layers taken from the terrain materials the scene builder made.
            GroundMat = FromTemplate(a.mapGroundMat, "RobotArena/MapGround");
            GroundMat.name = "MapGround";
            var t = a.terrainMats;
            Material T(int i) => t != null && t.Length > i ? t[i] : null;
            Texture dirt = Tex(T(0), "_BaseTex"), rubble = Tex(T(0), "_PatchTex"), rock = Tex(T(0), "_RockTex");
            Texture asphalt = Tex(T(1), "_BaseTex"), gravel = Tex(T(1), "_PatchTex");
            Texture cliff = Tex(T(2), "_RockTex"), snow = Tex(T(3), "_BaseTex"), ice = Tex(T(3), "_PatchTex");
            Texture dirtN = Tex(T(0), "_BaseN"), asphaltN = Tex(T(1), "_BaseN"), snowN = Tex(T(3), "_BaseN");
            void Set(string p, Texture tex, float tiling)
            {
                if (tex != null) GroundMat.SetTexture("_" + p + "Tex", tex);
                GroundMat.SetFloat("_" + p + "Tiling", tiling);
            }
            switch (map)
            {
                case MapId.Mine:
                    Set("Base", gravel, 3.5f); Set("Patch", dirt, 6f); Set("Rock", cliff, 9f); Set("Rock2", rock, 3f);
                    Set("Road", gravel, 2f); Set("Churn", dirt, 6f); Set("Ice", ice, 8f);
                    if (dirtN != null) GroundMat.SetTexture("_BaseN", Tex(T(1), "_PatchN") ?? dirtN);
                    GroundMat.SetFloat("_GroundMode", 1f);
                    break;
                case MapId.Coast:
                    // The harbour's colours are baked into the ground paint (GroundMode 1, like the mine);
                    // the textures only add detail: soil, slate cliffs, asphalt and setts.
                    Set("Base", dirt, 5f); Set("Patch", gravel, 4f); Set("Rock", cliff, 9f); Set("Rock2", rock, 3f);
                    Set("Road", asphalt, 6f); Set("Churn", dirt, 6f); Set("Ice", ice, 8f);
                    if (dirtN != null) GroundMat.SetTexture("_BaseN", dirtN);
                    GroundMat.SetFloat("_GroundMode", 1f);
                    break;
                case MapId.Flood:
                    Set("Base", asphalt, 6f); Set("Patch", rubble, 5f); Set("Rock", rock, 9f); Set("Rock2", rock, 3f);
                    Set("Road", asphalt, 6f); Set("Churn", dirt, 6f); Set("Ice", ice, 8f);
                    if (asphaltN != null) GroundMat.SetTexture("_BaseN", asphaltN);
                    GroundMat.SetFloat("_GroundMode", 2f);
                    break;
                default:
                    Set("Base", snow, 7f); Set("Patch", snow, 7f); Set("Rock", rock, 9f); Set("Rock2", rock, 3f);
                    Set("Road", gravel, 5f); Set("Churn", dirt, 6f); Set("Ice", ice, 8f);
                    if (snowN != null) GroundMat.SetTexture("_BaseN", snowN);
                    GroundMat.SetFloat("_GroundMode", 3f);
                    break;
            }

            // The far land keeps its paint on the vertices; the battlefield ground switches to paint textures (BuildFineGround).
            GroundMat.SetVector("_Grade", Grade);
            GroundFarMat = new Material(GroundMat) { name = "MapGroundFar" };
            GroundFarMat.DisableKeyword("PAINT_TEX");

            WaterMat = FromTemplate(a.mapWaterMat, "RobotArena/MapWater");
            WaterMat.name = "MapWater";
            if (map == MapId.Mine)
            {
                // Milky turquoise mine water, no scum.
                WaterMat.SetColor("_Color", new Color(0.03f, 0.17f, 0.15f, 1f));
                WaterMat.SetFloat("_ScumAmount", 0f);
            }
            else if (map == MapId.Coast)
            {
                // Clear green-blue sea over sand, a little weed drift near the shore.
                WaterMat.SetColor("_Color", new Color(0.02f, 0.11f, 0.13f, 1f));
                WaterMat.SetFloat("_ScumAmount", 0.15f);
            }
        }

        // ---------------------------------------------------------------------
        // Ground
        // ---------------------------------------------------------------------

        static ushort U16(int off) => (ushort)(data[off] | (data[off + 1] << 8));

        static void BuildGround(MapId map, GridJ g, Transform root, bool fine)
        {
            int n = g.n;
            var h = new float[n * n];
            int ho = blobBase + g.h[0];
            for (int k = 0; k < h.Length; k++) h[k] = g.hmin + U16(ho + k * 2) / 65535f * g.hscale;
            int co = blobBase + g.col[0], mo = blobBase + g.mask[0];
            var xs = new float[n];
            for (int i = 0; i < n; i++) xs[i] = g.x0 + i * g.step;
            if (fine)
            {
                BattleGround.SetHeightField(xs, h);
                BuildFineGround(g, h, xs, co, mo, root);
                return;
            }

            int Chunk = fine ? 64 : 12;
            var parent = new GameObject(fine ? "Ground" : "FarLand").transform;
            parent.SetParent(root, false);
            float fineHalf = -g.x0;
            for (int cj = 0; cj < n - 1; cj += Chunk)
            for (int ci = 0; ci < n - 1; ci += Chunk)
            {
                int w = Mathf.Min(Chunk, n - 1 - ci), d = Mathf.Min(Chunk, n - 1 - cj);
                if (!fine)
                {
                    // The far land only fills in where the battlefield grid isn't.
                    float x0 = xs[ci], x1 = xs[ci + w], z0 = xs[cj], z1 = xs[cj + d];
                    if (x0 > -620f && x1 < 620f && z0 > -620f && z1 < 620f) continue;
                    // Nor around the hangar stage, which stands out in the distance (Showroom.Spot).
                    Vector3 hs = Showroom.Spot;
                    if (x1 > hs.x - 150f && x0 < hs.x + 150f && z1 > hs.z - 150f && z0 < hs.z + 150f) continue;
                }
                int vw = w + 1, vd = d + 1;
                var verts = new Vector3[vw * vd];
                var nrm = new Vector3[verts.Length];
                var cols = new Color32[verts.Length];
                var uv0 = new Vector2[verts.Length];
                var uv1 = new Vector2[verts.Length];
                for (int jj = 0; jj < vd; jj++)
                for (int ii = 0; ii < vw; ii++)
                {
                    int i = ci + ii, j = cj + jj, k = j * n + i, v = jj * vw + ii;
                    float y = h[k];
                    if (!fine)
                    {
                        // Inside the battlefield the far land tucks under the fine ground.
                        float ax = Mathf.Abs(xs[i]), az = Mathf.Abs(xs[j]);
                        if (ax < 640f && az < 640f) y -= 1.5f;
                    }
                    verts[v] = new Vector3(xs[i], y, xs[j]);
                    float hl = h[j * n + Mathf.Max(i - 1, 0)], hr = h[j * n + Mathf.Min(i + 1, n - 1)];
                    float hd = h[Mathf.Max(j - 1, 0) * n + i], hu = h[Mathf.Min(j + 1, n - 1) * n + i];
                    nrm[v] = new Vector3(hl - hr, 2f * g.step, hd - hu).normalized;
                    int c4 = co + k * 4, m4 = mo + k * 4;
                    cols[v] = new Color32(data[c4], data[c4 + 1], data[c4 + 2], 255);
                    uv0[v] = new Vector2(data[m4] / 255f, data[m4 + 1] / 255f);
                    uv1[v] = new Vector2(data[m4 + 2] / 255f, data[m4 + 3] / 255f);
                }
                var tris = new int[w * d * 6];
                int t = 0;
                for (int jj = 0; jj < d; jj++)
                for (int ii = 0; ii < w; ii++)
                {
                    int a = jj * vw + ii, b = a + 1, c = a + vw, e = c + 1;
                    // Same split as BattleGround.HeightAt (a, c, b / b, c, e).
                    tris[t++] = a; tris[t++] = c; tris[t++] = b;
                    tris[t++] = b; tris[t++] = c; tris[t++] = e;
                }
                var mesh = new Mesh { name = fine ? "MapGround" : "MapFar" };
                if (verts.Length > 65000) mesh.indexFormat = IndexFormat.UInt32;
                mesh.vertices = verts;
                mesh.normals = nrm;
                mesh.colors32 = cols;
                mesh.uv = uv0;
                mesh.uv2 = uv1;
                mesh.triangles = tris;
                mesh.RecalculateBounds();
                // Named BattleGround: the AI grid and the clearance checks treat it as walkable ground.
                var go = new GameObject(fine ? "BattleGround" : "FarLand");
                go.transform.SetParent(parent, false);
                go.AddComponent<MeshFilter>().sharedMesh = fine ? mesh : DrawOnly(mesh);
                var r = go.AddComponent<MeshRenderer>();
                r.sharedMaterial = GroundFarMat;
                r.shadowCastingMode = fine ? ShadowCastingMode.On : ShadowCastingMode.Off;
                if (fine) go.AddComponent<MeshCollider>().sharedMesh = mesh;
            }
        }

        /// <summary>
        /// The battlefield ground (2 m grid): 64 x 64-cell chunks, each also made at 4 m and
        /// 8 m spacing for the distance (MapLod picks one so the shape is off by under a pixel).
        /// The paint lives in two textures over the same grid, so lighter chunks keep the full
        /// paint. Every level hangs a skirt under its edges, hiding the hairline seams where
        /// two levels meet. Walking and shots always use the full 2 m collision mesh.
        /// </summary>
        static void BuildFineGround(GridJ g, float[] h, float[] xs, int co, int mo, Transform root)
        {
            int n = g.n;
            const int Chunk = 64;

            // Paint textures: texel (i, j) = grid point (i, j); bilinear filtering = the old vertex blend.
            var col = new Color32[n * n];
            var msk = new Color32[n * n];
            for (int k = 0; k < col.Length; k++)
            {
                int c4 = co + k * 4, m4 = mo + k * 4;
                col[k] = new Color32(data[c4], data[c4 + 1], data[c4 + 2], 255);
                msk[k] = new Color32(data[m4], data[m4 + 1], data[m4 + 2], data[m4 + 3]);
            }
            Texture2D PaintTex(Color32[] px, string name)
            {
                var t = new Texture2D(n, n, TextureFormat.RGBA32, false, true)
                {
                    name = name, wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear, anisoLevel = 0
                };
                t.SetPixels32(px);
                t.Apply(false, true);
                return t;
            }
            GroundMat.SetTexture("_PaintCol", PaintTex(col, "GroundPaint"));
            GroundMat.SetTexture("_PaintMask", PaintTex(msk, "GroundMasks"));
            GroundMat.SetVector("_PaintRect", new Vector4(g.x0, g.x0, 1f / (g.step * n), 0.5f / n));
            GroundMat.EnableKeyword("PAINT_TEX");

            var parent = new GameObject("Ground").transform;
            parent.SetParent(root, false);

            float H(int i, int j) => h[j * n + i];
            Vector3 Normal(int i, int j)
            {
                float hl = H(Mathf.Max(i - 1, 0), j), hr = H(Mathf.Min(i + 1, n - 1), j);
                float hd = H(i, Mathf.Max(j - 1, 0)), hu = H(i, Mathf.Min(j + 1, n - 1));
                return new Vector3(hl - hr, 2f * g.step, hd - hu).normalized;
            }

            // How far a chunk drawn at spacing s is off the 2 m grid: the largest height gap
            // between every 2 m point and the coarse triangles (same split as HeightAt).
            float Error(int ci, int cj, int s)
            {
                float worst = 0f;
                for (int jj = 0; jj <= Chunk; jj++)
                for (int ii = 0; ii <= Chunk; ii++)
                {
                    int bi = Mathf.Min(ii / s, Chunk / s - 1) * s, bj = Mathf.Min(jj / s, Chunk / s - 1) * s;
                    float u = (ii - bi) / (float)s, v = (jj - bj) / (float)s;
                    int i0 = ci + bi, j0 = cj + bj;
                    float ha = H(i0, j0), hb = H(i0 + s, j0), hc = H(i0, j0 + s), he = H(i0 + s, j0 + s);
                    float y = u + v <= 1f ? ha + (hb - ha) * u + (hc - ha) * v
                                          : he + (hc - he) * (1f - u) + (hb - he) * (1f - v);
                    worst = Mathf.Max(worst, Mathf.Abs(y - H(ci + ii, cj + jj)));
                }
                return worst;
            }

            int chunks = (n - 1) / Chunk;
            var err = new float[chunks * chunks, 3];
            float worstUsed = 0f;
            const float MaxErr = 3f;   // a level worse than this would only switch in beyond ~2 km
            for (int b = 0; b < chunks; b++)
            for (int a = 0; a < chunks; a++)
            {
                err[b * chunks + a, 0] = 0f;
                for (int l = 1; l < 3; l++)
                {
                    float e = Error(a * Chunk, b * Chunk, 1 << l);
                    // A coarser level is never better than a finer one.
                    e = Mathf.Max(e, err[b * chunks + a, l - 1]);
                    err[b * chunks + a, l] = e;
                    if (e <= MaxErr) worstUsed = Mathf.Max(worstUsed, e);
                }
            }
            // Seams are at most the two sides' errors apart: the skirts hang deeper than that.
            float skirt = 2f * worstUsed + 0.5f;

            Mesh Make(int ci, int cj, int s, bool skirts, string name)
            {
                int cells = Chunk / s, vw = cells + 1;
                var verts = new List<Vector3>(vw * vw + 4 * vw);
                var nrm = new List<Vector3>(verts.Capacity);
                var tris = new List<int>(cells * cells * 6 + 4 * cells * 12);
                for (int jj = 0; jj < vw; jj++)
                for (int ii = 0; ii < vw; ii++)
                {
                    int i = ci + ii * s, j = cj + jj * s;
                    verts.Add(new Vector3(xs[i], H(i, j), xs[j]));
                    nrm.Add(Normal(i, j));
                }
                for (int jj = 0; jj < cells; jj++)
                for (int ii = 0; ii < cells; ii++)
                {
                    int a0 = jj * vw + ii, b0 = a0 + 1, c0 = a0 + vw, e0 = c0 + 1;
                    tris.Add(a0); tris.Add(c0); tris.Add(b0);
                    tris.Add(b0); tris.Add(c0); tris.Add(e0);
                }
                if (skirts)
                {
                    // Four edges, not on the outside of the battlefield; both faces, so a seam is closed seen from either side.
                    void Edge(int start, int step, bool outside)
                    {
                        if (outside) return;
                        int top0 = verts.Count;
                        for (int q = 0; q < vw; q++)
                        {
                            int src = start + q * step;
                            verts.Add(verts[src] + Vector3.down * skirt);
                            nrm.Add(nrm[src]);
                        }
                        for (int q = 0; q < cells; q++)
                        {
                            int a1 = start + q * step, b1 = start + (q + 1) * step, c1 = top0 + q, d1 = top0 + q + 1;
                            tris.Add(a1); tris.Add(b1); tris.Add(c1);
                            tris.Add(b1); tris.Add(d1); tris.Add(c1);
                            tris.Add(a1); tris.Add(c1); tris.Add(b1);
                            tris.Add(b1); tris.Add(c1); tris.Add(d1);
                        }
                    }
                    Edge(0, 1, cj == 0);                         // south row
                    Edge(cells * vw, 1, cj + Chunk >= n - 1);    // north row
                    Edge(0, vw, ci == 0);                        // west column
                    Edge(cells, vw, ci + Chunk >= n - 1);        // east column
                }
                var mesh = new Mesh { name = name };
                mesh.SetVertices(verts);
                if (skirts) mesh.SetNormals(nrm);   // the collision mesh needs no normals
                mesh.SetTriangles(tris, 0, true);
                return mesh;
            }

            for (int b = 0; b < chunks; b++)
            for (int a = 0; a < chunks; a++)
            {
                int ci = a * Chunk, cj = b * Chunk;
                // Collision: the plain 2 m grid. Named BattleGround: the AI grid and the
                // clearance checks treat it as walkable ground.
                var go = new GameObject("BattleGround");
                go.transform.SetParent(parent, false);
                go.AddComponent<MeshCollider>().sharedMesh = Make(ci, cj, 1, false, "MapGroundCol");

                var levels = new List<Renderer>();
                var errs = new List<float>();
                for (int l = 0; l < 3; l++)
                {
                    float e = err[b * chunks + a, l];
                    if (l > 0 && e > MaxErr) break;
                    var mesh = Make(ci, cj, 1 << l, true, "MapGround" + l);
                    var lgo = l == 0 ? go : new GameObject("GroundLod" + l);
                    if (l > 0) lgo.transform.SetParent(go.transform, false);
                    lgo.AddComponent<MeshFilter>().sharedMesh = DrawOnly(mesh);
                    var r = lgo.AddComponent<MeshRenderer>();
                    r.sharedMaterial = GroundMat;
                    r.shadowCastingMode = ShadowCastingMode.On;
                    levels.Add(r);
                    errs.Add(e);
                }
                if (levels.Count > 1) lod.Add(levels[0].bounds, levels.ToArray(), errs.ToArray());
            }
        }

        // ---------------------------------------------------------------------
        // Water
        // ---------------------------------------------------------------------

        static void BuildWater(MapId map, WaterJ[] water, Transform root)
        {
            Wading.Clear();
            if (water == null) return;
            foreach (var w in water)
            {
                if (w.outline == null || w.outline.Length < 6) continue;
                int k = w.outline.Length / 2;
                var verts = new Vector3[k];
                var flat = new Vector2[k];
                for (int i = 0; i < k; i++)
                {
                    verts[i] = new Vector3(w.outline[i * 2], w.level, w.outline[i * 2 + 1]);
                    flat[i] = new Vector2(verts[i].x, verts[i].z);
                }
                if (w.kind == "water") Wading.Add(w.level, flat);
                // Convex outline: a fan. The exporter's hull runs anticlockwise seen from above
                // in Blender, which is clockwise from above in Unity: the fan faces up.
                var tris = new List<int>();
                for (int i = 1; i < k - 1; i++) { tris.Add(0); tris.Add(i); tris.Add(i + 1); }
                var mesh = new Mesh { name = "Water" };
                mesh.vertices = verts;
                mesh.triangles = tris.ToArray();
                // Make sure it faces up whichever way the outline ran.
                mesh.RecalculateNormals();
                if (mesh.normals[0].y < 0f)
                {
                    tris.Reverse();
                    mesh.triangles = tris.ToArray();
                }
                var nm = new Vector3[k];
                for (int i = 0; i < k; i++) nm[i] = Vector3.up;
                mesh.normals = nm;
                mesh.RecalculateBounds();
                var go = new GameObject("Water");
                go.transform.SetParent(root, false);
                go.AddComponent<MeshFilter>().sharedMesh = mesh;
                var r = go.AddComponent<MeshRenderer>();
                r.sharedMaterial = WaterMat;
                r.shadowCastingMode = ShadowCastingMode.Off;
            }
        }

        // ---------------------------------------------------------------------
        // Static tiles
        // ---------------------------------------------------------------------

        /// <summary>Decodes a packed mesh (exporter's pack_mesh).</summary>
        public static Mesh DecodeMesh(MeshJ mj, string name, bool attrs, Vtx[] decoded = null)
        {
            if (mj == null || mj.vc <= 0 || mj.v == null) return null;
            int vo = blobBase + mj.v[0], io = blobBase + mj.i[0];
            var bmin = new Vector3(mj.bmin[0], mj.bmin[1], mj.bmin[2]);
            var bs = new Vector3(mj.bsize[0], mj.bsize[1], mj.bsize[2]) / 65535f;
            var mesh = new Mesh { name = name };
            int stride = mj.stride;
            if (attrs && decoded != null)
            {
                mesh.SetVertexBufferParams(decoded.Length, Layout);
                mesh.SetVertexBufferData(decoded, 0, 0, decoded.Length, 0, Quiet);
            }
            else if (attrs)
            {
                var vs = new Vtx[mj.vc];
                for (int k = 0; k < vs.Length; k++)
                {
                    int o = vo + k * stride;
                    Vtx v;
                    v.p = new Vector3(bmin.x + U16(o) * bs.x, bmin.y + U16(o + 2) * bs.y, bmin.z + U16(o + 4) * bs.z);
                    v.n = new Vector3((sbyte)data[o + 6] / 127f, (sbyte)data[o + 7] / 127f, (sbyte)data[o + 8] / 127f);
                    v.c = new Color32(data[o + 10], data[o + 11], data[o + 12], data[o + 13]);
                    v.u0 = U16(o + 14);
                    v.u1 = U16(o + 16);
                    v.x = new Color32(data[o + 18], data[o + 19], data[o + 20], data[o + 21]);
                    vs[k] = v;
                }
                mesh.SetVertexBufferParams(vs.Length, Layout);
                mesh.SetVertexBufferData(vs, 0, 0, vs.Length, 0, Quiet);
            }
            else
            {
                var vs = new Vector3[mj.vc];
                for (int k = 0; k < vs.Length; k++)
                {
                    int o = vo + k * stride;
                    vs[k] = new Vector3(bmin.x + U16(o) * bs.x, bmin.y + U16(o + 2) * bs.y, bmin.z + U16(o + 4) * bs.z);
                }
                mesh.indexFormat = mj.vc > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16;
                mesh.vertices = vs;
            }
            int subCount = mj.subs.Length / 3;
            if (mj.wide)
            {
                var idx = new int[mj.ic];
                CopyInts(io, idx, mj.ic);
                if (attrs)
                {
                    mesh.SetIndexBufferParams(mj.ic, IndexFormat.UInt32);
                    mesh.SetIndexBufferData(idx, 0, 0, mj.ic, Quiet);
                }
                else
                {
                    mesh.subMeshCount = 1;
                    mesh.SetTriangles(idx, 0, false);
                }
            }
            else
            {
                var idx = new ushort[mj.ic];
                for (int k = 0; k < idx.Length; k++) idx[k] = U16(io + k * 2);
                if (attrs)
                {
                    mesh.SetIndexBufferParams(mj.ic, IndexFormat.UInt16);
                    mesh.SetIndexBufferData(idx, 0, 0, mj.ic, Quiet);
                }
                else
                {
                    var ints = new int[mj.ic];
                    for (int k = 0; k < ints.Length; k++) ints[k] = idx[k];
                    mesh.subMeshCount = 1;
                    mesh.SetTriangles(ints, 0, false);
                }
            }
            if (attrs)
            {
                mesh.subMeshCount = subCount;
                // Let Unity fill in each part's vertex range and bounds: a part left with an
                // empty range can be dropped by the GPU path on some phones and browsers.
                for (int s = 0; s < subCount; s++)
                    mesh.SetSubMesh(s, new SubMeshDescriptor(mj.subs[s * 3 + 1], mj.subs[s * 3 + 2]), SubFlags);
            }
            mesh.bounds = new Bounds(bmin + Vector3.Scale(bs, Vector3.one * 65535f) * 0.5f, Vector3.Scale(bs, Vector3.one * 65535f) + Vector3.one * 0.1f);
            return mesh;
        }

        /// <summary>The vertices of a packed mesh, as laid out on the GPU.</summary>
        public static Vtx[] DecodeVtx(MeshJ mj)
        {
            if (mj == null || mj.vc <= 0 || mj.v == null) return null;
            int vo = blobBase + mj.v[0], stride = mj.stride;
            var bmin = new Vector3(mj.bmin[0], mj.bmin[1], mj.bmin[2]);
            var bs = new Vector3(mj.bsize[0], mj.bsize[1], mj.bsize[2]) / 65535f;
            var vs = new Vtx[mj.vc];
            for (int k = 0; k < vs.Length; k++)
            {
                int o = vo + k * stride;
                Vtx v;
                v.p = new Vector3(bmin.x + U16(o) * bs.x, bmin.y + U16(o + 2) * bs.y, bmin.z + U16(o + 4) * bs.z);
                v.n = new Vector3((sbyte)data[o + 6] / 127f, (sbyte)data[o + 7] / 127f, (sbyte)data[o + 8] / 127f);
                v.c = new Color32(data[o + 10], data[o + 11], data[o + 12], data[o + 13]);
                v.u0 = U16(o + 14);
                v.u1 = U16(o + 16);
                v.x = new Color32(data[o + 18], data[o + 19], data[o + 20], data[o + 21]);
                vs[k] = v;
            }
            return vs;
        }

        /// <summary>The triangle list of a packed mesh.</summary>
        public static int[] DecodeIdx(MeshJ mj)
        {
            if (mj == null || mj.ic <= 0 || mj.i == null) return null;
            int io = blobBase + mj.i[0];
            var idx = new int[mj.ic];
            if (mj.wide) CopyInts(io, idx, mj.ic);
            else for (int k = 0; k < idx.Length; k++) idx[k] = U16(io + k * 2);
            return idx;
        }

        /// <summary>Materials for a packed mesh's submeshes (kind 0 surface, 1 facade, 2 leaf).</summary>
        public static Material[] MatsFor(MeshJ mj)
        {
            int subCount = mj.subs.Length / 3;
            var mats = new Material[subCount];
            for (int s = 0; s < subCount; s++)
            {
                int kind = mj.subs[s * 3];
                mats[s] = kind == 1 ? (DebugFacade != null ? DebugFacade : FacadeMat) : kind == 2 ? LeafMat : SurfMat;
            }
            return mats;
        }

        /// <summary>Builds the 160 m tiles; each step of the enumerator asks for a frame break.</summary>
        static IEnumerator BuildTiles(TileJ[] tiles, Transform root)
        {
            if (tiles == null) yield break;
            var parent = new GameObject("MapTiles").transform;
            parent.SetParent(root, false);
            foreach (var t in tiles)
            {
                // Decoded once: the tile and its distance copy are made from the same vertices.
                var vs = DecodeVtx(t.mesh);
                var mesh = DecodeMesh(t.mesh, "Tile" + t.i + "_" + t.j, true, vs);
                if (mesh != null)
                {
                    var go = new GameObject("MapTile");
                    go.transform.SetParent(parent, false);
                    go.AddComponent<MeshFilter>().sharedMesh = DrawOnly(mesh);
                    var r0 = go.AddComponent<MeshRenderer>();
                    r0.sharedMaterials = MatsFor(t.mesh);
                    // A lighter copy for the distance (vertices merged in 0.5 m cells, specks left out).
                    var far = MapLod.Cluster(vs, DecodeIdx(t.mesh), t.mesh.subs, 0.5f, 0.6f, "TileFar" + t.i + "_" + t.j, out float e);
                    if (far != null && lod != null)
                    {
                        var fgo = new GameObject("MapTileFar");
                        fgo.transform.SetParent(go.transform, false);
                        fgo.AddComponent<MeshFilter>().sharedMesh = DrawOnly(far);
                        var r1 = fgo.AddComponent<MeshRenderer>();
                        r1.sharedMaterials = r0.sharedMaterials;
                        lod.Add(r0.bounds, new Renderer[] { r0, r1 }, new[] { 0f, e });
                    }
                }
                var cm = DecodeMesh(t.col, "TileCol" + t.i + "_" + t.j, false);
                if (cm != null)
                {
                    var go = new GameObject("MapSolid");
                    go.transform.SetParent(parent, false);
                    go.AddComponent<MeshCollider>().sharedMesh = cm;
                }
                vs = null;
                if (StepDone((t.mesh != null ? t.mesh.vc : 0) + (t.col != null ? t.col.vc : 0))) yield return null;
            }
        }

        // ---------------------------------------------------------------------
        // Scatter
        // ---------------------------------------------------------------------

        // Tree cards: the variants rendered into TreeCards.png, in atlas order.
        static readonly string[] CardOrder = { "spr0", "spr1", "spr2", "spr3", "spr4", "spr5", "dead0", "dead1" };

        /// <summary>
        /// Two crossed cards per tree for the distance, merged per 160 m tile. The card for a
        /// variant is framed exactly like render_cards.py framed its picture: centred on the
        /// trunk, square to max(height, 2 x width) x 1.02, half as wide as tall.
        /// </summary>
        static void BuildCards(Dictionary<string, (Vector3 lo, Vector3 hi, Matrix4x4[] inst)> trees, Transform root, MapScatter scatter)
        {
            var a = GameAssets.Get();
            if (trees.Count == 0) return;
            var mat = FromTemplate(a.mapCardMat, "RobotArena/TreeCards");
            mat.name = "TreeCards";
            mat.SetFloat("_Near", MapScatter.TreeFar - 12f);
            mat.SetFloat("_Band", 12f);
            mat.SetVector("_Grade", Grade);
            var tiles = new Dictionary<int, (List<Vector3> v, List<Vector3> n, List<Vector2> uv, List<int> t)>();
            // Which tree each card is (so a felled tree's card can be taken away).
            var owners = new Dictionary<int, (List<string> variant, List<int> inst, List<int> start)>();
            float cellW = 1f / CardOrder.Length;
            foreach (var kv in trees)
            {
                int cell = System.Array.IndexOf(CardOrder, kv.Key);
                if (cell < 0) continue;
                var (lo, hi, inst) = kv.Value;
                float h = hi.y - lo.y, w = Mathf.Max(hi.x - lo.x, hi.z - lo.z);
                float S = Mathf.Max(h, 2f * w) * 1.02f;
                float yc = lo.y + h * 0.5f;
                float y0 = yc - S * 0.5f, y1 = yc + S * 0.5f, hw = S * 0.25f;
                for (int q = 0; q < inst.Length; q++)
                {
                    var m = inst[q];
                    Vector3 pos = m.GetColumn(3);
                    float sc = ((Vector3)m.GetColumn(0)).magnitude;
                    Vector3 ax = ((Vector3)m.GetColumn(0)).normalized, az = ((Vector3)m.GetColumn(2)).normalized;
                    int key = Mathf.FloorToInt((pos.x + 2400f) / 160f) * 1000 + Mathf.FloorToInt((pos.z + 2400f) / 160f);
                    if (!tiles.TryGetValue(key, out var tl)) tiles[key] = tl = (new List<Vector3>(), new List<Vector3>(), new List<Vector2>(), new List<int>());
                    if (!owners.TryGetValue(key, out var ow)) owners[key] = ow = (new List<string>(), new List<int>(), new List<int>());
                    ow.variant.Add(kv.Key); ow.inst.Add(q); ow.start.Add(tl.v.Count);
                    foreach (var side in new[] { ax, az })
                    {
                        int b = tl.v.Count;
                        Vector3 l = pos - side * hw * sc, r = pos + side * hw * sc;
                        tl.v.Add(l + Vector3.up * y0 * sc); tl.v.Add(r + Vector3.up * y0 * sc);
                        tl.v.Add(r + Vector3.up * y1 * sc); tl.v.Add(l + Vector3.up * y1 * sc);
                        // Crown-shaped lighting: the edges lean outwards, the top looks up.
                        Vector3 up = Vector3.up * 0.7f;
                        tl.n.Add((up - side).normalized); tl.n.Add((up + side).normalized);
                        tl.n.Add((up * 1.6f + side * 0.4f).normalized); tl.n.Add((up * 1.6f - side * 0.4f).normalized);
                        float u0 = cell * cellW + 0.002f, u1 = (cell + 1) * cellW - 0.002f;
                        tl.uv.Add(new Vector2(u0, 0f)); tl.uv.Add(new Vector2(u1, 0f));
                        tl.uv.Add(new Vector2(u1, 1f)); tl.uv.Add(new Vector2(u0, 1f));
                        tl.t.AddRange(new[] { b, b + 2, b + 1, b, b + 3, b + 2 });
                    }
                }
            }
            var parent = new GameObject("TreeCards").transform;
            parent.SetParent(root, false);
            foreach (var tkv in tiles)
            {
                var tl = tkv.Value;
                var mesh = new Mesh { name = "TreeCards" };
                if (tl.v.Count > 65000) mesh.indexFormat = IndexFormat.UInt32;
                var verts = tl.v.ToArray();
                mesh.SetVertices(verts);
                // Cards of trees that can be felled stay editable (a fallen tree's card is taken away).
                (List<string> variant, List<int> inst, List<int> start) ow = default;
                bool editable = scatter != null && owners.TryGetValue(tkv.Key, out ow);
                if (editable)
                {
                    mesh.MarkDynamic();
                    scatter.AddCards(mesh, verts, ow.variant, ow.inst, ow.start);
                }
                mesh.SetNormals(tl.n);
                mesh.SetUVs(0, tl.uv);
                mesh.SetTriangles(tl.t, 0);
                mesh.RecalculateBounds();
                var go = new GameObject("TreeCards");
                go.transform.SetParent(parent, false);
                go.AddComponent<MeshFilter>().sharedMesh = editable ? mesh : DrawOnly(mesh);
                var r = go.AddComponent<MeshRenderer>();
                r.sharedMaterial = mat;
                r.shadowCastingMode = ShadowCastingMode.Off;
            }
        }

        /// <summary>Builds the scattered things; each step of the enumerator asks for a frame break.</summary>
        static IEnumerator BuildScatter(ScatterJ[] list, Transform root, string file)
        {
            if (list == null || list.Length == 0) yield break;
            // "?slod=0" leaves the offline lighter copies out (A/B test).
            var lods = PerfStats.Param("slod") == "0" ? null : LoadLods(file);
            var trees = new Dictionary<string, (Vector3 lo, Vector3 hi, Matrix4x4[] inst)>();
            var go = new GameObject("MapScatter");
            go.transform.SetParent(root, false);
            var sc = go.AddComponent<MapScatter>();
            var cols = new GameObject("ScatterSolids").transform;
            cols.SetParent(root, false);
            foreach (var s in list)
            {
                var vs = DecodeVtx(s.mesh);
                var mesh = DecodeMesh(s.mesh, s.name, true, vs);
                if (mesh == null) continue;
                var mats = new Matrix4x4[s.n];
                int mo = blobBase + s.m[0];
                for (int k = 0; k < s.n; k++)
                {
                    // Column-major 3x4 (exporter): c0, c1, c2, translation.
                    var m = Matrix4x4.identity;
                    int o = mo + k * 48;
                    for (int col = 0; col < 4; col++)
                    for (int row = 0; row < 3; row++)
                        m[row, col] = F32(o + (col * 3 + row) * 4);
                    mats[k] = m;
                }
                var lo = new Vector3(s.lo[0], s.lo[1], s.lo[2]);
                var hi = new Vector3(s.hi[0], s.hi[1], s.hi[2]);
                // Rocks, pebbles and berms also get a lighter copy for the distance (cells a tenth
                // of their size); leaf cards don't, their corners carry the leaf pictures.
                Mesh farMesh = null;
                float farErr = 0f;
                bool leafy = false;
                for (int q = 0; q < s.mesh.subs.Length; q += 3) leafy |= s.mesh.subs[q] == 2;
                if (!leafy && !s.tree && s.n >= 20)
                {
                    float size = Mathf.Max(hi.x - lo.x, Mathf.Max(hi.y - lo.y, hi.z - lo.z));
                    farMesh = MapLod.Cluster(vs, DecodeIdx(s.mesh), s.mesh.subs, size / 10f, 0f, s.name + "Far", out farErr, 0.25f);
                }
                // Shape-keeping lighter copies made offline (Tools/maplod), for the middle distances.
                var levels = new List<(Mesh mesh, float err)>();
                if (lods != null && lods.TryGetValue(s.name, out var lv) && lv.vc == s.mesh.vc && lv.ic == s.mesh.ic)
                    foreach (var (err, idx) in lv.levels)
                        levels.Add((FromIndices(vs, idx, s.name + "Lod" + levels.Count), err));
                if (farMesh != null) levels.Add((farMesh, farErr));
                var lodMeshes = Levels(levels, s.mesh.ic / 3, s.tree ? MapScatter.TreeFar : s.far, out var lodErrs);
                // Trees go over when a robot walks into them (MapScatterTrees): wood and leaves
                // of a variant fall together.
                bool leaves = s.name.EndsWith("_l") || s.name.StartsWith("hedge");
                bool fells = (s.tree || IsTreeName(s.name)) && (s.name.EndsWith("_w") || s.name.EndsWith("_l"));
                string fellGroup = fells ? s.name.Substring(0, s.name.Length - 2) : null;
                for (int q = 0; q < lodMeshes.Length; q++) DrawOnly(lodMeshes[q]);
                sc.Add(DrawOnly(mesh), MatsFor(s.mesh), mats, s.far, s.tree, (lo + hi) * 0.5f, hi - lo, lodMeshes, lodErrs,
                    fellGroup, fells ? Palette(vs) : null, leaves);
                if (s.tree && s.name.Length > 2)
                {
                    // Wood (_w) and leaves (_l) of a variant share their instances: one card set.
                    string v = s.name.Substring(0, s.name.Length - 2);
                    if (trees.TryGetValue(v, out var e)) trees[v] = (Vector3.Min(e.lo, lo), Vector3.Max(e.hi, hi), e.inst);
                    else trees[v] = (lo, hi, mats);
                }
                // Leaves, hedges and trees never block a war machine: trees fall over instead
                // (their trunk boxes trapped robots between them in the woods).
                bool trunk = s.tree || s.name.EndsWith("_w") && !s.name.StartsWith("rock") && !s.name.StartsWith("armour");
                if (s.collide && !leaves && !fells)
                    foreach (var m in mats)
                    {
                        var c = new GameObject("Rock");
                        c.transform.SetParent(cols, false);
                        Vector3 sx = m.GetColumn(0), sy = m.GetColumn(1), sz = m.GetColumn(2);
                        c.transform.SetPositionAndRotation(m.GetColumn(3), Quaternion.LookRotation(sz, sy));
                        c.transform.localScale = new Vector3(sx.magnitude, sy.magnitude, sz.magnitude);
                        var box = c.AddComponent<BoxCollider>();
                        // A little inside the rock's outline: boulders are rounded.
                        box.center = (lo + hi) * 0.5f;
                        box.size = Vector3.Scale(hi - lo, new Vector3(0.8f, 0.9f, 0.8f));
                        if (trunk)
                        {
                            float r = Mathf.Min(hi.x - lo.x, hi.z - lo.z) * 0.12f;
                            box.size = new Vector3(r, (hi.y - lo.y) * 0.9f, r);
                            box.center = new Vector3((lo.x + hi.x) * 0.5f, lo.y + box.size.y * 0.5f, (lo.z + hi.z) * 0.5f);
                        }
                    }
                vs = null;
                if (StepDone(s.mesh.vc + s.n * 8)) yield return null;
            }
            BuildCards(trees, root, sc);
            sc.FinishTrees();
            // Splinters and leaves thrown by falling trees.
            Rubble.Create(WorldDetail.PropMaterial());
        }

        class LodSet { public int vc, ic; public List<(float err, int[] idx)> levels = new List<(float, int[])>(); }

        /// <summary>Resources/MapLods/&lt;map&gt;.bytes (Tools/maplod/make_lods.py): per scatter kind, lighter index lists.</summary>
        static Dictionary<string, LodSet> LoadLods(string file)
        {
            var ta = Resources.Load<TextAsset>("MapLods/" + file);
            if (ta == null) return null;
            var b = ta.bytes;
            var d = new Dictionary<string, LodSet>();
            try
            {
                if (b.Length < 12 || b[0] != 'W' || b[1] != 'L' || b[2] != 'O' || b[3] != 'D') return null;
                int o = 8;
                int kinds = BitConverter.ToInt32(b, o); o += 4;
                for (int k = 0; k < kinds; k++)
                {
                    int nl = b[o++];
                    string name = System.Text.Encoding.UTF8.GetString(b, o, nl); o += nl;
                    var set = new LodSet { vc = BitConverter.ToInt32(b, o), ic = BitConverter.ToInt32(b, o + 4) };
                    o += 8;
                    int levels = b[o++];
                    for (int l = 0; l < levels; l++)
                    {
                        float err = BitConverter.ToSingle(b, o);
                        int cnt = BitConverter.ToInt32(b, o + 4);
                        o += 8;
                        var idx = new int[cnt];
                        if (set.vc <= 65535) { for (int i = 0; i < cnt; i++) idx[i] = b[o + i * 2] | (b[o + i * 2 + 1] << 8); o += cnt * 2; }
                        else { for (int i = 0; i < cnt; i++) idx[i] = BitConverter.ToInt32(b, o + i * 4); o += cnt * 4; }
                        set.levels.Add((err, idx));
                    }
                    d[name] = set;
                }
            }
            catch (Exception e) { Debug.LogWarning("[MapData] bad LOD file " + file + ": " + e.Message); return null; }
            finally { Resources.UnloadAsset(ta); }
            return d;
        }

        /// <summary>A one-part mesh from some of a decoded mesh's vertices.</summary>
        static Mesh FromIndices(Vtx[] vs, int[] idx, string name)
        {
            var map = new Dictionary<int, int>(idx.Length);
            var outV = new List<Vtx>(idx.Length / 2);
            var outI = new int[idx.Length];
            for (int i = 0; i < idx.Length; i++)
            {
                int v = idx[i];
                if (v < 0 || v >= vs.Length) return null;
                if (!map.TryGetValue(v, out int n)) { n = outV.Count; map[v] = n; outV.Add(vs[v]); }
                outI[i] = n;
            }
            var mesh = new Mesh { name = name };
            mesh.SetVertexBufferParams(outV.Count, Layout);
            mesh.SetVertexBufferData(outV, 0, 0, outV.Count, 0, Quiet);
            var fmt = outV.Count > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16;
            mesh.SetIndexBufferParams(outI.Length, fmt);
            if (fmt == IndexFormat.UInt16)
            {
                var sh = new ushort[outI.Length];
                for (int i = 0; i < outI.Length; i++) sh[i] = (ushort)outI[i];
                mesh.SetIndexBufferData(sh, 0, 0, sh.Length, Quiet);
            }
            else mesh.SetIndexBufferData(outI, 0, 0, outI.Length, Quiet);
            mesh.subMeshCount = 1;
            mesh.SetSubMesh(0, new SubMeshDescriptor(0, outI.Length), SubFlags);
            mesh.RecalculateBounds();
            return mesh;
        }

        /// <summary>
        /// The one lighter copy worth having. Every extra level costs its own draw calls (each
        /// instanced batch is drawn for the shadow map and the light passes too), so a kind gets a
        /// single one: the copy that saves the most triangles over the distances it would be used
        /// at (from where it is off by under a pixel, guessed for a phone screen, to the kind's draw
        /// distance).
        /// </summary>
        static Mesh[] Levels(List<(Mesh mesh, float err)> all, int fullTris, float drawDist, out float[] errs)
        {
            all.RemoveAll(l => l.mesh == null);
            int best = -1;
            float bestGain = 0f;
            for (int q = 0; q < all.Count; q++)
            {
                int t = 0;
                for (int m = 0; m < all[q].mesh.subMeshCount; m++) t += (int)all[q].mesh.GetIndexCount(m) / 3;
                float from = Mathf.Max(all[q].err * 900f, MapLod.MinDistance);
                float share = Mathf.Max(0f, 1f - from * from / (drawDist * drawDist));
                float gain = (fullTris - t) * share;
                if (gain > bestGain) { bestGain = gain; best = q; }
            }
            for (int q = 0; q < all.Count; q++) if (q != best) UnityEngine.Object.Destroy(all[q].mesh);
            if (best < 0) { errs = new float[0]; return new Mesh[0]; }
            errs = new[] { all[best].err };
            return new[] { all[best].mesh };
        }

        static bool IsTreeName(string n) =>
            n.StartsWith("oak") || n.StartsWith("olive") || n.StartsWith("pine") || n.StartsWith("citrus") || n.StartsWith("palm") || n.StartsWith("spr") || n.StartsWith("dead");

        /// <summary>A few of a mesh's own vertex colours (for the pieces it throws off).</summary>
        static Color32[] Palette(Vtx[] vs)
        {
            if (vs == null || vs.Length == 0) return null;
            var pal = new List<Color32>();
            for (int k = 0; k < 24 && pal.Count < 6; k++)
            {
                var c = vs[(int)((long)k * vs.Length / 24)].c;
                if (c.r + c.g + c.b < 45) continue;   // shadowed crevices
                c.a = 255;
                pal.Add(c);
            }
            return pal.Count > 0 ? pal.ToArray() : null;
        }
    }
}
