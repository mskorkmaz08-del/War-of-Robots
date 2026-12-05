using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Fewer draw calls for the Blender-made robots and weapons without changing their look.
    /// Each part has one submesh per paint (primary, secondary, dark, metal, chrome, ...), and
    /// every submesh is a draw call of its own, twice over with shadows. Here all painted
    /// submeshes of a part become one submesh drawn with a single shared material
    /// (RobotArena/TriplanarVP); the colour, metallic, smoothness, tiling and normal strength
    /// each paint had are written into the mesh instead (TEXCOORD1 and TEXCOORD2), and the
    /// shader does exactly the same sums with them. Self-lit parts (glow) and anything else
    /// keep their own material. Death and parts blowing off put the original mesh and
    /// materials back first, so the wreck code sees what it always saw.
    /// Off with ?vp=0 (for comparing).
    /// </summary>
    public static class RobotPaint
    {
        static bool? enabled;
        static Material shared;
        static readonly Dictionary<(Mesh, string), (Mesh mesh, Material[] mats)> cache = new Dictionary<(Mesh, string), (Mesh, Material[])>();
        static readonly Dictionary<Mesh, (Mesh mesh, Material[] mats)> original = new Dictionary<Mesh, (Mesh, Material[])>();

        static readonly int IdColor = Shader.PropertyToID("_Color");
        static readonly int IdMetallic = Shader.PropertyToID("_Metallic");
        static readonly int IdGloss = Shader.PropertyToID("_Glossiness");
        static readonly int IdTiling = Shader.PropertyToID("_Tiling");
        static readonly int IdBump = Shader.PropertyToID("_BumpScale");
        static readonly int IdBare = Shader.PropertyToID("_BareColor");
        static readonly int IdAO = Shader.PropertyToID("_AOStrength");
        static readonly int IdGrime = Shader.PropertyToID("_Grime");
        static readonly int IdEmission = Shader.PropertyToID("_EmissionColor");
        static readonly int IdMain = Shader.PropertyToID("_MainTex");
        static readonly int IdMask = Shader.PropertyToID("_MaskTex");
        static readonly int IdBumpMap = Shader.PropertyToID("_BumpMap");

        /// <summary>Draw calls saved so far by all converted parts (for ?perf).</summary>
        public static int Saved;

        static bool Ready()
        {
            if (enabled.HasValue) return enabled.Value;
            var assets = GameAssets.Get();
            if (assets == null || assets.litTemplate == null) return false;   // not yet: ask again next time
            enabled = false;
            if (PerfStats.Param("vp") == "0") return false;
            var shader = Shader.Find("RobotArena/TriplanarVP");
            if (shader == null || !shader.isSupported)
            {
                Debug.LogWarning("RobotPaint: shader unavailable, robots keep one material per paint");
                return false;
            }
            shared = new Material(assets.litTemplate) { name = "robot_paint_shared", shader = shader };
            shared.enableInstancing = false;
            enabled = true;
            return true;
        }

        /// <summary>True when this material is a plain robot paint that the shared material can stand in for.</summary>
        static bool IsPaint(Material m)
        {
            if (m == null) return false;
            var t = GameAssets.Get().litTemplate;
            if (m.shader != t.shader || m.shaderKeywords.Length != t.shaderKeywords.Length) return false;
            if (m.GetColor(IdBare) != shared.GetColor(IdBare)) return false;
            if (m.GetFloat(IdAO) != shared.GetFloat(IdAO) || m.GetFloat(IdGrime) != shared.GetFloat(IdGrime)) return false;
            if (m.GetColor(IdEmission) != shared.GetColor(IdEmission)) return false;
            if (m.GetTexture(IdMain) != shared.GetTexture(IdMain) || m.GetTexture(IdMask) != shared.GetTexture(IdMask)
                || m.GetTexture(IdBumpMap) != shared.GetTexture(IdBumpMap)) return false;
            return true;
        }

        static string Key(Material[] mats)
        {
            var sb = new System.Text.StringBuilder();
            foreach (var m in mats) sb.Append(m != null ? m.GetInstanceID() : 0).Append(',');
            return sb.ToString();
        }

        /// <summary>Swaps a freshly placed part to the shared paint material where that saves draws.</summary>
        public static void Apply(MeshFilter mf, MeshRenderer r)
        {
            if (mf == null || r == null || mf.sharedMesh == null || !Ready()) return;
            var src = mf.sharedMesh;
            var mats = r.sharedMaterials;
            if (mats.Length != src.subMeshCount || mats.Length < 2 || !src.isReadable) return;
            var key = (src, Key(mats));
            if (!cache.TryGetValue(key, out var made))
            {
                made = Convert(src, mats);
                cache[key] = made;
                if (made.mesh != null) original[made.mesh] = (src, mats);
            }
            if (made.mesh == null) return;
            mf.sharedMesh = made.mesh;
            r.sharedMaterials = made.mats;
            Saved += mats.Length - made.mats.Length;
        }

        /// <summary>Puts the original meshes and materials back on every converted part under this transform.</summary>
        public static void Restore(Transform root)
        {
            if (root == null || original.Count == 0) return;
            foreach (var mf in root.GetComponentsInChildren<MeshFilter>(true))
            {
                if (mf.sharedMesh == null || !original.TryGetValue(mf.sharedMesh, out var o)) continue;
                var r = mf.GetComponent<MeshRenderer>();
                if (r == null) continue;
                Saved -= o.mats.Length - r.sharedMaterials.Length;
                mf.sharedMesh = o.mesh;
                r.sharedMaterials = o.mats;
            }
        }

        static (Mesh, Material[]) Convert(Mesh src, Material[] mats)
        {
            int paints = 0;
            foreach (var m in mats) if (IsPaint(m)) paints++;
            if (paints < 2) return (null, null);

            var v = src.vertices;
            var n = src.normals;
            bool hasN = n != null && n.Length == v.Length;
            var pos = new List<Vector3>(v.Length + v.Length / 4);
            var nrm = new List<Vector3>(v.Length + v.Length / 4);
            var p1 = new List<Vector4>(v.Length + v.Length / 4);
            var p2 = new List<Vector4>(v.Length + v.Length / 4);
            bool linear = QualitySettings.activeColorSpace == ColorSpace.Linear;

            var outMats = new List<Material>();
            var outTris = new List<List<int>>();
            int paintSlot = -1;
            var remap = new int[v.Length];

            for (int s = 0; s < mats.Length; s++)
            {
                bool paint = IsPaint(mats[s]);
                Vector4 a = Vector4.zero, b = new Vector4(1f, 4f, 1f, 0f);
                if (paint)
                {
                    var m = mats[s];
                    Color c = m.GetColor(IdColor);
                    if (linear) c = c.linear;
                    a = new Vector4(c.r, c.g, c.b, m.GetFloat(IdMetallic));
                    b = new Vector4(m.GetFloat(IdGloss), m.GetFloat(IdTiling), m.GetFloat(IdBump), 0f);
                }
                List<int> into;
                if (paint && paintSlot >= 0) into = outTris[paintSlot];
                else
                {
                    into = new List<int>();
                    if (paint) paintSlot = outMats.Count;
                    outMats.Add(paint ? shared : mats[s]);
                    outTris.Add(into);
                }
                // Each submesh gets its own copy of the vertices it uses (paints differ per vertex now).
                for (int i = 0; i < remap.Length; i++) remap[i] = -1;
                var t = src.GetTriangles(s);
                for (int i = 0; i < t.Length; i++)
                {
                    int k = t[i];
                    if (remap[k] < 0)
                    {
                        remap[k] = pos.Count;
                        pos.Add(v[k]);
                        nrm.Add(hasN ? n[k] : Vector3.up);
                        p1.Add(a);
                        p2.Add(b);
                    }
                    into.Add(remap[k]);
                }
            }

            var mesh = new Mesh { name = src.name + " (one paint)" };
            if (pos.Count > 65000) mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
            mesh.SetVertices(pos);
            mesh.SetNormals(nrm);
            mesh.SetUVs(1, p1);
            mesh.SetUVs(2, p2);
            mesh.subMeshCount = outMats.Count;
            for (int s = 0; s < outTris.Count; s++) mesh.SetTriangles(outTris[s], s, false);
            mesh.bounds = src.bounds;
            return (mesh, outMats.ToArray());
        }
    }
}
