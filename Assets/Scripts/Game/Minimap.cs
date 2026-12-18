using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// Round radar in the corner. It turns with the camera, so "up" on the map is
    /// the way you're looking. Enemies are red dots, teammates blue, capture points rings; things out of range sit on the rim.
    /// </summary>
    public class Minimap : MonoBehaviour
    {
        public float worldRadius = 170f;
        public float arenaHalfSize = Frontier.Half;

        RectTransform rotor;
        RectTransform arenaRect;
        RectTransform playerArrow;
        float mapRadius;
        readonly Dictionary<Damageable, RectTransform> dots = new Dictionary<Damageable, RectTransform>();
        readonly Dictionary<Damageable, (Image img, bool building)> dotInfo = new Dictionary<Damageable, (Image, bool)>();
        readonly List<Damageable> stale = new List<Damageable>();
        readonly List<CaptureZone> staleZones = new List<CaptureZone>();
        readonly Dictionary<CaptureZone, (RectTransform rt, Image img, Text label)> zones = new Dictionary<CaptureZone, (RectTransform, Image, Text)>();

        public static Minimap Create(Transform parent, Vector2 anchor, Vector2 pos, float size)
        {
            var rt = UiKit.Rect("Minimap", parent, anchor, pos, new Vector2(size, size));
            UiKit.OwnCanvas(rt);
            var map = rt.gameObject.AddComponent<Minimap>();
            map.Build(rt, size);
            return map;
        }

        void Build(RectTransform rt, float size)
        {
            mapRadius = size * 0.5f - 10f;
            var bg = UiKit.Image(rt, UiKit.Circle, new Color(0.04f, 0.05f, 0.063f, 0.62f));
            var mask = rt.gameObject.AddComponent<Mask>();
            mask.showMaskGraphic = true;

            rotor = UiKit.Rect("Rotor", rt, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(size, size));

            // Range rings and cross lines for a radar look.
            foreach (float k in new[] { 0.33f, 0.66f })
            {
                var r = UiKit.Rect("RangeRing", rt, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.one * size * k);
                UiKit.Image(r, UiKit.Ring, new Color(0.949f, 0.937f, 0.902f, 0.16f));
            }
            var h = UiKit.Rect("LineH", rt, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(size, 2f));
            UiKit.Image(h, null, new Color(0.949f, 0.937f, 0.902f, 0.1f));
            var v = UiKit.Rect("LineV", rt, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(2f, size));
            UiKit.Image(v, null, new Color(0.949f, 0.937f, 0.902f, 0.1f));

            // Arena walls as a square that turns with the view.
            float scale = mapRadius / worldRadius;
            arenaRect = UiKit.Rect("Arena", rotor, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.one * arenaHalfSize * 2f * scale);
            foreach (var (anchor, sz) in new[]
            {
                (new Vector2(0.5f, 1f), new Vector2(arenaHalfSize * 2f * scale, 4f)),
                (new Vector2(0.5f, 0f), new Vector2(arenaHalfSize * 2f * scale, 4f)),
                (new Vector2(0f, 0.5f), new Vector2(4f, arenaHalfSize * 2f * scale)),
                (new Vector2(1f, 0.5f), new Vector2(4f, arenaHalfSize * 2f * scale)),
            })
            {
                var wall = UiKit.Rect("Wall", arenaRect, anchor, Vector2.zero, sz);
                UiKit.Image(wall, null, new Color(0.949f, 0.937f, 0.902f, 0.35f));
            }

            // Where the camera looks: the map turns with the view, so a fixed wedge pointing up.
            var cone = UiKit.Rect("View", rt, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.one * size * 0.62f);
            cone.localRotation = Quaternion.Euler(0f, 0f, 30f);
            var coneImg = UiKit.Image(cone, UiKit.Circle, new Color(0.949f, 0.937f, 0.902f, 0.09f));
            coneImg.type = Image.Type.Filled;
            coneImg.fillMethod = Image.FillMethod.Radial360;
            coneImg.fillOrigin = (int)Image.Origin360.Top;
            coneImg.fillClockwise = true;
            coneImg.fillAmount = 60f / 360f;

            // You: bone white, so you never get lost among the blue allies.
            playerArrow = UiKit.Rect("Player", rt, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(34f, 40f));
            UiKit.Image(playerArrow, UiKit.Triangle, UiKit.TextBright);
        }

        void LateUpdate()
        {
            var match = MatchManager.Instance;
            var cam = FollowCamera.Main;
            if (match == null || match.Player == null || cam == null) return;

            Vector3 center = match.Player.transform.position;
            float camYaw = cam.transform.eulerAngles.y;
            float scale = mapRadius / worldRadius;

            // Rotate the world so the camera's forward points up on the map.
            rotor.localRotation = Quaternion.Euler(0f, 0f, camYaw);
            arenaRect.anchoredPosition = new Vector2(-center.x, -center.z) * scale;

            float playerYaw = match.Player.transform.eulerAngles.y;
            playerArrow.localRotation = Quaternion.Euler(0f, 0f, camYaw - playerYaw);

            // Capture points: coloured rings with their letter.
            foreach (var z in CaptureZone.All)
            {
                if (z == null) continue;
                if (!zones.TryGetValue(z, out var zr))
                {
                    var ring = UiKit.Rect("Zone", rotor, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.one * z.radius * 2f * scale);
                    ring.SetAsFirstSibling();
                    UiKit.Image(ring, UiKit.Ring, Color.white);
                    var t = UiKit.Label(ring, z.label.Length > 1 ? z.label.Substring(0, 1) : z.label, 22, Color.white, TextAnchor.MiddleCenter, true);
                    zr = (ring, ring.GetComponent<Image>(), t);
                    zones[z] = zr;
                }
                Vector3 zo = z.transform.position - center;
                zr.rt.anchoredPosition = new Vector2(zo.x, zo.z) * scale;
                Color zc = CaptureZone.TeamColor(z.Owner);
                zr.img.color = zc;
                zr.label.color = zc;
                zr.label.rectTransform.localRotation = Quaternion.Euler(0f, 0f, -camYaw);
            }
            // Rings of zones that are gone (King of the Hill moves its hill) go with them.
            staleZones.Clear();
            foreach (var kv in zones) if (kv.Key == null) staleZones.Add(kv.Key);
            foreach (var k in staleZones)
            {
                if (zones[k].rt != null) Destroy(zones[k].rt.gameObject);
                zones.Remove(k);
            }

            foreach (var d in Damageable.All)
            {
                if (d == null || d == match.Player) continue;
                bool ally = d.team == match.Player.team;
                bool building;
                if (dotInfo.TryGetValue(d, out var info)) building = info.building;
                else building = d.GetComponent<Locomotion>() == null;
                if (!dots.TryGetValue(d, out var dot))
                {
                    dot = UiKit.Rect(ally ? "Ally" : "Enemy", rotor, new Vector2(0.5f, 0.5f), Vector2.zero, building ? new Vector2(30f, 30f) : new Vector2(ally ? 20f : 26f, ally ? 20f : 26f));
                    UiKit.Image(dot, building ? UiKit.Chamfer : UiKit.Circle, ally ? UiKit.Cyan : UiKit.Red);
                    if (!ally && !building) UiKit.Child(dot, "Ring", UiKit.Ring, new Color(1f, 0.8f, 0.7f, 0.9f));
                    dots[d] = dot;
                    info = (dot.GetComponent<Image>(), building);
                    dotInfo[d] = info;
                }
                Vector3 off = d.transform.position - center;
                Vector2 p = new Vector2(off.x, off.z) * scale;
                bool outside = p.magnitude > mapRadius - 12f;
                if (outside) p = p.normalized * (mapRadius - 12f);
                dot.anchoredPosition = p;
                float pulse = ally || building ? 1f : 1f + Mathf.Sin(Time.unscaledTime * 6f) * 0.12f;
                dot.localScale = Vector3.one * (outside ? 0.7f : pulse) * (d.IsDead ? 0.6f : 1f);
                info.img.color = d.IsDead ? new Color(0.4f, 0.4f, 0.4f, 0.8f) : ally ? UiKit.Cyan : UiKit.Red;
            }

            // Remove dots for robots that no longer exist.
            stale.Clear();
            foreach (var kv in dots) if (kv.Key == null) stale.Add(kv.Key);
            foreach (var k in stale)
            {
                if (dots[k] != null) Destroy(dots[k].gameObject);
                dots.Remove(k);
                dotInfo.Remove(k);
            }
        }
    }
}
