using UnityEngine;

namespace RobotArena
{
    /// <summary>Player settings, saved on the device (PlayerPrefs works in the browser too).</summary>
    public static class GameSettings
    {
        public enum Quality { Low, Medium, High }
        /// <summary>Frame pacing, see FramePacing.</summary>
        public enum FrameRate { Auto, Max, Steady30 }

        static bool loaded;
        static float volume = 0.9f;
        static float musicVolume = 0.6f;
        static float effectsVolume = 1f;
        static float lookSensitivity = 1f;
        static bool cameraShake = true;
        static Quality quality = Quality.Medium;
        static FrameRate frameRate = FrameRate.Auto;
        static bool showFps;
        static float cameraZoom = 1f;
        static float cameraHeight = 1f;
        static float zoomSensitivity = 0.5f, buttonSize = 1f, buttonOpacity = 0.85f;
        static bool fixedStick, secondFire = true, leftHanded, invertY;
        /// <summary>Stick and buttons the player can move: the five TouchControls.Act values, then the stick.</summary>
        public const int LayoutItems = 6;
        static readonly Vector2[] layout = new Vector2[LayoutItems];

        public static event System.Action Changed;

        public static float Volume { get { Load(); return volume; } set { Load(); volume = Mathf.Clamp01(value); Set(); } }
        public static float MusicVolume { get { Load(); return musicVolume; } set { Load(); musicVolume = Mathf.Clamp01(value); Set(); } }
        public static float LookSensitivity { get { Load(); return lookSensitivity; } set { Load(); lookSensitivity = Mathf.Clamp(value, 0.2f, 3f); Set(); } }
        public static bool CameraShake { get { Load(); return cameraShake; } set { Load(); cameraShake = value; Set(); } }
        /// <summary>Sound effects level (under the master Volume), separate from music.</summary>
        public static float EffectsVolume { get { Load(); return effectsVolume; } set { Load(); effectsVolume = Mathf.Clamp01(value); Set(); } }
        public static Quality GraphicsQuality { get { Load(); return quality; } set { Load(); quality = value; Set(); } }
        public static FrameRate FrameMode { get { Load(); return frameRate; } set { Load(); frameRate = value; Set(); } }
        /// <summary>Camera distance from the robot: below 1 closer, above 1 further back.</summary>
        public static float CameraZoom { get { Load(); return cameraZoom; } set { Load(); cameraZoom = Mathf.Clamp(value, 0.6f, 1.7f); Set(); } }
        /// <summary>How high the camera sits above the robot: above 1 looks down more steeply.</summary>
        public static float CameraHeight { get { Load(); return cameraHeight; } set { Load(); cameraHeight = Mathf.Clamp(value, 0.3f, 3f); Set(); } }
        /// <summary>Aim speed while zoomed in, as a share of the normal aim speed.</summary>
        public static float ZoomSensitivity { get { Load(); return zoomSensitivity; } set { Load(); zoomSensitivity = Mathf.Clamp(value, 0.15f, 1.5f); Set(); } }
        public static float ButtonSize { get { Load(); return buttonSize; } set { Load(); buttonSize = Mathf.Clamp(value, 0.7f, 1.4f); Set(); } }
        public static float ButtonOpacity { get { Load(); return buttonOpacity; } set { Load(); buttonOpacity = Mathf.Clamp(value, 0.25f, 1f); Set(); } }
        /// <summary>The movement stick stays in its place instead of appearing under the thumb.</summary>
        public static bool FixedStick { get { Load(); return fixedStick; } set { Load(); fixedStick = value; Set(); } }
        public static bool SecondFire { get { Load(); return secondFire; } set { Load(); secondFire = value; Set(); } }
        /// <summary>Stick on the right, buttons on the left.</summary>
        public static bool LeftHanded { get { Load(); return leftHanded; } set { Load(); leftHanded = value; Set(); } }
        public static bool InvertY { get { Load(); return invertY; } set { Load(); invertY = value; Set(); } }

        /// <summary>How far the player moved a control from its standard place (canvas units, right-handed).</summary>
        public static Vector2 LayoutOffset(int item) { Load(); return layout[item]; }
        /// <summary>save = false while a drag is still going: applies it live, writes nothing to disk yet.</summary>
        public static void SetLayoutOffset(int item, Vector2 offset, bool save = true)
        {
            Load();
            layout[item] = new Vector2(Mathf.Clamp(offset.x, -500f, 500f), Mathf.Clamp(offset.y, -400f, 400f));
            Set();
            if (save) Commit();
        }
        public static void ResetLayout()
        {
            Load();
            for (int i = 0; i < LayoutItems; i++) layout[i] = Vector2.zero;
            Set();
            Commit();
        }

        public static bool ShowFps { get { Load(); return showFps; } set { Load(); showFps = value; Set(); } }

        static void Load()
        {
            if (loaded) return;
            loaded = true;
            try
            {
                volume = PlayerPrefs.GetFloat("volume", 0.9f);
                lookSensitivity = PlayerPrefs.GetFloat("look", 1f);
                musicVolume = PlayerPrefs.GetFloat("music", 0.6f);
                effectsVolume = PlayerPrefs.GetFloat("sfx", 1f);
                cameraShake = PlayerPrefs.GetInt("shake", 1) == 1;
                showFps = PlayerPrefs.GetInt("fps", 0) == 1;
                cameraZoom = Mathf.Clamp(PlayerPrefs.GetFloat("camZoom", 1f), 0.6f, 1.7f);
                cameraHeight = Mathf.Clamp(PlayerPrefs.GetFloat("camHeight", 1f), 0.3f, 3f);
                zoomSensitivity = Mathf.Clamp(PlayerPrefs.GetFloat("lookZoom", 0.5f), 0.15f, 1.5f);
                buttonSize = Mathf.Clamp(PlayerPrefs.GetFloat("btnSize", 1f), 0.7f, 1.4f);
                buttonOpacity = Mathf.Clamp(PlayerPrefs.GetFloat("btnAlpha", 0.85f), 0.25f, 1f);
                fixedStick = PlayerPrefs.GetInt("stickFixed", 0) == 1;
                secondFire = PlayerPrefs.GetInt("fire2", 1) == 1;
                leftHanded = PlayerPrefs.GetInt("leftHand", 0) == 1;
                invertY = PlayerPrefs.GetInt("invertY", 0) == 1;
                for (int i = 0; i < LayoutItems; i++)
                    layout[i] = new Vector2(PlayerPrefs.GetFloat("ctlx" + i, 0f), PlayerPrefs.GetFloat("ctly" + i, 0f));
                frameRate = (FrameRate)Mathf.Clamp(PlayerPrefs.GetInt("frameRate", 0), 0, 2);
                int q = PlayerPrefs.GetInt("quality", -1);
                quality = q < 0 ? (Application.isMobilePlatform ? Quality.Medium : Quality.High) : (Quality)Mathf.Clamp(q, 0, 2);
            }
            catch { }
        }

        static bool dirty;
        static int appliedQuality = -1;

        /// <summary>
        /// A setting changed: it takes effect at once (and Changed fires), but nothing is
        /// written to disk yet. Sliders call Commit when the finger lets go, buttons right
        /// away, so dragging a slider no longer writes storage and resets the graphics
        /// on every frame of the drag.
        /// </summary>
        static void Set()
        {
            dirty = true;
            Apply();
            Changed?.Invoke();
        }

        /// <summary>Writes the settings to the device if anything changed since the last write.</summary>
        public static void Commit()
        {
            if (!dirty) return;
            dirty = false;
            try
            {
                PlayerPrefs.SetFloat("volume", volume);
                PlayerPrefs.SetFloat("look", lookSensitivity);
                PlayerPrefs.SetFloat("music", musicVolume);
                PlayerPrefs.SetFloat("sfx", effectsVolume);
                PlayerPrefs.SetInt("shake", cameraShake ? 1 : 0);
                PlayerPrefs.SetInt("fps", showFps ? 1 : 0);
                PlayerPrefs.SetFloat("camZoom", cameraZoom);
                PlayerPrefs.SetFloat("camHeight", cameraHeight);
                PlayerPrefs.SetInt("quality", (int)quality);
                PlayerPrefs.SetInt("frameRate", (int)frameRate);
                PlayerPrefs.SetFloat("lookZoom", zoomSensitivity);
                PlayerPrefs.SetFloat("btnSize", buttonSize);
                PlayerPrefs.SetFloat("btnAlpha", buttonOpacity);
                PlayerPrefs.SetInt("stickFixed", fixedStick ? 1 : 0);
                PlayerPrefs.SetInt("fire2", secondFire ? 1 : 0);
                PlayerPrefs.SetInt("leftHand", leftHanded ? 1 : 0);
                PlayerPrefs.SetInt("invertY", invertY ? 1 : 0);
                for (int i = 0; i < LayoutItems; i++)
                {
                    PlayerPrefs.SetFloat("ctlx" + i, layout[i].x);
                    PlayerPrefs.SetFloat("ctly" + i, layout[i].y);
                }
                PlayerPrefs.Save();
            }
            catch { }
        }

        /// <summary>Pushes the settings into the engine.</summary>
        public static void Apply()
        {
            Load();
            AudioListener.volume = volume;
            FramePacing.Apply();
            // Quality resets shadows, lights and the page's render size: only when it really changes.
            if ((int)quality == appliedQuality) return;
            appliedQuality = (int)quality;
            Performance.ApplyQuality(quality);
            FramePacing.Apply();   // ApplyQuality resets vSync
        }
    }
}
