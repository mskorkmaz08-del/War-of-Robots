using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// Every screen, built in code: main menu, hangar (robot preview), settings,
    /// in-fight HUD with radar and touch controls, pause menu and the end screen.
    /// </summary>
    public partial class Hud : MonoBehaviour
    {
        MatchManager match;
        Canvas canvas;

        GameObject menuPanel, hangarPanel, fightPanel, pausePanel, settingsPanel, endPanel, deployPanel, rotatePanel;
        GameObject settingsReturn;


        public bool ShowTouch => Application.isMobilePlatform || Application.isEditor || TouchAvailable();

        static bool TouchAvailable()
        {
#if ENABLE_LEGACY_INPUT_MANAGER
            return Input.touchSupported;
#elif ENABLE_INPUT_SYSTEM
            return UnityEngine.InputSystem.Touchscreen.current != null;
#else
            return false;
#endif
        }

        public void Build(MatchManager m)
        {
            match = m;
            var go = new GameObject("HUD", typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            canvas = go.GetComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvas.sortingOrder = 10;
            var scaler = go.GetComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1920f, 1080f);
            scaler.matchWidthOrHeight = 1f;
            this.scaler = scaler;

            var flash = UiKit.Fill("DamageFlash", canvas.transform);
            damageFlash = UiKit.Image(flash, null, new Color(1f, 0.1f, 0f, 0f));

            BuildHome();
            BuildChooseBattle();
            BuildWorkshop();
            BuildMissionSelect();
            BuildOnline();
            BuildLobby();
            BuildFight();
            BuildPause();
            BuildEnd();
            BuildDeploying();
            BuildSettings();
            BuildRotate();
            BuildInstall();
            HideAll();
            FitScreenShape();
        }

        GameObject Screen(string name, bool safe = true)
        {
            var rt = UiKit.Fill(name, canvas.transform);
            if (safe) rt.gameObject.AddComponent<SafeArea>();
            return rt.gameObject;
        }

        static RectTransform Place(Transform parent, float ax, float ay, float w, float h)
        {
            return UiKit.Rect("Slot", parent, new Vector2(ax, ay), Vector2.zero, new Vector2(w, h));
        }

        void HideAll()
        {
            foreach (var p in new[] { menuPanel, battlePanel, workshopPanel, missionPanel, onlinePanel, lobbyPanel, hangarPanel, fightPanel, pausePanel, settingsPanel, endPanel, deployPanel, installPanel })
                p.SetActive(false);
        }

        void Update()
        {
            // Landscape only: ask the player to turn the phone if it's upright.
            bool portrait = UnityEngine.Screen.height > UnityEngine.Screen.width;
            if (rotatePanel.activeSelf != portrait) rotatePanel.SetActive(portrait);
            UpdateInstall();

            var fc = damageFlash.color;
            if (fc.a > 0f)
            {
                fc.a = Mathf.MoveTowards(fc.a, 0f, Time.unscaledDeltaTime * 0.8f);
                damageFlash.color = fc;
            }

#if ENABLE_LEGACY_INPUT_MANAGER
            if (fightPanel.activeSelf && Input.GetKeyDown(KeyCode.Escape)) Pause(true);
            else if (pausePanel.activeSelf && Input.GetKeyDown(KeyCode.Escape)) Pause(false);
#endif
        }

        void LateUpdate()
        {
            // After the camera has moved this frame (FollowCamera runs its LateUpdate first), so
            // the gun reticle, lock marker and name tags sit on this frame's view, not last one's.
            if (fightPanel != null && fightPanel.activeSelf) UpdateFight();
        }

        void UpdateFps()
        {
            if (PerfStats.On)
            {
                // Test readout (?perf in the address): FPS, frame time, draw calls, triangles, garbage.
                if (fpsText.text != PerfStats.Line)
                {
                    fpsText.horizontalOverflow = HorizontalWrapMode.Overflow;
                    fpsText.text = PerfStats.Line;
                }
                return;
            }
            if (!GameSettings.ShowFps)
            {
                if (fpsText.text.Length > 0) fpsText.text = "";
                return;
            }
            fpsFrames++;
            fpsTimer += Time.unscaledDeltaTime;
            if (fpsTimer >= 0.5f)
            {
                fpsText.text = Mathf.RoundToInt(fpsFrames / fpsTimer) + " FPS";
                fpsFrames = 0;
                fpsTimer = 0f;
            }
        }

        static readonly System.Collections.Generic.Dictionary<int, string> rangeStrings = new System.Collections.Generic.Dictionary<int, string>();

        static readonly System.Collections.Generic.Dictionary<int, string> hpStrings = new System.Collections.Generic.Dictionary<int, string>();

        /// <summary>"4,210" style hit points, cached so the readout makes no garbage.</summary>
        static string HpString(int hp)
        {
            if (!hpStrings.TryGetValue(hp, out var s))
            {
                if (hpStrings.Count > 4096) hpStrings.Clear();
                hpStrings[hp] = s = hp.ToString("N0", System.Globalization.CultureInfo.InvariantCulture).Replace(',', ' ');
            }
            return s;
        }

        static string RangeString(int metres)
        {
            if (!rangeStrings.TryGetValue(metres, out var s)) rangeStrings[metres] = s = metres + " m";
            return s;
        }

        static void SetFill(RectTransform fill, float fraction)
        {
            if (fill == null) return;
            float f = Mathf.Round(Mathf.Clamp01(fraction) * 200f) / 200f;
            if (Mathf.Approximately(fill.anchorMax.x, f)) return;
            fill.anchorMax = new Vector2(f, 1f);
        }

        // =====================================================================
        // Loading / deploying, rotate-your-phone
        // =====================================================================

        Text deployText, deployCaption, deployMap, deployTip;
        Image deployPhoto;
        AspectRatioFitter deployFit;
        static readonly string[] Tips =
        {
            "Armour is thinnest at the back. Get behind a heavy robot before you fire.",
            "The aiming circle shrinks when you stand still. Stop, let it close, then shoot.",
            "Push the stick a little to walk, all the way to run.",
            "Hold FIRE and drag: the thumb that shoots keeps aiming.",
            "Shells drop over distance. Aim a little high at long range.",
            "A shell that hits at a shallow angle bounces off. Hit armour square on.",
            "ZOOM for long shots. Aim speed drops while you are zoomed in.",
            // The world (short field notes).
            "Field note: air defence closed the sky. The ground war is fought by machines.",
            "Field note: every war machine began as a work machine. Most still carry tow points.",
            "Field note: machines wade about 4.5 m of water. Deeper water slows them down.",
            "Field note: pilots eject when a machine dies. Recovery crews bring them back.",
            "Field note: Grayling Pit's copper buys reactor cores. Both sides keep coming back.",
            "Field note: Port Hewen is the last deep harbour on the coast. Spare parts land there.",
            "Field note: WARLORD is a callsign. Nobody on our side has seen the pilot's face.",
        };
        /// <summary>Maps whose briefing was already shown this session (later deploys mix in tips).</summary>
        static readonly HashSet<MapId> briefed = new HashSet<MapId>();

        /// <summary>The loading screen: the map's photo, its name, a tip and a bar, like the page that loads the game.</summary>
        void BuildDeploying()
        {
            deployPanel = Screen("Deploying", false);
            var root = deployPanel.transform;
            UiKit.Image(root, null, new Color(0.047f, 0.055f, 0.067f, 1f), true);
            deployPanel.AddComponent<RectMask2D>();
            var ph = UiKit.Fill("Photo", root);
            deployPhoto = UiKit.Image(ph, null, Color.white);
            deployFit = ph.gameObject.AddComponent<AspectRatioFitter>();
            deployFit.aspectMode = AspectRatioFitter.AspectMode.EnvelopeParent;
            var shade = UiKit.Rect("Shade", root, new Vector2(0f, 0f), new Vector2(1f, 0.6f), Vector2.zero, Vector2.zero);
            UiKit.Image(shade, UiKit.VGrad, new Color(0.03f, 0.036f, 0.045f, 0.95f));
            var safe = UiKit.Fill("Safe", root);
            safe.gameObject.AddComponent<SafeArea>();
            deployCaption = Txt(safe, new Vector2(0f, 1f), new Vector2(660f, -80f), new Vector2(1200f, 40f), "", 26, UiKit.AccentSoft, TextAnchor.MiddleLeft);
            deployMap = Txt(safe, new Vector2(0f, 0f), new Vector2(960f, 250f), new Vector2(1800f, 200f), "", 170, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
            deployMap.horizontalOverflow = HorizontalWrapMode.Overflow;
            // Two lines under the map name: the place's name, then its briefing or a tip.
            deployTip = Txt(safe, new Vector2(0f, 0f), new Vector2(960f, 124f), new Vector2(1800f, 78f), "", 28, UiKit.TextDim, TextAnchor.MiddleLeft, 2);
            var bar = UiKit.Rect("Bar", safe, new Vector2(0f, 0f), new Vector2(1f, 0f), new Vector2(-70f, 80f), new Vector2(-260f, 6f));
            UiKit.Image(bar, null, UiKit.Accent);
            deployText = Txt(safe, new Vector2(1f, 0f), new Vector2(-130f, 80f), new Vector2(200f, 40f), "", 26, UiKit.TextBright, TextAnchor.MiddleRight);
        }

        void FillDeploying(string state)
        {
            HideAll();
            deployText.text = state;
            deployCaption.text = UiKit.Spaced(SetupCaption().Replace("  /  ", "  ·  "));
            var mapId = MatchManager.CurrentMap;
            var mapInfo = MatchSetup.Maps.Find(m => m.map == mapId);
            deployMap.text = mapInfo?.name ?? "";
            // Deploy briefing card: mission briefing, or why this place matters (always the
            // first time a map comes up, then every other deploy); tips otherwise.
            string line = Tips[Random.Range(0, Tips.Length)];
            if (!line.StartsWith("Field note")) line = "Tip: " + line;
            bool deploying = state == "DEPLOYING";
            if (MatchSetup.Mode == GameMode.Mission && deploying) line = MatchSetup.Mission.briefing;
            else if (deploying && mapInfo != null && !string.IsNullOrEmpty(mapInfo.briefing) && (briefed.Add(mapId) || Random.value < 0.5f)) line = mapInfo.briefing;
            string site = mapInfo != null && !string.IsNullOrEmpty(mapInfo.site)
                ? "<color=#" + ColorUtility.ToHtmlStringRGB(UiKit.AccentSoft) + ">" + UiKit.Spaced(mapInfo.site) + "</color>\n" : "";
            deployTip.text = site + line;
            var photo = Resources.Load<Sprite>("UI/Maps/" + MapData.FileFor(mapId));
            deployPhoto.sprite = photo;
            deployPhoto.color = photo != null ? Color.white : new Color(0f, 0f, 0f, 0f);
            if (photo != null) deployFit.aspectRatio = photo.rect.width / photo.rect.height;
            deployPanel.SetActive(true);
        }

        public void ShowDeploying()
        {
            FillDeploying("DEPLOYING");
            GameAudio.Play2D(Sfx.Deploy, 0.9f);
        }

        void ShowLoading()
        {
            FillDeploying("LOADING");
        }

        void BuildRotate()
        {
            rotatePanel = Screen("Rotate", false);
            rotatePanel.transform.SetAsLastSibling();
            UiKit.Image(rotatePanel.transform, null, new Color(0.02f, 0.03f, 0.07f, 1f), true);
            rotateTitle = UiKit.Title(Place(rotatePanel.transform, 0.5f, 0.55f, 1800f, 200f), "TURN YOUR PHONE", 110, UiKit.Orange);
            rotateSub = UiKit.Label(Place(rotatePanel.transform, 0.5f, 0.42f, 1800f, 80f), "War of Robots is played sideways", 50, Color.white);
            rotatePanel.SetActive(false);
        }
    }

    /// <summary>Reports horizontal drags (used to spin the robot in the hangar).</summary>
    public class DragSpin : MonoBehaviour, IDragHandler
    {
        public System.Action<float> onDrag;
        public void OnDrag(PointerEventData e) => onDrag?.Invoke(e.delta.x * 1080f / Mathf.Max(1f, UnityEngine.Screen.height));
    }
}
