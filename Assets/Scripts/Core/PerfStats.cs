using Unity.Profiling;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Performance readout for testing: open the game with "?perf" in the address and the
    /// FPS line shows frame time, draw calls, triangles and garbage per frame; the same
    /// line goes to the browser console every two seconds as "[perf] ...". Without the
    /// parameter nothing runs. Garbage is measured with GC.GetTotalMemory (the profiler's
    /// "GC Allocated In Frame" counter only exists in development builds); "mem" shows the
    /// WebAssembly heap, Unity's reserved memory and the managed heap in MB; "scale" the 3D
    /// render scale when the camera has one; "pace" the FRAME RATE mode (FramePacing).
    /// "&off=shadow,ground,far,tiles,scatter,cards,water,lights,robots" also hides those parts
    /// (comma-separated), to find out which part of a map costs what on a given device.
    /// </summary>
    public class PerfStats : MonoBehaviour
    {
        public static bool On { get; private set; }
        /// <summary>The latest readout (two-second averages).</summary>
        public static string Line { get; private set; } = "";

        ProfilerRecorder draws, batches, tris, verts, reserved;
        int frames, gcRuns;
        float time, worst;
        double sumDraws, sumBatches, sumTris, sumVerts, sumGc;
        long lastHeap = -1;
        int lastGcCount = -1;

#if UNITY_WEBGL && !UNITY_EDITOR
        [System.Runtime.InteropServices.DllImport("__Internal")]
        static extern int WorHeapMB();
#else
        static int WorHeapMB() => -1;
#endif

        static string off = "";

        /// <summary>A query parameter of the page address (e.g. Param("vp") for ?vp=0), or null.</summary>
        public static string Param(string name)
        {
            string url = Application.absoluteURL;
            if (string.IsNullOrEmpty(url)) return null;
            int q = url.IndexOf('?');
            if (q < 0) return null;
            foreach (var kv in url.Substring(q + 1).Split('&', '#'))
            {
                int e = kv.IndexOf('=');
                string k = e < 0 ? kv : kv.Substring(0, e);
                if (k == name) return e < 0 ? "" : kv.Substring(e + 1);
            }
            return null;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Init()
        {
            string url = Application.absoluteURL;
            if (string.IsNullOrEmpty(url) || !url.Contains("perf")) return;
            On = true;
            int i = url.IndexOf("off=");
            if (i >= 0)
            {
                int j = i + 4, k = j;
                while (k < url.Length && url[k] != '&' && url[k] != '#') k++;
                off = url.Substring(j, k - j);
            }
            var go = new GameObject("PerfStats");
            DontDestroyOnLoad(go);
            go.AddComponent<PerfStats>();
        }

        void OnEnable()
        {
            draws = ProfilerRecorder.StartNew(ProfilerCategory.Render, "Draw Calls Count");
            batches = ProfilerRecorder.StartNew(ProfilerCategory.Render, "Batches Count");
            tris = ProfilerRecorder.StartNew(ProfilerCategory.Render, "Triangles Count");
            verts = ProfilerRecorder.StartNew(ProfilerCategory.Render, "Vertices Count");
            // Memory counters that also exist in release builds.
            reserved = ProfilerRecorder.StartNew(ProfilerCategory.Memory, "Total Reserved Memory");
        }

        void OnDisable()
        {
            draws.Dispose(); batches.Dispose(); tris.Dispose(); verts.Dispose(); reserved.Dispose();
        }

        static double Last(ProfilerRecorder r) => r.Valid ? r.LastValue : -1;

        float nextHide;

        static bool Off(string part) => off.Contains(part);

        /// <summary>Test switch: hides the map parts named in "off=".</summary>
        void Hide()
        {
            if (off.Length == 0 || Time.unscaledTime < nextHide) return;
            nextHide = Time.unscaledTime + 1f;
            void H(string name, string part)
            {
                if (!Off(part)) return;
                // Renderers only: the colliders stay, so robots still stand on the ground.
                var go = GameObject.Find(name);
                if (go != null) foreach (var r in go.GetComponentsInChildren<Renderer>()) r.enabled = false;
            }
            if (Off("ground") || Off("tiles"))
                foreach (var l in FindObjectsByType<MapLod>(FindObjectsSortMode.None)) l.enabled = false;
            H("Ground", "ground"); H("FarLand", "far"); H("MapTiles", "tiles"); H("TreeCards", "cards"); H("Water", "water");
            if (Off("scatter"))
                foreach (var sc in FindObjectsByType<MapScatter>(FindObjectsSortMode.None)) sc.enabled = false;
            if (Off("robots"))
                foreach (var d in Damageable.All)
                    if (d != null) foreach (var r in d.GetComponentsInChildren<Renderer>()) r.enabled = false;
            if (Off("shadow")) QualitySettings.shadows = ShadowQuality.Disable;
            if (Off("lights")) QualitySettings.pixelLightCount = 0;
        }

        /// <summary>WebAssembly heap / Unity reserved / managed heap, in MB.</summary>
        string Mem()
        {
            int wasm = -1;
            try { wasm = WorHeapMB(); } catch (System.Exception) { }
            double res = reserved.Valid && reserved.LastValue > 0 ? reserved.LastValue / 1048576.0 : -1;
            double managed = System.GC.GetTotalMemory(false) / 1048576.0;
            return (wasm > 0 ? wasm.ToString() : "?") + "/" + (res > 0 ? res.ToString("0") : "?") + "/" + managed.ToString("0") + " MB";
        }

        static System.Reflection.MemberInfo scaleMember;
        static bool scaleLooked;

        /// <summary>
        /// The 3D render scale, if the camera code has one: a static "RenderScale" property or
        /// field on PostFx (read by name so this file builds with or without it). "-" if none.
        /// </summary>
        static string RenderScale()
        {
            if (!scaleLooked)
            {
                scaleLooked = true;
                var t = typeof(PerfStats).Assembly.GetType("RobotArena.PostFx");
                const System.Reflection.BindingFlags f = System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static;
                if (t != null) scaleMember = (System.Reflection.MemberInfo)t.GetProperty("RenderScale", f) ?? t.GetField("RenderScale", f);
            }
            try
            {
                object v = scaleMember is System.Reflection.PropertyInfo p ? p.GetValue(null) : scaleMember is System.Reflection.FieldInfo fi ? fi.GetValue(null) : null;
                if (v is float s) return s.ToString("0.00");
            }
            catch (System.Exception) { }
            return "-";
        }

        /// <summary>A number from the page address (e.g. ParamFloat("scale", 1f) for "&scale=0.7"), or the fallback.</summary>
        public static float ParamFloat(string name, float fallback)
        {
            var v = Param(name);
            return v != null && float.TryParse(v, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float f) ? f : fallback;
        }

        void Update()
        {
            Hide();
            float dt = Time.unscaledDeltaTime;
            frames++;
            time += dt;
            worst = Mathf.Max(worst, dt);
            sumDraws += Last(draws); sumBatches += Last(batches); sumTris += Last(tris); sumVerts += Last(verts);
            // Garbage made this frame: growth of the managed heap since the last frame (a drop
            // means a collection ran; that frame's new garbage is unknown and counted as 0).
            long heap = System.GC.GetTotalMemory(false);
            if (lastHeap >= 0 && heap > lastHeap) sumGc += heap - lastHeap;
            lastHeap = heap;
            int gcCount = System.GC.CollectionCount(0);
            if (lastGcCount >= 0 && gcCount > lastGcCount) gcRuns += gcCount - lastGcCount;
            lastGcCount = gcCount;
            if (time < 2f) return;
            string Avg(double sum, double div, string unit) => sum < 0 ? "?" : (sum / frames / div).ToString("0.#") + unit;
            Line = (frames / time).ToString("0.0") + " FPS  " + (time / frames * 1000f).ToString("0") + " ms (worst " + (worst * 1000f).ToString("0") + ")  "
                 + "draws " + Avg(sumDraws, 1, "") + "  batches " + Avg(sumBatches, 1, "") + "  tris " + Avg(sumTris, 1000, "k")
                 + "  verts " + Avg(sumVerts, 1000, "k") + "  gc " + Avg(sumGc, 1024, " KB") + (gcRuns > 0 ? " (" + gcRuns + " runs)" : "")
                 + "  mem " + Mem() + "  scale " + RenderScale() + "  pace " + FramePacing.Describe();
            string map = "";
            var sc = FindFirstObjectByType<MapScatter>();
            if (sc != null) map += "  scatter shadow/plain/far " + MapScatter.StatShadowInst + "/" + MapScatter.StatPlainInst + "/" + MapScatter.StatFarInst + " = " + (MapScatter.StatTris / 1000) + "k tris";
            var lod = FindFirstObjectByType<MapLod>();
            if (lod != null) map += "  lod levels " + lod.LevelCounts();
            int saved = 0, robots = 0;
            foreach (var rb in FindObjectsByType<RobotBatcher>(FindObjectsSortMode.None)) { saved += rb.Saved; robots++; }
            map += "  robot draws saved " + saved + " over " + robots + " robots, one-paint saved " + RobotPaint.Saved;
            int lights = 0;
            foreach (var l in FindObjectsByType<Light>(FindObjectsSortMode.None)) if (l.enabled && l.type != LightType.Directional) lights++;
            var me = MatchManager.Instance != null ? MatchManager.Instance.Player : null;
            if (me != null) map += "  player at " + me.transform.position.ToString("F0") + " trees down " + MapScatter.StatFallen + " climb-outs " + Unstuck.Count;
            map += "  point lights " + lights + "  renderers " + FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None).Length;
            Debug.Log("[perf] " + Line + map + "  quality " + QualitySettings.GetQualityLevel() + " shadows " + QualitySettings.shadows + "/" + QualitySettings.shadowCascades + "/" + QualitySettings.shadowDistance + " lights " + QualitySettings.pixelLightCount + " phone " + Performance.IsPhone + " " + Screen.width + "x" + Screen.height);
            frames = 0; time = 0f; worst = 0f;
            sumDraws = sumBatches = sumTris = sumVerts = sumGc = 0;
            gcRuns = 0;
        }
    }
}
