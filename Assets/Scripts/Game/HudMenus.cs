using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// The screens outside a fight: the hangar (home), choose battle and the workshop.
    /// The hangar is the home screen: the robot stands in the middle, BATTLE is one tap
    /// away, and everything else opens from the buttons on the left.
    /// </summary>
    public partial class Hud
    {
        GameObject battlePanel, workshopPanel;

        static readonly Color PlateFill = new Color(0.07f, 0.082f, 0.098f, 0.9f);
        static readonly Color PlateLine = new Color(0.949f, 0.937f, 0.902f, 0.22f);
        static readonly Color PickFill = new Color(0.3f, 0.165f, 0.07f, 0.94f);
        static readonly Color Clear = new Color(0f, 0f, 0f, 0f);

        // =====================================================================
        // Small builders
        // =====================================================================

        /// <summary>Text in its own box. style 0 = label, 1 = title, 2 = body.</summary>
        static Text Txt(Transform parent, Vector2 anchor, Vector2 pos, Vector2 size, string text, int fontSize, Color color, TextAnchor align, int style = 0)
        {
            var rt = UiKit.Rect("T", parent, anchor, pos, size);
            Text t = style == 1 ? UiKit.Title(rt, text, fontSize, color) : style == 2 ? UiKit.Body(rt, text, fontSize, color, align) : UiKit.Label(rt, text, fontSize, color, align, true);
            t.alignment = align;
            t.supportRichText = true;
            return t;
        }

        /// <summary>A flat plate you can press; bg and edge are returned so it can show as picked.</summary>
        static Button PlateButton(Transform parent, Vector2 anchor, Vector2 pos, Vector2 size, UnityEngine.Events.UnityAction onClick, out Image bg, out Image edge)
        {
            var rt = UiKit.Rect("Plate", parent, anchor, pos, size);
            bg = UiKit.Image(rt, UiKit.Chamfer, PlateFill, true);
            edge = UiKit.Child(rt, "Edge", UiKit.ChamferOutline, PlateLine);
            var btn = rt.gameObject.AddComponent<Button>();
            btn.targetGraphic = bg;
            var c = btn.colors;
            c.highlightedColor = new Color(1.12f, 1.12f, 1.12f);
            c.pressedColor = new Color(0.8f, 0.8f, 0.8f);
            c.selectedColor = new Color(1.3f, 1.3f, 1.3f); // gamepad focus
            c.fadeDuration = 0.06f;
            btn.colors = c;
            btn.onClick.AddListener(() => GameAudio.Play2D(Sfx.UiClick));
            if (onClick != null) btn.onClick.AddListener(onClick);
            return btn;
        }

        static void Pick(Image bg, Image edge, bool on)
        {
            bg.color = on ? PickFill : PlateFill;
            edge.color = on ? UiKit.Accent : PlateLine;
        }

        /// <summary>Turns a box into a scrolling list; returns the content to fill (top-left origin).</summary>
        static RectTransform Scroller(RectTransform view, bool horizontal, out ScrollRect scroll)
        {
            UiKit.Image(view, null, Clear, true);
            view.gameObject.AddComponent<RectMask2D>();
            var content = UiKit.Rect("Content", view, new Vector2(0f, 1f), Vector2.zero, Vector2.zero);
            content.pivot = new Vector2(0f, 1f);
            scroll = view.gameObject.AddComponent<ScrollRect>();
            scroll.content = content;
            scroll.viewport = view;
            scroll.horizontal = horizontal;
            scroll.vertical = !horizontal;
            scroll.movementType = ScrollRect.MovementType.Clamped;
            scroll.scrollSensitivity = 40f;
            return content;
        }

        static string Thousands(int n) => n.ToString("N0", System.Globalization.CultureInfo.InvariantCulture).Replace(',', ' ');

        static string CreditsText() => "<color=#FFC857>" + Thousands(Upgrades.Credits) + "</color>  <size=28><color=#F2EFE6B8>CREDITS</color></size>";

        // =====================================================================
        // Hangar (home)
        // =====================================================================

        int hangarIndex;
        Loadout hLoadout;
        WeaponId hFocus;
        Text hDesc;
        Text hName, hRole, hCredits, hModeName, hModeMap, hMain, hSpecial, hPower, navMissionsSub;
        readonly RectTransform[] hStatFill = new RectTransform[4];
        readonly Text[] hStatVal = new Text[4];
        readonly List<(Image bg, Image edge)> rosterCards = new List<(Image, Image)>();
        ScrollRect rosterScroll;
        /// <summary>The mode BATTLE starts; missions are started from their own screen.</summary>
        static GameMode lastSkirmish = GameMode.TeamBattle;

        void BuildHome()
        {
            hangarPanel = Screen("Home");
            menuPanel = hangarPanel;
            var root = hangarPanel.transform;

            // Darken the floor so the roster and the robot's name read over the 3D scene.
            var fade = UiKit.Rect("Fade", root, new Vector2(0f, 0f), new Vector2(1f, 0.42f), Vector2.zero, Vector2.zero);
            fade.offsetMin = new Vector2(-400f, -400f); fade.offsetMax = new Vector2(400f, 0f);
            UiKit.Image(fade, UiKit.VGrad, new Color(0.03f, 0.038f, 0.05f, 0.9f));

            // Drag on the robot to turn it.
            var spin = UiKit.Rect("Spin", root, new Vector2(0.27f, 0.2f), new Vector2(0.6f, 1f), Vector2.zero, Vector2.zero);
            UiKit.Image(spin, null, Clear, true);
            spin.gameObject.AddComponent<DragSpin>().onDrag = dx => match.SpinPreview(dx * 0.3f);

            // Logo, top left.
            var badge = Resources.Load<Sprite>("UI/LogoBadge");
            if (badge != null)
                UiKit.Image(UiKit.Rect("Badge", root, new Vector2(0f, 1f), new Vector2(110f, -105f), new Vector2(150f, 150f)), badge, Color.white).preserveAspect = true;
            var word = Txt(root, new Vector2(0f, 1f), new Vector2(350f, -105f), new Vector2(300f, 130f), "WAR <color=#FF7A1A>OF</color>\nROBOTS", 48, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
            word.lineSpacing = 0.78f;

            // Where to go from here.
            NavItem(root, 0, "workshop", "WORKSHOP", "Guns and upgrades", ShowWorkshop);
            navMissionsSub = NavItem(root, 1, "missions", "MISSIONS", "", ShowMissionSelect);
            NavItem(root, 2, "online", "ONLINE", "Play with friends", () => ShowOnline());

            // Credits and settings, top right.
            UiKit.IconButton(root, UiKit.Icon("settings"), "S", new Vector2(1f, 1f), new Vector2(-85f, -80f), 90f, () => OpenSettings(hangarPanel));
            var cr = UiKit.Plate("Credits", root, new Vector2(1f, 1f), new Vector2(-320f, -80f), new Vector2(340f, 90f), 0.82f);
            hCredits = Txt(cr, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(320f, 60f), "", 34, UiKit.TextBright, TextAnchor.MiddleCenter);

            // The chosen robot's numbers and fit.
            var st = UiKit.Plate("Stats", root, new Vector2(1f, 1f), new Vector2(-400f, -375f), new Vector2(720f, 450f), 0.82f);
            string[] names = { "ARMOUR", "SPEED", "FIREPOWER", "RANGE" };
            Color[] cols = { UiKit.Green, UiKit.Cyan, UiKit.Accent, UiKit.Yellow };
            var mid = new Vector2(0.5f, 0.5f);
            for (int i = 0; i < 4; i++)
            {
                float y = 175f - i * 52f;
                Txt(st, mid, new Vector2(-230f, y), new Vector2(200f, 40f), names[i], 26, UiKit.TextDim, TextAnchor.MiddleLeft);
                hStatFill[i] = UiKit.Bar(st, mid, new Vector2(20f, y), new Vector2(290f, 8f), cols[i], out _);
                hStatVal[i] = Txt(st, mid, new Vector2(255f, y), new Vector2(150f, 40f), "", 28, UiKit.TextBright, TextAnchor.MiddleRight);
            }
            UiKit.Image(UiKit.Rect("Line", st, mid, new Vector2(0f, -17f), new Vector2(660f, 2f)), null, new Color(0.949f, 0.937f, 0.902f, 0.16f));
            hMain = FitRow(st, "MAIN", -62f);
            hSpecial = FitRow(st, "SPECIAL", -114f);
            hPower = FitRow(st, "POWER", -166f);

            // What BATTLE will start, and BATTLE itself.
            var modeBtn = PlateButton(root, new Vector2(1f, 0f), new Vector2(-400f, 416f), new Vector2(720f, 100f), ShowChooseBattle, out _, out _);
            hModeName = Txt(modeBtn.transform, mid, new Vector2(-80f, 16f), new Vector2(500f, 44f), "", 36, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
            hModeMap = Txt(modeBtn.transform, mid, new Vector2(-80f, -26f), new Vector2(500f, 30f), "", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            Txt(modeBtn.transform, mid, new Vector2(255f, 0f), new Vector2(150f, 40f), "CHANGE", 26, UiKit.Accent, TextAnchor.MiddleRight);
            UiKit.Button(root, "BATTLE", new Vector2(1f, 0f), new Vector2(-400f, 270f), new Vector2(720f, 160f), UiKit.ButtonStyle.Primary,
                () => match.StartMatch(RobotCatalog.All[hangarIndex].type), 100);

            // The robot's name, large, beside it.
            // It takes the room between the left buttons and the right column, whatever the screen's width.
            hRole = Txt(root, new Vector2(0f, 0f), new Vector2(940f, 425f), new Vector2(800f, 40f), "", 27, UiKit.AccentSoft, TextAnchor.MiddleLeft);
            hName = Txt(root, new Vector2(0f, 0f), new Vector2(940f, 305f), new Vector2(800f, 190f), "", 170, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
            var nameBox = (RectTransform)hName.transform.parent;
            nameBox.anchorMin = new Vector2(0f, 0f); nameBox.anchorMax = new Vector2(1f, 0f);
            nameBox.offsetMin = new Vector2(540f, 210f); nameBox.offsetMax = new Vector2(-790f, 400f);
            hName.resizeTextForBestFit = true;
            hName.resizeTextMinSize = 60;
            hName.resizeTextMaxSize = hName.fontSize;
            // Maker and role on one line (shrinks to fit), and a short description under the name.
            hRole.resizeTextForBestFit = true;
            hRole.resizeTextMinSize = 16;
            hRole.resizeTextMaxSize = hRole.fontSize;
            hDesc = Txt(root, new Vector2(0f, 0f), new Vector2(940f, 196f), new Vector2(800f, 54f), "", 22, UiKit.TextDim, TextAnchor.UpperLeft, 2);
            var descBox = (RectTransform)hDesc.transform.parent;
            descBox.anchorMin = new Vector2(0f, 0f); descBox.anchorMax = new Vector2(1f, 0f);
            descBox.offsetMin = new Vector2(540f, 170f); descBox.offsetMax = new Vector2(-790f, 224f);
            hDesc.resizeTextForBestFit = true;
            hDesc.resizeTextMinSize = 14;
            hDesc.resizeTextMaxSize = hDesc.fontSize;

            // Every robot in one strip along the bottom: swipe, tap to pick.
            var view = UiKit.Rect("Roster", root, new Vector2(0f, 0f), new Vector2(1f, 0f), new Vector2(0f, 100f), new Vector2(-80f, 140f));
            var content = Scroller(view, true, out rosterScroll);
            var all = RobotCatalog.All;
            content.sizeDelta = new Vector2(all.Count * 316f - 16f, 140f);
            for (int i = 0; i < all.Count; i++)
            {
                int idx = i;
                var card = PlateButton(content, new Vector2(0f, 1f), new Vector2(i * 316f + 150f, -70f), new Vector2(300f, 140f), () => SelectRobot(idx), out var bg, out var edge);
                Txt(card.transform, mid, new Vector2(0f, 26f), new Vector2(250f, 46f), all[i].name, 36, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
                var role = Txt(card.transform, mid, new Vector2(0f, -32f), new Vector2(250f, 30f), all[i].role, 26, UiKit.TextDim, TextAnchor.MiddleLeft);
                role.horizontalOverflow = HorizontalWrapMode.Overflow;
                rosterCards.Add((bg, edge));
            }
            UiKit.ScrollHint(rosterScroll, true, new Color(0.03f, 0.038f, 0.05f, 0.9f));
        }

        static Text NavItem(Transform root, int i, string icon, string title, string sub, UnityEngine.Events.UnityAction act)
        {
            var b = PlateButton(root, new Vector2(0f, 1f), new Vector2(270f, -278f - i * 152f), new Vector2(460f, 134f), act, out _, out _);
            UiKit.Image(UiKit.Rect("Icon", b.transform, new Vector2(0f, 0.5f), new Vector2(66f, 0f), new Vector2(56f, 56f)), UiKit.Icon(icon), UiKit.TextBright);
            Txt(b.transform, new Vector2(0f, 0.5f), new Vector2(280f, 20f), new Vector2(320f, 50f), title, 40, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
            return Txt(b.transform, new Vector2(0f, 0.5f), new Vector2(280f, -26f), new Vector2(320f, 34f), sub, 24, UiKit.TextDim, TextAnchor.MiddleLeft, 2);
        }

        static Text FitRow(Transform plate, string label, float y)
        {
            var mid = new Vector2(0.5f, 0.5f);
            Txt(plate, mid, new Vector2(-230f, y), new Vector2(200f, 40f), label, 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            var t = Txt(plate, mid, new Vector2(90f, y), new Vector2(480f, 40f), "", 28, UiKit.TextBright, TextAnchor.MiddleRight);
            t.resizeTextForBestFit = true;
            t.resizeTextMinSize = UiKit.MinFitPx;
            t.resizeTextMaxSize = t.fontSize;
            return t;
        }

        void SelectRobot(int index)
        {
            if (index == hangarIndex) return;
            var info = RobotCatalog.All[index];
            FillHangar(info);
            match.PreviewRobot(info);
            GameAudio.Play2D(Sfx.UiSelectRobot, 0.12f);
        }

        void FillHangar(RobotInfo info)
        {
            hangarIndex = Mathf.Max(0, RobotCatalog.All.IndexOf(info));
            hName.text = info.name;
            hRole.text = string.IsNullOrEmpty(info.brand) ? UiKit.Spaced(info.role) : UiKit.Spaced(info.brand) + "   ·   " + UiKit.Spaced(info.role);
            if (hDesc != null) hDesc.text = info.description;
            hLoadout = Loadout.ForPlayer(info.type);
            int hp = Mathf.RoundToInt(Balance.Health(info.type));
            float[] v = { hp / 4000f, info.speed, info.firepower, info.range };
            for (int i = 0; i < 4; i++)
            {
                SetFill(hStatFill[i], v[i]);
                hStatVal[i].text = i == 0 ? Thousands(hp) : Mathf.RoundToInt(v[i] * 100f).ToString();
            }
            hMain.text = Loadout.Info(hLoadout.primary).name;
            hSpecial.text = Loadout.Info(hLoadout.special).name;
            string power = Superpower.Describe(info.type);
            int colon = power.IndexOf(':');
            hPower.text = colon > 0 ? power.Substring(0, colon) : power;
            hCredits.text = CreditsText();
            for (int i = 0; i < rosterCards.Count; i++) Pick(rosterCards[i].bg, rosterCards[i].edge, i == hangarIndex);
        }

        public void ShowHangar(RobotInfo info)
        {
            HideAll();
            if (MatchSetup.Mode == GameMode.Mission) MatchSetup.Mode = lastSkirmish;
            FillHangar(info);
            RefreshModePlate();
            int done = Mathf.Min(MatchSetup.MissionsCompleted, MatchSetup.Missions.Count);
            navMissionsSub.text = done + " of " + MatchSetup.Missions.Count + " complete";
            hangarPanel.SetActive(true);
            // Bring the chosen robot's card into view.
            int n = RobotCatalog.All.Count;
            rosterScroll.horizontalNormalizedPosition = n > 1 ? Mathf.Clamp01((hangarIndex - 2f) / Mathf.Max(1f, n - 6f)) : 0f;
            GameAudio.PlayMusic(0.9f);
            GameAudio.PlayAmbience(false);
        }

        /// <summary>Home. Every back arrow ends here.</summary>
        public void ShowMenu()
        {
            if (match.Current == MatchManager.State.Menu || match.Current == MatchManager.State.Hangar) match.OpenHangar();
            else ShowHangar(RobotCatalog.All[hangarIndex]);
        }

        void RefreshModePlate()
        {
            var mode = MatchSetup.Modes.Find(m => m.mode == MatchSetup.Mode);
            hModeName.text = mode != null ? mode.name + "  <color=#F2EFE6B8>" + mode.tagline + "</color>" : "";
            hModeMap.text = MatchSetup.Maps.Find(m => m.map == MatchSetup.Map)?.name ?? "";
        }

        // =====================================================================
        // Choose battle: mode on the left, map on the right
        // =====================================================================

        Text cbDesc;
        readonly List<(GameMode mode, Image bg, Image edge)> cbModes = new List<(GameMode, Image, Image)>();
        readonly List<(MapId map, Image edge, GameObject tag)> cbMaps = new List<(MapId, Image, GameObject)>();

        void BuildChooseBattle()
        {
            battlePanel = SelectScreen("Battle", "CHOOSE BATTLE", () => ShowMenu(), "MODE ON THE LEFT, MAP ON THE RIGHT, THEN DEPLOY");
            var root = battlePanel.transform;
            var mid = new Vector2(0.5f, 0.5f);

            int row = 0;
            foreach (var info in MatchSetup.Modes)
            {
                if (info.mode == GameMode.Mission) continue;
                var m = info.mode;
                var b = PlateButton(root, new Vector2(0f, 1f), new Vector2(270f, -205f - row * 98f), new Vector2(460f, 86f), () => { MatchSetup.Mode = m; lastSkirmish = m; RefreshBattle(); }, out var bg, out var edge);
                // Name over tagline (side by side they collided once the tagline was readable).
                Txt(b.transform, mid, new Vector2(-15f, 14f), new Vector2(380f, 40f), info.name, 32, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
                var tag = Txt(b.transform, mid, new Vector2(-15f, -24f), new Vector2(380f, 30f), info.tagline, 26, UiKit.TextDim, TextAnchor.MiddleLeft);
                tag.horizontalOverflow = HorizontalWrapMode.Overflow;
                cbModes.Add((m, bg, edge));
                row++;
            }

            // Map photos fill the rest of the screen, two to a row.
            var grid = UiKit.Rect("Maps", root, new Vector2(0f, 0f), new Vector2(1f, 1f), Vector2.zero, Vector2.zero);
            grid.offsetMin = new Vector2(530f, 190f);
            grid.offsetMax = new Vector2(-40f, -155f);
            var maps = MatchSetup.Maps;
            int rows = (maps.Count + 1) / 2;
            for (int i = 0; i < maps.Count; i++)
            {
                var info = maps[i];
                int cx = i % 2, cy = i / 2;
                var card = UiKit.Rect("Map", grid, new Vector2(cx * 0.5f, 1f - (cy + 1f) / rows), new Vector2(cx * 0.5f + 0.5f, 1f - (float)cy / rows), Vector2.zero, Vector2.zero);
                card.offsetMin = new Vector2(8f, 8f);
                card.offsetMax = new Vector2(-8f, -8f);
                var bg = UiKit.Image(card, null, new Color(0.1f, 0.115f, 0.13f, 1f), true);
                card.gameObject.AddComponent<RectMask2D>();
                var photo = Resources.Load<Sprite>("UI/Maps/" + MapData.FileFor(info.map));
                if (photo != null)
                {
                    var ph = UiKit.Fill("Photo", card);
                    UiKit.Image(ph, photo, Color.white);
                    var fit = ph.gameObject.AddComponent<AspectRatioFitter>();
                    fit.aspectMode = AspectRatioFitter.AspectMode.EnvelopeParent;
                    fit.aspectRatio = photo.rect.width / photo.rect.height;
                }
                var shade = UiKit.Rect("Shade", card, new Vector2(0f, 0f), new Vector2(1f, 0.5f), Vector2.zero, Vector2.zero);
                UiKit.Image(shade, UiKit.VGrad, new Color(0.02f, 0.025f, 0.03f, 0.92f));
                Txt(card, new Vector2(0f, 0f), new Vector2(330f, 70f), new Vector2(600f, 54f), info.name, 44, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
                // The place's name in the story, small under the map name.
                Txt(card, new Vector2(0f, 0f), new Vector2(330f, 28f), new Vector2(600f, 30f), UiKit.Spaced(info.site ?? ""), 21, UiKit.TextDim, TextAnchor.MiddleLeft);
                var edge = UiKit.Child(card, "Edge", UiKit.ChamferOutline, PlateLine);
                var tag = UiKit.Rect("Tag", card, new Vector2(1f, 1f), new Vector2(-84f, -34f), new Vector2(140f, 36f));
                UiKit.Image(tag, null, UiKit.Accent);
                UiKit.Label(tag, "SELECTED", 26, UiKit.Ink, TextAnchor.MiddleCenter, true).GetComponent<Shadow>().enabled = false;
                var btn = card.gameObject.AddComponent<Button>();
                btn.targetGraphic = bg;
                var map = info.map;
                btn.onClick.AddListener(() => { GameAudio.Play2D(Sfx.UiClick); MatchSetup.Map = map; RefreshBattle(); });
                cbMaps.Add((map, edge, tag.gameObject));
            }

            var desc = UiKit.Rect("Desc", root, new Vector2(0f, 0f), new Vector2(1f, 0f), Vector2.zero, Vector2.zero);
            desc.offsetMin = new Vector2(540f, 40f);
            desc.offsetMax = new Vector2(-720f, 170f);
            cbDesc = UiKit.Body(desc, "", 28, UiKit.TextDim, TextAnchor.MiddleLeft);
            UiKit.Button(root, "RANDOM MAP", new Vector2(1f, 0f), new Vector2(-570f, 105f), new Vector2(240f, 110f), UiKit.ButtonStyle.Secondary,
                () => { MatchSetup.Map = maps[Random.Range(0, maps.Count)].map; RefreshBattle(); }, 30);
            UiKit.Button(root, "DEPLOY", new Vector2(1f, 0f), new Vector2(-235f, 105f), new Vector2(390f, 110f), UiKit.ButtonStyle.Primary,
                () => match.StartMatch(RobotCatalog.All[hangarIndex].type), 58);
        }

        void ShowChooseBattle()
        {
            HideAll();
            if (MatchSetup.Mode == GameMode.Mission) MatchSetup.Mode = lastSkirmish;
            RefreshBattle();
            battlePanel.SetActive(true);
        }

        void RefreshBattle()
        {
            foreach (var (mode, bg, edge) in cbModes) Pick(bg, edge, mode == MatchSetup.Mode);
            foreach (var (map, edge, tag) in cbMaps)
            {
                bool on = map == MatchSetup.Map;
                edge.color = on ? UiKit.Accent : PlateLine;
                tag.SetActive(on);
            }
            string mdesc = MatchSetup.Modes.Find(m => m.mode == MatchSetup.Mode)?.description ?? "";
            string map2 = MatchSetup.Maps.Find(m => m.map == MatchSetup.Map)?.description ?? "";
            cbDesc.text = "<color=#F2EFE6>" + mdesc + "</color>\n" + map2;
        }

        // =====================================================================
        // Workshop: fit guns and upgrade them
        // =====================================================================

        int wsSlot;
        Text wsSub, wsCredits, wsListHead, wsUpTitle, wsUpStats, wsUpLabel;
        Button wsUpButton;
        readonly Text[] wsSlotValue = new Text[3];
        readonly (Image bg, Image edge)[] wsSlotPlate = new (Image, Image)[3];
        RectTransform wsContent;
        ScrollRect wsScroll;

        void BuildWorkshop()
        {
            workshopPanel = Screen("Workshop");
            var root = workshopPanel.transform;
            var mid = new Vector2(0.5f, 0.5f);

            var spin = UiKit.Rect("Spin", root, new Vector2(0.27f, 0f), new Vector2(0.6f, 1f), Vector2.zero, Vector2.zero);
            UiKit.Image(spin, null, Clear, true);
            spin.gameObject.AddComponent<DragSpin>().onDrag = dx => match.SpinPreview(dx * 0.3f);

            UiKit.IconButton(root, UiKit.Icon("back"), "<", new Vector2(0f, 1f), new Vector2(85f, -80f), 90f, () => ShowMenu());
            Txt(root, new Vector2(0f, 1f), new Vector2(560f, -66f), new Vector2(800f, 70f), "WORKSHOP", 50, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
            wsSub = Txt(root, new Vector2(0f, 1f), new Vector2(560f, -116f), new Vector2(800f, 30f), "", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            var cr = UiKit.Plate("Credits", root, new Vector2(1f, 1f), new Vector2(-210f, -80f), new Vector2(340f, 90f), 0.82f);
            wsCredits = Txt(cr, mid, Vector2.zero, new Vector2(320f, 60f), "", 34, UiKit.TextBright, TextAnchor.MiddleCenter);

            // The robot's three slots.
            string[] slots = { "MAIN GUN", "SPECIAL", "POWER" };
            for (int i = 0; i < 3; i++)
            {
                int idx = i;
                var b = PlateButton(root, new Vector2(0f, 1f), new Vector2(270f, -225f - i * 128f), new Vector2(460f, 112f), () => { wsSlot = idx; RefreshWorkshop(); }, out var bg, out var edge);
                Txt(b.transform, mid, new Vector2(0f, 28f), new Vector2(400f, 26f), slots[i], 26, UiKit.AccentSoft, TextAnchor.MiddleLeft);
                wsSlotValue[i] = Txt(b.transform, mid, new Vector2(0f, -14f), new Vector2(400f, 46f), "", 36, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
                wsSlotValue[i].resizeTextForBestFit = true;
                wsSlotValue[i].resizeTextMinSize = UiKit.MinFitPx;
                wsSlotValue[i].resizeTextMaxSize = wsSlotValue[i].fontSize;
                wsSlotPlate[i] = (bg, edge);
            }

            // Upgrade the weapon in the picked slot with credits earned in battle.
            var up = UiKit.Plate("Upgrade", root, new Vector2(0f, 0f), new Vector2(270f, 185f), new Vector2(460f, 290f), 0.86f);
            wsUpTitle = Txt(up, mid, new Vector2(0f, 110f), new Vector2(400f, 30f), "", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            wsUpStats = Txt(up, mid, new Vector2(0f, 30f), new Vector2(400f, 120f), "", 27, UiKit.TextBright, TextAnchor.MiddleLeft);
            wsUpStats.lineSpacing = 1.05f;
            wsUpButton = UiKit.Button(up, "UPGRADE", mid, new Vector2(0f, -92f), new Vector2(400f, 80f), UiKit.ButtonStyle.Secondary, BuyUpgrade, 30);
            wsUpLabel = wsUpButton.GetComponentInChildren<Text>();
            wsUpLabel.color = UiKit.Accent;

            // Everything that fits the picked slot.
            wsListHead = Txt(root, new Vector2(1f, 1f), new Vector2(-380f, -152f), new Vector2(680f, 30f), "", 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            var view = UiKit.Rect("List", root, new Vector2(1f, 0f), new Vector2(1f, 1f), Vector2.zero, Vector2.zero);
            view.offsetMin = new Vector2(-720f, 185f);
            view.offsetMax = new Vector2(-40f, -195f);
            wsContent = Scroller(view, false, out wsScroll);
            UiKit.ScrollHint(wsScroll, false, new Color(0.03f, 0.038f, 0.05f, 0.85f));

            UiKit.Button(root, "DONE", new Vector2(1f, 0f), new Vector2(-235f, 100f), new Vector2(390f, 110f), UiKit.ButtonStyle.Primary, () => ShowMenu(), 58);
        }

        void ShowWorkshop()
        {
            HideAll();
            wsSlot = 0;
            RefreshWorkshop();
            workshopPanel.SetActive(true);
        }

        void RefreshWorkshop()
        {
            var info = RobotCatalog.All[hangarIndex];
            hLoadout = Loadout.ForPlayer(info.type);
            wsSub.text = info.name + "  ·  TAP A SLOT, THEN PICK WHAT TO FIT";
            wsCredits.text = CreditsText();
            wsSlotValue[0].text = Loadout.Info(hLoadout.primary).name;
            wsSlotValue[1].text = Loadout.Info(hLoadout.special).name;
            string power = Superpower.Describe(info.type);
            int colon = power.IndexOf(':');
            wsSlotValue[2].text = colon > 0 ? power.Substring(0, colon) : power;
            for (int i = 0; i < 3; i++) Pick(wsSlotPlate[i].bg, wsSlotPlate[i].edge, i == wsSlot);

            for (int i = wsContent.childCount - 1; i >= 0; i--) Destroy(wsContent.GetChild(i).gameObject);
            var more = wsScroll.GetComponentInChildren<ScrollHintRefresh>(true);
            if (more != null) more.Again();
            var mid = new Vector2(0.5f, 0.5f);
            bool isPower = wsSlot == 2;
            wsUpButton.gameObject.SetActive(!isPower);
            if (isPower)
            {
                wsListHead.text = "POWER  ·  BUILT INTO THIS ROBOT";
                var p = UiKit.Plate("Power", wsContent, new Vector2(0f, 1f), new Vector2(340f, -110f), new Vector2(680f, 220f), 0.86f);
                UiKit.Body(UiKit.Rect("T", p, mid, Vector2.zero, new Vector2(620f, 190f)), power, 27, UiKit.TextBright, TextAnchor.MiddleLeft);
                wsContent.sizeDelta = new Vector2(680f, 220f);
                wsUpTitle.text = "POWER";
                wsUpStats.text = "Every robot has its own power.\nIt cannot be swapped or upgraded.";
                return;
            }

            bool special = wsSlot == 1;
            var list = Loadout.Choices(special);
            var fitted = special ? hLoadout.special : hLoadout.primary;
            hFocus = fitted;
            wsListHead.text = (special ? "SPECIALS" : "MAIN GUNS") + "  ·  " + list.Count;
            const float rowH = 168f, gap = 12f;
            for (int i = 0; i < list.Count; i++)
            {
                var id = list[i];
                var w = Loadout.Info(id);
                var b = PlateButton(wsContent, new Vector2(0f, 1f), new Vector2(340f, -(i * (rowH + gap) + rowH * 0.5f)), new Vector2(680f, rowH), () => FitWeapon(special, id), out var bg, out var edge);
                Pick(bg, edge, id == fitted);
                // Name, two lines of blurb, then the three bars (row 168 high: +52 / +2 / -54).
                Txt(b.transform, mid, new Vector2(-70f, 52f), new Vector2(500f, 40f), w.name, 32, UiKit.TextBright, TextAnchor.MiddleLeft, 1);
                Txt(b.transform, mid, new Vector2(230f, 54f), new Vector2(180f, 30f), id == fitted ? "FITTED" : "LEVEL " + (Upgrades.Level(id) + 1), 26, id == fitted ? UiKit.Accent : UiKit.TextDim, TextAnchor.MiddleRight);
                var blurb = UiKit.Body(UiKit.Rect("T", b.transform, mid, new Vector2(0f, 2f), new Vector2(640f, 64f)), w.blurb, 28, UiKit.TextDim, TextAnchor.MiddleLeft);
                blurb.resizeTextForBestFit = true;
                blurb.resizeTextMinSize = UiKit.MinFitPx - 2;
                blurb.resizeTextMaxSize = blurb.fontSize;
                MiniBar(b.transform, "DMG", -320f, w.damage);
                MiniBar(b.transform, "RATE", -100f, w.rate);
                MiniBar(b.transform, "RNG", 120f, w.reach);
            }
            wsContent.sizeDelta = new Vector2(680f, list.Count * (rowH + gap) - gap);

            int level = Upgrades.Level(fitted);
            wsUpTitle.text = Loadout.Info(fitted).name + "  ·  LEVEL " + (level + 1) + " OF " + (WeaponStats.MaxLevel + 1);
            string hit = Mathf.RoundToInt(WeaponStats.Hit(fitted, level)) + (fitted == WeaponId.Flamethrower ? " per second" : " per hit");
            var mag = Magazines.For(fitted);
            string magText = mag.rounds <= 0 ? "No magazine" : fitted == WeaponId.Flamethrower ? (mag.rounds / 10) + " s of fuel" : "Magazine " + mag.rounds;
            wsUpStats.text = "Damage " + hit + "\n" + Mathf.RoundToInt(WeaponStats.Dps(fitted, level)) + " damage per second\n" + magText;
            int cost = Upgrades.NextCost(fitted);
            wsUpLabel.text = cost < 0 ? "MAX LEVEL" : "UPGRADE  ·  " + Thousands(cost);
            wsUpButton.interactable = cost >= 0 && Upgrades.Credits >= cost;
            wsUpLabel.color = wsUpButton.interactable ? UiKit.Accent : UiKit.TextDim;
        }

        static void MiniBar(Transform row, string label, float x, float value)
        {
            var mid = new Vector2(0.5f, 0.5f);
            Txt(row, mid, new Vector2(x + 32f, -54f), new Vector2(64f, 30f), label, 26, UiKit.TextDim, TextAnchor.MiddleLeft);
            var fill = UiKit.Bar(row, mid, new Vector2(x + 127f, -54f), new Vector2(116f, 6f), UiKit.TextBright, out _);
            SetFill(fill, value);
        }

        void FitWeapon(bool special, WeaponId id)
        {
            var info = RobotCatalog.All[hangarIndex];
            if (special) hLoadout.special = id; else hLoadout.primary = id;
            Loadout.SavePlayer(info.type, hLoadout);
            match.PreviewRobot(info);
            GameAudio.Play2D(Sfx.UiFitWeapon, 0.15f);
            float keep = wsScroll.verticalNormalizedPosition;
            RefreshWorkshop();
            wsScroll.verticalNormalizedPosition = keep;
        }

        void BuyUpgrade()
        {
            if (Upgrades.TryBuy(hFocus))
            {
                GameAudio.Play2D(Sfx.UiUpgrade, 0.2f);
                Announce("UPGRADED " + Loadout.Info(hFocus).name, UiKit.Yellow);
            }
            RefreshWorkshop();
        }
    }
}
