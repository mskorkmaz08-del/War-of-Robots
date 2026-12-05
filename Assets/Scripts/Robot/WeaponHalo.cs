using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Ammo you can read without looking away from the fight: a ring of small lamps
    /// around the end of each of the player's gun arms. Each lit lamp is a share of the
    /// magazine; they go dark as the gun fires and light again one by one while it
    /// reloads. A thin ring at the muzzle glows while the gun is ready, dims between
    /// shots, and pulses while reloading. Built from a few tiny boxes, no colliders.
    /// </summary>
    public class WeaponHalo : MonoBehaviour
    {
        Weapon weapon;
        readonly List<Renderer> lamps = new List<Renderer>();
        Renderer ring;
        Material lit, dark, ringOn, ringDim;
        int shownLit = -1;
        int shownRing = -1;

        static readonly Color LampColor = new Color(1f, 0.55f, 0.16f);
        static readonly Color RingColor = new Color(0.35f, 0.75f, 1f);

        /// <summary>Puts a halo round every gun arm of the robot's primary weapon.</summary>
        public static void AttachAll(GameObject robot)
        {
            var a = GameAssets.Get();
            if (a == null || robot == null) return;
            var d = robot.GetComponent<Damageable>();
            float size = d != null ? d.size : 2f;
            foreach (var w in robot.GetComponents<Weapon>())
            {
                if (w == null || w.slot != Weapon.Slot.Primary || w.muzzles == null || w.muzzles.Length == 0) continue;
                foreach (var group in Groups(w.muzzles, size))
                    Build(w, group, size, a);
            }
        }

        /// <summary>Muzzles close together belong to one arm (a gatling's barrels, a pod's tubes).</summary>
        static List<List<Transform>> Groups(Transform[] muzzles, float size)
        {
            var groups = new List<List<Transform>>();
            float join = 2.2f * Mathf.Max(0.6f, size / 2f);
            foreach (var m in muzzles)
            {
                if (m == null) continue;
                List<Transform> home = null;
                foreach (var g in groups)
                    if (Vector3.Distance(g[0].position, m.position) < join) { home = g; break; }
                if (home == null) groups.Add(home = new List<Transform>());
                home.Add(m);
            }
            return groups;
        }

        static void Build(Weapon w, List<Transform> group, float size, GameAssets a)
        {
            Transform anchor = group[0].parent != null ? group[0].parent : group[0];
            Vector3 centre = Vector3.zero;
            foreach (var m in group) centre += m.position;
            centre /= group.Count;
            Vector3 fwd = group[0].forward;
            float spread = 0f;
            foreach (var m in group) spread = Mathf.Max(spread, Vector3.ProjectOnPlane(m.position - centre, fwd).magnitude);

            float k = Mathf.Clamp(size / 2f, 0.6f, 1.8f);
            float radius = spread + 0.55f * k;
            var go = new GameObject("WeaponHalo");
            go.transform.SetParent(anchor, false);
            // A little behind the muzzle, round the barrel.
            go.transform.position = centre - fwd * 0.9f * k;
            go.transform.rotation = Quaternion.LookRotation(fwd, anchor.up);
            // Hug the gun: measure how wide it is just around the halo, so the lamps
            // sit on its surface instead of floating off it or sinking into it.
            float hug = GunRadius(anchor, go.transform, 0.7f * k);
            if (hug > 0f) radius = Mathf.Max(radius * 0.6f, hug + 0.14f * k);
            var h = go.AddComponent<WeaponHalo>();
            h.weapon = w;
            h.lit = a.Glow(LampColor, 2.6f);
            h.dark = a.Paint(new Color(0.12f, 0.1f, 0.09f), 0.4f, 0.3f, false);
            h.ringOn = a.Glow(RingColor, 2.2f);
            h.ringDim = a.Glow(RingColor * 0.45f, 0.8f);

            // Lamps: one per round for small magazines, a share of it for big ones.
            int n = w.HasMagazine ? Mathf.Clamp(w.magazine, 4, 8) : 6;
            for (int i = 0; i < n; i++)
            {
                float ang = (i + 0.5f) / n * 360f;
                var lamp = Part(go.transform, Quaternion.Euler(0f, 0f, -ang) * Vector3.up * (radius + 0.12f * k),
                    Quaternion.Euler(0f, 0f, -ang), new Vector3(0.36f, 0.22f, 0.3f) * k, h.lit);
                h.lamps.Add(lamp);
            }
            // The muzzle ring: a band of thin segments.
            var ringGo = new GameObject("Ring");
            ringGo.transform.SetParent(go.transform, false);
            ringGo.AddComponent<RobotBatcher.Keep>();   // segments change colour together
            ringGo.transform.localPosition = new Vector3(0f, 0f, 0.75f * k);
            const int segs = 16;
            float r = radius * 0.86f;
            float len = 2f * Mathf.PI * r / segs * 1.04f;
            Renderer first = null;
            for (int i = 0; i < segs; i++)
            {
                float ang = i * 360f / segs;
                var seg = Part(ringGo.transform, Quaternion.Euler(0f, 0f, ang) * Vector3.up * r,
                    Quaternion.Euler(0f, 0f, ang), new Vector3(len, 0.07f * k, 0.12f * k), h.ringOn);
                if (first == null) first = seg;
            }
            h.ring = first;
        }

        /// <summary>Furthest the gun's surface reaches from the barrel axis within +-band of the halo plane.</summary>
        static float GunRadius(Transform gun, Transform halo, float band)
        {
            float best = 0f;
            foreach (var mf in gun.GetComponentsInChildren<MeshFilter>())
            {
                var mesh = mf.sharedMesh;
                if (mesh == null || !mesh.isReadable || mf.transform.IsChildOf(halo)) continue;
                var v = mesh.vertices;
                var m = halo.worldToLocalMatrix * mf.transform.localToWorldMatrix;
                for (int i = 0; i < v.Length; i++)
                {
                    Vector3 p = m.MultiplyPoint3x4(v[i]);
                    if (p.z < -band || p.z > band) continue;
                    float r = Mathf.Sqrt(p.x * p.x + p.y * p.y);
                    if (r > best) best = r;
                }
            }
            return best;
        }

        static Renderer Part(Transform parent, Vector3 pos, Quaternion rot, Vector3 scale, Material mat)
        {
            var p = GameObject.CreatePrimitive(PrimitiveType.Cube);
            Object.Destroy(p.GetComponent<Collider>());
            p.transform.SetParent(parent, false);
            p.transform.localPosition = pos;
            p.transform.localRotation = rot;
            p.transform.localScale = scale;
            var r = p.GetComponent<Renderer>();
            r.sharedMaterial = mat;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            r.receiveShadows = false;
            return r;
        }

        void LateUpdate()
        {
            if (weapon == null || !weapon.enabled) { SetLit(0); SetRing(0); return; }
            int n = lamps.Count;
            float fill = weapon.HasMagazine ? weapon.Ammo01 : weapon.Ready01;
            int count = weapon.HasMagazine && !weapon.Reloading
                ? Mathf.CeilToInt(fill * n - 0.001f)
                : Mathf.FloorToInt(fill * n + 0.001f);
            SetLit(Mathf.Clamp(count, 0, n));

            int ringState;
            if (weapon.Jammed) ringState = (Time.time * 6f) % 1f < 0.5f ? 1 : 0;
            else if (weapon.Reloading) ringState = (Time.time * 2.5f) % 1f < 0.5f ? 1 : 0;
            else ringState = weapon.IsReady ? 1 : 0;
            SetRing(ringState);
        }

        void SetLit(int count)
        {
            if (count == shownLit) return;
            shownLit = count;
            for (int i = 0; i < lamps.Count; i++)
                if (lamps[i] != null) lamps[i].sharedMaterial = i < count ? lit : dark;
        }

        void SetRing(int state)
        {
            if (state == shownRing || ring == null) return;
            shownRing = state;
            var m = state == 1 ? ringOn : ringDim;
            foreach (Transform t in ring.transform.parent)
            {
                var r = t.GetComponent<Renderer>();
                if (r != null) r.sharedMaterial = m;
            }
        }
    }
}
