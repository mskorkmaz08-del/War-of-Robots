using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// The fight screen. Thin readouts round the edge and nothing in the middle but the sight:
    ///   top left the radar and the objective, top centre the score strip, top right the
    ///   kill feed and pause; bottom centre your hull; bottom right the action buttons;
    ///   the movement stick appears under the left thumb.
    /// The sight is a small cross where you look plus the gun's own aiming circle, which
    /// shows where the shots will really go, how far they can stray, the reload, and what
    /// the armour under it will do to the shot.
    /// </summary>
    public partial class Hud
    {
        // The player's machine
        Weapon special, primary;
        Locomotion playerLoco;
        Superpower playerPower;
        ShieldBrace playerShield;
        Damageable turretOwner;
        Turret playerTurret;

        // Hull plate
        RectTransform healthFill, fuelFill, shieldFill;
        Image healthImg, damageFlash;
        GameObject shieldBar;
        Text playerName, healthText, powerLabel, powerState, weaponName, ammoText, fpsText;
        float fpsTimer;
        int fpsFrames;
        float lastHealth = -1f, lastHitSound;
        int lastHpKey = -1, lastAmmo = -2, lastPowerState = -1;

        // Readout over the robot under the sight
        RectTransform targetMarker;
        Damageable lastTarget, lockShown;
        Text lockName, lockHp;
        RectTransform lockHealth;
        Image lockHealthImg;
        int lockRangeKey = -1, lockHpKey = -1;

        // Touch controls
        GameObject touchControls;
        TouchControls touch;

        class ActionBtn
        {
            public RectTransform rt;
            public Image fill, charge, icon;
            public Text num, caption;
            public int key = -1;
        }
        ActionBtn fireBtn, fire2Btn, specialBtn, powerBtn, zoomBtn;

        // Sight
        RectTransform gunReticle, reticleInfo, hitMarker;
        Image reticleRing, reticleDot, reloadArc;
        Image[] hitMarkerBars, reticleTickImgs;
        Text reticleRange, reticleReload, armourText, hitText;
        float hitMarkerUntil, hitTextUntil;
        int rangeKey = -1, reloadKey = -1, armourKey = -1;
        static Hud aimHud;
        static bool hitHooked;

        // Kill feed
        const int FeedRows = 4;
        readonly Text[] feedText = new Text[FeedRows];
        readonly GameObject[] feedRow = new GameObject[FeedRows];
        readonly float[] feedTime = new float[FeedRows];
        /// <summary>Left edge of a row: orange for your kills, red when you went down.</summary>
        readonly Image[] feedEdge = new Image[FeedRows];
        readonly Color[] feedEdgeColor = new Color[FeedRows];
        readonly HashSet<Damageable> feedDead = new HashSet<Damageable>();

        static readonly Color Bone = new Color(0.949f, 0.937f, 0.902f);
        static readonly Color ReticleWhite = new Color(0.949f, 0.937f, 0.902f, 0.95f);
        static readonly Color ArmourWeak = new Color(0.608f, 0.89f, 0.416f, 1f);
        static readonly Color ArmourNormal = new Color(1f, 0.784f, 0.341f, 1f);
        static readonly Color ArmourThick = new Color(1f, 0.478f, 0.102f, 1f);
        static readonly Color ArmourBounce = new Color(1f, 0.302f, 0.239f, 1f);
        static readonly string[] ArmourWords = { "", "WEAK ARMOUR", "WILL PENETRATE", "THICK ARMOUR", "WILL RICOCHET" };

        static Color A(Color c, float a) => new Color(c.r, c.g, c.b, a);

        // Damage direction: red arcs round the sight pointing at whoever hit you.
        const int ArcCount = 4;
        const float ArcLife = 1.2f;
        readonly Image[] arcImg = new Image[ArcCount];
        readonly Damageable[] arcFrom = new Damageable[ArcCount];
        readonly Vector3[] arcPoint = new Vector3[ArcCount];
        readonly float[] arcStart = new float[ArcCount];
        readonly float[] arcAlpha = new float[ArcCount];
        Damageable damageBound;
        /// <summary>"?dmgdir=0": the old full-screen red flash instead of the arcs.</summary>
        static readonly bool DamageArcs = PerfStats.Param("dmgdir") != "0";
        /// <summary>Hull side of the last hit you took ("FRONT", "REAR"...), for the results screen.</summary>
        string lastHitSide;

        void BuildDamageArcs()
        {
            var root = UiKit.Rect("DamageArcs", fightPanel.transform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(640f, 640f));
            UiKit.OwnCanvas(root);
            for (int i = 0; i < ArcCount; i++)
            {
                var a = UiKit.Fill("Arc", root);
                arcImg[i] = UiKit.Image(a, UiKit.Arc, A(UiKit.Red, 0f));
                a.gameObject.SetActive(false);
            }
        }

        void BindDamage(Damageable p)
        {
            if (damageBound == p) return;
            if (damageBound != null) damageBound.Damaged -= OnPlayerDamaged;
            damageBound = p;
            if (p != null) p.Damaged += OnPlayerDamaged;
            for (int i = 0; i < ArcCount; i++) if (arcImg[i] != null) arcImg[i].gameObject.SetActive(false);
            lastHitSide = null;
        }

        void OnPlayerDamaged(float amount, Vector3 point)
        {
            var p = damageBound;
            if (p == null || arcImg[0] == null) return;
            var from = p.LastAttacker != null && p.LastAttacker != p ? p.LastAttacker : null;
            Vector3 src = from != null ? from.Center : point;
            Vector3 flat = src - p.Center;
            flat.y = 0f;
            if (flat.sqrMagnitude < 0.25f) return; // no direction known (e.g. online client)
            float side = Vector3.SignedAngle(p.transform.forward, flat, Vector3.up);
            float abs = Mathf.Abs(side);
            lastHitSide = abs < 45f ? "FRONT" : abs > 135f ? "REAR" : side > 0f ? "RIGHT SIDE" : "LEFT SIDE";
            if (!DamageArcs) return;
            // Same attacker: refresh its arc; otherwise take the oldest.
            int slot = -1;
            float oldest = float.MaxValue;
            for (int i = 0; i < ArcCount; i++)
            {
                bool live = arcImg[i].gameObject.activeSelf;
                if (live && from != null && arcFrom[i] == from) { slot = i; break; }
                float start = live ? arcStart[i] : float.MinValue;
                if (start < oldest) { oldest = start; slot = i; }
            }
            float a = Mathf.Clamp(0.45f + amount / Mathf.Max(1f, p.maxHealth) * 6f, 0.45f, 0.95f);
            if (arcImg[slot].gameObject.activeSelf && arcFrom[slot] == from && from != null)
                a = Mathf.Max(a, CurrentArcAlpha(slot));
            arcFrom[slot] = from;
            arcPoint[slot] = src;
            arcStart[slot] = Time.unscaledTime;
            arcAlpha[slot] = a;
            arcImg[slot].gameObject.SetActive(true);
            AimArc(slot);
        }

        float CurrentArcAlpha(int i) => arcAlpha[i] * Mathf.Clamp01(1f - (Time.unscaledTime - arcStart[i]) / ArcLife);

        /// <summary>Turns an arc towards its source as seen from the camera (it keeps pointing right while you turn).</summary>
        void AimArc(int i)
        {
            var cam = Camera.main;
            var p = damageBound;
            if (cam == null || p == null) return;
            Vector3 src = arcFrom[i] != null && arcFrom[i] ? arcFrom[i].Center : arcPoint[i];
            Vector3 d = cam.transform.InverseTransformDirection(src - p.Center);
            float ang = Mathf.Atan2(d.x, d.z) * Mathf.Rad2Deg;
            arcImg[i].rectTransform.localRotation = Quaternion.Euler(0f, 0f, -ang);
            arcImg[i].color = A(UiKit.Red, CurrentArcAlpha(i));
        }

        void UpdateDamageArcs()
        {
            for (int i = 0; i < ArcCount; i++)
            {
                var img = arcImg[i];
                if (img == null || !img.gameObject.activeSelf) continue;
                if (Time.unscaledTime - arcStart[i] >= ArcLife) { img.gameObject.SetActive(false); continue; }
                AimArc(i);
            }
        }

        // =====================================================================
        // Build
        // =====================================================================

        void BuildFight()
        {
            fightPanel = Screen("Fight");

            // World markers and name tags go in first (BuildTeamHud), so they sit under the readouts.
            BuildTeamHud(null);

            // Radar, top left, with a hairline rim.
            const float mapSize = 234f;
            var mapPos = new Vector2(37f + mapSize * 0.5f, -(29f + mapSize * 0.5f));
            Minimap.Create(fightPanel.transform, new Vector2(0f, 1f), mapPos, mapSize);
            var rim = UiKit.Rect("MinimapRim", fightPanel.transform, new Vector2(0f, 1f), mapPos, new Vector2(mapSize, mapSize));
            UiKit.Image(rim, UiKit.RingThin, A(Bone, 0.45f));

            BuildHull();
            BuildSight();
            BuildLockReadout();
            BuildFeed();

            fpsText = UiKit.Label(UiKit.Rect("Fps", fightPanel.transform, new Vector2(0.5f, 1f), new Vector2(0f, -205f), new Vector2(300f, 36f)), "", 26, UiKit.TextDim);

            if (!ShowTouch)
            {
                var hint = UiKit.Rect("Hint", fightPanel.transform, new Vector2(0.5f, 0f), new Vector2(0f, 168f), new Vector2(1800f, 36f));
                UiKit.Label(hint, "CLICK to aim with mouse   WASD move   LEFT CLICK fire   RIGHT CLICK special   SHIFT power   Z / WHEEL zoom   ESC pause", 26, UiKit.TextDim);
            }

            BuildTouchControls();
            BuildCoach();

            // Pause sits above the touch layer so a tap on it is never taken for aiming.
            var pauseBtn = UiKit.IconButton(fightPanel.transform, UiKit.Icon("pause") ?? UiKit.PauseIcon, "II", new Vector2(1f, 1f), new Vector2(-77f, -66f), 80f, () => Pause(true));
            pauseBtn.transform.SetAsLastSibling();
        }

        /// <summary>Your machine, bottom centre: name, hit points, armour bar, shield strip and the power.</summary>
        void BuildHull()
        {
            var hull = UiKit.Plate("Hull", fightPanel.transform, new Vector2(0.5f, 0f), new Vector2(0f, 80f), new Vector2(620f, 108f), 0.58f);
            UiKit.OwnCanvas(hull);
            playerName = UiKit.Label(Place(hull, 0.27f, 0.78f, 290f, 34f), "", 27, Bone, TextAnchor.MiddleLeft, true);
            playerName.horizontalOverflow = HorizontalWrapMode.Overflow;
            healthText = UiKit.Label(Place(hull, 0.73f, 0.78f, 290f, 40f), "", 36, Bone, TextAnchor.MiddleRight, true);
            healthText.horizontalOverflow = HorizontalWrapMode.Overflow;
            healthText.supportRichText = true;
            healthFill = UiKit.Bar(hull, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(576f, 18f), UiKit.Green, out healthImg);
            // WARDEN's arm shield: a thin strip under the armour bar.
            shieldFill = UiKit.Bar(hull, new Vector2(0.5f, 0.36f), Vector2.zero, new Vector2(576f, 6f), UiKit.Yellow, out _);
            shieldBar = shieldFill.parent.gameObject;
            shieldBar.SetActive(false);
            // Power name left (up to "REACTOR OVERDRIVE", 215 wide at this size), bar, state right.
            powerLabel = UiKit.Label(Place(hull, 0.18f, 0.17f, 180f, 30f), "POWER", 26, UiKit.TextDim, TextAnchor.MiddleLeft, true);
            powerLabel.horizontalOverflow = HorizontalWrapMode.Overflow;
            fuelFill = UiKit.Bar(hull, new Vector2(0.5f, 0.17f), new Vector2(64f, 0f), new Vector2(250f, 7f), UiKit.Cyan, out _);
            powerState = UiKit.Label(Place(hull, 0.89f, 0.17f, 110f, 30f), "", 26, UiKit.Cyan, TextAnchor.MiddleRight, true);
            powerState.horizontalOverflow = HorizontalWrapMode.Overflow;
        }

        /// <summary>The cross where you look and the gun's own aiming circle.</summary>
        void BuildSight()
        {
            aimHud = this;
            if (!hitHooked)
            {
                hitHooked = true;
                Gunnery.PlayerHit += (t, dmg, r, big) => { if (aimHud != null) aimHud.OnPlayerHit(t, dmg, r, big); };
            }

            BuildDamageArcs();
            var cross = UiKit.Rect("Crosshair", fightPanel.transform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(80f, 80f));
            foreach (var p in new[] { new Vector2(0f, 13f), new Vector2(0f, -13f), new Vector2(13f, 0f), new Vector2(-13f, 0f) })
            {
                var tick = UiKit.Rect("Tick", cross, new Vector2(0.5f, 0.5f), p, p.x == 0f ? new Vector2(2f, 10f) : new Vector2(10f, 2f));
                UiKit.Image(tick, null, A(Bone, 0.6f));
            }
            var cdot = UiKit.Rect("Dot", cross, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(3f, 3f));
            UiKit.Image(cdot, null, A(Bone, 0.8f));

            gunReticle = UiKit.Rect("GunReticle", fightPanel.transform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(60f, 60f));
            UiKit.OwnCanvas(gunReticle);
            // Reload arc: a wider ring that fills clockwise while the gun reloads.
            var arc = UiKit.Fill("Reload", gunReticle);
            UiKit.Stretch(arc, -26f);
            reloadArc = UiKit.Image(arc, UiKit.RingThin, UiKit.Accent);
            reloadArc.type = Image.Type.Filled;
            reloadArc.fillMethod = Image.FillMethod.Radial360;
            reloadArc.fillOrigin = (int)Image.Origin360.Top;
            reloadArc.fillClockwise = true;
            var ring = UiKit.Fill("Ring", gunReticle);
            reticleRing = UiKit.Image(ring, UiKit.RingThin, ReticleWhite);
            // Four short ticks on the circle, so it reads even when it is tiny.
            var ticks = UiKit.Fill("Ticks", gunReticle);
            foreach (var a in new[] { new Vector2(0.5f, 1f), new Vector2(0.5f, 0f), new Vector2(1f, 0.5f), new Vector2(0f, 0.5f) })
            {
                Vector2 outward = (a - new Vector2(0.5f, 0.5f)) * 2f;
                var tick = UiKit.Rect("Tick", ticks, a, outward * 4f, outward.x == 0f ? new Vector2(3f, 18f) : new Vector2(18f, 3f));
                UiKit.Image(tick, null, ReticleWhite);
            }
            reticleTickImgs = ticks.GetComponentsInChildren<Image>();
            var dot = UiKit.Rect("Dot", gunReticle, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(7f, 7f));
            reticleDot = UiKit.Image(dot, UiKit.Circle, ReticleWhite);

            // Range, reload and the armour verdict, to the right of the circle.
            reticleInfo = UiKit.Rect("Info", gunReticle, new Vector2(0.5f, 0.5f), new Vector2(200f, 0f), new Vector2(260f, 84f));
            reticleRange = UiKit.Label(UiKit.Rect("Range", reticleInfo, new Vector2(0.5f, 0.5f), new Vector2(0f, 31f), new Vector2(260f, 30f)), "", 26, Bone, TextAnchor.MiddleLeft, true);
            reticleRange.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiKit.Outlined(reticleRange);
            reticleReload = UiKit.Label(UiKit.Rect("Reload", reticleInfo, new Vector2(0.5f, 0.5f), new Vector2(0f, 0f), new Vector2(260f, 30f)), "", 26, UiKit.AccentSoft, TextAnchor.MiddleLeft, true);
            reticleReload.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiKit.Outlined(reticleReload);
            armourText = UiKit.Label(UiKit.Rect("Armour", reticleInfo, new Vector2(0.5f, 0.5f), new Vector2(0f, -31f), new Vector2(260f, 30f)), "", 26, Bone, TextAnchor.MiddleLeft, true);
            armourText.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiKit.Outlined(armourText);

            // Hit marker: four slanted bars round the circle's centre.
            hitMarker = UiKit.Rect("HitMarker", gunReticle, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(70f, 70f));
            hitMarkerBars = new Image[4];
            for (int i = 0; i < 4; i++)
            {
                float ang = 45f + i * 90f;
                Vector2 d = new Vector2(Mathf.Cos(ang * Mathf.Deg2Rad), Mathf.Sin(ang * Mathf.Deg2Rad));
                var bar = UiKit.Rect("Bar", hitMarker, new Vector2(0.5f, 0.5f), d * 22f, new Vector2(4f, 18f));
                bar.localRotation = Quaternion.Euler(0f, 0f, ang - 90f);
                hitMarkerBars[i] = UiKit.Image(bar, null, Color.white);
            }
            hitMarker.gameObject.SetActive(false);
            hitText = UiKit.Label(UiKit.Rect("HitText", gunReticle, new Vector2(0.5f, 0f), new Vector2(0f, -44f), new Vector2(420f, 34f)), "", 27, Color.white, TextAnchor.MiddleCenter, true);
            hitText.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiKit.Outlined(hitText);
        }

        /// <summary>Name, range and armour bar over the robot your sight is on.</summary>
        void BuildLockReadout()
        {
            targetMarker = UiKit.Rect("Target", fightPanel.transform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(10f, 10f));
            UiKit.OwnCanvas(targetMarker);
            var chev = UiKit.Rect("Chevron", targetMarker, new Vector2(0.5f, 0.5f), new Vector2(0f, 10f), new Vector2(24f, 18f));
            UiKit.Image(chev, UiKit.Triangle, UiKit.Red);
            chev.localRotation = Quaternion.Euler(0f, 0f, 180f);
            lockHealth = UiKit.Bar(targetMarker, new Vector2(0.5f, 0.5f), new Vector2(0f, 32f), new Vector2(150f, 10f), UiKit.Red, out lockHealthImg);
            lockHp = UiKit.Label(UiKit.Rect("Hp", targetMarker, new Vector2(0.5f, 0.5f), new Vector2(150f, 32f), new Vector2(130f, 30f)), "", 26, Bone, TextAnchor.MiddleLeft, true);
            lockHp.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiKit.Outlined(lockHp);
            var plate = UiKit.Rect("Name", targetMarker, new Vector2(0.5f, 0.5f), new Vector2(0f, 62f), new Vector2(260f, 30f));
            lockName = UiKit.Label(plate, "", 26, Bone, TextAnchor.MiddleCenter, true);
            lockName.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiKit.Outlined(lockName);
            targetMarker.gameObject.SetActive(false);
        }

        /// <summary>Who went down, top right beside pause. Newest on top; lines fade after a few seconds.</summary>
        void BuildFeed()
        {
            // 420 wide so the first row clears the score strip on a 16:9 screen.
            var root = UiKit.Rect("Feed", fightPanel.transform, new Vector2(1f, 1f), new Vector2(-135f, -26f), new Vector2(10f, 10f));
            UiKit.OwnCanvas(root);
            for (int i = 0; i < FeedRows; i++)
            {
                var row = UiKit.Rect("Row", root, new Vector2(0.5f, 0.5f), new Vector2(-210f, -21f - i * 48f), new Vector2(420f, 42f));
                UiKit.Image(row, UiKit.Chamfer, new Color(0.04f, 0.05f, 0.063f, 0.55f));
                var edge = UiKit.Rect("Edge", row, new Vector2(0f, 0.5f), new Vector2(3f, 0f), new Vector2(4f, 30f));
                feedEdge[i] = UiKit.Image(edge, null, Clear);
                var t = UiKit.Label(UiKit.Rect("T", row, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(392f, 42f)), "", 26, Bone, TextAnchor.MiddleRight, true);
                t.supportRichText = true;
                t.horizontalOverflow = HorizontalWrapMode.Overflow;
                feedText[i] = t;
                feedRow[i] = row.gameObject;
                row.gameObject.SetActive(false);
            }
        }

        void PushFeed(string line, Color edge)
        {
            for (int i = FeedRows - 1; i > 0; i--)
            {
                feedText[i].text = feedText[i - 1].text;
                feedTime[i] = feedTime[i - 1];
                feedEdgeColor[i] = feedEdgeColor[i - 1];
                feedEdge[i].color = feedEdgeColor[i];
                feedRow[i].SetActive(feedRow[i - 1].activeSelf);
            }
            feedText[0].text = line;
            feedTime[0] = Time.unscaledTime;
            feedEdgeColor[0] = edge;
            feedEdge[0].color = edge;
            feedRow[0].SetActive(true);
        }

        /// <summary>A name in the feed: "YOU" for the player, blue for your side, red for the other.</summary>
        string FeedName(Damageable d)
        {
            string name = d == match.Player ? "YOU" : d.displayName;
            return (d.team == 0 ? "<color=#8CCBFF>" : "<color=#FF8A7D>") + name + "</color>";
        }

        /// <summary>"KILLER › VICTIM"; your kills get an orange edge and a confirmation at the sight.</summary>
        void NoteFallen(Damageable d)
        {
            if (d == null) return;
            if (!d.IsDead) { feedDead.Remove(d); return; }
            if (!feedDead.Add(d)) return;
            var killer = d.LastAttacker;
            var me = match.Player;
            Color edge = Clear;
            if (me != null && killer == me && d != me) edge = UiKit.Accent;
            else if (d == me) edge = UiKit.Red;
            string line = killer != null && killer != d
                ? FeedName(killer) + "  <color=#F2EFE6B4>›</color>  " + FeedName(d)
                : FeedName(d) + (d.team == 0 ? "  LOST" : "  DESTROYED");
            PushFeed(line, edge);
            if (me != null && killer == me && d != me) ConfirmKill();
        }

        void UpdateFeed()
        {
            NoteFallen(match.Player);
            foreach (var a in match.Allies) NoteFallen(a);
            foreach (var e in match.Enemies) NoteFallen(e);
            for (int i = 0; i < FeedRows; i++)
                if (feedRow[i].activeSelf && Time.unscaledTime - feedTime[i] > 6f) feedRow[i].SetActive(false);
        }

        // =====================================================================
        // Touch controls
        // =====================================================================

        void BuildTouchControls()
        {
            var root = UiKit.Fill("TouchControls", fightPanel.transform);
            touchControls = root.gameObject;
            UiKit.OwnCanvas(root, true);
            // One clear layer takes every touch; TouchControls sorts out stick, aim and buttons.
            // It reaches past the safe area, so a thumb in the notch strip still moves or aims.
            var catcher = UiKit.Fill("Catch", root);
            UiKit.Stretch(catcher, -400f);
            UiKit.Image(catcher, null, new Color(0f, 0f, 0f, 0f), ShowTouch);
            touch = touchControls.AddComponent<TouchControls>();
            touch.Setup(root);
            touch.enabled = ShowTouch;

            // Main gun, bottom right under the thumb. The ring is the reload.
            fireBtn = MakeButton(TouchControls.Act.Fire, "Fire", "fire", UiKit.Accent, true);
            fireBtn.fill.color = A(UiKit.Accent, 0.22f);
            specialBtn = MakeButton(TouchControls.Act.Special, "Special", "special", UiKit.Accent, true);
            powerBtn = MakeButton(TouchControls.Act.Power, "Power", "power", UiKit.Cyan, true);
            // The caption sits in the lower part of the disc (about 117 wide there); best fit keeps
            // "OVERDRIVE" inside it, everything else shows at full size.
            powerBtn.caption = UiKit.Label(UiKit.Rect("Caption", powerBtn.rt, new Vector2(0.5f, 0f), new Vector2(0f, 36f), new Vector2(116f, 30f)), "", 26, Bone, TextAnchor.MiddleCenter, true);
            powerBtn.caption.resizeTextForBestFit = true;
            powerBtn.caption.resizeTextMinSize = 20;
            powerBtn.caption.resizeTextMaxSize = powerBtn.caption.fontSize;
            powerBtn.icon.rectTransform.anchoredPosition = new Vector2(0f, 16f);
            zoomBtn = MakeButton(TouchControls.Act.Zoom, "Zoom", "zoom", Bone, true);

            // Weapon name and magazine above the buttons.
            weaponName = UiKit.Label(UiKit.Rect("Weapon", root, new Vector2(1f, 0f), new Vector2(-250f, 508f), new Vector2(400f, 32f)), "", 28, Bone, TextAnchor.MiddleRight, true);
            weaponName.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiKit.Outlined(weaponName);
            ammoText = UiKit.Label(UiKit.Rect("Ammo", root, new Vector2(1f, 0f), new Vector2(-250f, 472f), new Vector2(400f, 32f)), "", 28, UiKit.TextDim, TextAnchor.MiddleRight, true);
            ammoText.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiKit.Outlined(ammoText);

            if (ShowTouch)
            {
                // A second FIRE for the left thumb, for players who aim with the right and shoot with the left.
                fire2Btn = MakeButton(TouchControls.Act.Fire2, "Fire2", "fire", UiKit.Accent, false);
                fire2Btn.icon.color = UiKit.AccentSoft;
                touch.BuildStick(root, StickHome);
            }
            ApplyControlSettings();
            GameSettings.Changed += ApplyControlSettings;
        }

        // Standard places of the controls, right-handed: offset from the bottom-right corner
        // (FIRE 2 and the stick: from the bottom-left) and diameter. Order = TouchControls.Act.
        public static readonly Vector2[] ControlPos = { new Vector2(-188f, 188f), new Vector2(108f, 509f), new Vector2(-403f, 130f), new Vector2(-345f, 308f), new Vector2(-139f, 390f) };
        // FIRE 2 and ZOOM are 120 so every control is at least 44 pt to touch (with the 18 % slack).
        public static readonly float[] ControlSize = { 215f, 120f, 135f, 135f, 120f };
        public static readonly Vector2 StickHome = new Vector2(296f, 241f);
        /// <summary>True for controls that sit on the stick's side of the screen.</summary>
        public static bool OnStickSide(int item) => item == (int)TouchControls.Act.Fire2 || item == 5;

        /// <summary>Puts every control where the player's settings say: hand, size, opacity, moved buttons.</summary>
        void ApplyControlSettings()
        {
            if (touch == null) return;
            bool left = GameSettings.LeftHanded;
            float size = GameSettings.ButtonSize;
            var all = new[] { fireBtn, fire2Btn, specialBtn, powerBtn, zoomBtn };
            for (int i = 0; i < all.Length; i++)
            {
                var b = all[i];
                if (b == null) continue;
                bool stickSide = OnStickSide(i);
                Vector2 p = ControlPos[i] + GameSettings.LayoutOffset(i);
                // Mirror for left-handed players: right-corner controls go to the left corner and back.
                bool rightCorner = stickSide == left;
                b.rt.anchorMin = b.rt.anchorMax = new Vector2(rightCorner ? 1f : 0f, 0f);
                b.rt.anchoredPosition = new Vector2(rightCorner ? -Mathf.Abs(p.x) : Mathf.Abs(p.x), p.y);
                float d = ControlSize[i] * size;
                b.rt.sizeDelta = new Vector2(d, d);
                touch.SetRadius((TouchControls.Act)i, d * 0.5f);
                var g = b.rt.GetComponent<CanvasGroup>();
                if (g == null) g = b.rt.gameObject.AddComponent<CanvasGroup>();
                g.alpha = GameSettings.ButtonOpacity;
            }
            if (fire2Btn != null) fire2Btn.rt.gameObject.SetActive(GameSettings.SecondFire);
            touch.leftHanded = left;
            touch.fixedStick = GameSettings.FixedStick;
            touch.SetStickHome(StickHome + GameSettings.LayoutOffset(5));
            // The weapon readout follows the fire button's side.
            foreach (var t in new[] { weaponName, ammoText })
            {
                var rt = (RectTransform)t.transform.parent;
                rt.anchorMin = rt.anchorMax = new Vector2(left ? 0f : 1f, 0f);
                rt.anchoredPosition = new Vector2(left ? 250f : -250f, rt.anchoredPosition.y);
                t.alignment = left ? TextAnchor.MiddleLeft : TextAnchor.MiddleRight;
            }
        }

        ActionBtn MakeButton(TouchControls.Act act, string name, string icon, Color tint, bool aims)
        {
            var b = new ActionBtn();
            float size = ControlSize[(int)act];
            b.rt = UiKit.Rect(name, touchControls.transform, new Vector2(1f, 0f), ControlPos[(int)act], new Vector2(size, size));
            b.fill = UiKit.Image(b.rt, UiKit.Disc, new Color(0.04f, 0.05f, 0.063f, 0.5f));
            UiKit.Child(b.rt, "Track", UiKit.RingThin, A(Bone, 0.4f));
            // The charge ring fills as the weapon or power comes ready.
            b.charge = UiKit.Child(b.rt, "Charge", UiKit.Ring, tint);
            b.charge.type = Image.Type.Filled;
            b.charge.fillMethod = Image.FillMethod.Radial360;
            b.charge.fillOrigin = (int)Image.Origin360.Top;
            b.charge.fillClockwise = true;
            var ic = UiKit.Rect("Icon", b.rt, new Vector2(0.28f, 0.28f), new Vector2(0.72f, 0.72f), Vector2.zero, Vector2.zero);
            b.icon = UiKit.Image(ic, UiKit.Icon(icon), Bone);
            b.num = UiKit.Label(UiKit.Rect("Num", b.rt, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(size, size * 0.4f)), "", Mathf.RoundToInt(size * 0.3f), Bone, TextAnchor.MiddleCenter, true);
            touch.Register(act, b.rt, size * 0.5f, aims);
            return b;
        }

        public void ConnectControls(RobotInput input)
        {
            input.touch = touch;
        }

        // =====================================================================
        // Show / bind
        // =====================================================================

        public void ShowFight()
        {
            HideAll();
            fightPanel.SetActive(true);
            GameAudio.SetCue(MusicCue.Calm, 3f);
            GameAudio.PlayAmbience(true);
            BindPlayer();
            ResetTeamHud();
            feedDead.Clear();
            for (int i = 0; i < FeedRows; i++) feedRow[i].SetActive(false);
        }

        /// <summary>Points the readouts at the player's robot (again after a respawn).</summary>
        public void BindPlayer()
        {
            special = null;
            primary = null;
            lastAmmo = -2;
            lastHpKey = -1;
            lastPowerState = -1;
            lastPowerPct = -1;
            playerLoco = null;
            playerPower = null;
            playerShield = null;
            if (shieldBar != null) shieldBar.SetActive(false);
            lastHealth = -1f;
            var p = match.Player;
            BindDamage(p);
            if (p == null) return;
            playerLoco = p.GetComponent<Locomotion>();
            playerPower = p.GetComponent<Superpower>();
            playerShield = playerPower as ShieldBrace;
            if (shieldBar != null) shieldBar.SetActive(playerShield != null);
            powerLabel.text = playerPower != null ? playerPower.title : "BOOST";
            if (powerBtn != null && powerBtn.caption != null) powerBtn.caption.text = playerPower != null ? playerPower.button : "BOOST";
            foreach (var w in p.GetComponents<Weapon>())
            {
                if (w.slot == Weapon.Slot.Special) special = w;
                else if (primary == null) primary = w;
            }
            playerName.text = p.displayName;
            if (weaponName != null) weaponName.text = primary != null ? primary.displayName.ToUpperInvariant() : "";
            if (specialBtn != null) specialBtn.rt.gameObject.SetActive(special != null);
        }

        static readonly Dictionary<int, string> ammoStrings = new Dictionary<int, string>();

        /// <summary>"48 / 80", made once per value so firing doesn't churn garbage.</summary>
        static string AmmoString(int n, int mag)
        {
            int key = n * 1000 + mag;
            if (!ammoStrings.TryGetValue(key, out var s)) ammoStrings[key] = s = n + " / " + mag;
            return s;
        }

        static readonly string[] percentStrings = new string[101];
        int lastPowerPct = -1;

        static string Percent(int p) => percentStrings[p] ?? (percentStrings[p] = p + " %");

        static readonly Dictionary<int, string> secondStrings = new Dictionary<int, string>();

        static string Seconds(int tenths)
        {
            if (!secondStrings.TryGetValue(tenths, out var s)) secondStrings[tenths] = s = (tenths / 10) + "." + (tenths % 10) + " s";
            return s;
        }

        // =====================================================================
        // Every frame
        // =====================================================================

        void UpdateFight()
        {
            var p = match.Player;
            if (p != null)
            {
                float hp = p.HealthFraction;
                SetFill(healthFill, hp);
                if (playerShield != null) SetFill(shieldFill, playerShield.Shield01);
                healthImg.color = hp > 0.5f ? UiKit.Green : hp > 0.25f ? UiKit.Yellow : UiKit.Red;
                // Only make a new string when the number changes (no garbage every frame).
                int hpNow = Mathf.CeilToInt(Mathf.Max(0f, p.Health));
                if (hpNow != lastHpKey)
                {
                    lastHpKey = hpNow;
                    healthText.text = HpString(hpNow) + "<size=28><color=#F2EFE6B4>  / " + HpString(Mathf.RoundToInt(p.maxHealth)) + "</color></size>";
                }
                UpdatePower();
                UpdateWeapons();

                if (lastHealth >= 0f && hp < lastHealth && Time.unscaledTime - lastHitSound > 0.18f)
                {
                    lastHitSound = Time.unscaledTime;
                    GameAudio.Play2D(Sfx.HitTaken2D, Mathf.Clamp01(0.35f + (lastHealth - hp) * 8f));
                }
                // With the direction arcs the full-screen flash is only a faint warning when badly hurt.
                if (lastHealth >= 0f && hp < lastHealth && (!DamageArcs || hp < 0.25f))
                    damageFlash.color = new Color(1f, 0.1f, 0f, Mathf.Min(DamageArcs ? 0.12f : 0.35f, damageFlash.color.a + (lastHealth - hp) * 4f));
                lastHealth = hp;
            }

            // Lock first: the name tags read which robot it is showing so they never draw a second bar for it.
            if (p != damageBound) BindDamage(p);
            UpdateDamageArcs();
            UpdateTargetMarker(p);
            UpdateAim(p);
            UpdateTeamHud();
            UpdateCoach(p);
            UpdateFeed();
            UpdateFps();
        }

        void UpdatePower()
        {
            if (playerLoco == null) return;
            float fuel = playerLoco.Fuel01;
            SetFill(fuelFill, fuel);
            bool active = playerPower != null && playerPower.Active;
            bool ready = playerPower == null ? fuel > 0.25f : playerPower.IsReady;
            int state = active ? 2 : ready ? 1 : 0;
            // While charging, the state shows how far (a bare "CHARGING" beside an almost full bar read as broken).
            int pct = state == 0 ? Mathf.Clamp(Mathf.FloorToInt(fuel * 100f), 0, 99) : 0;
            if (state == 0 && pct != lastPowerPct)
            {
                lastPowerPct = pct;
                powerState.text = Percent(pct);
            }
            if (state != lastPowerState)
            {
                lastPowerState = state;
                lastPowerPct = state == 0 ? pct : -1;
                powerState.text = state == 2 ? "ACTIVE" : state == 1 ? "READY" : Percent(pct);
                powerState.color = state == 0 ? UiKit.TextDim : UiKit.Cyan;
                if (powerBtn != null)
                {
                    powerBtn.fill.color = state == 0 ? new Color(0.04f, 0.05f, 0.063f, 0.5f) : A(UiKit.Cyan, state == 2 ? 0.4f : 0.2f);
                    powerBtn.icon.color = A(Bone, state == 0 ? 0.45f : 1f);
                    powerBtn.charge.color = A(UiKit.Cyan, state == 0 ? 0.6f : 1f);
                }
            }
            if (powerBtn != null) powerBtn.charge.fillAmount = fuel;
        }

        /// <summary>Main gun: magazine above the buttons, reload on the FIRE ring. Special: countdown on its button.</summary>
        void UpdateWeapons()
        {
            if (primary != null && fireBtn != null)
            {
                bool mag = primary.HasMagazine;
                bool slow = primary.cooldown >= 1.2f;
                fireBtn.charge.fillAmount = mag ? primary.Ammo01 : slow ? primary.Ready01 : 1f;
                float left = primary.ReloadLeft;
                int tenths = left > 0.25f && (slow || primary.Reloading) ? Mathf.CeilToInt(left * 10f) : 0;
                if (tenths != fireBtn.key)
                {
                    fireBtn.key = tenths;
                    fireBtn.num.text = tenths > 0 ? Seconds(tenths) : "";
                    fireBtn.num.color = UiKit.AccentSoft;
                    fireBtn.num.rectTransform.anchoredPosition = new Vector2(0f, -58f);
                    fireBtn.num.fontSize = 30;
                    fireBtn.icon.rectTransform.anchoredPosition = new Vector2(0f, tenths > 0 ? 14f : 0f);
                    fireBtn.icon.color = A(Bone, tenths > 0 ? 0.6f : 1f);
                }

                int key = !mag ? -1 : primary.Reloading ? -3 : primary.Ammo;
                if (key != lastAmmo && ammoText != null)
                {
                    lastAmmo = key;
                    if (key == -1) ammoText.text = "";
                    else if (key == -3) { ammoText.text = "RELOADING"; ammoText.color = UiKit.AccentSoft; }
                    else
                    {
                        ammoText.text = AmmoString(key, primary.magazine);
                        ammoText.color = key <= Mathf.Max(1, primary.magazine / 5) ? UiKit.Red : UiKit.TextDim;
                    }
                }
            }

            if (special != null && specialBtn != null)
            {
                specialBtn.charge.fillAmount = special.Ready01;
                var rail = special as PlasmaRailgun;
                bool charging = rail != null && rail.IsCharging;
                int secs = special.IsReady || charging ? 0 : Mathf.CeilToInt(special.ReloadLeft);
                int key = charging ? -5 : secs;
                if (key != specialBtn.key)
                {
                    specialBtn.key = key;
                    bool ready = secs == 0;
                    specialBtn.num.text = ready ? "" : secs.ToString();
                    specialBtn.icon.color = A(Bone, ready ? 1f : 0.22f);
                    specialBtn.fill.color = charging ? A(UiKit.Accent, 0.45f) : ready ? A(UiKit.Accent, 0.2f) : new Color(0.04f, 0.05f, 0.063f, 0.5f);
                }
            }

            var fc = FollowCamera.Main;
            if (zoomBtn != null)
            {
                int z = fc != null && fc.Zoomed ? 1 : 0;
                if (z != zoomBtn.key)
                {
                    zoomBtn.key = z;
                    zoomBtn.charge.fillAmount = z;
                    zoomBtn.fill.color = z == 1 ? A(Bone, 0.3f) : new Color(0.04f, 0.05f, 0.063f, 0.5f);
                }
            }
        }

        void UpdateTargetMarker(Damageable p)
        {
            if (p != turretOwner) { turretOwner = p; playerTurret = p != null ? p.GetComponent<Turret>() : null; }
            var turret = p != null && !p.IsDead ? playerTurret : null;
            var cam = Camera.main;
            lockShown = null;
            if (turret == null || turret.Target == null || cam == null)
            {
                if (targetMarker.gameObject.activeSelf) targetMarker.gameObject.SetActive(false);
                return;
            }
            var t = turret.Target;
            Vector3 sp = cam.WorldToScreenPoint(t.Center + Vector3.up * (t.size * 3.2f + 2f));
            if (sp.z < 0f)
            {
                targetMarker.gameObject.SetActive(false);
                return;
            }
            lockShown = t;
            targetMarker.gameObject.SetActive(true);
            SetFill(lockHealth, t.HealthFraction);
            int hp = Mathf.CeilToInt(Mathf.Max(0f, t.Health));
            if (hp != lockHpKey)
            {
                lockHpKey = hp;
                lockHp.text = HpString(hp);
            }
            int metres = Mathf.RoundToInt(Vector3.Distance(p.transform.position, t.Center));
            if (t != lastTarget || metres != lockRangeKey)
            {
                lastTarget = t;
                lockRangeKey = metres;
                lockName.text = t.displayName + "   " + RangeString(metres);
            }
            var parentRt = (RectTransform)targetMarker.parent;
            if (RectTransformUtility.ScreenPointToLocalPointInRectangle(parentRt, sp, null, out Vector2 local))
                targetMarker.anchoredPosition = local;
        }

        /// <summary>Your shot finished a robot (any gun, also small rounds and splash): red, larger marker and DESTROYED.</summary>
        void ConfirmKill()
        {
            if (gunReticle == null || !fightPanel.activeSelf) return;
            killMarkUntil = hitMarkerUntil = Time.unscaledTime + 0.5f;
            foreach (var b in hitMarkerBars) b.color = ArmourBounce;
            hitMarker.localScale = new Vector3(1.4f, 1.4f, 1f);
            hitMarker.gameObject.SetActive(true);
            if (!hitText.text.StartsWith("DESTROYED")) hitText.text = "DESTROYED";
            hitText.color = ArmourBounce;
            hitTextUntil = Time.unscaledTime + 1.4f;
        }

        float killMarkUntil;

        void OnPlayerHit(Damageable target, float damage, Gunnery.Result r, bool big)
        {
            if (gunReticle == null || !fightPanel.activeSelf) return;
            // A kill confirmation keeps the marker for its half second.
            if (Time.unscaledTime < killMarkUntil) return;
            hitMarker.localScale = Vector3.one;
            Color c = r.ricochet ? ArmourBounce : r.mult >= 1.25f ? ArmourWeak : r.mult < 0.9f ? ArmourThick : Color.white;
            hitMarkerUntil = Time.unscaledTime + (big ? 0.35f : 0.12f);
            foreach (var b in hitMarkerBars) b.color = c;
            hitMarker.gameObject.SetActive(true);
            if (!big) return; // small rounds: just the marker, coloured by what they hit
            hitTextUntil = Time.unscaledTime + 1.4f;
            hitText.color = c;
            if (r.ricochet) hitText.text = "RICOCHET";
            else if (target != null && target.IsDead) hitText.text = "DESTROYED  " + Mathf.RoundToInt(damage);
            else hitText.text = Gunnery.FaceName(r.face) + "  " + Mathf.RoundToInt(damage);
            GameAudio.Play2D(r.ricochet ? Sfx.HitConfirmRicochet2D : Sfx.HitConfirm2D);
        }

        void UpdateAim(Damageable p)
        {
            if (gunReticle == null) return;
            var cam = Camera.main;
            var turret = p != null && !p.IsDead ? playerTurret : null;
            if (turret == null || cam == null || primary == null)
            {
                if (gunReticle.gameObject.activeSelf) gunReticle.gameObject.SetActive(false);
                return;
            }
            if (!gunReticle.gameObject.activeSelf) gunReticle.gameObject.SetActive(true);

            var g = primary.Gun;
            Vector3 origin = turret.GunOrigin, fwd = turret.GunForward;
            float speed = g.None ? 0f : g.speed;
            bool hitSomething = Gunnery.Predict(origin, fwd, speed, g.gravity, Mathf.Max(turret.GunRange * 1.3f, 300f), p.Body, out RaycastHit hit);
            Vector3 point = hitSomething ? hit.point : origin + fwd * Mathf.Max(turret.GunRange, 300f);
            Vector3 sp = cam.WorldToScreenPoint(point);
            if (sp.z < 0f)
            {
                gunReticle.gameObject.SetActive(false);
                return;
            }
            var parentRt = (RectTransform)gunReticle.parent;
            if (RectTransformUtility.ScreenPointToLocalPointInRectangle(parentRt, sp, null, out Vector2 local))
                gunReticle.anchoredPosition = local;

            // The circle's size on screen: its angle against the camera's view angle.
            float scale = canvas != null && canvas.scaleFactor > 0f ? canvas.scaleFactor : 1f;
            float halfFov = cam.fieldOfView * 0.5f * Mathf.Deg2Rad;
            float disp = g.None ? 0f : primary.Dispersion;
            // Seen from the camera the circle at the impact point looks a little bigger or
            // smaller than from the guns; scale by the two distances.
            float gunDist = Vector3.Distance(origin, point), camDist = Mathf.Max(1f, Vector3.Distance(cam.transform.position, point));
            float radPx = Mathf.Tan(disp * Mathf.Deg2Rad) * gunDist / camDist / Mathf.Tan(halfFov) * UnityEngine.Screen.height * 0.5f;
            float d = Mathf.Clamp(radPx / scale * 2f, 26f, 700f);
            gunReticle.sizeDelta = new Vector2(d, d);
            reticleInfo.anchoredPosition = new Vector2(Mathf.Min(d * 0.5f, 150f) + 172f, 0f);

            // What the armour under the circle will do to the shot.
            int verdict = 0;
            var target = hitSomething ? hit.collider.GetComponentInParent<Damageable>() : null;
            if (target != null && !target.IsDead && target.team != p.team)
            {
                bool beam = primary is PulseLaser || primary is IonBeam || primary is PlasmaRailgun;
                bool splashOnly = primary is RocketPods || primary is Flamethrower;
                Vector3 inDir = (point - origin).normalized;
                if (splashOnly) verdict = 2;
                else
                {
                    var r = Gunnery.Evaluate(target, hit.collider, hit.normal, inDir, beam ? Gunnery.Kind.Energy : Gunnery.Kind.Kinetic);
                    verdict = r.ricochet ? 4 : r.mult >= 1.25f ? 1 : r.mult < 0.9f ? 3 : 2;
                }
            }
            Color col = verdict == 0 ? ReticleWhite : verdict == 1 ? ArmourWeak : verdict == 2 ? ArmourNormal : verdict == 3 ? ArmourThick : ArmourBounce;
            if (verdict != armourKey)
            {
                armourKey = verdict;
                armourText.text = ArmourWords[verdict];
                armourText.color = col;
            }
            // Brighter once fully aimed.
            col.a = Mathf.Lerp(0.55f, 1f, primary.Aimed01);
            reticleRing.color = col;
            reticleDot.color = col;
            foreach (var img in reticleTickImgs) img.color = col;

            // Range to the aim point, and the reload countdown for slow guns.
            int metres = Mathf.RoundToInt(Vector3.Distance(p.transform.position, turret.AimPoint));
            if (metres != rangeKey)
            {
                rangeKey = metres;
                reticleRange.text = metres >= 1400 ? "" : RangeString(metres);
            }
            float left = primary.ReloadLeft;
            bool slow = primary.cooldown >= 1.2f || primary.Reloading;
            int tenths = left > 0.25f && slow ? Mathf.CeilToInt(left * 10f) : 0;
            if (tenths != reloadKey)
            {
                reloadKey = tenths;
                reticleReload.text = tenths > 0 ? "RELOAD  " + Seconds(tenths) : "";
            }
            bool arc = tenths > 0;
            if (reloadArc.enabled != arc) reloadArc.enabled = arc;
            if (arc) reloadArc.fillAmount = primary.Reloading ? primary.Reload01 : primary.Ready01;

            if (hitMarker.gameObject.activeSelf && Time.unscaledTime > hitMarkerUntil) hitMarker.gameObject.SetActive(false);
            if (hitText.text.Length > 0)
            {
                float k = hitTextUntil - Time.unscaledTime;
                if (k <= 0f) hitText.text = "";
                else { var c = hitText.color; c.a = Mathf.Clamp01(k / 0.4f); hitText.color = c; }
            }
        }
    }
}
