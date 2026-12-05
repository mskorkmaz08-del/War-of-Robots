using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

namespace RobotArena
{
    /// <summary>
    /// Fewer draw calls per robot without changing how it looks or moves. A robot is
    /// hundreds of small parts, most with several materials; parts that hang still under
    /// the same moving joint are drawn as one mesh, one draw per material. A part is left alone if any script holds
    /// on to it (barrels that kick, rams, lamps, legs: anything a script might move,
    /// swap or hide), if it has children or scripts of its own, or if it uses its own
    /// material settings. The original parts stay where they are (colliders, bounds and
    /// scripts that look for them still find them); they just aren't drawn while their
    /// merged copy is. If a part ever changes after all (moved, re-parented, hidden,
    /// recoloured), its group goes back to the separate parts. Death and parts blowing
    /// off undo the groups involved first.
    /// </summary>
    public class RobotBatcher : MonoBehaviour
    {
        /// <summary>A merged mesh made by the batcher (so wreck code never throws it as a part).</summary>
        public class Batch : MonoBehaviour { }

        /// <summary>Put on a transform whose child parts change look together (e.g. a ready ring): never merged.</summary>
        public class Keep : MonoBehaviour { }

        class Group
        {
            public Transform parent;
            public MeshRenderer[] parts;
            public Material[][] mats;
            public Vector3[] pos;
            public Quaternion[] rot;
            public Vector3[] scale;
            public GameObject merged;
            public int saved;
        }

        readonly List<Group> groups = new List<Group>();
        static readonly List<Material> matBuf = new List<Material>();
        int checkAt;

        /// <summary>Draw calls saved (parts now drawn as part of a merged mesh, minus the merged meshes).</summary>
        public int Saved { get; private set; }

        // ---------------------------------------------------------------------

        static readonly Dictionary<Type, FieldInfo[]> fieldCache = new Dictionary<Type, FieldInfo[]>();

        static FieldInfo[] Fields(Type t)
        {
            if (fieldCache.TryGetValue(t, out var f)) return f;
            var list = new List<FieldInfo>();
            for (var x = t; x != null && x != typeof(MonoBehaviour) && x != typeof(object) && x != typeof(ValueType); x = x.BaseType)
                list.AddRange(x.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly));
            f = list.ToArray();
            fieldCache[t] = f;
            return f;
        }

        /// <summary>Every transform a script on the robot holds (directly, in a list, or inside a struct/class it holds).</summary>
        static void Collect(object value, HashSet<Transform> into, int depth)
        {
            if (value == null || depth > 3) return;
            switch (value)
            {
                case Transform t: if (t != null) into.Add(t); return;
                case Component c: if (c != null) into.Add(c.transform); return;
                case GameObject g: if (g != null) into.Add(g.transform); return;
                case Object _: return;            // materials, meshes, textures
                case string _: return;
            }
            var type = value.GetType();
            if (type.IsPrimitive || type.IsEnum) return;
            if (value is IEnumerable e)
            {
                int n = 0;
                foreach (var item in e)
                {
                    if (item == null) continue;
                    var it = item.GetType();
                    if (it.IsPrimitive || it.IsEnum) return;   // a list of numbers: nothing to find
                    Collect(item, into, depth + 1);
                    if (++n > 4096) break;
                }
                return;
            }
            // Plain classes and structs (e.g. a walker's Leg): look one level in.
            if (type.Namespace != null && type.Namespace.StartsWith("UnityEngine")) return;
            foreach (var f in Fields(type)) Collect(f.GetValue(value), into, depth + 1);
        }

        static bool PlainPart(MeshRenderer r, out MeshFilter mf)
        {
            mf = null;
            if (!r.enabled || r.forceRenderingOff || !r.gameObject.activeInHierarchy) return false;
            var t = r.transform;
            if (t.childCount > 0) return false;
            if (r.HasPropertyBlock()) return false;
            mf = r.GetComponent<MeshFilter>();
            if (mf == null || mf.sharedMesh == null || !mf.sharedMesh.isReadable) return false;
            var mesh = mf.sharedMesh;
            var mats = r.sharedMaterials;
            if (mats.Length != mesh.subMeshCount || mats.Length == 0) return false;
            for (int i = 0; i < mats.Length; i++)
                if (mats[i] == null || mesh.GetTopology(i) != MeshTopology.Triangles) return false;
            // Only a mesh, its renderer and colliders: nothing that could move or change it.
            foreach (var c in r.GetComponents<Component>())
                if (!(c is Transform) && !(c is MeshFilter) && !(c is MeshRenderer) && !(c is Collider)) return false;
            return true;
        }

        /// <summary>Merges the still parts of a freshly built robot.</summary>
        public static RobotBatcher Apply(GameObject root)
        {
            if (root == null) return null;
            var held = new HashSet<Transform>();
            foreach (var mb in root.GetComponentsInChildren<MonoBehaviour>(true))
            {
                if (mb == null) continue;
                foreach (var f in Fields(mb.GetType()))
                {
                    if (f.IsStatic) continue;
                    try { Collect(f.GetValue(mb), held, 0); } catch (Exception) { }
                }
            }
            var dmg = root.GetComponent<Damageable>();
            if (dmg != null && dmg.detachableParts != null)
                foreach (var p in dmg.detachableParts) if (p != null) held.Add(p);

            var keep = root.GetComponentsInChildren<Keep>(true);
            var byKey = new Dictionary<(Transform, ShadowCastingMode, bool, int), List<MeshRenderer>>();
            foreach (var r in root.GetComponentsInChildren<MeshRenderer>())
            {
                if (held.Contains(r.transform) || r.transform == root.transform) continue;
                if (!PlainPart(r, out _)) continue;
                bool kept = false;
                foreach (var k in keep) if (k != null && r.transform.IsChildOf(k.transform)) { kept = true; break; }
                if (kept) continue;
                var key = (r.transform.parent, r.shadowCastingMode, r.receiveShadows, r.gameObject.layer);
                if (!byKey.TryGetValue(key, out var list)) byKey[key] = list = new List<MeshRenderer>();
                list.Add(r);
            }

            var b = root.GetComponent<RobotBatcher>() ?? root.AddComponent<RobotBatcher>();
            foreach (var kv in byKey)
            {
                if (kv.Value.Count < 2) continue;
                b.MakeGroup(kv.Key.Item1, kv.Value);
            }
            return b;
        }

        /// <summary>
        /// One mesh for all the parts of a group, one submesh per material, so the group
        /// costs one draw per material instead of one per part and material.
        /// </summary>
        void MakeGroup(Transform parent, List<MeshRenderer> parts)
        {
            var first = parts[0];
            var toLocal = parent.worldToLocalMatrix;
            var meshes = new Mesh[parts.Count];
            var matsOf = new Material[parts.Count][];
            bool hasUv = false, hasTan = false, hasCol = false;
            int vtotal = 0, drawsBefore = 0;
            for (int i = 0; i < parts.Count; i++)
            {
                meshes[i] = parts[i].GetComponent<MeshFilter>().sharedMesh;
                matsOf[i] = parts[i].sharedMaterials;
                var m = meshes[i];
                hasUv |= m.HasVertexAttribute(VertexAttribute.TexCoord0);
                hasTan |= m.HasVertexAttribute(VertexAttribute.Tangent);
                hasCol |= m.HasVertexAttribute(VertexAttribute.Color);
                vtotal += m.vertexCount;
                drawsBefore += matsOf[i].Length;
            }

            var pos = new List<Vector3>(vtotal);
            var nrm = new List<Vector3>(vtotal);
            var uv = hasUv ? new List<Vector2>(vtotal) : null;
            var tan = hasTan ? new List<Vector4>(vtotal) : null;
            var col = hasCol ? new List<Color32>(vtotal) : null;
            var order = new List<Material>();
            var tris = new List<List<int>>();

            for (int i = 0; i < parts.Count; i++)
            {
                var mesh = meshes[i];
                var m = toLocal * parts[i].transform.localToWorldMatrix;
                var nm = m.inverse.transpose;
                bool flip = m.determinant < 0f;
                int baseV = pos.Count;
                var v = mesh.vertices;
                var n = mesh.normals;
                bool hasN = n != null && n.Length == v.Length;
                for (int k = 0; k < v.Length; k++)
                {
                    pos.Add(m.MultiplyPoint3x4(v[k]));
                    nrm.Add(hasN ? nm.MultiplyVector(n[k]).normalized : Vector3.up);
                }
                if (hasUv)
                {
                    var src = mesh.HasVertexAttribute(VertexAttribute.TexCoord0) ? mesh.uv : null;
                    for (int k = 0; k < v.Length; k++) uv.Add(src != null ? src[k] : Vector2.zero);
                }
                if (hasTan)
                {
                    var src = mesh.HasVertexAttribute(VertexAttribute.Tangent) ? mesh.tangents : null;
                    for (int k = 0; k < v.Length; k++)
                    {
                        if (src == null) { tan.Add(new Vector4(1f, 0f, 0f, 1f)); continue; }
                        Vector3 d = m.MultiplyVector(new Vector3(src[k].x, src[k].y, src[k].z)).normalized;
                        tan.Add(new Vector4(d.x, d.y, d.z, flip ? -src[k].w : src[k].w));
                    }
                }
                if (hasCol)
                {
                    var src = mesh.HasVertexAttribute(VertexAttribute.Color) ? mesh.colors32 : null;
                    for (int k = 0; k < v.Length; k++) col.Add(src != null ? src[k] : new Color32(255, 255, 255, 255));
                }
                for (int s = 0; s < matsOf[i].Length; s++)
                {
                    var mat = matsOf[i][s];
                    int slot = order.IndexOf(mat);
                    if (slot < 0) { slot = order.Count; order.Add(mat); tris.Add(new List<int>()); }
                    var t = mesh.GetTriangles(s);
                    var into = tris[slot];
                    for (int k = 0; k + 2 < t.Length; k += 3)
                    {
                        into.Add(baseV + t[k]);
                        if (flip) { into.Add(baseV + t[k + 2]); into.Add(baseV + t[k + 1]); }
                        else { into.Add(baseV + t[k + 1]); into.Add(baseV + t[k + 2]); }
                    }
                }
            }
            if (order.Count >= drawsBefore) return;   // nothing to gain

            var merged = new Mesh { name = "RobotBatch" };
            if (pos.Count > 65000) merged.indexFormat = IndexFormat.UInt32;
            merged.SetVertices(pos);
            merged.SetNormals(nrm);
            if (hasUv) merged.SetUVs(0, uv);
            if (hasTan) merged.SetTangents(tan);
            if (hasCol) merged.SetColors(col);
            merged.subMeshCount = order.Count;
            for (int s = 0; s < order.Count; s++) merged.SetTriangles(tris[s], s, false);
            merged.RecalculateBounds();

            var go = new GameObject("Batch " + parent.name);
            go.layer = first.gameObject.layer;
            go.transform.SetParent(parent, false);
            go.AddComponent<Batch>();
            go.AddComponent<MeshFilter>().sharedMesh = merged;
            var r = go.AddComponent<MeshRenderer>();
            r.sharedMaterials = order.ToArray();
            r.shadowCastingMode = first.shadowCastingMode;
            r.receiveShadows = first.receiveShadows;

            var g = new Group
            {
                parent = parent, parts = parts.ToArray(), mats = matsOf, merged = go,
                pos = new Vector3[parts.Count], rot = new Quaternion[parts.Count], scale = new Vector3[parts.Count],
                saved = drawsBefore - order.Count
            };
            for (int i = 0; i < parts.Count; i++)
            {
                var t = parts[i].transform;
                g.pos[i] = t.localPosition; g.rot[i] = t.localRotation; g.scale[i] = t.localScale;
                parts[i].forceRenderingOff = true;
            }
            groups.Add(g);
            Saved += g.saved;
        }

        void Undo(Group g)
        {
            if (g.merged == null && g.parts == null) return;
            if (g.merged != null)
            {
                var mf = g.merged.GetComponent<MeshFilter>();
                if (mf != null && mf.sharedMesh != null) Destroy(mf.sharedMesh);
                Destroy(g.merged);
            }
            g.merged = null;
            foreach (var p in g.parts) if (p != null) p.forceRenderingOff = false;
            Saved -= g.saved;
            g.parts = null;
        }

        /// <summary>Back to separate parts everywhere (death: wreck code recolours and throws parts).</summary>
        public void UndoAll()
        {
            foreach (var g in groups) Undo(g);
            groups.Clear();
        }

        /// <summary>Back to separate parts for every group with a part under this transform (it is about to fly off).</summary>
        public void UndoUnder(Transform part)
        {
            if (part == null) return;
            for (int i = groups.Count - 1; i >= 0; i--)
            {
                var g = groups[i];
                bool hit = false;
                foreach (var p in g.parts) if (p != null && p.transform.IsChildOf(part)) { hit = true; break; }
                if (!hit) continue;
                Undo(g);
                groups.RemoveAt(i);
            }
        }

        /// <summary>Safety net: a few groups a frame, any change to a part undoes its group.</summary>
        void LateUpdate()
        {
            if (groups.Count == 0) return;
            int n = Mathf.Min(groups.Count, 6);
            for (int k = 0; k < n; k++)
            {
                if (checkAt >= groups.Count) checkAt = 0;
                var g = groups[checkAt];
                bool changed = g.parent == null || g.merged == null;
                for (int i = 0; !changed && i < g.parts.Length; i++)
                {
                    var p = g.parts[i];
                    if (p == null) { changed = true; break; }
                    var t = p.transform;
                    changed = t.parent != g.parent || !p.enabled || !p.gameObject.activeSelf || p.HasPropertyBlock()
                              || t.localPosition != g.pos[i] || t.localRotation != g.rot[i] || t.localScale != g.scale[i];
                    if (!changed)
                    {
                        p.GetSharedMaterials(matBuf);
                        var want = g.mats[i];
                        if (matBuf.Count != want.Length) changed = true;
                        else for (int s = 0; s < want.Length; s++) if (matBuf[s] != want[s]) { changed = true; break; }
                    }
                }
                if (changed)
                {
                    Undo(g);
                    groups.RemoveAt(checkAt);
                }
                else checkAt++;
            }
        }
    }
}
