using Unity.Profiling;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Performance readout for testing: open the game with "?perf" in the address and the
    /// FPS line shows frame time, draw calls, triangles and garbage per frame; the same
    /// line goes to the browser console every two seconds as "[perf] ...". Without the
    /// parameter nothing runs.
    /// "&off=shadow,ground,far,tiles,scatter,cards,water,lights,robots" also hides those parts
    /// (comma-separated), to find out which part of a map costs what on a given device.
    /// </summary>
    public class PerfStats : MonoBehaviour
    {
        public static bool On { get; private set; }
        /// <summary>The latest readout (two-second averages).</summary>
        public static string Line { get; private set; } = "";

        ProfilerRecorder draws, batches, tris, verts, gc;
        int frames;
        float time, worst;
        double sumDraws, sumBatches, sumTris, sumVerts, sumGc;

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
            gc = ProfilerRecorder.StartNew(ProfilerCategory.Memory, "GC Allocated In Frame");
        }

        void OnDisable()
        {
            draws.Dispose(); batches.Dispose(); tris.Dispose(); verts.Dispose(); gc.Dispose();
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

        void Update()
        {
            Hide();
            float dt = Time.unscaledDeltaTime;
            frames++;
            time += dt;
            worst = Mathf.Max(worst, dt);
            sumDraws += Last(draws); sumBatches += Last(batches); sumTris += Last(tris); sumVerts += Last(verts); sumGc += Last(gc);
            if (time < 2f) return;
            string Avg(double sum, double div, string unit) => sum < 0 ? "?" : (sum / frames / div).ToString("0.#") + unit;
            Line = (frames / time).ToString("0.0") + " FPS  " + (time / frames * 1000f).ToString("0") + " ms (worst " + (worst * 1000f).ToString("0") + ")  "
                 + "draws " + Avg(sumDraws, 1, "") + "  batches " + Avg(sumBatches, 1, "") + "  tris " + Avg(sumTris, 1000, "k")
                 + "  verts " + Avg(sumVerts, 1000, "k") + "  gc " + Avg(sumGc, 1024, " KB");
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
        }
    }
}
