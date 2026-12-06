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

        // Hangar
        int hangarIndex;
        Text hName, hRole, hDesc, hPrimary, hSpecial, hMobility, hCount, hMode, hWeaponInfo;
        Loadout hLoadout;
        WeaponId hFocus;
        Text hUpgradeLevel, hCredits;
        Button hUpgradeButton;
        Image[] sArmour, sSpeed, sFire, sRange;

        // End
        Text endTitle, endSub;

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

            BuildMenu();
            BuildModeSelect();
            BuildMapSelect();
            BuildMissionSelect();
            BuildOnline();
            BuildLobby();
            BuildHangar();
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

        void HideAll()
        {
            foreach (var p in new[] { menuPanel, modePanel, mapPanel, missionPanel, onlinePanel, lobbyPanel, hangarPanel, fightPanel, pausePanel, settingsPanel, endPanel, deployPanel, installPanel })
                p.SetActive(false);
        }

        // =====================================================================
        // Main menu
        // =====================================================================

        void BuildMenu()
        {
            menuPanel = Screen("Menu");
            // Dark fade from the bottom and a light veil so text reads over the 3D scene.
            var dim = UiKit.Fill("Dim", menuPanel.transform);
            UiKit.Stretch(dim, -400f);
            UiKit.Image(dim, null, new Color(0.01f, 0.015f, 0.025f, 0.25f));
            var fade = UiKit.Rect("Fade", menuPanel.transform, new Vector2(0f, 0f), new Vector2(1f, 0.6f), Vector2.zero, Vector2.zero);
            fade.offsetMin = new Vector2(-400f, -400f); fade.offsetMax = new Vector2(400f, 0f);
            UiKit.Image(fade, UiKit.VGrad, new Color(0.01f, 0.015f, 0.025f, 0.85f));

            // The game logo: one finished title image (badge + lettering). Falls back to
            // plain text if the image is missing.
            var lockup = Resources.Load<Sprite>("UI/LogoTitle");
            if (lockup != null)
            {
                float h = 330f, w = h * lockup.rect.width / lockup.rect.height;
                if (w > 1500f) { h *= 1500f / w; w = 1500f; }
                var mark = UiKit.Rect("Logo", menuPanel.transform, new Vector2(0.5f, 0.785f), Vector2.zero, new Vector2(w, h));
                UiKit.Image(mark, lockup, Color.white).preserveAspect = true;
            }
            else
            {
                var top = UiKit.Rect("Over", menuPanel.transform, new Vector2(0.5f, 0.86f), Vector2.zero, new Vector2(1200f, 60f));
                UiKit.Label(top, UiKit.Spaced("GIANT ROBOT BATTLES"), 34, UiKit.Orange, TextAnchor.MiddleCenter, true);
                var title = UiKit.Rect("Title", menuPanel.transform, new Vector2(0.5f, 0.73f), Vector2.zero, new Vector2(1700f, 200f));
                UiKit.Title(title, "WAR OF ROBOTS", 160, UiKit.TextBright);
                var line = UiKit.Rect("Line", menuPanel.transform, new Vector2(0.5f, 0.615f), Vector2.zero, new Vector2(900f, 2f));
                UiKit.Image(line, null, new Color(1f, 1f, 1f, 0.25f));
                var lineMid = UiKit.Rect("LineMid", menuPanel.transform, new Vector2(0.5f, 0.615f), Vector2.zero, new Vector2(160f, 6f));
                UiKit.Image(lineMid, null, UiKit.Orange);
            }

            UiKit.Button(menuPanel.transform, "PLAY", new Vector2(0.5f, 0.45f), Vector2.zero, new Vector2(560f, 124f), UiKit.ButtonStyle.Primary, () => ShowModeSelect(), 64);
            UiKit.Button(menuPanel.transform, "PLAY ONLINE", new Vector2(0.5f, 0.31f), Vector2.zero, new Vector2(560f, 100f), UiKit.ButtonStyle.Secondary, () => ShowOnline(), 42);
            UiKit.Button(menuPanel.transform, "SETTINGS", new Vector2(0.5f, 0.19f), Vector2.zero, new Vector2(560f, 90f), UiKit.ButtonStyle.Secondary, () => OpenSettings(menuPanel), 38);

            var foot = UiKit.Rect("Footer", menuPanel.transform, new Vector2(0.5f, 0.06f), Vector2.zero, new Vector2(1600f, 50f));
            UiKit.Label(foot, "Team battles, capture points, survival waves and a mission campaign.", 30, UiKit.TextDim);
        }

        public void ShowMenu()
        {
            HideAll();
            menuPanel.SetActive(true);
            GameAudio.PlayMusic(0.9f);
            GameAudio.PlayAmbience(false);
        }

        // =====================================================================
        // Hangar: robot preview and choice
        // =====================================================================

        void BuildHangar()
        {
            hangarPanel = Screen("Hangar");

            // Drag anywhere on the left to spin the robot.
            var spin = UiKit.Rect("Spin", hangarPanel.transform, Vector2.zero, new Vector2(0.6f, 1f), Vector2.zero, Vector2.zero);
            UiKit.Image(spin, null, new Color(0f, 0f, 0f, 0f), true);
            spin.gameObject.AddComponent<DragSpin>().onDrag = dx => match.SpinPreview(dx * 0.3f);

            UiKit.Button(hangarPanel.transform, "BACK", new Vector2(0f, 1f), new Vector2(150f, -70f), new Vector2(240f, 84f), UiKit.ButtonStyle.Secondary, () => match.BackToMenu(), 36);
            var head = UiKit.Rect("Head", hangarPanel.transform, new Vector2(0.3f, 1f), new Vector2(0f, -70f), new Vector2(800f, 80f));
            UiKit.Title(head, "CHOOSE YOUR MACHINE", 50, UiKit.TextBright);
            var modeRt = UiKit.Rect("Mode", hangarPanel.transform, new Vector2(0.3f, 1f), new Vector2(0f, -128f), new Vector2(900f, 50f));
            hMode = UiKit.Label(modeRt, "", 28, UiKit.Orange, TextAnchor.MiddleCenter, true);

            // Switch robots
            UiKit.IconButton(hangarPanel.transform, null, "<", new Vector2(0.06f, 0.5f), Vector2.zero, 130f, () => StepRobot(-1));
            UiKit.IconButton(hangarPanel.transform, null, ">", new Vector2(0.54f, 0.5f), Vector2.zero, 130f, () => StepRobot(1));
            var countRt = UiKit.Rect("Count", hangarPanel.transform, new Vector2(0.3f, 0.07f), Vector2.zero, new Vector2(400f, 60f));
            hCount = UiKit.Label(countRt, "", 34, UiKit.TextDim, TextAnchor.MiddleCenter, true);

            // Info card on the right
            var card = UiKit.Panel("Info", hangarPanel.transform, new Vector2(0.79f, 0.5f), new Vector2(-10f, 20f), new Vector2(700f, 900f));
            var stripe = UiKit.Rect("Stripe", card, new Vector2(0.5f, 0.775f), Vector2.zero, new Vector2(600f, 2f));
            UiKit.Image(stripe, null, new Color(1f, 1f, 1f, 0.15f));

            hName = UiKit.Title(Place(card, 0.5f, 0.905f, 640f, 110f), "", 92, UiKit.TextBright);
            hRole = UiKit.Label(Place(card, 0.5f, 0.82f, 640f, 50f), "", 32, UiKit.Orange, TextAnchor.MiddleCenter, true);
            hDesc = UiKit.Label(Place(card, 0.5f, 0.73f, 600f, 110f), "", 30, Color.white);

            float y = 0.6f;
            sArmour = StatRow(card, "ARMOUR", y, UiKit.Green);
            sSpeed = StatRow(card, "SPEED", y - 0.055f, UiKit.Cyan);
            sFire = StatRow(card, "FIREPOWER", y - 0.11f, UiKit.Orange);
            sRange = StatRow(card, "RANGE", y - 0.165f, UiKit.Yellow);

            hPrimary = WeaponPicker(card, "MAIN", 0.37f, false);
            hSpecial = WeaponPicker(card, "SPECIAL", 0.31f, true);
            hMobility = WeaponRow(card, "POWER", 0.255f);
            // A power's name and what it does: shrink to fit on one or two lines.
            hMobility.resizeTextForBestFit = true;
            hMobility.resizeTextMinSize = 15;
            hMobility.resizeTextMaxSize = 26;
            hMobility.verticalOverflow = VerticalWrapMode.Truncate;
            // The label stretches over its slot, so size the slot, not the label.
            ((RectTransform)hMobility.transform.parent).sizeDelta = new Vector2(470f, 56f);
            hWeaponInfo = UiKit.Label(Place(card, 0.5f, 0.207f, 640f, 40f), "", 22, UiKit.TextDim, TextAnchor.MiddleCenter);

            // Upgrade the weapon shown above with credits earned in battle.
            hUpgradeLevel = UiKit.Label(Place(card, 0.27f, 0.155f, 330f, 62f), "", 22, UiKit.Yellow, TextAnchor.MiddleCenter, true);
            hUpgradeButton = UiKit.Button(card, "UPGRADE", new Vector2(0.73f, 0.155f), Vector2.zero, new Vector2(330f, 54f), UiKit.ButtonStyle.Secondary, BuyUpgrade, 24);

            UiKit.Button(card, "DEPLOY", new Vector2(0.5f, 0.068f), Vector2.zero, new Vector2(560f, 100f), UiKit.ButtonStyle.Primary,
                () => match.StartMatch(RobotCatalog.All[hangarIndex].type), 54);

            var creditsRt = UiKit.Rect("Credits", hangarPanel.transform, new Vector2(1f, 1f), new Vector2(-230f, -70f), new Vector2(420f, 70f));
            hCredits = UiKit.Label(creditsRt, "", 34, UiKit.Yellow, TextAnchor.MiddleRight, true);
        }

        static RectTransform Place(Transform parent, float ax, float ay, float w, float h)
        {
            return UiKit.Rect("Slot", parent, new Vector2(ax, ay), Vector2.zero, new Vector2(w, h));
        }

        Image[] StatRow(Transform card, string label, float y, Color color)
        {
            UiKit.Label(Place(card, 0.24f, y, 220f, 40f), label, 26, UiKit.TextDim, TextAnchor.MiddleLeft, true);
            return UiKit.SegmentBar(card, new Vector2(0.67f, y), Vector2.zero, new Vector2(400f, 24f), color);
        }

        Text WeaponRow(Transform card, string label, float y)
        {
            UiKit.Label(Place(card, 0.2f, y, 180f, 40f), label, 26, UiKit.TextDim, TextAnchor.MiddleLeft, true);
            return UiKit.Label(Place(card, 0.62f, y, 460f, 40f), "", 28, Color.white, TextAnchor.MiddleLeft);
        }

        /// <summary>A weapon slot with arrows to swap the weapon for this robot.</summary>
        Text WeaponPicker(Transform card, string label, float y, bool special)
        {
            UiKit.Label(Place(card, 0.15f, y, 160f, 40f), label, 26, UiKit.TextDim, TextAnchor.MiddleLeft, true);
            var slot = Place(card, 0.615f, y, 470f, 52f);
            UiKit.Image(slot, UiKit.Chamfer, new Color(1f, 1f, 1f, 0.06f), true);
            // Tap the weapon to see its stats and upgrade it.
            slot.gameObject.AddComponent<Button>().onClick.AddListener(() => ShowLoadout(special ? hLoadout.special : hLoadout.primary));
            var text = UiKit.Label(slot, "", 28, Color.white, TextAnchor.MiddleCenter, true);
            UiKit.Button(card, "<", new Vector2(0.38f, y), Vector2.zero, new Vector2(70f, 52f), UiKit.ButtonStyle.Secondary, () => StepWeapon(special, -1), 30);
            UiKit.Button(card, ">", new Vector2(0.85f, y), Vector2.zero, new Vector2(70f, 52f), UiKit.ButtonStyle.Secondary, () => StepWeapon(special, 1), 30);
            return text;
        }

        void StepWeapon(bool special, int dir)
        {
            var type = RobotCatalog.All[hangarIndex].type;
            var list = Loadout.Choices(special);
            var current = special ? hLoadout.special : hLoadout.primary;
            int i = Mathf.Max(0, list.IndexOf(current));
            i = ((i + dir) % list.Count + list.Count) % list.Count;
            if (special) hLoadout.special = list[i]; else hLoadout.primary = list[i];
            Loadout.SavePlayer(type, hLoadout);
            ShowLoadout(special ? hLoadout.special : hLoadout.primary);
            match.PreviewRobot(RobotCatalog.All[hangarIndex]);
            GameAudio.Play2D(Sfx.Servo, 0.15f);
        }

        void ShowLoadout(WeaponId focus)
        {
            hFocus = focus;
            hPrimary.text = Loadout.Info(hLoadout.primary).name;
            hSpecial.text = Loadout.Info(hLoadout.special).name;
            int level = Upgrades.Level(focus);
            hWeaponInfo.text = Loadout.Info(focus).name + ": " + Loadout.Info(focus).blurb;
            string hit = Mathf.RoundToInt(WeaponStats.Hit(focus, level)) + (focus == WeaponId.Flamethrower ? " DMG/S" : " DMG");
            var mag = Magazines.For(focus);
            string magText = mag.rounds <= 0 ? "" : focus == WeaponId.Flamethrower ? "  ·  " + (mag.rounds / 10) + " S FUEL" : "  ·  MAG " + mag.rounds;
            hUpgradeLevel.text = "LEVEL " + (level + 1) + " / " + (WeaponStats.MaxLevel + 1) + magText + "\n" + hit + "  ·  " + Mathf.RoundToInt(WeaponStats.Dps(focus, level)) + " DPS";
            int cost = Upgrades.NextCost(focus);
            var label = hUpgradeButton != null ? hUpgradeButton.GetComponentInChildren<Text>() : null;
            if (label != null) label.text = cost < 0 ? "MAX LEVEL" : "UPGRADE  " + cost + " CR";
            if (hUpgradeButton != null) hUpgradeButton.interactable = cost >= 0 && Upgrades.Credits >= cost;
            if (hCredits != null) hCredits.text = Upgrades.Credits + " CREDITS";
        }

        void BuyUpgrade()
        {
            if (Upgrades.TryBuy(hFocus))
            {
                GameAudio.Play2D(Sfx.Servo, 0.2f);
                Announce("UPGRADED " + Loadout.Info(hFocus).name, UiKit.Yellow);
            }
            ShowLoadout(hFocus);
        }

        void StepRobot(int dir)
        {
            int n = RobotCatalog.All.Count;
            hangarIndex = ((hangarIndex + dir) % n + n) % n;
            var info = RobotCatalog.All[hangarIndex];
            FillHangar(info);
            match.PreviewRobot(info);
            GameAudio.Play2D(Sfx.Servo, 0.12f);
        }

        void FillHangar(RobotInfo info)
        {
            hangarIndex = RobotCatalog.All.IndexOf(info);
            hName.text = info.name;
            hRole.text = UiKit.Spaced(info.role);
            hDesc.text = info.description;
            hLoadout = Loadout.ForPlayer(info.type);
            ShowLoadout(hLoadout.primary);
            hMobility.text = Superpower.Describe(info.type);
            hCount.text = (hangarIndex + 1) + " / " + RobotCatalog.All.Count;
            UiKit.SetSegments(sArmour, Balance.Health(info.type) / 4000f, UiKit.Green);
            UiKit.SetSegments(sSpeed, info.speed, UiKit.Cyan);
            UiKit.SetSegments(sFire, info.firepower, UiKit.Orange);
            UiKit.SetSegments(sRange, info.range, UiKit.Yellow);
        }

        public void ShowHangar(RobotInfo info)
        {
            HideAll();
            FillHangar(info);
            hMode.text = UiKit.Spaced(SetupCaption());
            hangarPanel.SetActive(true);
            GameAudio.PlayMusic(0.9f);
            GameAudio.PlayAmbience(false);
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

            if (!fightPanel.activeSelf) return;
            UpdateFight();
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
        // Pause
        // =====================================================================

        void BuildPause()
        {
            pausePanel = Screen("Pause", false);
            UiKit.Image(pausePanel.transform, null, new Color(0.01f, 0.012f, 0.018f, 0.7f), true);
            var card = UiKit.Panel("Card", pausePanel.transform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(640f, 760f));
            UiKit.Title(Place(card, 0.5f, 0.88f, 600f, 110f), "PAUSED", 80, UiKit.TextBright);
            UiKit.Button(card, "RESUME", new Vector2(0.5f, 0.68f), Vector2.zero, new Vector2(480f, 110f), UiKit.ButtonStyle.Primary, () => Pause(false), 48);
            UiKit.Button(card, "SETTINGS", new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(480f, 100f), UiKit.ButtonStyle.Secondary, () => OpenSettings(pausePanel), 40);
            pauseRestart = UiKit.Button(card, "RESTART", new Vector2(0.5f, 0.34f), Vector2.zero, new Vector2(480f, 100f), UiKit.ButtonStyle.Secondary, () => { ShowLoading(); match.Restart(); }, 40).gameObject;
            UiKit.Button(card, "QUIT TO MENU", new Vector2(0.5f, 0.15f), Vector2.zero, new Vector2(480f, 100f), UiKit.ButtonStyle.Danger, () => { ShowLoading(); match.QuitToMenu(); }, 40);
        }

        void Pause(bool on)
        {
            if (on && match.Current != MatchManager.State.Fighting) return;
            match.SetPaused(on);
            pauseRestart.SetActive(!NetSession.Online);
            pausePanel.SetActive(on);
            fightPanel.SetActive(!on);
        }

        // =====================================================================
        // Settings
        // =====================================================================

        GameObject pauseRestart;
        Button[] qualityButtons;
        Text shakeText, fpsToggleText;

        void BuildSettings()
        {
            settingsPanel = Screen("Settings", false);
            UiKit.Image(settingsPanel.transform, null, new Color(0.01f, 0.012f, 0.018f, 0.75f), true);
            var card = UiKit.Panel("Card", settingsPanel.transform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(1100f, 1010f));
            UiKit.Title(Place(card, 0.5f, 0.925f, 900f, 100f), "SETTINGS", 72, UiKit.TextBright);

            // Rows from the top, evenly spaced.
            float row = 0.82f;
            const float step = 0.083f;
            SettingLabel(card, "SOUND", row);
            UiSlider.Create(card, new Vector2(0.64f, row), Vector2.zero, 620f, 0f, 1f, GameSettings.Volume, v => GameSettings.Volume = v);
            row -= step;

            SettingLabel(card, "MUSIC", row);
            UiSlider.Create(card, new Vector2(0.64f, row), Vector2.zero, 620f, 0f, 1f, GameSettings.MusicVolume, v => GameSettings.MusicVolume = v);
            row -= step;

            SettingLabel(card, "LOOK SPEED", row);
            UiSlider.Create(card, new Vector2(0.64f, row), Vector2.zero, 620f, 0.3f, 2.5f, GameSettings.LookSensitivity, v => GameSettings.LookSensitivity = v);
            row -= step;

            // Camera: how far back and how high the view sits behind the robot (applies live).
            SettingLabel(card, "CAMERA ZOOM", row);
            UiSlider.Create(card, new Vector2(0.64f, row), Vector2.zero, 620f, 0.6f, 1.7f, GameSettings.CameraZoom, v => GameSettings.CameraZoom = v);
            row -= step;

            SettingLabel(card, "CAMERA HEIGHT", row);
            UiSlider.Create(card, new Vector2(0.64f, row), Vector2.zero, 620f, 0.3f, 3f, GameSettings.CameraHeight, v => GameSettings.CameraHeight = v);
            row -= step;

            SettingLabel(card, "GRAPHICS", row);
            qualityButtons = new Button[3];
            string[] names = { "LOW", "MEDIUM", "HIGH" };
            for (int i = 0; i < 3; i++)
            {
                int q = i;
                qualityButtons[i] = UiKit.Button(card, names[i], new Vector2(0.64f, row), new Vector2((i - 1) * 210f, 0f), new Vector2(195f, 72f),
                    UiKit.ButtonStyle.Secondary, () => { GameSettings.GraphicsQuality = (GameSettings.Quality)q; RefreshSettings(); }, 30);
            }
            row -= step;

            SettingLabel(card, "CAMERA SHAKE", row);
            var shakeBtn = UiKit.Button(card, "ON", new Vector2(0.64f, row), Vector2.zero, new Vector2(300f, 72f), UiKit.ButtonStyle.Secondary,
                () => { GameSettings.CameraShake = !GameSettings.CameraShake; RefreshSettings(); }, 32);
            shakeText = shakeBtn.GetComponentInChildren<Text>();
            row -= step;

            SettingLabel(card, "SHOW FPS", row);
            var fpsBtn = UiKit.Button(card, "OFF", new Vector2(0.64f, row), Vector2.zero, new Vector2(300f, 72f), UiKit.ButtonStyle.Secondary,
                () => { GameSettings.ShowFps = !GameSettings.ShowFps; RefreshSettings(); }, 32);
            fpsToggleText = fpsBtn.GetComponentInChildren<Text>();

            UiKit.Button(card, "DONE", new Vector2(0.5f, 0.065f), Vector2.zero, new Vector2(420f, 90f), UiKit.ButtonStyle.Primary, CloseSettings, 44);
        }

        static void SettingLabel(Transform card, string text, float y)
        {
            UiKit.Label(Place(card, 0.2f, y, 320f, 60f), text, 34, UiKit.TextDim, TextAnchor.MiddleLeft, true);
        }

        void RefreshSettings()
        {
            for (int i = 0; i < qualityButtons.Length; i++)
            {
                bool on = (int)GameSettings.GraphicsQuality == i;
                var img = qualityButtons[i].GetComponent<Image>();
                img.color = on ? UiKit.Orange : UiKit.Steel;
                qualityButtons[i].GetComponentInChildren<Text>().color = on ? new Color(0.07f, 0.05f, 0.02f) : UiKit.TextBright;
            }
            shakeText.text = GameSettings.CameraShake ? "ON" : "OFF";
            fpsToggleText.text = GameSettings.ShowFps ? "ON" : "OFF";
        }

        void OpenSettings(GameObject from)
        {
            settingsReturn = from;
            from.SetActive(false);
            RefreshSettings();
            settingsPanel.SetActive(true);
        }

        void CloseSettings()
        {
            settingsPanel.SetActive(false);
            if (settingsReturn != null) settingsReturn.SetActive(true);
        }

        // =====================================================================
        // End of match
        // =====================================================================

        void BuildEnd()
        {
            endPanel = Screen("End");
            var dim = UiKit.Fill("Dim", endPanel.transform);
            UiKit.Stretch(dim, -400f);
            UiKit.Image(dim, null, new Color(0.01f, 0.012f, 0.018f, 0.6f), true);
            endTitle = UiKit.Title(Place(endPanel.transform, 0.5f, 0.68f, 1600f, 240f), "", 170, UiKit.Orange);
            endSub = UiKit.Label(Place(endPanel.transform, 0.5f, 0.52f, 1400f, 80f), "", 40, Color.white);
            var again = UiKit.Button(endPanel.transform, "FIGHT AGAIN", new Vector2(0.5f, 0.34f), Vector2.zero, new Vector2(560f, 130f), UiKit.ButtonStyle.Primary,
                () =>
                {
                    ShowLoading();
                    if (NetSession.Online) match.ReturnToLobby();
                    else if (endNext) match.NextMission();
                    else match.Restart();
                }, 54);
            endAgain = again.gameObject;
            endAgainText = again.GetComponentInChildren<Text>();
            endChange = UiKit.Button(endPanel.transform, "CHANGE ROBOT", new Vector2(0.5f, 0.34f), new Vector2(-560f, 0f), new Vector2(420f, 110f), UiKit.ButtonStyle.Secondary,
                () => { ShowLoading(); match.ChangeRobot(); }, 38).gameObject;
            var menu = UiKit.Button(endPanel.transform, "MENU", new Vector2(0.5f, 0.34f), new Vector2(520f, 0f), new Vector2(320f, 110f), UiKit.ButtonStyle.Secondary,
                () => { ShowLoading(); match.QuitToMenu(); }, 38);
            endMenuText = menu.GetComponentInChildren<Text>();
        }

        Text endAgainText, endMenuText;
        GameObject endAgain, endChange;
        bool endNext;

        public void ShowEnd(bool won, string title, string sub, bool nextMission)
        {
            HideAll();
            endPanel.SetActive(true);
            endTitle.text = title;
            endTitle.color = won ? UiKit.Orange : UiKit.Red;
            endTitle.fontSize = Mathf.RoundToInt((title.Length > 10 ? 120 : 170) * 0.74f);
            GameAudio.Play2D(won ? Sfx.Victory : Sfx.Defeat, 1f);
            GameAudio.StopMusic();
            endSub.text = sub;
            endNext = nextMission;
            endAgainText.text = nextMission ? "NEXT MISSION" : won ? "PLAY AGAIN" : "TRY AGAIN";
            bool online = NetSession.Online;
            endChange.SetActive(!online);
            endAgain.SetActive(!online || NetSession.IsHost);
            if (online) endAgainText.text = "BACK TO ROOM";
            endMenuText.text = online ? "LEAVE" : "MENU";
            if (online && !NetSession.IsHost) endSub.text = sub + "\nWaiting for the host.";
        }

        // =====================================================================
        // Loading / deploying, rotate-your-phone
        // =====================================================================

        Text deployText;

        void BuildDeploying()
        {
            deployPanel = Screen("Deploying", false);
            UiKit.Image(deployPanel.transform, null, new Color(0.01f, 0.012f, 0.018f, 0.75f), true);
            deployText = UiKit.Title(Place(deployPanel.transform, 0.5f, 0.5f, 1600f, 180f), "DEPLOYING", 80, UiKit.TextBright);
        }

        public void ShowDeploying()
        {
            HideAll();
            deployText.text = "DEPLOYING";
            deployPanel.SetActive(true);
            GameAudio.Play2D(Sfx.Confirm, 0.9f);
        }

        void ShowLoading()
        {
            HideAll();
            deployText.text = "LOADING";
            deployPanel.SetActive(true);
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
