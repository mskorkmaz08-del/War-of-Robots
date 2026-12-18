using UnityEngine;
using UnityEngine.SceneManagement;

namespace RobotArena
{
    /// <summary>
    /// The air of the new maps: height fog with a glow towards the sun, shared by every map,
    /// robot and particle shader (Resources/Shaders/Atmos.cginc), and a sky that melts into the
    /// same haze at the horizon (RobotArena/Sky). Like the approved Blender renders, the haze
    /// is thick low down (the pit, the valley, the flooded streets) and thin higher up, so the
    /// far mountain tops keep their shape instead of turning into flat white cut-outs, and the
    /// land no longer meets the sky in a hard band.
    /// Frontier.Haze calls Apply per map. Off (Unity's own linear fog, the old look) with ?atm=0,
    /// on Low quality, and in the menu. Also sets the robot paint-wear switch (?wear=0).
    /// </summary>
    public static class Atmos
    {
        static readonly int IdOn = Shader.PropertyToID("_AtmOn");
        static readonly int IdFog = Shader.PropertyToID("_AtmFog");
        static readonly int IdSun = Shader.PropertyToID("_AtmSun");
        static readonly int IdParams = Shader.PropertyToID("_AtmParams");
        static readonly int IdSunDir = Shader.PropertyToID("_AtmSunDir");
        static readonly int IdExtra = Shader.PropertyToID("_AtmExtra");
        static readonly int IdWearOff = Shader.PropertyToID("_RobotWearOff");
        static readonly int IdRimOff = Shader.PropertyToID("_RobotRimOff");

        /// <summary>True while the height fog is on (the map's sky then uses RobotArena/Sky).</summary>
        public static bool On { get; private set; }

        static bool Low => GameSettings.GraphicsQuality == GameSettings.Quality.Low;

        /// <summary>Height fog wanted: not with ?atm=0, not on Low quality.</summary>
        public static bool Wanted => PerfStats.Param("atm") != "0" && !Low;

        struct Profile
        {
            public float height;    // metres over which the haze thins to a third
            public float depth;     // optical depth at the old fog end, seen from 15 m over the ground
            public float glow;      // 0..1: how much the haze turns to the sun's colour looking into it
            public float power;     // how tight the glow is around the sun
            public float band;      // sky: height of the haze band over the horizon (sine of elevation)
            public float veil;      // sky: haze over the whole sky
            public float max;       // most haze anything gets
            public Profile(float height, float depth, float glow, float power, float band, float veil, float max)
            {
                this.height = height; this.depth = depth; this.glow = glow; this.power = power;
                this.band = band; this.veil = veil; this.max = max;
            }
        }

        // Read off the Blender scenes' volumes (render_*.py): dust heavy in the pit and thinning
        // over ~60 m with a strong forward glow (anisotropy 0.55); thick low fog over the flood
        // water under an overcast sky (almost no glow); valley mist with a thin far haze; light
        // sea haze over the harbour.
        static Profile For(MapId map)
        {
            switch (map)
            {
                case MapId.Mine: return new Profile(70f, 1.7f, 0.7f, 6f, 0.10f, 0.10f, 0.97f);
                case MapId.Flood: return new Profile(45f, 2.0f, 0.15f, 3f, 0.16f, 0.18f, 0.97f);
                case MapId.Valley: return new Profile(60f, 1.6f, 0.5f, 8f, 0.10f, 0.08f, 0.95f);
                case MapId.Coast: return new Profile(150f, 1.6f, 0.6f, 6f, 0.08f, 0.08f, 0.95f);
                default: return new Profile(100f, 1.7f, 0.5f, 6f, 0.10f, 0.10f, 0.96f);
            }
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Init()
        {
            Off();
            SetRobotSwitches();
            // Shader globals outlive a scene reload (back to the menu): start clean each time.
            SceneManager.sceneLoaded += (s, m) => Off();
        }

        /// <summary>Back to Unity's linear fog (the menu, ?atm=0, Low quality).</summary>
        public static void Off()
        {
            On = false;
            Shader.SetGlobalFloat(IdOn, 0f);
        }

        /// <summary>
        /// Paint wear, specular occlusion and rim on the robots (RobotLook.cginc): off with ?wear=0
        /// and on Low quality (the old, cheaper sums).
        /// </summary>
        static void SetRobotSwitches()
        {
            float off = PerfStats.Param("wear") == "0" || Low ? 1f : 0f;
            Shader.SetGlobalFloat(IdWearOff, off);
            Shader.SetGlobalFloat(IdRimOff, off);
        }

        /// <summary>
        /// Sets the map's haze from the fog colour and the distances its linear fog used
        /// (start: clear air up to here; end: about 80 % haze at eye height). Call after the sun is set.
        /// </summary>
        public static void Apply(MapId map, Color fog, float start, float end)
        {
            SetRobotSwitches();
            if (!Wanted) { Off(); return; }
            var p = For(map);
            float k = 1f / Mathf.Max(p.height, 1f);
            float baseY = GroundHeight();
            // Density at the ground such that a camera 15 m up sees the old fog's end at the profile's depth.
            float atEye = p.depth / Mathf.Max(end - start, 50f);
            float atBase = atEye * Mathf.Exp(k * 15f);

            var sun = RenderSettings.sun;
            Vector3 toSun = sun != null ? -sun.transform.forward : Vector3.up;
            Color sunCol = sun != null ? sun.color : Color.white;
            float lift = Mathf.Max(fog.maxColorComponent * 1.25f, 0.85f);
            Color glow = Color.Lerp(fog, new Color(sunCol.r * lift, sunCol.g * lift, sunCol.b * lift), p.glow);
            glow = new Color(Mathf.Min(glow.r, 1f), Mathf.Min(glow.g, 1f), Mathf.Min(glow.b, 1f), 1f);

            Shader.SetGlobalVector(IdFog, new Vector4(fog.r, fog.g, fog.b, 1f));
            Shader.SetGlobalVector(IdSun, new Vector4(glow.r, glow.g, glow.b, 1f));
            Shader.SetGlobalVector(IdParams, new Vector4(atBase, k, baseY, start));
            Shader.SetGlobalVector(IdSunDir, new Vector4(toSun.x, toSun.y, toSun.z, p.power));
            Shader.SetGlobalVector(IdExtra, new Vector4(p.max, p.band, p.veil, 0f));
            Shader.SetGlobalFloat(IdOn, 1f);
            On = true;
            Debug.Log($"[Atmos] {map}: base {baseY:0.0} m, density {atBase:0.00000}/m, height {p.height} m");
        }

        /// <summary>The sky shader that fades into the haze, or null when the haze is off or it is missing.</summary>
        public static Shader SkyShader()
        {
            if (!On) return null;
            var s = Shader.Find("RobotArena/Sky");
            return s != null && s.isSupported ? s : null;
        }

        /// <summary>Typical ground height of the map: the median of a 3 x 3 grid of rays down.</summary>
        static float GroundHeight()
        {
            Physics.SyncTransforms();
            var ys = new float[9];
            int n = 0;
            float r = Frontier.Half * 0.5f;
            for (int i = -1; i <= 1; i++)
            for (int j = -1; j <= 1; j++)
            {
                var from = new Vector3(i * r, 3000f, j * r);
                if (Physics.Raycast(from, Vector3.down, out RaycastHit hit, 6000f, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore))
                    ys[n++] = hit.point.y;
            }
            if (n == 0) return 0f;
            System.Array.Sort(ys, 0, n);
            return ys[n / 2];
        }
    }
}
