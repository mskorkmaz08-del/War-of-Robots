using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Two small things every robot in battle gets, without touching its materials:
    ///  - wear: the damage taken (0 fresh .. 1 near death) goes to the paint shader as _Wear
    ///    through a MaterialPropertyBlock, so chipped patches widen and soot appears as a machine
    ///    is shot up (RobotLook.cginc). The shared paint material of RobotPaint stays shared, and
    ///    parts hidden behind a RobotBatcher merge are left alone (a block would undo the merge).
    ///    Updated only when the damage moves by 5 %. Off with ?wear=0.
    ///  - a contact shadow: one soft dark blob on the ground under the machine
    ///    (RobotArena/ContactShadow, GPU-instanced: all blobs can go in one draw). It thins out
    ///    as the machine lifts off (jumps, hover) and is hidden on wrecks. Off with ?blob=0.
    /// </summary>
    public class RobotWear : MonoBehaviour
    {
        class Entry
        {
            public bool robot;
            public float wear;
            public Rigidbody body;
            public Transform blob;
            public MeshRenderer blobR;
            public float radius = -1f;
            public float rest = -1f;
        }

        static readonly int IdWear = Shader.PropertyToID("_Wear");
        static readonly int IdFade = Shader.PropertyToID("_Fade");

        readonly Dictionary<Damageable, Entry> entries = new Dictionary<Damageable, Entry>();
        readonly List<Damageable> gone = new List<Damageable>();
        readonly List<MeshRenderer> rends = new List<MeshRenderer>();
        readonly RaycastHit[] hits = new RaycastHit[8];
        MaterialPropertyBlock block;
        bool wearOn, blobOn;
        Mesh quad;
        Material blobMat;
        Shader vp, tri;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            var go = new GameObject("RobotWear");
            DontDestroyOnLoad(go);
            go.AddComponent<RobotWear>();
        }

        void Awake()
        {
            block = new MaterialPropertyBlock();
            wearOn = PerfStats.Param("wear") != "0";
            vp = Shader.Find("RobotArena/TriplanarVP");
            tri = Shader.Find("RobotArena/Triplanar");
            var s = Shader.Find("RobotArena/ContactShadow");
            blobOn = PerfStats.Param("blob") != "0" && s != null && s.isSupported;
            if (blobOn)
            {
                blobMat = new Material(s) { name = "ContactShadow", enableInstancing = true };
                quad = new Mesh { name = "ContactShadow" };
                quad.vertices = new[] { new Vector3(-0.5f, 0f, -0.5f), new Vector3(0.5f, 0f, -0.5f), new Vector3(0.5f, 0f, 0.5f), new Vector3(-0.5f, 0f, 0.5f) };
                quad.uv = new[] { new Vector2(0f, 0f), new Vector2(1f, 0f), new Vector2(1f, 1f), new Vector2(0f, 1f) };
                quad.normals = new[] { Vector3.up, Vector3.up, Vector3.up, Vector3.up };
                quad.triangles = new[] { 0, 2, 1, 0, 3, 2 };
                quad.RecalculateBounds();
            }
        }

        void LateUpdate()
        {
            var all = Damageable.All;
            for (int i = 0; i < all.Count; i++)
            {
                var d = all[i];
                if (d == null) continue;
                if (!entries.TryGetValue(d, out var e))
                {
                    e = new Entry { robot = d.GetComponent<RobotCommands>() != null, body = d.GetComponent<Rigidbody>() };
                    entries[d] = e;
                }
                if (!e.robot) continue;
                if (wearOn && !d.IsDead) Wear(d, e);
                if (blobOn) Blob(d, e);
            }
            // Machines that are gone (scene change, removed wrecks): drop their blob.
            gone.Clear();
            foreach (var kv in entries) if (kv.Key == null) gone.Add(kv.Key);
            foreach (var k in gone)
            {
                var e = entries[k];
                if (e.blob != null) Destroy(e.blob.gameObject);
                entries.Remove(k);
            }
        }

        void Wear(Damageable d, Entry e)
        {
            float w = 1f - d.HealthFraction;
            if (Mathf.Abs(w - e.wear) < 0.05f && !(w == 0f && e.wear != 0f)) return;
            e.wear = w;
            d.GetComponentsInChildren(true, rends);
            foreach (var r in rends)
            {
                if (r == null || r.forceRenderingOff || !UsesPaint(r)) continue;
                r.GetPropertyBlock(block);
                block.SetFloat(IdWear, w);
                r.SetPropertyBlock(block);
            }
            rends.Clear();
        }

        bool UsesPaint(MeshRenderer r)
        {
            var mats = r.sharedMaterials;
            foreach (var m in mats)
                if (m != null && (m.shader == vp || m.shader == tri)) return true;
            return false;
        }

        void Blob(Damageable d, Entry e)
        {
            var cam = Camera.main;
            if (d.IsDead || cam == null || !d.gameObject.activeInHierarchy)
            {
                if (e.blobR != null) e.blobR.enabled = false;
                return;
            }
            if (e.blob == null)
            {
                var go = new GameObject("ContactShadow");
                go.transform.SetParent(transform, false);
                go.AddComponent<MeshFilter>().sharedMesh = quad;
                e.blobR = go.AddComponent<MeshRenderer>();
                e.blobR.sharedMaterial = blobMat;
                e.blobR.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                e.blobR.receiveShadows = false;
                e.blobR.lightProbeUsage = UnityEngine.Rendering.LightProbeUsage.Off;
                e.blobR.reflectionProbeUsage = UnityEngine.Rendering.ReflectionProbeUsage.Off;
                e.blob = go.transform;
            }
            if (e.radius < 0f) e.radius = Footprint(d);

            Vector3 c = d.Center;
            if ((c - cam.transform.position).sqrMagnitude > 170f * 170f || !Ground(c, out RaycastHit hit))
            {
                e.blobR.enabled = false;
                return;
            }
            // Height of the body over the ground: the lowest seen is "standing"; the blob thins
            // as the machine rises above that (a slow creep up follows crouch changes).
            float h = c.y - hit.point.y;
            e.rest = e.rest < 0f || h < e.rest ? h : Mathf.MoveTowards(e.rest, h, 0.4f * Time.deltaTime);
            float fade = 1f - Mathf.Clamp01((h - e.rest) / (e.radius * 1.2f));
            if (fade <= 0.01f) { e.blobR.enabled = false; return; }

            Vector3 fwd = Vector3.ProjectOnPlane(d.transform.forward, hit.normal);
            if (fwd.sqrMagnitude < 1e-4f) fwd = Vector3.ProjectOnPlane(Vector3.forward, hit.normal);
            e.blob.SetPositionAndRotation(hit.point + hit.normal * 0.12f, Quaternion.LookRotation(fwd, hit.normal));
            e.blob.localScale = new Vector3(e.radius * 2f, 1f, e.radius * 2.3f);
            e.blobR.enabled = true;
            e.blobR.GetPropertyBlock(block);
            block.SetFloat(IdFade, fade);
            e.blobR.SetPropertyBlock(block);
        }

        /// <summary>The nearest ground (no rigidbody: not a robot, not debris) below a point.</summary>
        bool Ground(Vector3 c, out RaycastHit best)
        {
            best = default;
            int n = Physics.RaycastNonAlloc(c + Vector3.up * 0.5f, Vector3.down, hits, 60f, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
            float bestD = float.MaxValue;
            for (int i = 0; i < n; i++)
            {
                if (hits[i].rigidbody != null || hits[i].distance >= bestD) continue;
                bestD = hits[i].distance;
                best = hits[i];
            }
            return bestD < float.MaxValue;
        }

        /// <summary>Blob radius from the machine's drawn size (its widest horizontal extent).</summary>
        float Footprint(Damageable d)
        {
            d.GetComponentsInChildren(false, rends);
            bool any = false;
            Bounds b = default;
            foreach (var r in rends)
            {
                if (r == null) continue;
                if (!any) { b = r.bounds; any = true; }
                else b.Encapsulate(r.bounds);
            }
            rends.Clear();
            if (!any) return 3f;
            return Mathf.Clamp(Mathf.Max(b.size.x, b.size.z) * 0.38f, 1.5f, 12f);
        }
    }
}
