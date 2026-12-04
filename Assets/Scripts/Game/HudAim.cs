using UnityEngine;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// The gunner's reticle. The small cross in the middle of the screen is where you are
    /// looking; the circle is where the main gun really points and how far its shots can
    /// stray (it lags while the guns swing round, opens up while you move or fire, and
    /// tightens when you hold still). Its colour reads the armour under it: green for thin
    /// armour, amber for normal, orange for thick front plates, red where a shell would
    /// glance off. Hits flash a marker and say what they hit.
    /// </summary>
    public partial class Hud
    {
        RectTransform gunReticle, reticleTicks, hitMarker;
        Image reticleRing, reticleDot, zoomCharge;
        Image[] hitMarkerBars, reticleTickImgs;
        Text reticleRange, reticleReload, hitText;
        TouchButton zoomButton;
        float hitMarkerUntil, hitTextUntil;
        int rangeKey = -1, reloadKey = -1;
        static Hud aimHud;
        static bool hitHooked;

        static readonly Color ReticleWhite = new Color(1f, 1f, 1f, 0.9f);
        static readonly Color ReticleWeak = new Color(0.45f, 0.95f, 0.45f, 1f);
        static readonly Color ReticleNormal = new Color(1f, 0.82f, 0.3f, 1f);
        static readonly Color ReticleStrong = new Color(1f, 0.5f, 0.18f, 1f);
        static readonly Color ReticleBounce = new Color(0.95f, 0.22f, 0.18f, 1f);

        void BuildAim()
        {
            aimHud = this;
            if (!hitHooked)
            {
                hitHooked = true;
                Gunnery.PlayerHit += (t, dmg, r, big) => { if (aimHud != null) aimHud.OnPlayerHit(t, dmg, r, big); };
            }

            gunReticle = UiKit.Rect("GunReticle", fightPanel.transform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(60f, 60f));
            UiKit.OwnCanvas(gunReticle);
            var ring = UiKit.Fill("Ring", gunReticle);
            reticleRing = UiKit.Image(ring, UiKit.Ring, ReticleWhite);
            // Four short ticks just outside the circle, so it reads even when it is tiny.
            reticleTicks = UiKit.Fill("Ticks", gunReticle);
            foreach (var a in new[] { new Vector2(0.5f, 1f), new Vector2(0.5f, 0f), new Vector2(1f, 0.5f), new Vector2(0f, 0.5f) })
            {
                Vector2 outward = (a - new Vector2(0.5f, 0.5f)) * 2f;
                var tick = UiKit.Rect("Tick", reticleTicks, a, outward * 9f, outward.x == 0f ? new Vector2(3f, 14f) : new Vector2(14f, 3f));
                UiKit.Image(tick, null, ReticleWhite);
            }
            reticleTickImgs = reticleTicks.GetComponentsInChildren<Image>();
            var dot = UiKit.Rect("Dot", gunReticle, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(6f, 6f));
            reticleDot = UiKit.Image(dot, UiKit.Circle, ReticleWhite);

            reticleRange = UiKit.Label(UiKit.Rect("Range", gunReticle, new Vector2(0.5f, 0f), new Vector2(0f, -30f), new Vector2(200f, 30f)), "", 22, new Color(1f, 1f, 1f, 0.75f), TextAnchor.MiddleCenter, true);
            reticleRange.horizontalOverflow = HorizontalWrapMode.Overflow;
            reticleReload = UiKit.Label(UiKit.Rect("Reload", gunReticle, new Vector2(0.5f, 1f), new Vector2(0f, 30f), new Vector2(260f, 30f)), "", 22, UiKit.Yellow, TextAnchor.MiddleCenter, true);
            reticleReload.horizontalOverflow = HorizontalWrapMode.Overflow;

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
            hitText = UiKit.Label(UiKit.Rect("HitText", gunReticle, new Vector2(1f, 0.5f), new Vector2(170f, 0f), new Vector2(300f, 34f)), "", 26, Color.white, TextAnchor.MiddleLeft, true);
            hitText.horizontalOverflow = HorizontalWrapMode.Overflow;
        }

        /// <summary>The ZOOM touch button (tap to zoom in, tap again to zoom out).</summary>
        void BuildZoomButton()
        {
            zoomButton = ActionButton("ZOOM", new Vector2(-430f, 395f), 140f, UiKit.Cyan, out zoomCharge);
        }

        void OnPlayerHit(Damageable target, float damage, Gunnery.Result r, bool big)
        {
            if (gunReticle == null || !fightPanel.activeSelf) return;
            Color c = r.ricochet ? ReticleBounce : r.mult >= 1.25f ? ReticleWeak : r.mult < 0.9f ? ReticleStrong : Color.white;
            hitMarkerUntil = Time.unscaledTime + (big ? 0.35f : 0.12f);
            foreach (var b in hitMarkerBars) b.color = c;
            hitMarker.gameObject.SetActive(true);
            if (!big) return; // small rounds: just the marker, coloured by what they hit
            hitTextUntil = Time.unscaledTime + 1.4f;
            hitText.color = c;
            if (r.ricochet) hitText.text = "RICOCHET";
            else if (target != null && target.IsDead) hitText.text = "DESTROYED  " + Mathf.RoundToInt(damage);
            else hitText.text = Gunnery.FaceName(r.face) + "  " + Mathf.RoundToInt(damage);
            if (big) GameAudio.Play2D(Sfx.MetalHit, r.ricochet ? 0.35f : 0.25f);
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
            float d = Mathf.Clamp(radPx / scale * 2f, 22f, 700f);
            gunReticle.sizeDelta = new Vector2(d, d);

            // Colour: the armour the shot would meet there.
            Color col = ReticleWhite;
            var target = hitSomething ? hit.collider.GetComponentInParent<Damageable>() : null;
            if (target != null && !target.IsDead && target.team != p.team)
            {
                bool beam = primary is PulseLaser || primary is IonBeam || primary is PlasmaRailgun;
                bool splashOnly = primary is RocketPods || primary is Flamethrower;
                Vector3 inDir = (point - origin).normalized;
                if (splashOnly) col = ReticleNormal;
                else
                {
                    var r = Gunnery.Evaluate(target, hit.collider, hit.normal, inDir, beam ? Gunnery.Kind.Energy : Gunnery.Kind.Kinetic);
                    col = r.ricochet ? ReticleBounce : r.mult >= 1.25f ? ReticleWeak : r.mult < 0.9f ? ReticleStrong : ReticleNormal;
                }
            }
            // Brighter and solid once fully aimed.
            float aimed = primary.Aimed01;
            col.a = Mathf.Lerp(0.55f, 1f, aimed);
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
            int tenths = left > 0.25f && (primary.cooldown >= 1.2f || primary.Reloading) ? Mathf.CeilToInt(left * 10f) : 0;
            if (tenths != reloadKey)
            {
                reloadKey = tenths;
                reticleReload.text = tenths > 0 ? (tenths / 10) + "." + (tenths % 10) + " s" : "";
            }

            if (hitMarker.gameObject.activeSelf && Time.unscaledTime > hitMarkerUntil) hitMarker.gameObject.SetActive(false);
            if (hitText.text.Length > 0)
            {
                float k = hitTextUntil - Time.unscaledTime;
                if (k <= 0f) hitText.text = "";
                else { var c = hitText.color; c.a = Mathf.Clamp01(k / 0.4f); hitText.color = c; }
            }

            var fc = FollowCamera.Main;
            if (zoomCharge != null) zoomCharge.fillAmount = fc != null && fc.Zoomed ? 1f : 0f;
        }
    }
}
