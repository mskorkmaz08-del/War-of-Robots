using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>Pause, settings (with the control layout editor) and the results screen.</summary>
    public partial class Hud
    {
        // =====================================================================
        // Pause
        // =====================================================================

        GameObject pauseRestart;

        void BuildPause()
        {
            pausePanel = Screen("Pause", false);
            UiKit.Image(pausePanel.transform, null, new Color(0.02f, 0.025f, 0.03f, 0.78f), true);
            var card = UiKit.Panel("Card", pausePanel.transform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(620f, 700f));
            UiKit.Title(Place(card, 0.5f, 0.88f, 560f, 100f), "PAUSED", 76, UiKit.TextBright);
            UiKit.Button(card, "RESUME", new Vector2(0.5f, 0.68f), Vector2.zero, new Vector2(500f, 110f), UiKit.ButtonStyle.Primary, () => Pause(false), 52);
            UiKit.Button(card, "SETTINGS", new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(500f, 92f), UiKit.ButtonStyle.Secondary, () => OpenSettings(pausePanel), 38);
            pauseRestart = UiKit.Button(card, "RESTART", new Vector2(0.5f, 0.35f), Vector2.zero, new Vector2(500f, 92f), UiKit.ButtonStyle.Secondary, () => { ShowLoading(); match.Restart(); }, 38).gameObject;
            UiKit.Button(card, "LEAVE BATTLE", new Vector2(0.5f, 0.15f), Vector2.zero, new Vector2(500f, 92f), UiKit.ButtonStyle.Danger, () => { ShowLoading(); match.QuitToMenu(); }, 38);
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

        readonly List<System.Action> settingsRefresh = new List<System.Action>();
        readonly GameObject[] settingsTabs = new GameObject[4];
        readonly (Image bg, Text label)[] settingsTabButtons = new (Image, Text)[4];
        int settingsTab;
        readonly RectTransform[] layoutDiscs = new RectTransform[GameSettings.LayoutItems];
        const float LayoutW = 860f, LayoutH = 400f, LayoutScale = LayoutH / 1080f;

        void BuildSettings()
        {
            settingsPanel = Screen("Settings");
            var root = settingsPanel.transform;
            var dim = UiKit.Fill("Dim", root);
            UiKit.Stretch(dim, -400f);
            UiKit.Image(dim, null, new Color(0.035f, 0.043f, 0.055f, 0.95f), true);
            UiKit.IconButton(root, UiKit.Icon("back"), "<", new Vector2(0f, 1f), new Vector2(85f, -80f), 90f, CloseSettings);
            Txt(root, new Vector2(0f, 1f), new Vector2(310f, -80f), new Vector2(300f, 70f), "SETTINGS", 50, UiKit.TextBright, TextAnchor.MiddleLeft, 1);

            string[] tabs = { "CONTROLS", "CAMERA", "SOUND", "GRAPHICS" };
            for (int i = 0; i < 4; i++)
            {
                int idx = i;
                var b = UiKit.Button(root, tabs[i], new Vector2(0f, 1f), new Vector2(560f + i * 226f, -80f), new Vector2(214f, 84f), UiKit.ButtonStyle.Secondary, () => { settingsTab = idx; RefreshSettings(); }, 30);
                settingsTabButtons[i] = (b.GetComponent<Image>(), b.GetComponentInChildren<Text>());
                var tab = UiKit.Fill(tabs[i], root);
                settingsTabs[i] = tab.gameObject;
            }
            UiKit.Button(root, "DONE", new Vector2(1f, 0f), new Vector2(-235f, 100f), new Vector2(390f, 110f), UiKit.ButtonStyle.Primary, CloseSettings, 58);

            // ---- Controls ----
            var t = settingsTabs[0].transform;
            float y = -225f;
            const float step = 92f;
            SliderRow(t, y, "AIM SPEED", 0.3f, 2.5f, () => GameSettings.LookSensitivity, v => GameSettings.LookSensitivity = v, v => v.ToString("0.0")); y -= step;
            SliderRow(t, y, "AIM SPEED ZOOMED", 0.15f, 1.5f, () => GameSettings.ZoomSensitivity, v => GameSettings.ZoomSensitivity = v, v => v.ToString("0.0")); y -= step;
            SliderRow(t, y, "BUTTON SIZE", 0.7f, 1.4f, () => GameSettings.ButtonSize, v => { GameSettings.ButtonSize = v; RefreshLayoutEditor(); }, v => Mathf.RoundToInt(v * 100f) + " %"); y -= step;
            SliderRow(t, y, "BUTTON OPACITY", 0.25f, 1f, () => GameSettings.ButtonOpacity, v => GameSettings.ButtonOpacity = v, v => Mathf.RoundToInt(v * 100f) + " %"); y -= step;
            Seg(t, y, "MOVEMENT STICK", new[] { "FOLLOWS THUMB", "FIXED PLACE" }, () => GameSettings.FixedStick ? 1 : 0, i => GameSettings.FixedStick = i == 1, 230f); y -= step;
            Seg(t, y, "SECOND FIRE BUTTON", new[] { "ON", "OFF" }, () => GameSettings.SecondFire ? 0 : 1, i => GameSettings.SecondFire = i == 0, 120f); y -= step;
            Seg(t, y, "HAND", new[] { "RIGHT-HANDED", "LEFT-HANDED" }, () => GameSettings.LeftHanded ? 1 : 0, i => GameSettings.LeftHanded = i == 1, 230f); y -= step;
            Seg(t, y, "INVERT UP / DOWN", new[] { "OFF", "ON" }, () => GameSettings.InvertY ? 1 : 0, i => GameSettings.InvertY = i == 1, 120f);
            BuildLayoutEditor(t);

            // ---- Camera ----
            t = settingsTabs[1].transform;
            y = -225f;
            SliderRow(t, y, "CAMERA DISTANCE", 0.6f, 1.7f, () => GameSettings.CameraZoom, v => GameSettings.CameraZoom = v, v => v.ToString("0.0")); y -= step;
            SliderRow(t, y, "CAMERA HEIGHT", 0.3f, 3f, () => GameSettings.CameraHeight, v => GameSettings.CameraHeight = v, v => v.ToString("0.0")); y -= step;
            Seg(t, y, "CAMERA SHAKE", new[] { "ON", "OFF" }, () => GameSettings.CameraShake ? 0 : 1, i => GameSettings.CameraShake = i == 0, 120f);

            // ---- Sound ----
            t = settingsTabs[2].transform;
            y = -225f;
            SliderRow(t, y, "SOUND", 0f, 1f, () => GameSettings.Volume, v => GameSettings.Volume = v, v => Mathf.RoundToInt(v * 100f) + " %"); y -= step;
            SliderRow(t, y, "MUSIC", 0f, 1f, () => GameSettings.MusicVolume, v => GameSettings.MusicVolume = v, v => Mathf.RoundToInt(v * 100f) + " %");

            // ---- Graphics ----
            t = settingsTabs[3].transform;
            y = -225f;
            Seg(t, y, "QUALITY", new[] { "LOW", "MEDIUM", "HIGH" }, () => (int)GameSettings.GraphicsQuality, i => GameSettings.GraphicsQuality = (GameSettings.Quality)i, 170f); y -= step;
            Seg(t, y, "FRAME RATE", new[] { "AUTO", "60 MAX", "STEADY 30" }, () => (int)GameSettings.FrameMode, i => GameSettings.FrameMode = (GameSettings.FrameRate)i, 170f); y -= step;
            Seg(t, y, "SHOW FPS", new[] { "OFF", "ON" }, () => GameSettings.ShowFps ? 1 : 0, i => GameSettings.ShowFps = i == 1, 120f);
        }

        static void SettingLabel(Transform tab, string text, float y)
        {
            Txt(tab, new Vector2(0f, 1f), new Vector2(230f, y), new Vector2(380f, 50f), text, 28, UiKit.TextDim, TextAnchor.MiddleLeft);
        }

        void SliderRow(Transform tab, float y, string label, float min, float max, System.Func<float> get, System.Action<float> set, System.Func<float, string> show)
        {
            SettingLabel(tab, label, y);
            var value = Txt(tab, new Vector2(0f, 1f), new Vector2(950f, y), new Vector2(110f, 50f), show(get()), 30, UiKit.TextBright, TextAnchor.MiddleRight);
            var slider = UiSlider.Create(tab, new Vector2(0f, 1f), new Vector2(680f, y), 480f, min, max, get(), v => { set(v); value.text = show(v); });
            slider.onReleased = GameSettings.Commit;
            settingsRefresh.Add(() => { slider.Value = get(); value.text = show(get()); });
        }

        /// <summary>A row of options where exactly one is on (the bright one).</summary>
        void Seg(Transform tab, float y, string label, string[] options, System.Func<int> get, System.Action<int> set, float width)
        {
            SettingLabel(tab, label, y);
            var parts = new (Image bg, Text label, Image edge)[options.Length];
            for (int i = 0; i < options.Length; i++)
            {
                int idx = i;
                var b = UiKit.Button(tab, options[i], new Vector2(0f, 1f), new Vector2(440f + width * 0.5f + i * (width + 6f), y), new Vector2(width, 76f), UiKit.ButtonStyle.Secondary, () => { set(idx); GameSettings.Commit(); RefreshSettings(); }, 26);
                var edgeT = b.transform.Find("Edge");
                parts[i] = (b.GetComponent<Image>(), b.GetComponentInChildren<Text>(), edgeT != null ? edgeT.GetComponent<Image>() : null);
            }
            settingsRefresh.Add(() =>
            {
                int on = get();
                for (int i = 0; i < parts.Length; i++) Bright(parts[i].bg, parts[i].label, parts[i].edge, i == on);
            });
        }

        /// <summary>The picked option: same look as a picked plate in the menus (dark orange fill, orange edge).</summary>
        static void Bright(Image bg, Text label, Image edge, bool on)
        {
            bg.color = on ? PickFill : new Color(0.09f, 0.105f, 0.12f, 0.9f);
            if (edge != null) edge.color = on ? UiKit.Accent : new Color(0.949f, 0.937f, 0.902f, 0.28f);
            label.color = on ? UiKit.TextBright : UiKit.TextDim;
        }

        // A small picture of the fight screen: drag a control to move it in the real one.
        void BuildLayoutEditor(Transform tab)
        {
            Txt(tab, new Vector2(1f, 1f), new Vector2(-560f, -200f), new Vector2(620f, 30f), "LAYOUT  ·  DRAG ANY BUTTON TO MOVE IT", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            UiKit.Button(tab, "RESET LAYOUT", new Vector2(1f, 1f), new Vector2(-150f, -194f), new Vector2(220f, 76f), UiKit.ButtonStyle.Secondary, () => { GameSettings.ResetLayout(); RefreshLayoutEditor(); }, 26);
            var box = UiKit.Plate("Layout", tab, new Vector2(1f, 1f), new Vector2(-40f - LayoutW * 0.5f, -240f - LayoutH * 0.5f), new Vector2(LayoutW, LayoutH), 0.9f);
            box.gameObject.AddComponent<RectMask2D>();
            UiKit.Image(UiKit.Rect("Split", box, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(2f, LayoutH - 30f)), null, new Color(0.949f, 0.937f, 0.902f, 0.12f));
            // Each disc shows its button's own icon (text at this scale was 5 pt on a phone).
            string[] names = { "FIRE", "FIRE", "SPEC", "POWER", "ZOOM", "STICK" };
            string[] icons = { "fire", "fire", "special", "power", "zoom", null };
            for (int i = 0; i < GameSettings.LayoutItems; i++)
            {
                var d = UiKit.Rect(names[i], box, Vector2.zero, Vector2.zero, Vector2.one * 50f);
                UiKit.Image(d, UiKit.Disc, new Color(0.04f, 0.05f, 0.063f, 0.9f), true);
                Color ring = i == 0 || i == 1 || i == 2 ? UiKit.Accent : i == 3 ? UiKit.Cyan : UiKit.TextBright;
                UiKit.Child(d, "Ring", UiKit.RingThin, ring);
                var icon = icons[i] != null ? UiKit.Icon(icons[i]) : null;
                if (icon != null)
                {
                    var ic = UiKit.Rect("Icon", d, new Vector2(0.24f, 0.24f), new Vector2(0.76f, 0.76f), Vector2.zero, Vector2.zero);
                    UiKit.Image(ic, icon, i == 1 ? UiKit.AccentSoft : UiKit.TextBright);
                }
                else if (i == 5)
                {
                    // The stick: a knob in the middle of its ring.
                    var knob = UiKit.Rect("Knob", d, new Vector2(0.36f, 0.36f), new Vector2(0.64f, 0.64f), Vector2.zero, Vector2.zero);
                    UiKit.Image(knob, UiKit.Disc, new Color(0.949f, 0.937f, 0.902f, 0.8f));
                }
                var drag = d.gameObject.AddComponent<LayoutDrag>();
                drag.item = i;
                drag.onMoved = RefreshLayoutEditor;
                layoutDiscs[i] = d;
            }
            Txt(tab, new Vector2(1f, 1f), new Vector2(-40f - LayoutW * 0.5f, -240f - LayoutH - 50f), new Vector2(LayoutW, 60f),
                "Left of the line your thumb moves the robot. Right of it, drag anywhere to aim. FIRE, SPECIAL, POWER and ZOOM keep aiming while you hold them.", 28, UiKit.TextDim, TextAnchor.UpperLeft, 2);
            Button hints = null;
            hints = UiKit.Button(tab, "SHOW HINTS AGAIN", new Vector2(1f, 1f), new Vector2(-200f, -790f), new Vector2(320f, 76f), UiKit.ButtonStyle.Secondary,
                () => { ResetCoach(); hints.GetComponentInChildren<Text>().text = "HINTS ARE BACK"; }, 26);
        }

        void RefreshLayoutEditor()
        {
            bool left = GameSettings.LeftHanded;
            for (int i = 0; i < layoutDiscs.Length; i++)
            {
                var d = layoutDiscs[i];
                if (d == null) continue;
                bool stickSide = OnStickSide(i);
                Vector2 p = (i == 5 ? StickHome : ControlPos[i]) + GameSettings.LayoutOffset(i);
                bool rightCorner = stickSide == left;
                float x = rightCorner ? LayoutW - Mathf.Abs(p.x) * LayoutScale : Mathf.Abs(p.x) * LayoutScale;
                d.anchoredPosition = new Vector2(x, p.y * LayoutScale);
                float size = (i == 5 ? 320f : ControlSize[i] * GameSettings.ButtonSize) * LayoutScale;
                d.sizeDelta = new Vector2(size, size);
                d.gameObject.SetActive(i != 1 || GameSettings.SecondFire);
                d.GetComponent<LayoutDrag>().sign = left ? -1f : 1f;
            }
        }

        void RefreshSettings()
        {
            for (int i = 0; i < 4; i++)
            {
                settingsTabs[i].SetActive(i == settingsTab);
                bool on = i == settingsTab;
                settingsTabButtons[i].bg.color = on ? UiKit.Accent : new Color(0.09f, 0.105f, 0.12f, 0.9f);
                settingsTabButtons[i].label.color = on ? UiKit.Ink : UiKit.TextBright;
                var sh = settingsTabButtons[i].label.GetComponent<Shadow>();
                if (sh != null) sh.enabled = !on;
            }
            foreach (var r in settingsRefresh) r();
            RefreshLayoutEditor();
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
            GameSettings.Commit();
            settingsPanel.SetActive(false);
            if (settingsReturn != null) settingsReturn.SetActive(true);
        }

        // =====================================================================
        // Results
        // =====================================================================

        Text endCaption, endTitle, endSub, endEarned, endEarnedLine, endAgainText, endMenuText;
        readonly Text[] endTileValue = new Text[3];
        readonly Text[] endTileNote = new Text[3];
        readonly List<(GameObject go, Image bg, Text name, Text robot, Text damage, Text kills)> endRows = new List<(GameObject, Image, Text, Text, Text, Text)>();
        /// <summary>Orange left edge on your own row (as on your kills in the kill feed).</summary>
        readonly List<Image> endRowEdges = new List<Image>();
        Text endEnemyHead;
        GameObject endAgain;
        bool endNext;
        const int EndRowsPerTeam = 6;

        void BuildEnd()
        {
            endPanel = Screen("End");
            var root = endPanel.transform;
            var dim = UiKit.Fill("Dim", root);
            UiKit.Stretch(dim, -400f);
            UiKit.Image(dim, null, new Color(0.03f, 0.036f, 0.045f, 0.8f), true);
            var tl = new Vector2(0f, 1f);
            var mid = new Vector2(0.5f, 0.5f);

            endCaption = Txt(root, tl, new Vector2(490f, -95f), new Vector2(900f, 34f), "", 24, UiKit.AccentSoft, TextAnchor.MiddleLeft);
            endTitle = Txt(root, tl, new Vector2(490f, -215f), new Vector2(900f, 210f), "", 190, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
            endTitle.horizontalOverflow = HorizontalWrapMode.Overflow;
            endSub = Txt(root, tl, new Vector2(490f, -350f), new Vector2(900f, 70f), "", 27, UiKit.TextDim, TextAnchor.MiddleLeft, 2);

            string[] heads = { "DAMAGE DEALT", "DESTROYED", "BATTLE TIME" };
            for (int i = 0; i < 3; i++)
            {
                var tile = UiKit.Plate("Tile", root, tl, new Vector2(180f + i * 295f, -490f), new Vector2(280f, 160f), 0.86f);
                Txt(tile, mid, new Vector2(0f, 52f), new Vector2(230f, 26f), heads[i], 26, UiKit.TextDim, TextAnchor.MiddleLeft);
                endTileValue[i] = Txt(tile, mid, new Vector2(0f, 2f), new Vector2(230f, 64f), "", 54, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
                endTileNote[i] = Txt(tile, mid, new Vector2(0f, -54f), new Vector2(230f, 30f), "", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            }
            var earned = UiKit.Plate("Earned", root, tl, new Vector2(475f, -670f), new Vector2(870f, 150f), 0.86f);
            Txt(earned, mid, new Vector2(-255f, 38f), new Vector2(300f, 26f), "EARNED", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            endEarned = Txt(earned, mid, new Vector2(150f, 26f), new Vector2(510f, 60f), "", 46, UiKit.Yellow, TextAnchor.MiddleRight, 1);
            endEarnedLine = Txt(earned, mid, new Vector2(0f, -38f), new Vector2(810f, 30f), "", 26, UiKit.TextDim, TextAnchor.MiddleLeft);

            // Both teams, best damage first.
            var table = UiKit.Plate("Table", root, new Vector2(1f, 1f), new Vector2(-470f, -480f), new Vector2(860f, 800f), 0.86f);
            float y = 365f;
            TableHead(table, y, "YOUR TEAM", true);
            y -= 48f;
            for (int i = 0; i < EndRowsPerTeam * 2; i++)
            {
                if (i == EndRowsPerTeam)
                {
                    y -= 20f;
                    endEnemyHead = TableHead(table, y, "ENEMY TEAM", false);
                    y -= 48f;
                }
                var row = UiKit.Rect("Row", table, mid, new Vector2(0f, y), new Vector2(820f, 46f));
                var bg = UiKit.Image(row, null, Clear);
                endRowEdges.Add(UiKit.Image(UiKit.Rect("Edge", row, new Vector2(0f, 0.5f), new Vector2(2f, 0f), new Vector2(4f, 36f)), null, Clear));
                var name = Txt(row, mid, new Vector2(-220f, 0f), new Vector2(360f, 40f), "", 25, UiKit.TextBright, TextAnchor.MiddleLeft);
                var robot = Txt(row, mid, new Vector2(60f, 0f), new Vector2(240f, 40f), "", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
                var dmg = Txt(row, mid, new Vector2(245f, 0f), new Vector2(150f, 40f), "", 25, UiKit.TextBright, TextAnchor.MiddleRight);
                var kills = Txt(row, mid, new Vector2(360f, 0f), new Vector2(80f, 40f), "", 25, UiKit.TextBright, TextAnchor.MiddleRight);
                endRows.Add((row.gameObject, bg, name, robot, dmg, kills));
                y -= 50f;
            }

            // Primary action on the right, under the thumb, as on every other screen.
            var again = UiKit.Button(root, "BATTLE AGAIN", new Vector2(0f, 0f), new Vector2(590f, 105f), new Vector2(460f, 115f), UiKit.ButtonStyle.Primary,
                () =>
                {
                    ShowLoading();
                    if (NetSession.Online) match.ReturnToLobby();
                    else if (endNext) match.NextMission();
                    else match.Restart();
                }, 54);
            endAgain = again.gameObject;
            endAgainText = again.GetComponentInChildren<Text>();
            var menu = UiKit.Button(root, "HANGAR", new Vector2(0f, 0f), new Vector2(190f, 105f), new Vector2(300f, 115f), UiKit.ButtonStyle.Secondary,
                () =>
                {
                    ShowLoading();
                    if (NetSession.Online) match.QuitToMenu(); else match.ChangeRobot();
                }, 40);
            endMenuText = menu.GetComponentInChildren<Text>();
        }

        static Text TableHead(Transform table, float y, string team, bool columns)
        {
            var mid = new Vector2(0.5f, 0.5f);
            var t = Txt(table, mid, new Vector2(-220f, y), new Vector2(360f, 30f), team, 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            if (columns)
            {
                Txt(table, mid, new Vector2(60f, y), new Vector2(240f, 30f), "ROBOT", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
                Txt(table, mid, new Vector2(245f, y), new Vector2(150f, 30f), "DAMAGE", 26, UiKit.TextDim, TextAnchor.MiddleRight);
                Txt(table, mid, new Vector2(360f, y), new Vector2(80f, 30f), "KILLS", 26, UiKit.TextDim, TextAnchor.MiddleRight);
            }
            return t;
        }

        public void ShowEnd(bool won, string title, string sub, bool nextMission)
        {
            HideAll();
            endPanel.SetActive(true);
            GameAudio.SetCue(MusicCue.Results, 1.5f);

            endCaption.text = UiKit.Spaced(SetupCaption().Replace("  /  ", "  ·  "));
            endTitle.text = title;
            endTitle.color = won ? UiKit.TextBright : UiKit.Red;
            endTitle.fontSize = title.Length > 9 ? 130 : 200;
            endSub.text = sub;
            // Who finished you and from where: teaches armour angling without a tutorial.
            var mePlayer = match.Player;
            if (!won && mePlayer != null && mePlayer.IsDead && mePlayer.LastAttacker != null && mePlayer.LastAttacker != mePlayer)
                endSub.text = sub + "\nDestroyed by " + mePlayer.LastAttacker.displayName + (lastHitSide != null ? ", hit in the " + lastHitSide.ToLowerInvariant() + "." : ".");

            // Rows: the player's side on top, the other side below, most damage first.
            var mine = new List<BattleStats.Row>();
            var theirs = new List<BattleStats.Row>();
            foreach (var r in BattleStats.Rows) (r.team == 0 ? mine : theirs).Add(r);
            mine.Sort((a, b) => b.damage.CompareTo(a.damage));
            theirs.Sort((a, b) => b.damage.CompareTo(a.damage));
            BattleStats.Row me = mine.Find(r => r.player);
            for (int i = 0; i < endRows.Count; i++)
            {
                bool top = i < EndRowsPerTeam;
                var list = top ? mine : theirs;
                int k = top ? i : i - EndRowsPerTeam;
                var v = endRows[i];
                v.go.SetActive(k < list.Count);
                if (k >= list.Count) continue;
                var r = list[k];
                v.name.text = r.player ? "YOU" : r.name;
                v.name.color = top ? UiKit.Cyan : UiKit.Red;
                v.robot.text = r.robot;
                v.damage.text = Thousands(Mathf.RoundToInt(r.damage));
                v.kills.text = r.kills.ToString();
                v.bg.color = r.player ? new Color(1f, 0.478f, 0.102f, 0.16f) : Clear;
                endRowEdges[i].color = r.player ? UiKit.Accent : Clear;
            }
            endEnemyHead.gameObject.SetActive(theirs.Count > 0);

            float myDamage = me != null ? me.damage : 0f;
            int myKills = me != null ? me.kills : match.PlayerKills;
            bool best = me != null && mine.Count > 1 && mine[0] == me && myDamage > 0f;
            endTileValue[0].text = Thousands(Mathf.RoundToInt(myDamage));
            endTileNote[0].text = best ? "BEST IN TEAM" : "";
            endTileValue[1].text = myKills.ToString();
            endTileNote[1].text = myKills == 1 ? "ENEMY ROBOT" : "ENEMY ROBOTS";
            int secs = Mathf.Max(0, Mathf.RoundToInt(Time.time - BattleStats.StartTime));
            endTileValue[2].text = (secs / 60).ToString("00") + ":" + (secs % 60).ToString("00");
            endTileNote[2].text = "";

            endEarned.text = "+ " + Thousands(match.LastEarned) + " CREDITS";
            endEarnedLine.text = match.EarnedLine + "   ·   BALANCE " + Thousands(Upgrades.Credits);

            endNext = nextMission;
            endAgainText.text = nextMission ? "NEXT MISSION" : "BATTLE AGAIN";
            bool online = NetSession.Online;
            endAgain.SetActive(!online || NetSession.IsHost);
            if (online) endAgainText.text = "BACK TO ROOM";
            endMenuText.text = online ? "LEAVE" : "HANGAR";
            if (online && !NetSession.IsHost) endSub.text = sub + "\nWaiting for the host.";
        }
    }

    /// <summary>A control in the settings' layout picture: dragging it moves the real control.</summary>
    public class LayoutDrag : MonoBehaviour, IDragHandler, IEndDragHandler, IInitializePotentialDragHandler
    {
        public int item;
        /// <summary>-1 when the layout is mirrored for a left-handed player.</summary>
        public float sign = 1f;
        public System.Action onMoved;

        public void OnInitializePotentialDrag(PointerEventData e) => e.useDragThreshold = false;

        public void OnDrag(PointerEventData e)
        {
            var canvas = GetComponentInParent<Canvas>();
            float k = canvas != null ? canvas.rootCanvas.scaleFactor : 1f;
            const float layoutScale = 400f / 1080f;
            Vector2 d = e.delta / Mathf.Max(0.01f, k) / layoutScale;
            GameSettings.SetLayoutOffset(item, GameSettings.LayoutOffset(item) + new Vector2(d.x * sign, d.y), false);
            onMoved?.Invoke();
        }

        public void OnEndDrag(PointerEventData e)
        {
            GameSettings.SetLayoutOffset(item, GameSettings.LayoutOffset(item));
        }
    }
}
