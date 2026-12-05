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
    /// hundreds of small parts; parts that hang still under the same moving joint and
    /// share a material are drawn as one mesh. A part is left alone if any script holds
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

        class Group
        {
            public Transform parent;
            public Material material;
            public MeshRenderer[] parts;
            public Vector3[] pos;
            public Quaternion[] rot;
            public Vector3[] scale;
            public GameObject merged;
        }

        readonly List<Group> groups = new List<Group>();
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
            var mats = r.sharedMaterials;
            if (mats.Length != 1 || mats[0] == null) return false;
            mf = r.GetComponent<MeshFilter>();
            if (mf == null || mf.sharedMesh == null || !mf.sharedMesh.isReadable || mf.sharedMesh.subMeshCount != 1) return false;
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

            var byKey = new Dictionary<(Transform, Material, ShadowCastingMode, bool, int), List<MeshRenderer>>();
            foreach (var r in root.GetComponentsInChildren<MeshRenderer>())
            {
                if (held.Contains(r.transform) || r.transform == root.transform) continue;
                if (!PlainPart(r, out _)) continue;
                var key = (r.transform.parent, r.sharedMaterial, r.shadowCastingMode, r.receiveShadows, r.gameObject.layer);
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

        static readonly Dictionary<Mesh, Mesh> mirrored = new Dictionary<Mesh, Mesh>();

        static Mesh Mirrored(Mesh src)
        {
            if (mirrored.TryGetValue(src, out var m) && m != null) return m;
            m = Object.Instantiate(src);
            m.name = src.name + " (mirrored)";
            var t = m.GetTriangles(0);
            for (int i = 0; i < t.Length; i += 3) { int a = t[i + 1]; t[i + 1] = t[i + 2]; t[i + 2] = a; }
            m.SetTriangles(t, 0);
            mirrored[src] = m;
            return m;
        }

        void MakeGroup(Transform parent, List<MeshRenderer> parts)
        {
            var first = parts[0];
            var toLocal = parent.worldToLocalMatrix;
            var ci = new CombineInstance[parts.Count];
            int verts = 0;
            for (int i = 0; i < parts.Count; i++)
            {
                var mesh = parts[i].GetComponent<MeshFilter>().sharedMesh;
                var m = toLocal * parts[i].transform.localToWorldMatrix;
                ci[i] = new CombineInstance { mesh = m.determinant < 0f ? Mirrored(mesh) : mesh, subMeshIndex = 0, transform = m };
                verts += mesh.vertexCount;
            }
            var merged = new Mesh { name = "RobotBatch" };
            if (verts > 65000) merged.indexFormat = IndexFormat.UInt32;
            merged.CombineMeshes(ci, true, true);
            merged.RecalculateBounds();

            var go = new GameObject("Batch " + first.sharedMaterial.name);
            go.layer = first.gameObject.layer;
            go.transform.SetParent(parent, false);
            go.AddComponent<Batch>();
            go.AddComponent<MeshFilter>().sharedMesh = merged;
            var r = go.AddComponent<MeshRenderer>();
            r.sharedMaterial = first.sharedMaterial;
            r.shadowCastingMode = first.shadowCastingMode;
            r.receiveShadows = first.receiveShadows;

            var g = new Group
            {
                parent = parent, material = first.sharedMaterial, parts = parts.ToArray(), merged = go,
                pos = new Vector3[parts.Count], rot = new Quaternion[parts.Count], scale = new Vector3[parts.Count]
            };
            for (int i = 0; i < parts.Count; i++)
            {
                var t = parts[i].transform;
                g.pos[i] = t.localPosition; g.rot[i] = t.localRotation; g.scale[i] = t.localScale;
                parts[i].forceRenderingOff = true;
            }
            groups.Add(g);
            Saved += parts.Count - 1;
        }

        void Undo(Group g)
        {
            if (g.merged == null && g.parts == null) return;
            if (g.merged != null) Destroy(g.merged);
            g.merged = null;
            foreach (var p in g.parts) if (p != null) p.forceRenderingOff = false;
            Saved -= g.parts.Length - 1;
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
                    changed = t.parent != g.parent || !p.enabled || !p.gameObject.activeSelf || p.sharedMaterial != g.material
                              || t.localPosition != g.pos[i] || t.localRotation != g.rot[i] || t.localScale != g.scale[i];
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
