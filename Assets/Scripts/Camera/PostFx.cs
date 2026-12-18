using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// The camera's screen pass: bloom, the AgX tone curve, colour grading, vignette,
    /// edge smoothing and sharpening, all folded into one final full-screen pass.
    ///
    /// Medium/High: the 3D scene renders into its own texture (high dynamic range
    /// R11G11B10 where the device can, the same 32 bits a pixel as before) at a render
    /// scale, then one pass upscales it to the screen, smooths edges, sharpens, adds
    /// bloom (High), maps the light through Blender's AgX curve (the approved renders'
    /// look) and grades. The HUD draws afterwards at full resolution.
    /// On phones the render scale follows the frame time between 0.7 and 1.0 (not while
    /// the frame rate is held at 30). The scene texture stays at full size; a lower scale
    /// renders into its lower-left part (camera viewport), so a step never re-allocates it.
    /// Low: nothing at all (the camera draws straight to the screen).
    ///
    /// Testing switches (page address): ?tm=0 old look (no AgX, no HDR), ?exp=-0.5
    /// exposure in stops, ?lut=base / ?lut=punchy, ?scale=0.8 fixed render scale, ?dres=0/1
    /// dynamic resolution off/on, ?aa=0 no edge smoothing, ?sharp=0.3 sharpen
    /// strength, ?dith=0 no banding dither in the HDR scene buffer, ?rs=0 the previous
    /// full-resolution pipeline exactly as before.
    /// </summary>
    [RequireComponent(typeof(Camera))]
    public class PostFx : MonoBehaviour
    {
        public Material material;

        [Header("Bloom")]
        public float threshold = 0.9f;
        public float intensity = 0.55f;
        public int iterations = 4;

        [Header("Grading")]
        public float contrast = 1.08f;
        public float saturation = 1.04f;
        public Color tint = new Color(1.02f, 1f, 0.97f);
        public float vignette = 1.0f;

        // With the AgX curve on, it supplies the contrast: the old LDR boosts go back to neutral
        // and bloom only catches what is really bright (fire, lamps, sun glints).
        const float ToneContrast = 1.0f, ToneSaturation = 1.0f, ToneThreshold = 1.3f;

        /// <summary>Exposure of the map being played, in stops (set by Frontier after a map build).</summary>
        public static float MapExposure;
        /// <summary>Tone curve of the map being played: "mhc" (AgX Medium High Contrast, the approved renders' look), "base" or "punchy".</summary>
        public static string MapLut = "mhc";
        /// <summary>The 3D render scale in use (1 = the page's full pixel ratio).</summary>
        public static float CurrentScale = 1f;

        public static void SetMapLook(float exposure, string lut = "mhc")
        {
            MapExposure = exposure;
            MapLut = string.IsNullOrEmpty(lut) ? "mhc" : lut;
        }

        static readonly int ThresholdId = Shader.PropertyToID("_Threshold");
        static readonly int KneeId = Shader.PropertyToID("_Knee");
        static readonly int IntensityId = Shader.PropertyToID("_Intensity");
        static readonly int ContrastId = Shader.PropertyToID("_Contrast");
        static readonly int SaturationId = Shader.PropertyToID("_Saturation");
        static readonly int VignetteId = Shader.PropertyToID("_Vignette");
        static readonly int TintId = Shader.PropertyToID("_Tint");
        static readonly int BloomTexId = Shader.PropertyToID("_BloomTex");
        static readonly int LutTexId = Shader.PropertyToID("_LutTex");
        static readonly int LutParamsId = Shader.PropertyToID("_LutParams");
        static readonly int ToneId = Shader.PropertyToID("_Tone");
        static readonly int FilterId = Shader.PropertyToID("_Filter");
        static readonly int OutId = Shader.PropertyToID("_Out");
        static readonly int SrcRectId = Shader.PropertyToID("_SrcRect");
        static readonly int SceneDitherId = Shader.PropertyToID("_SceneDither");
        static readonly Rect FullRect = new Rect(0f, 0f, 1f, 1f);

        const int LutSize = 32;
        // The LUT's input range, as baked by Tools/post/bake_agx_lut.py: 10 stops under to 6.5 over mid grey.
        const float LutLo = -10f, LutHi = 6.5f;

        readonly RenderTexture[] chain = new RenderTexture[8];
        bool supported;
        Camera cam;
        Camera presenter;
        RenderTexture sceneRt;
        bool renderedToRt;
        // The part of sceneRt this frame rendered to: uv scale (xy) and the last texel centre (zw).
        Vector4 srcRect = new Vector4(1f, 1f, 1f, 1f);
        int srcW, srcH;

        // Switches and device abilities, read once.
        bool legacy, toneSwitch = true, aaSwitch = true, hdrOk, ditherSwitch = true;
        float forcedScale = -1f, forcedExposure = float.NaN, forcedSharpen = -1f;
        int dynSwitch = -1; // -1 auto (phones), 0 off, 1 on
        string forcedLut;

        Texture2D lut;
        string lutName;
        string lutFailed;

        void Awake()
        {
            cam = GetComponent<Camera>();
            supported = material != null && material.shader != null && material.shader.isSupported;
            if (!supported) { enabled = false; return; }
            MapExposure = 0f;
            MapLut = "mhc";
            CurrentScale = 1f;

            legacy = PerfStats.Param("rs") == "0";
            toneSwitch = PerfStats.Param("tm") != "0";
            aaSwitch = PerfStats.Param("aa") != "0";
            ditherSwitch = PerfStats.Param("dith") != "0";
            forcedScale = ParamFloat("scale", -1f);
            if (forcedScale > 0f) forcedScale = Mathf.Clamp(forcedScale, 0.3f, 1f);
            forcedExposure = ParamFloat("exp", float.NaN);
            forcedSharpen = ParamFloat("sharp", -1f);
            var d = PerfStats.Param("dres");
            dynSwitch = d == "0" ? 0 : d == "1" ? 1 : -1;
            forcedLut = PerfStats.Param("lut");

            hdrOk = SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.RGB111110Float)
                && SystemInfo.SupportsBlendingOnRenderTextureFormat(RenderTextureFormat.RGB111110Float);

            if (legacy)
            {
                // The previous pipeline, exactly: full resolution, LDR, OnRenderImage.
                gameObject.AddComponent<PostFxImage>().owner = this;
                return;
            }

            // A camera that draws nothing, after the main one: it puts the scene texture on the
            // screen. Blitting to the screen from the camera that just switched targets is unreliable.
            var go = new GameObject("PostFxPresent");
            go.transform.SetParent(transform, false);
            presenter = go.AddComponent<Camera>();
            presenter.cullingMask = 0;
            presenter.clearFlags = CameraClearFlags.Nothing;
            presenter.depth = cam.depth + 50f;
            presenter.allowHDR = false;
            presenter.allowMSAA = false;
            presenter.useOcclusionCulling = false;
            presenter.renderingPath = RenderingPath.Forward;
            presenter.nearClipPlane = 0.3f;
            presenter.farClipPlane = 1f;
            go.AddComponent<PostFxPresent>().owner = this;
            presenter.enabled = false;
        }

        static float ParamFloat(string name, float fallback)
        {
            var s = PerfStats.Param(name);
            float v;
            if (!string.IsNullOrEmpty(s) && float.TryParse(s, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out v)) return v;
            return fallback;
        }

        bool Active => supported && !legacy && GameSettings.GraphicsQuality != GameSettings.Quality.Low;
        bool Tonemap => toneSwitch && hdrOk && Lut() != null;

        void Update()
        {
            // A main-camera render aborted after OnPreCull would leave the camera on the scene
            // texture (and its viewport) for scripts outside rendering: put it back.
            if (cam != null && sceneRt != null && cam.targetTexture == sceneRt) { cam.targetTexture = null; cam.rect = FullRect; }
            if (presenter == null) return;
            bool on = Active;
            if (presenter.enabled != on) presenter.enabled = on;
            if (on) SteerScale();
            else if (sceneRt != null) { sceneRt.Release(); Destroy(sceneRt); sceneRt = null; }
        }

        void OnDestroy()
        {
            if (sceneRt != null) { sceneRt.Release(); Destroy(sceneRt); sceneRt = null; }
            if (lut != null) Destroy(lut);
        }

        // ---------------------------------------------------------------- scene texture

        void OnPreCull()
        {
            renderedToRt = false;
            if (!Active || presenter == null || !presenter.enabled) { Shader.SetGlobalFloat(SceneDitherId, 0f); return; }
            // The texture is allocated at full size; the render scale only shrinks the viewport.
            int w = Mathf.Max(16, UnityEngine.Screen.width);
            int h = Mathf.Max(16, UnityEngine.Screen.height);
            srcW = Mathf.Clamp(Mathf.RoundToInt(w * CurrentScale), 16, w);
            srcH = Mathf.Clamp(Mathf.RoundToInt(h * CurrentScale), 16, h);
            bool hdr = Tonemap;
            var fmt = hdr ? RenderTextureFormat.RGB111110Float : RenderTextureFormat.ARGB32;
            Shader.SetGlobalFloat(SceneDitherId, hdr && ditherSwitch ? 1f : 0f);
            if (sceneRt == null || sceneRt.width != w || sceneRt.height != h || sceneRt.format != fmt)
            {
                if (sceneRt != null) { sceneRt.Release(); Destroy(sceneRt); }
                sceneRt = new RenderTexture(w, h, 24, fmt) { name = "SceneColor", useMipMap = false, antiAliasing = 1 };
                sceneRt.filterMode = FilterMode.Bilinear;
                sceneRt.wrapMode = TextureWrapMode.Clamp;
                sceneRt.Create();
            }
            cam.targetTexture = sceneRt;
            float sx = (float)srcW / w, sy = (float)srcH / h;
            cam.rect = srcW < w || srcH < h ? new Rect(0f, 0f, sx, sy) : FullRect;
            srcRect = new Vector4(sx, sy, sx - 0.5f / w, sy - 0.5f / h);
            renderedToRt = true;
        }

        void OnPostRender()
        {
            // Scripts outside rendering (aiming rays, HUD markers) keep seeing the screen.
            if (renderedToRt) { cam.targetTexture = null; cam.rect = FullRect; }
        }

        /// <summary>Called by the presenter camera: the one final pass onto the screen.</summary>
        internal void Present()
        {
            if (!renderedToRt || sceneRt == null) return;
            renderedToRt = false;
            var q = GameSettings.GraphicsQuality;
            bool tone = Tonemap && sceneRt.format == RenderTextureFormat.RGB111110Float;
            SetCommon(tone, CurrentScale, aaSwitch, UnityEngine.Screen.width, UnityEngine.Screen.height, srcRect);
            if (q == GameSettings.Quality.High)
                Composite(sceneRt, null, tone);
            else
                Graphics.Blit(sceneRt, (RenderTexture)null, material, 4);
        }

        /// <summary>The ?rs=0 path: exactly the previous OnRenderImage pipeline.</summary>
        internal void RenderImage(RenderTexture src, RenderTexture dst)
        {
            var q = GameSettings.GraphicsQuality;
            if (!supported || q == GameSettings.Quality.Low)
            {
                Graphics.Blit(src, dst);
                return;
            }
            SetCommon(false, 1f, false, src.width, src.height, new Vector4(1f, 1f, 1f, 1f));
            if (q == GameSettings.Quality.Medium)
            {
                Graphics.Blit(src, dst, material, 4);
                return;
            }
            Composite(src, dst, false);
        }

        void SetCommon(bool tone, float scale, bool aa, int outW, int outH, Vector4 src)
        {
            material.SetVector(SrcRectId, src);
            material.SetFloat(ContrastId, tone ? ToneContrast : contrast);
            material.SetFloat(SaturationId, tone ? ToneSaturation : saturation);
            material.SetFloat(VignetteId, vignette);
            material.SetColor(TintId, tint);

            if (tone)
            {
                float ev = float.IsNaN(forcedExposure) ? MapExposure : forcedExposure;
                // Shader: u = saturate(log2(c) * x + y) with linear = c^2.2 * 2^ev, u = (log2(linear/0.18) - lo) / (hi - lo).
                float span = LutHi - LutLo;
                float offset = (ev - Mathf.Log(0.18f, 2f) - LutLo) / span;
                material.SetVector(ToneId, new Vector4(1f, 2.2f / span, offset, 1f / 255f));
                material.SetTexture(LutTexId, lut);
                material.SetVector(LutParamsId, new Vector4(1f / (LutSize * LutSize), 1f / LutSize, LutSize - 1, 0f));
            }
            else material.SetVector(ToneId, Vector4.zero);

            // Sharpening makes up for the softer upscale: stronger the lower the render scale.
            float sharp = forcedSharpen >= 0f ? forcedSharpen : (legacy ? 0f : 0.12f + Mathf.Clamp01((1f - scale) / 0.3f) * 0.2f);
            material.SetVector(FilterId, new Vector4(sharp, aa ? 1f : 0f, 0.05f, 0f));
            material.SetVector(OutId, new Vector4(outW, outH, 0f, 0f));
        }

        void Composite(RenderTexture src, RenderTexture dst, bool hdr)
        {
            float thr = hdr ? ToneThreshold : threshold;
            material.SetFloat(ThresholdId, thr);
            material.SetFloat(KneeId, thr < 1f ? 1f - thr : 0.5f * thr);
            material.SetFloat(IntensityId, intensity);

            var fmt = src.format;
            // The bloom chain follows the rendered part of the scene texture (the prefilter
            // reads only that part and stretches it over the chain).
            bool part = src == sceneRt;
            int w = (part ? srcW : src.width) / 2, h = (part ? srcH : src.height) / 2;
            int count = 0;
            var current = RenderTexture.GetTemporary(w, h, 0, fmt);
            chain[count++] = current;
            Graphics.Blit(src, current, material, 0);
            for (int i = 1; i < iterations; i++)
            {
                w /= 2; h /= 2;
                if (w < 8 || h < 8) break;
                var next = RenderTexture.GetTemporary(w, h, 0, fmt);
                chain[count++] = next;
                Graphics.Blit(current, next, material, 1);
                current = next;
            }
            for (int i = count - 2; i >= 0; i--)
            {
                Graphics.Blit(current, chain[i], material, 2);
                current = chain[i];
            }

            material.SetTexture(BloomTexId, current);
            Graphics.Blit(src, dst, material, 3);

            for (int i = 0; i < count; i++)
            {
                RenderTexture.ReleaseTemporary(chain[i]);
                chain[i] = null;
            }
        }

        // ---------------------------------------------------------------- AgX lookup table

        /// <summary>The 32x32x32 AgX table (Resources/Post/agx_*.bytes, 128 KB, baked by Tools/post/bake_agx_lut.py), or null.</summary>
        Texture2D Lut()
        {
            string want = forcedLut ?? MapLut;
            if (want != "punchy" && want != "base") want = "mhc";
            if (lut != null && lutName == want) return lut;
            // A missing or broken table is looked for once, not twice a frame.
            if (lutFailed == want) return lut;
            var asset = Resources.Load<TextAsset>("Post/agx_" + want);
            if (asset == null || asset.bytes.Length != LutSize * LutSize * LutSize * 4)
            {
                if (asset != null) Resources.UnloadAsset(asset);
                lutFailed = want;
                return lut;
            }
            if (lut == null)
            {
                lut = new Texture2D(LutSize * LutSize, LutSize, TextureFormat.RGBA32, false, true)
                {
                    name = "AgxLut",
                    filterMode = FilterMode.Bilinear,
                    wrapMode = TextureWrapMode.Clamp,
                    anisoLevel = 0
                };
            }
            lut.LoadRawTextureData(asset.bytes);
            lut.Apply(false, false);
            lutName = want;
            Resources.UnloadAsset(asset);
            return lut;
        }

        // ---------------------------------------------------------------- dynamic resolution

        const float MinScale = 0.85f, MaxScale = 1f;
        float winTime;
        int winFrames;
        float lastMs = -1f;
        int stepState; // 0 steady, -1 just lowered, +1 just raised
        float lowerBlockedUntil, raiseBlockedUntil;
        int fastWindows;
        int failedLowers;

        void SteerScale()
        {
            if (forcedScale > 0f) { CurrentScale = forcedScale; return; }
            bool dyn = dynSwitch == 1 || (dynSwitch == -1 && Performance.IsPhone);
            if (!dyn) { CurrentScale = MaxScale; return; }
            // Held at 30 fps the frame time is the cap, not the pixels: steering would only
            // see 33 ms and pump the scale. The GPU has headroom then, so full scale.
            if (FramePacing.Steady)
            {
                winTime = 0f; winFrames = 0; stepState = 0; fastWindows = 0;
                CurrentScale = MaxScale;
                return;
            }

            float dt = Time.unscaledDeltaTime;
            // Loading hitches and pauses say nothing about the GPU.
            if (dt > 0.1f || dt <= 0f) return;
            winTime += dt;
            winFrames++;
            if (winTime < 1f) return;
            float ms = winTime * 1000f / winFrames;
            winTime = 0f;
            winFrames = 0;
            float now = Time.unscaledTime;

            if (stepState == -1)
            {
                // Lowering didn't help: the frame is held up by the CPU (draw calls), not by pixels.
                if (ms > lastMs * 0.96f)
                {
                    // Each failed try waits twice as long as the last (20 s, 40 s, 80 s ... 640 s).
                    CurrentScale = Mathf.Min(MaxScale, CurrentScale + 0.05f);
                    lowerBlockedUntil = now + 20f * (1 << Mathf.Min(failedLowers, 5));
                    failedLowers++;
                }
                else failedLowers = 0;
                stepState = 0;
            }
            else if (stepState == 1)
            {
                // Raising cost frames: go back and stay there for a while.
                if (ms > 18.5f)
                {
                    CurrentScale = Mathf.Max(MinScale, CurrentScale - 0.05f);
                    raiseBlockedUntil = now + 30f;
                }
                stepState = 0;
            }
            else if (ms > 20f && CurrentScale > MinScale + 0.001f && now >= lowerBlockedUntil)
            {
                CurrentScale = Mathf.Max(MinScale, CurrentScale - 0.05f);
                stepState = -1;
                fastWindows = 0;
            }
            else if (ms < 17.5f && CurrentScale < MaxScale - 0.001f && now >= raiseBlockedUntil)
            {
                if (++fastWindows >= 3)
                {
                    CurrentScale = Mathf.Min(MaxScale, CurrentScale + 0.05f);
                    stepState = 1;
                    fastWindows = 0;
                }
            }
            else fastWindows = 0;
            lastMs = ms;
        }
    }
}
