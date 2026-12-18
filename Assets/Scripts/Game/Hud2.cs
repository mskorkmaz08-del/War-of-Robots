using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// Mode, map and mission selection screens, and the team part of the fight HUD:
    /// score/status, team pips, objective, markers over points and robots, announcements.
    /// </summary>
    public partial class Hud
    {
        GameObject missionPanel;

        /// <summary>A full screen over the hangar with a back arrow and a title, top left.</summary>
        GameObject SelectScreen(string name, string title, UnityEngine.Events.UnityAction back, string sub = null)
        {
            var panel = Screen(name);
            var dim = UiKit.Fill("Dim", panel.transform);
            UiKit.Stretch(dim, -400f);
            UiKit.Image(dim, null, new Color(0.035f, 0.043f, 0.055f, 0.9f), true);
            UiKit.IconButton(panel.transform, UiKit.Icon("back"), "<", new Vector2(0f, 1f), new Vector2(85f, -80f), 90f, back);
            var head = UiKit.Rect("Head", panel.transform, new Vector2(0f, 1f), new Vector2(560f, sub == null ? -80f : -66f), new Vector2(800f, 70f));
            UiKit.Title(head, title, 50, UiKit.TextBright).alignment = TextAnchor.MiddleLeft;
            if (sub != null)
            {
                var s2 = UiKit.Rect("Sub", panel.transform, new Vector2(0f, 1f), new Vector2(560f, -116f), new Vector2(800f, 30f));
                UiKit.Label(s2, sub, 26, UiKit.TextDim, TextAnchor.MiddleLeft, true);
            }
            return panel;
        }

        /// <summary>"TEAM BATTLE  /  DOCKYARD", shown in the hangar.</summary>
        static string SetupCaption()
        {
            if (MatchSetup.Mode == GameMode.Mission)
                return "MISSION " + (MatchSetup.MissionIndex + 1) + "  " + MatchSetup.Mission.name;
            string mode = MatchSetup.Modes.Find(m => m.mode == MatchSetup.Mode)?.name ?? "";
            string map = MatchSetup.Maps.Find(m => m.map == MatchSetup.Map)?.name ?? "";
            return mode + "  /  " + map;
        }

        // =====================================================================
        // Mission select
        // =====================================================================

        readonly List<(Image bg, Text status)> missionRows = new List<(Image, Text)>();
        const int MissionsPerPage = 7;
        int missionPage = -1;
        Text missionPageText;
        Text mName, mMap, mBrief, mGoal, mTeams;
        Button mStart;
        Text mStartText;
        int missionSel;

        void BuildMissionSelect()
        {
            missionPanel = SelectScreen("Missions", "MISSIONS", () => ShowMenu());
            var list = UiKit.Panel("List", missionPanel.transform, new Vector2(0.5f, 0.5f), new Vector2(-500f, -50f), new Vector2(760f, 820f));
            for (int i = 0; i < MatchSetup.Missions.Count; i++)
            {
                int idx = i;
                // Seven to a page; the arrows below the list turn the page.
                var row = UiKit.Button(list, "", new Vector2(0.5f, 1f), new Vector2(0f, -70f - (i % MissionsPerPage) * 100f), new Vector2(680f, 90f), UiKit.ButtonStyle.Secondary, () => SelectMission(idx));
                UiKit.Label(Place(row.transform, 0.1f, 0.5f, 60f, 60f), (i + 1).ToString("00"), 34, UiKit.Orange, TextAnchor.MiddleCenter, true);
                UiKit.Label(Place(row.transform, 0.5f, 0.5f, 400f, 60f), MatchSetup.Missions[i].name, 34, UiKit.TextBright, TextAnchor.MiddleLeft, true);
                var st = UiKit.Label(Place(row.transform, 0.83f, 0.5f, 180f, 50f), "", 22, UiKit.TextDim, TextAnchor.MiddleRight, true);
                missionRows.Add((row.GetComponent<Image>(), st));
            }
            int pages = (MatchSetup.Missions.Count + MissionsPerPage - 1) / MissionsPerPage;
            if (pages > 1)
            {
                UiKit.Button(list, "<", new Vector2(0.5f, 0f), new Vector2(-250f, 52f), new Vector2(150f, 76f), UiKit.ButtonStyle.Secondary,
                    () => SelectMission(Mathf.Max(0, missionPage - 1) * MissionsPerPage), 40);
                UiKit.Button(list, ">", new Vector2(0.5f, 0f), new Vector2(250f, 52f), new Vector2(150f, 76f), UiKit.ButtonStyle.Secondary,
                    () => SelectMission(Mathf.Min(MatchSetup.Missions.Count - 1, (missionPage + 1) * MissionsPerPage)), 40);
                missionPageText = UiKit.Label(UiKit.Rect("Page", list, new Vector2(0.5f, 0f), new Vector2(0f, 52f), new Vector2(300f, 50f)), "", 26, UiKit.TextDim, TextAnchor.MiddleCenter, true);
            }

            var info = UiKit.Panel("Brief", missionPanel.transform, new Vector2(0.5f, 0.5f), new Vector2(420f, -50f), new Vector2(980f, 820f));
            mName = UiKit.Title(Place(info, 0.5f, 0.9f, 900f, 100f), "", 66, UiKit.TextBright);
            mMap = UiKit.Label(Place(info, 0.5f, 0.8f, 900f, 50f), "", 28, UiKit.Orange, TextAnchor.MiddleCenter, true);
            var stripe = UiKit.Rect("Stripe", info, new Vector2(0.5f, 0.75f), Vector2.zero, new Vector2(860f, 2f));
            UiKit.Image(stripe, null, new Color(1f, 1f, 1f, 0.15f));
            mBrief = UiKit.Label(Place(info, 0.5f, 0.6f, 840f, 170f), "", 34, Color.white);
            UiKit.Label(Place(info, 0.2f, 0.42f, 300f, 44f), "OBJECTIVE", 24, UiKit.TextDim, TextAnchor.MiddleLeft, true);
            mGoal = UiKit.Label(Place(info, 0.6f, 0.42f, 560f, 44f), "", 30, UiKit.TextBright, TextAnchor.MiddleLeft, true);
            UiKit.Label(Place(info, 0.2f, 0.34f, 300f, 44f), "FORCES", 24, UiKit.TextDim, TextAnchor.MiddleLeft, true);
            mTeams = UiKit.Label(Place(info, 0.6f, 0.34f, 560f, 44f), "", 28, UiKit.TextBright, TextAnchor.MiddleLeft);
            mStart = UiKit.Button(info, "START MISSION", new Vector2(0.5f, 0.12f), Vector2.zero, new Vector2(560f, 120f), UiKit.ButtonStyle.Primary, StartMission, 50);
            mStartText = mStart.GetComponentInChildren<Text>();
        }

        static string GoalText(MissionInfo m)
        {
            switch (m.goal)
            {
                case MissionGoal.DestroyDepots: return "Destroy 3 fuel tanks";
                case MissionGoal.DefendReactor: return "Defend the reactor for " + Mathf.RoundToInt(m.amount / 60f * 10f) / 10f + " min";
                case MissionGoal.HoldUplink: return "Hold the uplink for " + Mathf.RoundToInt(m.amount) + " s";
                case MissionGoal.KillCommander: return "Destroy the commander";
                case MissionGoal.SurviveWaves: return "Survive " + Mathf.RoundToInt(m.amount) + " waves";
                case MissionGoal.EscortVip: return "Escort ATLAS PRIME to extraction";
                case MissionGoal.Sabotage: return "Destroy 2 power cores" + (m.boss ? ", WARLORD guards them" : "");
                case MissionGoal.Extraction: return "Reach the extraction point";
                case MissionGoal.Duel: return "Defeat the enemy ace, one on one";
                default: return "Destroy all enemies";
            }
        }

        void ShowMissionSelect()
        {
            HideAll();
            int first = Mathf.Clamp(MatchSetup.MissionsCompleted, 0, MatchSetup.Missions.Count - 1);
            SelectMission(MatchSetup.IsUnlocked(MatchSetup.MissionIndex) ? MatchSetup.MissionIndex : first);
            missionPanel.SetActive(true);
        }

        void SelectMission(int i)
        {
            missionSel = i;
            missionPage = i / MissionsPerPage;
            int pageCount = (MatchSetup.Missions.Count + MissionsPerPage - 1) / MissionsPerPage;
            if (missionPageText != null) missionPageText.text = "PAGE " + (missionPage + 1) + " / " + pageCount;
            for (int k = 0; k < missionRows.Count; k++)
            {
                missionRows[k].bg.gameObject.SetActive(k / MissionsPerPage == missionPage);
                var (bg, st) = missionRows[k];
                bool done = MatchSetup.IsDone(k), open = MatchSetup.IsUnlocked(k);
                st.text = done ? "DONE" : open ? "NEW" : "LOCKED";
                st.color = done ? UiKit.Green : open ? UiKit.Orange : UiKit.TextDim;
                bg.color = k == i ? new Color(0.32f, 0.22f, 0.08f, 0.97f) : open ? UiKit.Steel : new Color(0.07f, 0.08f, 0.1f, 0.9f);
            }
            var m = MatchSetup.Missions[i];
            mName.text = m.name;
            string map = MatchSetup.Maps.Find(x => x.map == m.map)?.name ?? "";
            mMap.text = UiKit.Spaced("MISSION " + (i + 1) + "  /  " + map);
            mBrief.text = m.briefing;
            mGoal.text = GoalText(m);
            bool waves = m.goal == MissionGoal.SurviveWaves || m.goal == MissionGoal.EscortVip || m.goal == MissionGoal.Extraction;
            string enemies = waves ? "waves of enemies" : (m.enemies.Length + (m.goal == MissionGoal.KillCommander || m.boss ? 1 : 0)) + " enemy robots";
            if (m.goal == MissionGoal.Sabotage || m.goal == MissionGoal.DefendReactor || m.goal == MissionGoal.HoldUplink) enemies += " and reinforcements";
            mTeams.text = m.allies == 0 ? "You alone  vs  " + enemies : "You + " + m.allies + (m.allies == 1 ? " teammate" : " teammates") + "  vs  " + enemies;
            bool unlocked = MatchSetup.IsUnlocked(i);
            mStart.interactable = unlocked;
            mStartText.text = unlocked ? "START MISSION" : "LOCKED";
        }

        void StartMission()
        {
            if (!MatchSetup.IsUnlocked(missionSel)) return;
            MatchSetup.Mode = GameMode.Mission;
            MatchSetup.MissionIndex = missionSel;
            match.StartMatch(RobotCatalog.All[hangarIndex].type);
        }

        // =====================================================================
        // Fight HUD: teams, status, objective, markers, announcements
        // =====================================================================

        Text statusText, objectiveText, announceText, respawnText;
        float announceTime = -10f;
        RectTransform allyPipRoot, enemyPipRoot, markerRoot, tagRoot;
        readonly List<Image> allyPips = new List<Image>();
        readonly List<Image> enemyPips = new List<Image>();
        readonly List<(RectTransform rt, Image diamond, Text label, Text dist)> markerViews = new List<(RectTransform, Image, Text, Text)>();
        readonly List<(RectTransform rt, Text name, RectTransform fill, Image fillImg)> tagViews = new List<(RectTransform, Text, RectTransform, Image)>();
        // Red arrows on the screen edge pointing at nearby enemies you can't see.
        readonly List<RectTransform> edgeArrows = new List<RectTransform>();
        const float TagRange = 520f, EdgeWarnRange = 320f;
        // Capture points strip under the team panel: one lettered tile per point plus both teams' score race.
        RectTransform zoneStrip, allyScoreFill, enemyScoreFill;
        readonly List<(RectTransform rt, Image tile, Image fill, Text letter)> zoneTiles = new List<(RectTransform, Image, Image, Text)>();
        const int MaxPips = 8;

        void BuildTeamHud(RectTransform statusCard)
        {
            // World markers and robot name tags sit under everything else.
            markerRoot = UiKit.Fill("Markers", fightPanel.transform);
            UiKit.OwnCanvas(markerRoot);
            markerRoot.SetAsFirstSibling();
            tagRoot = UiKit.Fill("Tags", fightPanel.transform);
            UiKit.OwnCanvas(tagRoot);
            tagRoot.SetAsFirstSibling();

            // Score strip, top centre: the mode's status line over both teams' machines.
            var top = UiKit.Plate("Teams", fightPanel.transform, new Vector2(0.5f, 1f), new Vector2(0f, -66f), new Vector2(500f, 96f));
            UiKit.OwnCanvas(top);
            statusText = UiKit.Label(Place(top, 0.5f, 0.64f, 480f, 46f), "", 36, UiKit.TextBright, TextAnchor.MiddleCenter, true);
            statusText.horizontalOverflow = HorizontalWrapMode.Overflow;
            allyPipRoot = UiKit.Rect("Allies", top, new Vector2(0.5f, 0.2f), new Vector2(-10f, 0f), new Vector2(10f, 14f));
            enemyPipRoot = UiKit.Rect("Enemies", top, new Vector2(0.5f, 0.2f), new Vector2(10f, 0f), new Vector2(10f, 14f));
            for (int i = 0; i < MaxPips; i++)
            {
                var a = UiKit.Rect("Pip", allyPipRoot, new Vector2(0.5f, 0.5f), new Vector2(-i * 36f - 15f, 0f), new Vector2(30f, 14f));
                allyPips.Add(UiKit.Image(a, null, UiKit.Cyan));
                var e = UiKit.Rect("Pip", enemyPipRoot, new Vector2(0.5f, 0.5f), new Vector2(i * 36f + 15f, 0f), new Vector2(30f, 14f));
                enemyPips.Add(UiKit.Image(e, null, UiKit.Red));
            }

            zoneStrip = UiKit.Rect("Points", fightPanel.transform, new Vector2(0.5f, 1f), new Vector2(0f, -150f), new Vector2(620f, 56f));
            allyScoreFill = UiKit.Bar(zoneStrip, new Vector2(0f, 0.5f), new Vector2(75f, 0f), new Vector2(150f, 10f), UiKit.Cyan, out _);
            enemyScoreFill = UiKit.Bar(zoneStrip, new Vector2(1f, 0.5f), new Vector2(-75f, 0f), new Vector2(150f, 10f), UiKit.Red, out _);
            // The enemy bar grows from the right, towards the middle.
            var ebar = (RectTransform)enemyScoreFill.parent;
            ebar.localScale = new Vector3(-1f, 1f, 1f);
            zoneStrip.gameObject.SetActive(false);

            // Objective, under the radar.
            var obj = UiKit.Plate("Objective", fightPanel.transform, new Vector2(0f, 1f), new Vector2(37f + 230f, -317f), new Vector2(460f, 84f));
            UiKit.Label(Place(obj, 0.5f, 0.75f, 424f, 30f), "OBJECTIVE", 26, UiKit.AccentSoft, TextAnchor.MiddleLeft, true);
            objectiveText = UiKit.Label(Place(obj, 0.5f, 0.3f, 424f, 34f), "", 26, UiKit.TextBright, TextAnchor.MiddleLeft, true);
            objectiveText.horizontalOverflow = HorizontalWrapMode.Overflow;
            Radio.BuildLine(fightPanel.transform);

            announceText = UiKit.Title(Place(fightPanel.transform, 0.5f, 0.74f, 1600f, 120f), "", 64, UiKit.Orange);
            respawnText = UiKit.Title(Place(fightPanel.transform, 0.5f, 0.6f, 1600f, 120f), "", 56, UiKit.TextBright);
        }

        void ResetTeamHud()
        {
            announceText.text = "";
            respawnText.text = "";
            foreach (var m in markerViews) m.rt.gameObject.SetActive(false);
            foreach (var t in tagViews) t.rt.gameObject.SetActive(false);
            foreach (var a in edgeArrows) a.gameObject.SetActive(false);
        }

        /// <summary>Big centred message that fades out ("WAVE 2", "POINT B").</summary>
        public void Announce(string text, Color color)
        {
            if (announceText == null) return;
            announceText.text = text;
            announceText.color = color;
            announceTime = Time.unscaledTime;
            GameAudio.Play2D(Sfx.Announce, 0.6f);
        }

        int lastRespawn = -1;
        readonly List<int> markerDist = new List<int>();

        void UpdateTeamHud()
        {
            var rules = match.Rules;
            if (rules != null)
            {
                if (statusText.text != rules.Status) statusText.text = rules.Status;
                if (objectiveText.text != rules.Objective) objectiveText.text = rules.Objective;
                int rsec = rules.RespawnIn > 0f ? Mathf.CeilToInt(rules.RespawnIn) : 0;
                if (rsec != lastRespawn)
                {
                    lastRespawn = rsec;
                    respawnText.text = rsec > 0 ? "RESPAWN IN " + rsec : "";
                }
            }

            // Announcement fade
            float age = Time.unscaledTime - announceTime;
            if (announceText.text.Length > 0)
            {
                var c = announceText.color;
                c.a = Mathf.Clamp01(2.8f - age);
                announceText.color = c;
                if (age > 2.8f) announceText.text = "";
            }

            // Team pips: your side (you + teammates), alive bright, fallen dim.
            int allyTotal = 0, allyAlive = 0;
            if (match.Player != null) { allyTotal++; if (!match.Player.IsDead) allyAlive++; }
            foreach (var a in match.Allies) if (a != null) { allyTotal++; if (!a.IsDead) allyAlive++; }
            int enemyAlive = 0;
            foreach (var e in match.Enemies) if (e != null && !e.IsDead) enemyAlive++;
            for (int i = 0; i < MaxPips; i++)
            {
                bool on = i < allyTotal;
                if (allyPips[i].gameObject.activeSelf != on) allyPips[i].gameObject.SetActive(on);
                if (on) allyPips[i].color = i < allyAlive ? UiKit.Cyan : new Color(0.357f, 0.714f, 1f, 0.22f);
                bool eon = i < enemyAlive;
                if (enemyPips[i].gameObject.activeSelf != eon) enemyPips[i].gameObject.SetActive(eon);
            }

            UpdateZoneStrip(rules);

            var cam = Camera.main;
            if (cam == null) return;
            UpdateMarkers(cam, rules);
            UpdateTags(cam);
        }

        void UpdateZoneStrip(ModeController rules)
        {
            var zones = CaptureZone.All;
            bool race = rules != null && rules.AllyScore01 >= 0f;
            bool show = zones.Count > 0 || race;
            if (zoneStrip.gameObject.activeSelf != show) zoneStrip.gameObject.SetActive(show);
            if (!show) return;
            allyScoreFill.parent.gameObject.SetActive(race);
            enemyScoreFill.parent.gameObject.SetActive(race);
            if (race)
            {
                SetFill(allyScoreFill, rules.AllyScore01);
                SetFill(enemyScoreFill, rules.EnemyScore01);
            }
            int n = Mathf.Min(zones.Count, 5);
            while (zoneTiles.Count < n)
            {
                var rt = UiKit.Rect("Point", zoneStrip, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(46f, 46f));
                var tile = UiKit.Image(rt, UiKit.Chamfer, new Color(0f, 0f, 0f, 0.55f));
                // Fills up from the bottom in the colour of whoever is taking the point.
                var fill = UiKit.Child(rt, "Fill", UiKit.Chamfer, Color.white);
                fill.type = Image.Type.Filled;
                fill.fillMethod = Image.FillMethod.Vertical;
                fill.fillOrigin = (int)Image.OriginVertical.Bottom;
                UiKit.Child(rt, "Edge", UiKit.ChamferOutline, new Color(1f, 1f, 1f, 0.5f));
                var letter = UiKit.Label(rt, "", 26, UiKit.TextBright, TextAnchor.MiddleCenter, true);
                zoneTiles.Add((rt, tile, fill, letter));
            }
            for (int i = 0; i < zoneTiles.Count; i++)
            {
                var t = zoneTiles[i];
                bool on = i < n;
                if (t.rt.gameObject.activeSelf != on) t.rt.gameObject.SetActive(on);
                if (!on) continue;
                var z = zones[i];
                t.rt.anchoredPosition = new Vector2((i - (n - 1) * 0.5f) * 56f, 0f);
                // Short labels fit the tile ("A"); long ones ("UPLINK") use their first letter.
                string l = z.label.Length <= 2 ? z.label : z.label.Substring(0, 1);
                if (t.letter.text != l) t.letter.text = l;
                Color owner = CaptureZone.TeamColor(z.Owner);
                t.tile.color = z.Owner >= 0 ? new Color(owner.r * 0.55f, owner.g * 0.55f, owner.b * 0.55f, 0.9f) : new Color(0f, 0f, 0f, 0.55f);
                float prog = z.Progress;
                bool taking = z.Owner < 0 || (z.Owner == 0 ? prog < 1f : prog > -1f);
                t.fill.fillAmount = taking ? Mathf.Abs(prog) : 0f;
                t.fill.color = prog >= 0f ? new Color(UiKit.Cyan.r, UiKit.Cyan.g, UiKit.Cyan.b, 0.75f) : new Color(UiKit.Red.r, UiKit.Red.g, UiKit.Red.b, 0.75f);
                // Pulse while contested so you notice a point under attack.
                float k = z.Contested ? 1f + 0.08f * Mathf.Sin(Time.unscaledTime * 10f) : 1f;
                t.rt.localScale = new Vector3(k, k, 1f);
            }
        }

        bool ToLocal(RectTransform root, Camera cam, Vector3 world, bool clampToEdge, out Vector2 local, out float dist)
        {
            Vector3 sp = cam.WorldToScreenPoint(world);
            dist = sp.z;
            bool behind = sp.z < 0f;
            float w = UnityEngine.Screen.width, h = UnityEngine.Screen.height;
            if (behind)
            {
                sp.x = w - sp.x;
                sp.y = 0f;
            }
            bool off = behind || sp.x < 0f || sp.x > w || sp.y < 0f || sp.y > h;
            if (off && !clampToEdge)
            {
                local = Vector2.zero;
                return false;
            }
            float m = Mathf.Min(w, h) * 0.07f;
            sp.x = Mathf.Clamp(sp.x, m, w - m);
            sp.y = Mathf.Clamp(sp.y, m, h - m * 1.6f);
            return RectTransformUtility.ScreenPointToLocalPointInRectangle(root, sp, null, out local);
        }

        void UpdateMarkers(Camera cam, ModeController rules)
        {
            int n = rules != null ? rules.Markers.Count : 0;
            while (markerViews.Count < n)
            {
                var rt = UiKit.Rect("Marker", markerRoot, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(160f, 110f));
                var d = UiKit.Rect("Diamond", rt, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(36f, 36f));
                d.localRotation = Quaternion.Euler(0f, 0f, 45f);
                var dImg = UiKit.Image(d, UiKit.Chamfer, Color.white);
                UiKit.Child(d, "Edge", UiKit.ChamferOutline, new Color(0f, 0f, 0f, 0.6f));
                var label = UiKit.Label(Place(rt, 0.5f, 0.86f, 240f, 34f), "", 26, Color.white, TextAnchor.MiddleCenter, true);
                label.horizontalOverflow = HorizontalWrapMode.Overflow;
                UiKit.Outlined(label);
                var dist = UiKit.Outlined(UiKit.Label(Place(rt, 0.5f, 0.12f, 200f, 30f), "", 26, UiKit.TextDim, TextAnchor.MiddleCenter, true));
                markerViews.Add((rt, dImg, label, dist));
            }
            Vector3 from = match.Player != null ? match.Player.transform.position : cam.transform.position;
            for (int i = 0; i < markerViews.Count; i++)
            {
                var v = markerViews[i];
                var mk = i < n ? rules.Markers[i] : null;
                bool show = mk != null && mk.Active && ToLocal(markerRoot, cam, mk.WorldPos, true, out var local, out _);
                if (v.rt.gameObject.activeSelf != show) v.rt.gameObject.SetActive(show);
                if (!show) continue;
                ToLocal(markerRoot, cam, mk.WorldPos, true, out local, out _);
                v.rt.anchoredPosition = local;
                v.diamond.color = mk.color;
                if (v.label.text != mk.label) v.label.text = mk.label;
                v.label.color = mk.color;
                // Rebuild the text only when the numbers change (no garbage every frame).
                int metres = Mathf.RoundToInt(Vector3.Distance(from, mk.WorldPos));
                int hpPct = mk.target != null && mk.target.GetComponent<Locomotion>() == null ? Mathf.CeilToInt(mk.target.HealthFraction * 100f) : -1;
                int key = metres * 1000 + hpPct + 1;
                while (markerDist.Count <= i) markerDist.Add(-1);
                if (markerDist[i] != key)
                {
                    markerDist[i] = key;
                    string dt = metres + " m";
                    if (hpPct >= 0) dt = hpPct + "%  " + dt;
                    v.dist.text = dt;
                }
            }
        }

        // Tags waiting to be placed this frame, nearest first, and the boxes already taken on screen.
        readonly List<(Damageable d, Vector2 local, float sq)> tagCands = new List<(Damageable, Vector2, float)>();
        readonly List<Vector4> tagBoxes = new List<Vector4>();
        static readonly System.Comparison<(Damageable d, Vector2 local, float sq)> NearestFirst = (a, b) => a.sq.CompareTo(b.sq);

        void UpdateTags(Camera cam)
        {
            int used = 0, arrows = 0;
            Vector3 from = cam.transform.position;
            Vector3 me = match.Player != null ? match.Player.transform.position : from;
            tagCands.Clear();
            for (int side = 0; side < 2; side++)
            {
                var list = side == 0 ? match.Allies : match.Enemies;
                foreach (var d in list)
                {
                    if (d == null || d.IsDead) continue;
                    // The locked robot already has its name, health and range beside the lock brackets:
                    // one health bar per robot, never two.
                    if (d == lockShown) continue;
                    Vector3 head = d.Center + Vector3.up * (d.size * 3.2f + 2f);
                    float sq = (head - from).sqrMagnitude;
                    if (sq > TagRange * TagRange) continue;
                    if (!ToLocal(tagRoot, cam, head, false, out var local, out _))
                    {
                        if (side == 1 && (d.Center - me).sqrMagnitude < EdgeWarnRange * EdgeWarnRange)
                            ShowEdgeArrow(arrows++, cam, d.Center);
                        continue;
                    }
                    tagCands.Add((d, local, sq));
                }
            }

            // Nearest robots keep their spot; farther tags that would cover one slide up above it.
            tagCands.Sort(NearestFirst);
            tagBoxes.Clear();
            if (lockShown != null && targetMarker.gameObject.activeSelf)
            {
                // Keep tags off the lock brackets and the readout beside them.
                Vector2 m = targetMarker.anchoredPosition;
                tagBoxes.Add(new Vector4(m.x + 30f, m.y + 40f, 150f, 42f));
            }
            foreach (var c in tagCands)
            {
                var d = c.d;
                if (used >= tagViews.Count)
                {
                    var rt = UiKit.Rect("Tag", tagRoot, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(180f, 50f));
                    var name = UiKit.Label(Place(rt, 0.5f, 0.7f, 260f, 30f), "", 26, Color.white, TextAnchor.MiddleCenter, true);
                    name.horizontalOverflow = HorizontalWrapMode.Overflow;
                    UiKit.Outlined(name);
                    var fill = UiKit.Bar(rt, new Vector2(0.5f, 0.2f), Vector2.zero, new Vector2(130f, 9f), UiKit.Red, out var img);
                    tagViews.Add((rt, name, fill, img));
                }
                var v = tagViews[used++];
                if (!v.rt.gameObject.activeSelf) v.rt.gameObject.SetActive(true);
                // Far tags shrink a little so a crowded horizon stays readable.
                float k = Mathf.Lerp(1f, 0.8f, Mathf.InverseLerp(140f, TagRange, Mathf.Sqrt(c.sq)));
                float hw = Mathf.Max(72f, d.displayName.Length * 9.5f + 8f) * k, hh = 28f * k;
                Vector2 pos = c.local;
                for (int pass = 0; pass < 6; pass++)
                {
                    bool moved = false;
                    for (int b = 0; b < tagBoxes.Count; b++)
                    {
                        var box = tagBoxes[b];
                        if (Mathf.Abs(pos.x - box.x) >= hw + box.z || Mathf.Abs(pos.y - box.y) >= hh + box.w) continue;
                        pos.y = box.y + box.w + hh + 2f;
                        moved = true;
                    }
                    if (!moved) break;
                }
                tagBoxes.Add(new Vector4(pos.x, pos.y, hw, hh));
                v.rt.anchoredPosition = pos;
                v.rt.localScale = new Vector3(k, k, 1f);
                Color col = d.team == 0 ? UiKit.Cyan : UiKit.Red;
                if (v.name.text != d.displayName) v.name.text = d.displayName;
                v.name.color = d.team == 0 ? new Color(0.55f, 0.8f, 1f) : new Color(1f, 0.54f, 0.49f);
                v.fillImg.color = col;
                SetFill(v.fill, d.HealthFraction);
            }
            for (int i = used; i < tagViews.Count; i++)
                if (tagViews[i].rt.gameObject.activeSelf) tagViews[i].rt.gameObject.SetActive(false);
            for (int i = arrows; i < edgeArrows.Count; i++)
                if (edgeArrows[i].gameObject.activeSelf) edgeArrows[i].gameObject.SetActive(false);
        }

        /// <summary>Points from the screen edge towards an off-screen enemy.</summary>
        void ShowEdgeArrow(int index, Camera cam, Vector3 world)
        {
            while (edgeArrows.Count <= index)
            {
                var rt = UiKit.Rect("EdgeArrow", tagRoot, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(34f, 30f));
                UiKit.Image(rt, UiKit.Triangle, new Color(UiKit.Red.r, UiKit.Red.g, UiKit.Red.b, 0.85f));
                edgeArrows.Add(rt);
            }
            var a = edgeArrows[index];
            // Direction to the enemy in camera space, flattened onto the screen.
            Vector3 lp = cam.transform.InverseTransformPoint(world);
            // Enemies behind you point down and to their side.
            var dir = lp.z >= 0f ? new Vector2(lp.x, lp.y) : new Vector2(lp.x, -Mathf.Abs(lp.z) * 0.6f);
            if (dir.sqrMagnitude < 1e-4f) dir = Vector2.down;
            dir.Normalize();
            var size = tagRoot.rect.size * 0.5f;
            float mx = size.x - 60f, my = size.y - 90f;
            // Push the point out along the direction until it hits the inset screen border.
            float t = Mathf.Min(Mathf.Abs(dir.x) > 1e-4f ? mx / Mathf.Abs(dir.x) : float.MaxValue,
                                Mathf.Abs(dir.y) > 1e-4f ? my / Mathf.Abs(dir.y) : float.MaxValue);
            if (!a.gameObject.activeSelf) a.gameObject.SetActive(true);
            a.anchoredPosition = dir * t;
            a.localRotation = Quaternion.Euler(0f, 0f, Mathf.Atan2(dir.y, dir.x) * Mathf.Rad2Deg - 90f);
        }
    }
}
