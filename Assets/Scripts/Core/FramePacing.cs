using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Frame pacing (GRAPHICS > FRAME RATE): AUTO, 60 MAX or STEADY 30.
    /// A phone that can't hold 60 swaps between 16 ms and 33 ms frames, which reads as
    /// judder, and runs its GPU flat out until it heats up and slows down mid-match.
    /// STEADY 30 shows every frame for exactly two screen refreshes instead (on the web
    /// vSyncCount = 2: the browser's own frame callback, every second one; Unity's docs
    /// recommend vSyncCount over targetFrameRate there because the timer version stutters).
    /// AUTO (the default) stays at 60, and on phones switches to steady 30 for the rest of a
    /// battle when 10 seconds of fighting average under 45 fps. Leaving the battle resets it.
    /// Test switch: "?fps=30", "?fps=60" or "?fps=auto" overrides the setting.
    /// </summary>
    public class FramePacing : MonoBehaviour
    {
        const float AutoBelowFps = 45f, Window = 10f, SettleTime = 8f;

        /// <summary>True while frames are held to 30 per second.</summary>
        public static bool Steady { get; private set; }
        /// <summary>True when AUTO switched to 30 in this battle.</summary>
        public static bool AutoSteady { get; private set; }

        static FramePacing instance;
        static bool urlRead;
        static string urlMode;

        float battleTime, winTime;
        int winFrames;
        bool winBad;

        public static GameSettings.FrameRate Mode
        {
            get
            {
                if (!urlRead)
                {
                    urlRead = true;
                    urlMode = PerfStats.Param("fps");
                }
                if (urlMode == "30") return GameSettings.FrameRate.Steady30;
                if (urlMode == "60") return GameSettings.FrameRate.Max;
                if (urlMode == "auto") return GameSettings.FrameRate.Auto;
                return GameSettings.FrameMode;
            }
        }

        /// <summary>Short state for the ?perf readout.</summary>
        public static string Describe() => Mode + (Steady ? " (30)" : " (max)") + (AutoSteady ? " auto-dropped" : "");

        /// <summary>Pushes the current mode into the engine (called from settings and Performance.Apply).</summary>
        public static void Apply()
        {
            if (instance == null && Application.isPlaying)
            {
                var go = new GameObject("FramePacing");
                DontDestroyOnLoad(go);
                instance = go.AddComponent<FramePacing>();
            }
            var mode = Mode;
            if (mode != GameSettings.FrameRate.Auto) AutoSteady = false;
            Steady = mode == GameSettings.FrameRate.Steady30 || AutoSteady;
#if UNITY_WEBGL && !UNITY_EDITOR
            // The browser paces frames; a frame-rate cap would switch Unity to timers.
            Application.targetFrameRate = -1;
            QualitySettings.vSyncCount = Steady ? 2 : 0;
#else
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = Steady ? 30 : 60;
#endif
        }

        void Update()
        {
            var mm = MatchManager.Instance;
            bool fighting = mm != null && mm.Current == MatchManager.State.Fighting;
            if (!fighting)
            {
                battleTime = 0f;
                ResetWindow();
                if (AutoSteady) { AutoSteady = false; Apply(); }
                return;
            }
            if (AutoSteady || Mode != GameSettings.FrameRate.Auto || !Performance.IsPhone) return;

            float dt = Time.unscaledDeltaTime;
            battleTime += dt;
            // The first seconds after deploying carry loading hitches; skip them.
            if (battleTime < SettleTime) return;
            winTime += dt;
            winFrames++;
            // A frame this long is a hitch or a paused tab, not the phone's pace.
            if (dt > 0.5f) winBad = true;
            if (winTime < Window) return;
            float fps = winFrames / winTime;
            bool bad = winBad;
            ResetWindow();
            if (bad || fps >= AutoBelowFps) return;
            AutoSteady = true;
            Apply();
            Debug.Log("[FramePacing] " + fps.ToString("0.0") + " fps over " + Window + " s: steady 30 for this battle");
        }

        void ResetWindow()
        {
            winTime = 0f;
            winFrames = 0;
            winBad = false;
        }
    }
}
