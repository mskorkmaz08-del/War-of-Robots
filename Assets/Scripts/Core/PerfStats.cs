using Unity.Profiling;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Performance readout for testing: open the game with "?perf" in the address and the
    /// FPS line shows frame time, draw calls, triangles and garbage per frame; the same
    /// line goes to the browser console every two seconds as "[perf] ...". Without the
    /// parameter nothing runs.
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

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Init()
        {
            string url = Application.absoluteURL;
            if (string.IsNullOrEmpty(url) || !url.Contains("perf")) return;
            On = true;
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

        void Update()
        {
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
            Debug.Log("[perf] " + Line);
            frames = 0; time = 0f; worst = 0f;
            sumDraws = sumBatches = sumTris = sumVerts = sumGc = 0;
        }
    }
}
