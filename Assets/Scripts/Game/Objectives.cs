using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>A point of interest shown on the HUD: capture points, depots, the reactor, the commander.</summary>
    public class WorldMarker
    {
        public string label;
        public Color color = Color.white;
        public Vector3 position;
        /// <summary>When set, the marker follows this robot or building and hides when it is destroyed.</summary>
        public Damageable target;
        public float height = 8f;
        public bool visible = true;

        /// <summary>
        /// A marker that never had a target uses its position. One whose target was destroyed
        /// (a cleared wreck) hides for good instead of falling back to position (0,0,0).
        /// </summary>
        public bool Active => visible && (ReferenceEquals(target, null) || (target != null && !target.IsDead));
        public Vector3 WorldPos => (target != null ? target.Center : position) + Vector3.up * height;
    }

    /// <summary>
    /// A capture point: a glowing ring on the ground. Robots of one team standing inside
    /// with no enemies present slowly take it over. Contested points don't move.
    /// </summary>
    public class CaptureZone : MonoBehaviour
    {
        public static readonly List<CaptureZone> All = new List<CaptureZone>();

        public string label = "A";
        public float radius = 20f;
        public float captureTime = 7f;

        /// <summary>-1 neutral, 0 your team, 1 enemy team.</summary>
        public int Owner { get; private set; } = -1;
        /// <summary>The team that held the point before it last went neutral (-1: never held).</summary>
        public int LastHolder { get; private set; } = -1;
        /// <summary>-1..1; positive leans to your team.</summary>
        public float Progress { get; private set; }
        public int Count0 { get; private set; }
        public int Count1 { get; private set; }
        public bool Contested => Count0 > 0 && Count1 > 0;

        public event System.Action<CaptureZone, int> Captured;

        /// <summary>Online clients: ownership comes from the host.</summary>
        public bool netDriven;

        public void NetSet(int owner, float progress)
        {
            if (owner != Owner && Owner >= 0) LastHolder = Owner;
            Owner = owner;
            Progress = progress;
            Refresh();
        }

        MeshRenderer ring;
        MeshRenderer sweep;
        Mesh sweepMesh;
        int[] ringTris, sweepTris;
        int sweepShown = -1, sweepSide;
        MeshRenderer beacon;
        MeshRenderer column;
        Material neutralMat, allyMat, enemyMat;
        Material neutralBeam, allyBeam, enemyBeam;
        static Texture2D beamTex;
        int shown = -2;

        public static Color TeamColor(int owner) => owner == 0 ? UiKit.Cyan : owner == 1 ? UiKit.Red : new Color(0.9f, 0.9f, 0.85f);

        public static CaptureZone Create(Vector3 pos, float radius, string label)
        {
            var go = new GameObject("Zone " + label);
            go.transform.position = new Vector3(pos.x, 0f, pos.z);
            var z = go.AddComponent<CaptureZone>();
            z.radius = radius;
            z.label = label;
            z.BuildVisual();
            return z;
        }

        void OnEnable() { if (!All.Contains(this)) All.Add(this); }
        void OnDisable() { All.Remove(this); }

        void BuildVisual()
        {
            var a = GameAssets.Get();
            if (a == null) return;
            neutralMat = a.Glow(new Color(0.9f, 0.9f, 0.85f), 1.2f);
            allyMat = a.Glow(UiKit.Cyan, 1.8f);
            enemyMat = a.Glow(UiKit.Red, 1.8f);

            var ringGo = new GameObject("Ring");
            ringGo.transform.SetParent(transform, false);
            int segs = Mathf.Clamp(Mathf.RoundToInt(radius * 5f), 72, 240);
            ringGo.AddComponent<MeshFilter>().sharedMesh = RingMesh(transform.position, radius - 0.9f, radius, segs, out ringTris);
            ring = ringGo.AddComponent<MeshRenderer>();
            ring.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;

            // Capture progress: an inner band that sweeps round from the north as the
            // point changes hands, in the colour of the team taking it.
            var sweepGo = new GameObject("Sweep");
            sweepGo.transform.SetParent(transform, false);
            sweepMesh = RingMesh(transform.position, radius - 2.6f, radius - 1.5f, segs, out sweepTris);
            sweepGo.AddComponent<MeshFilter>().sharedMesh = sweepMesh;
            sweep = sweepGo.AddComponent<MeshRenderer>();
            sweep.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            sweep.enabled = false;

            // Beacon post at the centre (on top of whatever is there, e.g. the Foundry tower).
            float baseY = 0f;
            if (Physics.Raycast(transform.position + Vector3.up * 80f, Vector3.down, out RaycastHit hit, 90f + Mathf.Max(0f, -BattleGround.HeightAt(transform.position.x, transform.position.z)), ~(1 << 2), QueryTriggerInteraction.Ignore)
                && hit.rigidbody == null)
                baseY = hit.point.y;
            var post = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            Destroy(post.GetComponent<Collider>());
            post.name = "Beacon";
            post.transform.SetParent(transform, false);
            post.transform.localPosition = new Vector3(0f, baseY + 7f, 0f);
            post.transform.localScale = new Vector3(0.7f, 7f, 0.7f);
            beacon = post.GetComponent<MeshRenderer>();
            beacon.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;

            var cap = GameObject.CreatePrimitive(PrimitiveType.Cube);
            Destroy(cap.GetComponent<Collider>());
            cap.transform.SetParent(transform, false);
            cap.transform.localPosition = new Vector3(0f, baseY + 0.4f, 0f);
            cap.transform.localScale = new Vector3(3f, 0.8f, 3f);
            cap.GetComponent<Renderer>().sharedMaterial = a.Paint(new Color(0.16f, 0.17f, 0.19f), 0.7f, 0.4f);
            BuildColumn(a, baseY);
            Refresh();
        }

        /// <summary>
        /// A tall column of light in the owner's colour, so every point can be found from
        /// anywhere on the map. One soft quad that turns to face the camera.
        /// </summary>
        void BuildColumn(GameAssets a, float baseY)
        {
            if (a.particleAdditive == null) return;
            neutralBeam = BeamMat(a, new Color(1f, 0.97f, 0.9f), 0.32f);
            allyBeam = BeamMat(a, UiKit.Cyan, 0.42f);
            enemyBeam = BeamMat(a, UiKit.Red, 0.42f);
            const float width = 10f, height = 150f;
            var mesh = new Mesh { name = "ZoneColumn" };
            mesh.vertices = new[] { new Vector3(-width * 0.5f, 0f, 0f), new Vector3(width * 0.5f, 0f, 0f), new Vector3(-width * 0.5f, height, 0f), new Vector3(width * 0.5f, height, 0f) };
            mesh.uv = new[] { new Vector2(0f, 0f), new Vector2(1f, 0f), new Vector2(0f, 1f), new Vector2(1f, 1f) };
            mesh.colors = new[] { Color.white, Color.white, Color.white, Color.white };
            mesh.triangles = new[] { 0, 2, 1, 1, 2, 3, 0, 1, 2, 1, 3, 2 };
            mesh.RecalculateBounds();
            var go = new GameObject("LightColumn");
            go.transform.SetParent(transform, false);
            go.transform.localPosition = new Vector3(0f, baseY + 1f, 0f);
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            column = go.AddComponent<MeshRenderer>();
            column.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            column.receiveShadows = false;
        }

        static Material BeamMat(GameAssets a, Color c, float strength)
        {
            if (beamTex == null)
            {
                // Bright narrow core inside a wide soft glow, fading out towards the sky.
                const int w = 32, h = 128;
                beamTex = new Texture2D(w, h, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, name = "ZoneBeam" };
                var px = new Color32[w * h];
                for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                {
                    float u = (x + 0.5f) / w * 2f - 1f, v = (y + 0.5f) / h;
                    float across = 0.85f * Mathf.Exp(-u * u / 0.006f) + 0.3f * Mathf.Exp(-u * u / 0.12f);
                    float up = Mathf.Pow(1f - v, 1.6f) * Mathf.Clamp01(v * 40f);
                    px[y * w + x] = new Color32(255, 255, 255, (byte)(Mathf.Clamp01(across * up) * 255f));
                }
                beamTex.SetPixels32(px);
                beamTex.Apply();
            }
            var m = new Material(a.particleAdditive) { name = "ZoneBeam", mainTexture = beamTex };
            if (m.HasProperty("_TintColor")) m.SetColor("_TintColor", new Color(c.r * 0.5f, c.g * 0.5f, c.b * 0.5f, strength));
            return m;
        }

        void LateUpdate()
        {
            if (column == null) return;
            var cam = Camera.main;
            if (cam == null) return;
            // Turn about the vertical axis only, so the column stays upright.
            Vector3 to = cam.transform.position - column.transform.position;
            to.y = 0f;
            if (to.sqrMagnitude > 0.01f) column.transform.rotation = Quaternion.LookRotation(-to);
            // Throbs while the point is changing hands.
            bool changing = Mathf.Abs(Progress) < 1f && (Count0 > 0 || Count1 > 0);
            float wide = changing ? 1f + 0.3f * Mathf.Sin(Time.time * 7f) : 1f;
            column.transform.localScale = new Vector3(wide, 1f, 1f);
        }

        /// <summary>
        /// A flat band that lies on the ground: every vertex sits just above the terrain
        /// under it, so the ring follows mounds and dips instead of floating or vanishing
        /// into them. Segments run clockwise from the north so a partial draw is a sweep.
        /// </summary>
        static Mesh RingMesh(Vector3 centre, float inner, float outer, int segments, out int[] tris)
        {
            var verts = new Vector3[(segments + 1) * 2];
            var normals = new Vector3[verts.Length];
            tris = new int[segments * 6];
            float baseY = centre.y;
            for (int i = 0; i <= segments; i++)
            {
                float ang = i * Mathf.PI * 2f / segments;
                var dir = new Vector3(Mathf.Sin(ang), 0f, Mathf.Cos(ang));
                for (int k = 0; k < 2; k++)
                {
                    Vector3 v = dir * (k == 0 ? inner : outer);
                    float ground = BattleGround.HeightAt(centre.x + v.x, centre.z + v.z);
                    v.y = ground - baseY + 0.18f;
                    verts[i * 2 + k] = v;
                    normals[i * 2 + k] = Vector3.up;
                }
                if (i == segments) break;
                int t = i * 6, a = i * 2, b = (i + 1) * 2;
                tris[t] = a; tris[t + 1] = a + 1; tris[t + 2] = b;
                tris[t + 3] = a + 1; tris[t + 4] = b + 1; tris[t + 5] = b;
            }
            var m = new Mesh { name = "ZoneRing", vertices = verts, normals = normals, triangles = tris };
            m.RecalculateBounds();
            return m;
        }

        void UpdateSweep()
        {
            if (sweep == null || sweepTris == null) return;
            float p = Mathf.Abs(Progress);
            bool show = p > 0.01f && p < 0.999f;
            int side = Progress >= 0f ? 0 : 1;
            int segs = sweepTris.Length / 6;
            int n = show ? Mathf.Clamp(Mathf.CeilToInt(p * segs), 1, segs) : 0;
            if (n == sweepShown && side == sweepSide) return;
            sweepShown = n;
            sweepSide = side;
            sweep.enabled = n > 0;
            if (n == 0) return;
            sweep.sharedMaterial = side == 0 ? allyMat : enemyMat;
            sweepMesh.SetTriangles(sweepTris, 0, n * 6, 0);
        }

        void Update()
        {
            if (netDriven) return;
            int c0 = 0, c1 = 0;
            Vector3 p = transform.position;
            foreach (var d in Damageable.All)
            {
                if (d == null || d.IsDead || d.GetComponent<Locomotion>() == null) continue;
                Vector3 off = d.transform.position - p;
                off.y = 0f;
                if (off.sqrMagnitude > radius * radius) continue;
                if (d.team == 0) c0++; else c1++;
            }
            Count0 = c0;
            Count1 = c1;

            float rate = Time.deltaTime / captureTime;
            if (c0 > 0 && c1 == 0) Progress = Mathf.Min(1f, Progress + rate * (1f + 0.3f * (c0 - 1)));
            else if (c1 > 0 && c0 == 0) Progress = Mathf.Max(-1f, Progress - rate * (1f + 0.3f * (c1 - 1)));

            int owner = Owner;
            if (Progress >= 1f) owner = 0;
            else if (Progress <= -1f) owner = 1;
            else if (Owner == 0 && Progress <= 0f) owner = -1;
            else if (Owner == 1 && Progress >= 0f) owner = -1;
            if (owner != Owner)
            {
                if (Owner >= 0) LastHolder = Owner;
                Owner = owner;
                if (owner >= 0)
                {
                    Captured?.Invoke(this, owner);
                    GameAudio.Play(owner == 0 ? Sfx.ZoneCaptured : Sfx.ZoneLost, p);
                }
            }
            Refresh();
        }

        void Refresh()
        {
            UpdateSweep();
            if (ring == null || shown == Owner) return;
            shown = Owner;
            var m = Owner == 0 ? allyMat : Owner == 1 ? enemyMat : neutralMat;
            ring.sharedMaterial = m;
            if (beacon != null) beacon.sharedMaterial = m;
            if (column != null) column.sharedMaterial = Owner == 0 ? allyBeam : Owner == 1 ? enemyBeam : neutralBeam;
        }
    }

    /// <summary>Mission buildings: enemy fuel depots to destroy and your reactor to defend.</summary>
    public static partial class Structures
    {
        static Transform Part(PrimitiveType type, Transform parent, Vector3 pos, Vector3 scale, Material mat, float yaw = 0f)
        {
            var go = GameObject.CreatePrimitive(type);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = pos;
            go.transform.localRotation = Quaternion.Euler(0f, yaw, 0f);
            go.transform.localScale = scale;
            go.GetComponent<Renderer>().sharedMaterial = mat;
            return go.transform;
        }

        static Damageable Finish(GameObject go, int team, string name, float health, float size, Vector3 smokeAt, Vector3? aimAt = null)
        {
            var rb = go.AddComponent<Rigidbody>();
            rb.isKinematic = true;
            rb.mass = 50000f;
            // Auto-aim and missiles go for the centre of mass: put it on the target itself.
            rb.centerOfMass = aimAt ?? new Vector3(0f, smokeAt.y * 0.5f, 0f);
            var smoke = new GameObject("Smoke").transform;
            smoke.SetParent(go.transform, false);
            smoke.localPosition = smokeAt;
            var d = go.AddComponent<Damageable>();
            d.team = team;
            d.displayName = name;
            d.maxHealth = health;
            d.Heal(health);
            d.size = size;
            d.smokePoint = smoke;
            d.impactThreshold = 30f;
            return d;
        }

        public static Damageable FuelDepot(Vector3 pos, float yaw)
        {
            // One big fuel tank: a single, obvious target that auto-aim locks onto squarely.
            var a = GameAssets.Get();
            var go = new GameObject("Fuel Depot");
            // On the ground: layout spots carry y = 0, but the maps' terrain doesn't.
            go.transform.SetPositionAndRotation(new Vector3(pos.x, BattleGround.HeightAt(pos.x, pos.z), pos.z), Quaternion.Euler(0f, yaw, 0f));
            var t = go.transform;
            var concrete = a.floorMat != null ? a.floorMat : a.Paint(new Color(0.4f, 0.4f, 0.4f), 0f, 0.3f, false);
            var tank = a.Paint(new Color(0.62f, 0.24f, 0.12f), 0.6f, 0.45f);
            var steel = a.Paint(new Color(0.3f, 0.32f, 0.34f), 0.8f, 0.5f);
            var hazard = a.hazardMat != null ? a.hazardMat : a.Paint(UiKit.Yellow, 0.2f, 0.4f, false);

            Part(PrimitiveType.Cube, t, new Vector3(0f, 0.5f, 0f), new Vector3(16f, 1f, 16f), concrete);
            Part(PrimitiveType.Cylinder, t, new Vector3(0f, 7.5f, 0f), new Vector3(11f, 6.5f, 11f), tank);
            NoCollide(Part(PrimitiveType.Sphere, t, new Vector3(0f, 14f, 0f), new Vector3(11f, 3.2f, 11f), tank));
            NoCollide(Part(PrimitiveType.Cylinder, t, new Vector3(0f, 3.2f, 0f), new Vector3(11.3f, 0.7f, 11.3f), hazard));
            NoCollide(Part(PrimitiveType.Cylinder, t, new Vector3(0f, 9f, 0f), new Vector3(11.2f, 0.25f, 11.2f), steel));
            NoCollide(Part(PrimitiveType.Cylinder, t, new Vector3(0f, 12f, 0f), new Vector3(11.2f, 0.25f, 11.2f), steel));
            // Legs, ladder and pipework
            for (int i = 0; i < 4; i++)
            {
                Vector3 o = Quaternion.Euler(0f, 45f + i * 90f, 0f) * new Vector3(0f, 0f, 5.6f);
                NoCollide(Part(PrimitiveType.Cube, t, o + new Vector3(0f, 2f, 0f), new Vector3(0.8f, 3f, 0.8f), steel, 45f + i * 90f));
            }
            NoCollide(Part(PrimitiveType.Cube, t, new Vector3(0f, 8f, -5.8f), new Vector3(1.2f, 13f, 0.25f), steel));
            NoCollide(Part(PrimitiveType.Cylinder, t, new Vector3(4f, 1.6f, -6.5f), new Vector3(0.9f, 1.2f, 0.9f), steel));
            NoCollide(Part(PrimitiveType.Cube, t, new Vector3(4f, 2.8f, -4.5f), new Vector3(0.7f, 0.7f, 4f), steel));
            var lamp = Part(PrimitiveType.Cube, t, new Vector3(0f, 17.3f, 0f), new Vector3(0.8f, 1f, 0.8f), a.Glow(UiKit.Red, 3f));
            NoCollide(lamp);
            return Finish(go, 1, "FUEL TANK", 1400f, 2.2f, new Vector3(0f, 15f, 0f), new Vector3(0f, 7.5f, 0f));
        }

        static void NoCollide(Transform part) => Object.Destroy(part.GetComponent<Collider>());

        public static Damageable Reactor(Vector3 pos)
        {
            var a = GameAssets.Get();
            var go = new GameObject("Reactor");
            go.transform.position = new Vector3(pos.x, BattleGround.HeightAt(pos.x, pos.z), pos.z);
            var t = go.transform;
            var steel = a.Paint(new Color(0.24f, 0.27f, 0.3f), 0.85f, 0.5f);
            var plate = a.Paint(new Color(0.75f, 0.76f, 0.72f), 0.4f, 0.5f);
            var hazard = a.hazardMat != null ? a.hazardMat : a.Paint(UiKit.Yellow, 0.2f, 0.4f, false);
            var core = a.Glow(UiKit.Cyan, 2.6f);
            Part(PrimitiveType.Cylinder, t, new Vector3(0f, 1f, 0f), new Vector3(18f, 1f, 18f), steel);
            Part(PrimitiveType.Cylinder, t, new Vector3(0f, 2.2f, 0f), new Vector3(16f, 0.25f, 16f), hazard);
            var c = Part(PrimitiveType.Cylinder, t, new Vector3(0f, 8f, 0f), new Vector3(4.5f, 6f, 4.5f), core);
            c.name = "Core";
            for (int i = 0; i < 6; i++)
            {
                float ang = i * 60f;
                Vector3 o = Quaternion.Euler(0f, ang, 0f) * new Vector3(0f, 0f, 5.2f);
                Part(PrimitiveType.Cube, t, o + new Vector3(0f, 8f, 0f), new Vector3(1.6f, 12f, 1.2f), plate, ang);
            }
            Part(PrimitiveType.Cylinder, t, new Vector3(0f, 14.4f, 0f), new Vector3(12f, 0.8f, 12f), steel);
            Part(PrimitiveType.Cylinder, t, new Vector3(0f, 15.4f, 0f), new Vector3(5f, 1.2f, 5f), plate);
            return Finish(go, 0, "REACTOR", 5000f, 2.6f, new Vector3(0f, 15f, 0f));
        }
    }
}
