using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// Shared look for every screen: gunmetal plates with a thin hairline edge, bone-white
    /// text, one signal-orange accent, blue for your side and red for the enemy.
    /// Fonts are Barlow Condensed (labels, titles) and Barlow (longer text), both OFL.
    /// </summary>
    public static class UiKit
    {
        public static readonly Color PanelColor = new Color(0.047f, 0.059f, 0.071f, 0.72f);
        public static readonly Color PanelEdge = new Color(0.949f, 0.937f, 0.902f, 0.2f);
        /// <summary>Your side: allies, your power, friendly markers.</summary>
        public static readonly Color Cyan = new Color(0.357f, 0.714f, 1f);
        /// <summary>The one UI accent: signal orange.</summary>
        public static readonly Color Accent = new Color(1f, 0.478f, 0.102f);
        /// <summary>Same as the accent (old name, used all over the screens).</summary>
        public static readonly Color Orange = Accent;
        public static readonly Color AccentSoft = new Color(1f, 0.702f, 0.478f);
        public static readonly Color Yellow = new Color(1f, 0.784f, 0.341f);
        public static readonly Color Red = new Color(1f, 0.302f, 0.239f);
        public static readonly Color Green = new Color(0.608f, 0.89f, 0.416f);
        public static readonly Color TextDim = new Color(0.949f, 0.937f, 0.902f, 0.72f);
        public static readonly Color TextBright = new Color(0.949f, 0.937f, 0.902f);
        public static readonly Color Ink = new Color(0.078f, 0.063f, 0.047f);
        public static readonly Color Steel = new Color(0.047f, 0.059f, 0.071f, 0.62f);

        static Font font, fontStrong, titleFont, bodyFont;
        static Sprite rounded, roundedOutline, sheen, circle, ring, triangle, gear, pauseIcon, chamfer, chamferOutline, vgrad, corner;

        static Font Builtin()
        {
            Font f = null;
            try { f = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf"); } catch { }
            if (f == null) { try { f = Resources.GetBuiltinResource<Font>("Arial.ttf"); } catch { } }
            return f;
        }

        /// <summary>Labels (Barlow Condensed SemiBold).</summary>
        public static Font Font => font != null ? font : font = Resources.Load<Font>("Fonts/BarlowCondensed-SemiBold") ?? Builtin();
        /// <summary>Buttons, numbers and titles (Barlow Condensed Bold).</summary>
        public static Font FontStrong => fontStrong != null ? fontStrong : fontStrong = Resources.Load<Font>("Fonts/BarlowCondensed-Bold") ?? Font;
        public static Font TitleFont => titleFont != null ? titleFont : titleFont = FontStrong;
        /// <summary>Sentences and descriptions (Barlow Medium, not condensed).</summary>
        public static Font BodyFont => bodyFont != null ? bodyFont : bodyFont = Resources.Load<Font>("Fonts/Barlow-Medium") ?? Font;

        // ---------- Generated sprites ----------

        delegate float Shape(float x, float y, int size);

        static Sprite MakeSprite(string name, int size, Shape alpha, Vector4 border, float vScale = 1f)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, name = name, filterMode = FilterMode.Bilinear };
            var px = new Color32[size * size];
            for (int y = 0; y < size; y++)
            for (int x = 0; x < size; x++)
            {
                float a = Mathf.Clamp01(alpha(x + 0.5f, y + 0.5f, size));
                px[y * size + x] = new Color32(255, 255, 255, (byte)(a * 255f));
            }
            tex.SetPixels32(px);
            tex.Apply();
            return Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100f, 0, SpriteMeshType.FullRect, border);
        }

        static float RoundRectDist(float x, float y, int size, float radius)
        {
            float h = size * 0.5f;
            float qx = Mathf.Abs(x - h) - (h - radius);
            float qy = Mathf.Abs(y - h) - (h - radius);
            float outside = new Vector2(Mathf.Max(qx, 0f), Mathf.Max(qy, 0f)).magnitude;
            return outside + Mathf.Min(Mathf.Max(qx, qy), 0f) - radius;
        }

        /// <summary>Signed distance to a box whose top-left and bottom-right corners are cut at 45 degrees.</summary>
        static float ChamferDist(float x, float y, int size, float cut)
        {
            float box = Mathf.Max(Mathf.Max(-x, x - size), Mathf.Max(-y, y - size));
            // Top-left cut: x + (size - y) >= cut ; bottom-right: (size - x) + y >= cut
            float tl = (cut - (x + (size - y))) * 0.7071f;
            float br = (cut - ((size - x) + y)) * 0.7071f;
            return Mathf.Max(box, Mathf.Max(tl, br));
        }

        /// <summary>Small-radius rounded box (bars, segments, chips).</summary>
        public static Sprite Rounded => rounded != null ? rounded : rounded =
            MakeSprite("Rounded", 48, (x, y, s) => 0.5f - RoundRectDist(x, y, s, 6f), new Vector4(10, 10, 10, 10));

        public static Sprite RoundedOutline => roundedOutline != null ? roundedOutline : roundedOutline =
            MakeSprite("RoundedOutline", 48, (x, y, s) =>
            {
                float d = RoundRectDist(x, y, s, 6f);
                return Mathf.Min(0.5f - d, d + 2.5f);
            }, new Vector4(10, 10, 10, 10));

        /// <summary>Cut-corner plate used by panels and buttons.</summary>
        public static Sprite Chamfer => chamfer != null ? chamfer : chamfer =
            MakeSprite("Chamfer", 96, (x, y, s) => 0.5f - RoundRectDist(x, y, s, 6f), new Vector4(32, 32, 32, 32));

        /// <summary>Thin 2px outline of the cut-corner plate.</summary>
        public static Sprite ChamferOutline => chamferOutline != null ? chamferOutline : chamferOutline =
            MakeSprite("ChamferOutline", 96, (x, y, s) =>
            {
                float d = RoundRectDist(x, y, s, 6f);
                return Mathf.Min(0.5f - d, d + 1.6f);
            }, new Vector4(32, 32, 32, 32));

        /// <summary>Faint lighter band along the top edge (replaces the old glossy blob).</summary>
        public static Sprite Sheen => sheen != null ? sheen : sheen =
            MakeSprite("Sheen", 8, (x, y, s) => 0f, Vector4.zero);

        /// <summary>Vertical fade: opaque at the bottom, clear at the top.</summary>
        public static Sprite VGrad => vgrad != null ? vgrad : vgrad =
            MakeSprite("VGrad", 64, (x, y, s) => 1f - y / s, Vector4.zero);

        static Sprite hgrad;

        /// <summary>Horizontal fade: opaque at the right, clear at the left.</summary>
        public static Sprite HGrad => hgrad != null ? hgrad : hgrad =
            MakeSprite("HGrad", 64, (x, y, s) => x / s, Vector4.zero);

        /// <summary>
        /// A soft dark edge over a scrolling list that shows there is more (bottom or right),
        /// gone once the list is at its end.
        /// </summary>
        public static void ScrollHint(ScrollRect scroll, bool horizontal, Color color)
        {
            var view = (RectTransform)scroll.transform;
            var rt = horizontal
                ? Rect("MoreRight", view, new Vector2(1f, 0f), new Vector2(1f, 1f), new Vector2(-45f, 0f), new Vector2(90f, 0f))
                : Rect("MoreBelow", view, new Vector2(0f, 0f), new Vector2(1f, 0f), new Vector2(0f, 35f), new Vector2(0f, 70f));
            var img = Image(rt, horizontal ? HGrad : VGrad, color);
            System.Action<Vector2> refresh = p =>
            {
                bool more = horizontal ? scroll.content.rect.width > view.rect.width + 1f && p.x < 0.99f
                                       : scroll.content.rect.height > view.rect.height + 1f && p.y > 0.01f;
                if (img.enabled != more) img.enabled = more;
            };
            scroll.onValueChanged.AddListener(v => refresh(v));
            rt.gameObject.AddComponent<ScrollHintRefresh>().refresh = () => refresh(scroll.normalizedPosition);
        }

        /// <summary>L-shaped corner bracket (decorates panels and the crosshair).</summary>
        public static Sprite Corner => corner != null ? corner : corner =
            MakeSprite("Corner", 64, (x, y, s) => (x < 6f || y > s - 6f) && x < s * 0.75f + 0.5f && y > s * 0.25f ? 1f : 0f, Vector4.zero);

        public static Sprite Circle => circle != null ? circle : circle =
            MakeSprite("Circle", 128, (x, y, s) => s * 0.5f - Vector2.Distance(new Vector2(x, y), Vector2.one * s * 0.5f), Vector4.zero);

        public static Sprite Ring => ring != null ? ring : ring =
            MakeSprite("Ring", 128, (x, y, s) =>
            {
                float d = Vector2.Distance(new Vector2(x, y), Vector2.one * s * 0.5f);
                return Mathf.Min(s * 0.5f - d, d - (s * 0.5f - 4f));
            }, Vector4.zero);

        static Sprite ringThin, ringDashed, disc;
        static readonly System.Collections.Generic.Dictionary<string, Sprite> icons = new System.Collections.Generic.Dictionary<string, Sprite>();

        /// <summary>Hairline circle (about 2 px of 256).</summary>
        public static Sprite RingThin => ringThin != null ? ringThin : ringThin =
            MakeSprite("RingThin", 256, (x, y, s) =>
            {
                float d = Vector2.Distance(new Vector2(x, y), Vector2.one * s * 0.5f);
                return Mathf.Min(s * 0.5f - d, d - (s * 0.5f - 3.2f));
            }, Vector4.zero);

        /// <summary>Dashed hairline circle (the walk ring of the movement stick, the aiming circle).</summary>
        public static Sprite RingDashed => ringDashed != null ? ringDashed : ringDashed =
            MakeSprite("RingDashed", 256, (x, y, s) =>
            {
                Vector2 p = new Vector2(x, y) - Vector2.one * s * 0.5f;
                float d = p.magnitude;
                float a = Mathf.Min(s * 0.5f - d, d - (s * 0.5f - 3.6f));
                float dash = Mathf.Cos(Mathf.Atan2(p.y, p.x) * 12f) * 4f + 1.2f;
                return Mathf.Min(a, dash);
            }, Vector4.zero);

        /// <summary>Filled circle with a soft 1 px edge, 256 px so big buttons stay crisp.</summary>
        public static Sprite Disc => disc != null ? disc : disc =
            MakeSprite("Disc", 256, (x, y, s) => s * 0.5f - Vector2.Distance(new Vector2(x, y), Vector2.one * s * 0.5f), Vector4.zero);

        /// <summary>A line icon from Resources/UI/Icons (white, tint it with the image colour).</summary>
        public static Sprite Icon(string name)
        {
            if (!icons.TryGetValue(name, out var sp)) icons[name] = sp = Resources.Load<Sprite>("UI/Icons/" + name);
            return sp;
        }

        static Sprite arc;

        /// <summary>
        /// A 50-degree piece of a ring at the top of the square, soft towards the centre and
        /// crisp at the outside: the damage-direction marker (rotate it towards the attacker).
        /// </summary>
        public static Sprite Arc => arc != null ? arc : arc =
            MakeSprite("Arc", 256, (x, y, s) =>
            {
                Vector2 p = new Vector2(x, y) - Vector2.one * s * 0.5f;
                float r = p.magnitude / (s * 0.5f);
                float ang = Mathf.Abs(Mathf.Atan2(p.x, p.y)) * Mathf.Rad2Deg;
                float across = Mathf.Clamp01((25f - ang) / 9f);
                float inner = Mathf.Clamp01((r - 0.8f) / 0.16f);
                float outer = Mathf.Clamp01((1f - r) * s * 0.5f);
                return across * inner * inner * outer;
            }, Vector4.zero);

        public static Sprite Triangle => triangle != null ? triangle : triangle =
            MakeSprite("Triangle", 64, (x, y, s) =>
            {
                // Arrow pointing up.
                float u = x / s, v = y / s;
                float half = (1f - v) * 0.42f;
                float edge = Mathf.Min(half - Mathf.Abs(u - 0.5f), v - 0.08f);
                if (v > 0.92f) edge = -1f;
                return edge * s;
            }, Vector4.zero);

        public static Sprite Gear => gear != null ? gear : gear =
            MakeSprite("Gear", 128, (x, y, s) =>
            {
                Vector2 p = new Vector2(x, y) - Vector2.one * s * 0.5f;
                float r = p.magnitude;
                float ang = Mathf.Atan2(p.y, p.x);
                float teeth = Mathf.Clamp01(Mathf.Cos(ang * 8f) * 3f + 0.5f);
                float outer = Mathf.Lerp(s * 0.36f, s * 0.47f, teeth);
                return Mathf.Min(outer - r, r - s * 0.17f);
            }, Vector4.zero);

        public static Sprite PauseIcon => pauseIcon != null ? pauseIcon : pauseIcon =
            MakeSprite("Pause", 64, (x, y, s) =>
            {
                float u = x / s, v = y / s;
                bool bar = (u > 0.28f && u < 0.42f) || (u > 0.58f && u < 0.72f);
                return bar && v > 0.22f && v < 0.78f ? 1f : 0f;
            }, Vector4.zero);

        // ---------- Layout helpers ----------

        public static RectTransform Rect(string name, Transform parent, Vector2 anchor, Vector2 pos, Vector2 size)
        {
            return Rect(name, parent, anchor, anchor, pos, size);
        }

        public static RectTransform Rect(string name, Transform parent, Vector2 anchorMin, Vector2 anchorMax, Vector2 pos, Vector2 size)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.transform.SetParent(parent, false);
            var rt = (RectTransform)go.transform;
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.pivot = new Vector2(0.5f, 0.5f);
            rt.anchoredPosition = pos;
            rt.sizeDelta = size;
            return rt;
        }

        /// <summary>
        /// Gives a part of the HUD that changes every frame (bars, radar, markers) its
        /// own canvas, so moving it only rebuilds that part and not the whole screen.
        /// interactive = it has buttons or touch areas (needs its own raycaster).
        /// </summary>
        public static void OwnCanvas(Component c, bool interactive = false)
        {
            if (c == null || c.GetComponent<Canvas>() != null) return;
            c.gameObject.AddComponent<Canvas>();
            if (interactive) c.gameObject.AddComponent<GraphicRaycaster>();
        }

        public static RectTransform Fill(string name, Transform parent)
        {
            var rt = Rect(name, parent, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero);
            return rt;
        }

        public static void Stretch(RectTransform rt, float inset = 0f)
        {
            rt.anchorMin = Vector2.zero;
            rt.anchorMax = Vector2.one;
            rt.offsetMin = new Vector2(inset, inset);
            rt.offsetMax = new Vector2(-inset, -inset);
        }

        public static Image Image(Transform parent, Sprite sprite, Color color, bool raycast = false)
        {
            var img = parent.gameObject.AddComponent<Image>();
            img.sprite = sprite;
            img.type = sprite != null && sprite.border != Vector4.zero ? UnityEngine.UI.Image.Type.Sliced : UnityEngine.UI.Image.Type.Simple;
            img.color = color;
            img.raycastTarget = raycast;
            return img;
        }

        public static Image Child(Transform parent, string name, Sprite sprite, Color color, float inset = 0f)
        {
            var rt = Fill(name, parent);
            Stretch(rt, inset);
            return Image(rt, sprite, color);
        }

        /// <summary>Spreads capitals out ("RADAR" -> "R A D A R") for small captions.</summary>
        public static string Spaced(string s) => string.Join(" ", s.ToCharArray());

        /// <summary>
        /// Smallest text size (layout units, before the 1.1 below): about 10 pt on a phone held
        /// sideways, where one unit is about 0.32-0.36 pt. "?txt=0" in the address turns the floor off.
        /// </summary>
        public static int MinText => minText >= 0 ? minText : minText = PerfStats.Param("txt") == "0" ? 0 : 26;
        /// <summary>Smallest size for sentences in the wider Barlow face (multiplied by 0.92).</summary>
        public static int MinBody => MinText > 0 ? 28 : 0;
        /// <summary>Lowest real font size best-fit text may shrink to.</summary>
        public static int MinFitPx => MinText > 0 ? 24 : 14;
        static int minText = -1;

        public static Text Label(Transform parent, string text, int size, Color color, TextAnchor anchor = TextAnchor.MiddleCenter, bool bold = false)
        {
            size = Mathf.Max(size, MinText);
            var go = new GameObject("Text", typeof(RectTransform), typeof(Text));
            go.transform.SetParent(parent, false);
            var t = go.GetComponent<Text>();
            t.font = bold ? FontStrong : Font;
            t.text = text;
            t.fontSize = Mathf.RoundToInt(size * 1.1f);
            t.color = color;
            t.alignment = anchor;
            t.raycastTarget = false;
            t.fontStyle = FontStyle.Normal;
            t.lineSpacing = 0.9f;
            t.horizontalOverflow = HorizontalWrapMode.Wrap;
            t.verticalOverflow = VerticalWrapMode.Overflow;
            var shadow = go.AddComponent<Shadow>();
            shadow.effectColor = new Color(0f, 0f, 0f, 0.6f);
            shadow.effectDistance = new Vector2(0f, -1.5f);
            Stretch((RectTransform)go.transform);
            return t;
        }

        /// <summary>
        /// Text drawn straight over the 3D world (sight readouts, weapon, name tags): a dark
        /// outline instead of the drop shadow, so it reads on sand and sky as well as on rock.
        /// </summary>
        public static Text Outlined(Text t)
        {
            var sh = t.GetComponent<Shadow>();
            if (sh != null) sh.enabled = false;
            var o = t.gameObject.AddComponent<Outline>();
            o.effectColor = new Color(0f, 0f, 0f, 0.7f);
            o.effectDistance = new Vector2(1.5f, -1.5f);
            return t;
        }

        /// <summary>Big heading (Barlow Condensed Bold).</summary>
        public static Text Title(Transform parent, string text, int size, Color color)
        {
            var t = Label(parent, text, size, color, TextAnchor.MiddleCenter, true);
            t.font = TitleFont;
            t.fontSize = Mathf.RoundToInt(size * 1.05f);
            return t;
        }

        /// <summary>A sentence in the regular (not condensed) face.</summary>
        public static Text Body(Transform parent, string text, int size, Color color, TextAnchor anchor = TextAnchor.MiddleLeft)
        {
            var t = Label(parent, text, size, color, anchor);
            t.font = BodyFont;
            t.fontSize = Mathf.RoundToInt(Mathf.Max(size, MinBody) * 0.92f);
            t.lineSpacing = 1f;
            return t;
        }

        /// <summary>Small translucent plate behind HUD readouts (no raycast).</summary>
        public static RectTransform Plate(string name, Transform parent, Vector2 anchor, Vector2 pos, Vector2 size, float alpha = 0.6f)
        {
            var rt = Rect(name, parent, anchor, pos, size);
            Image(rt, Chamfer, new Color(0.04f, 0.05f, 0.063f, alpha));
            Child(rt, "Edge", ChamferOutline, PanelEdge);
            return rt;
        }

        /// <summary>Gunmetal plate with a hairline edge.</summary>
        public static RectTransform Panel(string name, Transform parent, Vector2 anchor, Vector2 pos, Vector2 size)
        {
            var rt = Rect(name, parent, anchor, pos, size);
            Image(rt, Chamfer, new Color(0.047f, 0.059f, 0.071f, 0.86f), true);
            Child(rt, "Edge", ChamferOutline, PanelEdge);
            return rt;
        }

        public enum ButtonStyle { Primary, Secondary, Danger }

        /// <summary>
        /// Primary: solid orange with dark lettering (the one thing to press on a screen).
        /// Secondary: a quiet plate with a hairline. Danger: the same with a red edge.
        /// </summary>
        public static Button Button(Transform parent, string label, Vector2 anchor, Vector2 pos, Vector2 size, ButtonStyle style, UnityEngine.Events.UnityAction onClick, int fontSize = 0)
        {
            var rt = Rect(label, parent, anchor, pos, size);
            Color fill, text, edge;
            switch (style)
            {
                case ButtonStyle.Primary:
                    fill = Accent; text = Ink; edge = new Color(1f, 0.85f, 0.72f, 0.5f); break;
                case ButtonStyle.Danger:
                    fill = new Color(0.16f, 0.05f, 0.05f, 0.9f); text = TextBright; edge = new Color(Red.r, Red.g, Red.b, 0.9f); break;
                default:
                    fill = new Color(0.09f, 0.105f, 0.12f, 0.9f); text = TextBright; edge = new Color(0.949f, 0.937f, 0.902f, 0.28f); break;
            }
            var img = Image(rt, Chamfer, fill, true);
            Child(rt, "Edge", ChamferOutline, edge);
            var t = Label(rt, label, fontSize > 0 ? fontSize : Mathf.RoundToInt(size.y * 0.4f), text, TextAnchor.MiddleCenter, true);
            if (style == ButtonStyle.Primary) { var sh = t.GetComponent<Shadow>(); if (sh != null) sh.enabled = false; }

            var btn = rt.gameObject.AddComponent<Button>();
            btn.targetGraphic = img;
            var c = btn.colors;
            c.normalColor = Color.white;
            c.highlightedColor = new Color(1.12f, 1.12f, 1.12f);
            c.pressedColor = new Color(0.78f, 0.78f, 0.78f);
            c.selectedColor = new Color(1.25f, 1.25f, 1.25f); // gamepad focus
            c.fadeDuration = 0.06f;
            btn.colors = c;
            btn.onClick.AddListener(() => GameAudio.Play2D(Sfx.UiClick));
            if (onClick != null) btn.onClick.AddListener(onClick);
            rt.gameObject.AddComponent<PressBounce>();
            if (style == ButtonStyle.Primary) Primaries.Add(btn);
            return btn;
        }

        /// <summary>Every primary (orange) button: a gamepad starts on the one that is showing.</summary>
        public static readonly System.Collections.Generic.List<Button> Primaries = new System.Collections.Generic.List<Button>();

        /// <summary>Smallest touch target in layout units (44 pt at about 0.34 pt per unit).</summary>
        public const float TouchMin = 130f;

        /// <summary>Square cut-corner icon button (pause, arrows).</summary>
        public static Button IconButton(Transform parent, Sprite icon, string fallbackText, Vector2 anchor, Vector2 pos, float size, UnityEngine.Events.UnityAction onClick)
        {
            var rt = Rect("IconButton", parent, anchor, pos, new Vector2(size, size));
            // An invisible margin makes the touch target at least 130 units (about 44 pt on a phone)
            // while the plate keeps its drawn size.
            if (size < TouchMin)
            {
                var hit = Fill("Hit", rt);
                Stretch(hit, -(TouchMin - size) * 0.5f);
                Image(hit, null, new Color(0f, 0f, 0f, 0f), true);
            }
            var img = Image(rt, Chamfer, Steel, true);
            Child(rt, "Edge", ChamferOutline, new Color(0.949f, 0.937f, 0.902f, 0.3f));
            if (icon != null) Child(rt, "Icon", icon, TextBright, size * 0.24f);
            else Label(rt, fallbackText, Mathf.RoundToInt(size * 0.5f), TextBright, TextAnchor.MiddleCenter, true);
            var btn = rt.gameObject.AddComponent<Button>();
            btn.targetGraphic = img;
            btn.onClick.AddListener(() => GameAudio.Play2D(Sfx.UiClick));
            if (onClick != null) btn.onClick.AddListener(onClick);
            rt.gameObject.AddComponent<PressBounce>();
            return btn;
        }

        /// <summary>Thin stat bar made of 10 segments.</summary>
        public static Image[] SegmentBar(Transform parent, Vector2 anchor, Vector2 pos, Vector2 size, Color color)
        {
            var rt = Rect("Segments", parent, anchor, pos, size);
            var segs = new Image[10];
            float w = size.x / 10f;
            for (int i = 0; i < 10; i++)
            {
                var s = Rect("Seg", rt, new Vector2(0f, 0.5f), new Vector2(w * i + w * 0.5f, 0f), new Vector2(w - 5f, size.y * 0.6f));
                segs[i] = Image(s, null, color);
            }
            return segs;
        }

        public static void SetSegments(Image[] segs, float value, Color on)
        {
            int lit = Mathf.RoundToInt(Mathf.Clamp01(value) * segs.Length);
            for (int i = 0; i < segs.Length; i++)
                segs[i].color = i < lit ? on : new Color(1f, 1f, 1f, 0.08f);
        }

        /// <summary>Flat progress bar with a dark track; returns the fill rect (set its anchorMax.x).</summary>
        public static RectTransform Bar(Transform parent, Vector2 anchor, Vector2 pos, Vector2 size, Color color, out Image fillImage)
        {
            var bg = Rect("Bar", parent, anchor, pos, size);
            Image(bg, null, new Color(0.949f, 0.937f, 0.902f, 0.14f));
            var fill = Fill("Fill", bg);
            fillImage = Image(fill, null, color);
            return fill;
        }
    }

    /// <summary>Re-checks a scroll hint when its list is shown or refilled.</summary>
    public class ScrollHintRefresh : MonoBehaviour
    {
        public System.Action refresh;
        int frames;
        void OnEnable() => frames = 2;
        void LateUpdate()
        {
            if (frames <= 0) return;
            frames--;
            refresh?.Invoke();
        }
        public void Again() => frames = 2;
    }

    /// <summary>Squashes a button a little while it's held, for a satisfying tap.</summary>
    public class PressBounce : MonoBehaviour, IPointerDownHandler, IPointerUpHandler, IPointerExitHandler
    {
        float target = 1f;
        float scale = 1f;

        public void OnPointerDown(PointerEventData e) => target = 0.95f;
        public void OnPointerUp(PointerEventData e) => target = 1f;
        public void OnPointerExit(PointerEventData e) => target = 1f;

        void OnDisable()
        {
            target = scale = 1f;
            transform.localScale = Vector3.one;
        }

        void Update()
        {
            if (Mathf.Approximately(scale, target)) return;
            scale = Mathf.MoveTowards(scale, target, Time.unscaledDeltaTime * 8f);
            transform.localScale = new Vector3(scale, scale, 1f);
        }
    }

    /// <summary>Simple horizontal slider: drag or tap along the track.</summary>
    public class UiSlider : MonoBehaviour, IPointerDownHandler, IDragHandler, IPointerUpHandler
    {
        public RectTransform track;
        public RectTransform fill;
        public RectTransform knob;
        public float min = 0f, max = 1f;
        public System.Action<float> onChanged;
        /// <summary>The finger let go: the moment to save (onChanged runs on every drag step).</summary>
        public System.Action onReleased;
        float value;
        bool held;

        public float Value
        {
            get => value;
            set
            {
                this.value = Mathf.Clamp(value, min, max);
                float t = Mathf.InverseLerp(min, max, this.value);
                fill.anchorMax = new Vector2(t, 1f);
                knob.anchorMin = knob.anchorMax = new Vector2(t, 0.5f);
                knob.anchoredPosition = Vector2.zero;
            }
        }

        public void OnPointerDown(PointerEventData e) { held = true; Set(e); }
        public void OnDrag(PointerEventData e) => Set(e);
        public void OnPointerUp(PointerEventData e) => Release();

        void OnDisable() => Release();

        void Release()
        {
            if (!held) return;
            held = false;
            onReleased?.Invoke();
        }

        void Set(PointerEventData e)
        {
            if (!RectTransformUtility.ScreenPointToLocalPointInRectangle(track, e.position, e.pressEventCamera, out Vector2 local)) return;
            float t = Mathf.Clamp01((local.x + track.rect.width * 0.5f) / Mathf.Max(1f, track.rect.width));
            Value = Mathf.Lerp(min, max, t);
            onChanged?.Invoke(Value);
        }

        public static UiSlider Create(Transform parent, Vector2 anchor, Vector2 pos, float width, float min, float max, float value, System.Action<float> onChanged)
        {
            var area = UiKit.Rect("Slider", parent, anchor, pos, new Vector2(width, 70f));
            UiKit.Image(area, null, new Color(0f, 0f, 0f, 0f), true);
            var track = UiKit.Rect("Track", area, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(width - 40f, 8f));
            UiKit.Image(track, null, new Color(0f, 0f, 0f, 0.55f));
            var fill = UiKit.Fill("Fill", track);
            UiKit.Image(fill, null, UiKit.Orange);
            var knob = UiKit.Rect("Knob", track, new Vector2(0f, 0.5f), Vector2.zero, new Vector2(30f, 54f));
            UiKit.Image(knob, UiKit.Chamfer, UiKit.TextBright);
            UiKit.Child(knob, "Edge", UiKit.ChamferOutline, new Color(0f, 0f, 0f, 0.4f));
            var s = area.gameObject.AddComponent<UiSlider>();
            s.track = track;
            s.fill = fill;
            s.knob = knob;
            s.min = min;
            s.max = max;
            s.Value = value;
            s.onChanged = onChanged;
            return s;
        }
    }
}
