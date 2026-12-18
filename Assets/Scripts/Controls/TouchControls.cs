using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// All touch input of a fight, on one full-screen layer.
    ///   Left side: the movement stick appears where the thumb lands and follows it if the
    ///   thumb runs past the rim. Inside the dashed ring the robot walks; at the rim it runs.
    ///   Right side: drag anywhere to aim.
    ///   Buttons: FIRE, SPECIAL, POWER and ZOOM also aim while they are held, so the thumb
    ///   that shoots keeps steering the guns. A second FIRE sits on the left for the other thumb.
    /// Every finger is tracked by its own id, so all of this works at the same time.
    /// </summary>
    public class TouchControls : MonoBehaviour, IPointerDownHandler, IDragHandler, IPointerUpHandler, IInitializePotentialDragHandler
    {
        public enum Act { Fire, Fire2, Special, Power, Zoom }
        const int None = int.MinValue;

        class Btn
        {
            public RectTransform rt;
            public float radius;
            public bool aims;
            public int pointer = None;
            public float scale = 1f;
        }

        readonly Btn[] buttons = new Btn[5];
        readonly HashSet<int> lookPointers = new HashSet<int>();
        RectTransform area;
        Vector2 look;

        // Movement stick
        public float stickRadius = 160f;
        /// <summary>Share of the screen width, from the left, where a touch starts the stick.</summary>
        public float moveZone = 0.42f;
        /// <summary>Stick on the right half, buttons on the left.</summary>
        public bool leftHanded;
        /// <summary>The stick stays at its home instead of appearing under the thumb.</summary>
        public bool fixedStick;
        RectTransform stickRoot, knob;
        Image outerRing, walkRing, knobImg;
        CanvasGroup stickGroup;
        Vector2 stickHome, stickOrigin;
        int stickPointer = None;

        /// <summary>Stick push, length 0 to 1.</summary>
        public Vector2 Move { get; private set; }
        public bool MoveActive => stickPointer != None;
        /// <summary>Stick length at which a walker breaks into a run (drawn as the dashed ring).</summary>
        public const float RunAt = 0.7f;

        /// <summary>Total aim drag this fight, in 1080-high pixels (for the first-battle hints).</summary>
        public float LookTravel { get; private set; }

        public bool Held(Act a) { var b = buttons[(int)a]; return b != null && b.pointer != None; }

        public bool AnyActive
        {
            get
            {
                if (stickPointer != None || lookPointers.Count > 0) return true;
                foreach (var b in buttons) if (b != null && b.pointer != None) return true;
                return false;
            }
        }

        /// <summary>Aim drag since the last call, in pixels of a 1080-high screen (y up = look up).</summary>
        public Vector2 ConsumeLook()
        {
            Vector2 d = look;
            look = Vector2.zero;
            return new Vector2(d.x, -d.y);
        }

        public void Setup(RectTransform areaRect)
        {
            area = areaRect;
        }

        public void Register(Act a, RectTransform rt, float radius, bool aims)
        {
            buttons[(int)a] = new Btn { rt = rt, radius = radius, aims = aims };
        }

        public void SetRadius(Act a, float radius)
        {
            if (buttons[(int)a] != null) buttons[(int)a].radius = radius;
        }

        /// <summary>Where the stick rests, from the bottom-left corner (or bottom-right when left-handed).</summary>
        public void SetStickHome(Vector2 home) => stickHome = home;

        Vector2 HomeInArea()
        {
            Rect r = area.rect;
            return new Vector2(leftHanded ? r.width - stickHome.x : stickHome.x, stickHome.y);
        }

        /// <summary>Builds the stick's rings and knob. home = where it rests, from the bottom-left corner.</summary>
        public void BuildStick(Transform parent, Vector2 home)
        {
            stickHome = home;
            float d = stickRadius * 2f;
            stickRoot = UiKit.Rect("Stick", parent, Vector2.zero, home, new Vector2(d, d));
            stickGroup = stickRoot.gameObject.AddComponent<CanvasGroup>();
            stickGroup.blocksRaycasts = false;
            stickGroup.interactable = false;
            UiKit.Image(stickRoot, UiKit.Disc, new Color(0.04f, 0.05f, 0.063f, 0.25f));
            outerRing = UiKit.Child(stickRoot, "Rim", UiKit.RingThin, new Color(0.949f, 0.937f, 0.902f, 0.5f));
            var walk = UiKit.Rect("Walk", stickRoot, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.one * d * RunAt);
            walkRing = UiKit.Image(walk, UiKit.RingDashed, new Color(0.949f, 0.937f, 0.902f, 0.5f));
            knob = UiKit.Rect("Knob", stickRoot, new Vector2(0.5f, 0.5f), Vector2.zero, Vector2.one * stickRadius * 0.7f);
            var halo = UiKit.Child(knob, "Halo", UiKit.Disc, new Color(0.949f, 0.937f, 0.902f, 0.18f), -11f);
            halo.transform.SetAsFirstSibling();
            var body = UiKit.Fill("Body", knob);
            knobImg = UiKit.Image(body, UiKit.Disc, new Color(0.949f, 0.937f, 0.902f, 0.9f));
            stickGroup.alpha = 0.35f;
        }

        Vector2 Local(PointerEventData e)
        {
            RectTransformUtility.ScreenPointToLocalPointInRectangle(area, e.position, e.pressEventCamera, out Vector2 p);
            return p;
        }

        // Aiming must follow the very first pixel of a drag.
        public void OnInitializePotentialDrag(PointerEventData e) => e.useDragThreshold = false;

        public void OnPointerDown(PointerEventData e)
        {
            if (e.pointerId < 0 && !Application.isMobilePlatform)
            {
                // A mouse on a touch laptop: capture the cursor for mouse-look (Esc releases it).
                Cursor.lockState = CursorLockMode.Locked;
                Cursor.visible = false;
                return;
            }
            Vector2 p = Local(e);
            Rect r = area.rect;

            // Buttons first: the nearest one whose circle (plus a little slack) holds the touch.
            Btn hit = null;
            float best = float.MaxValue;
            foreach (var b in buttons)
            {
                if (b == null || !b.rt.gameObject.activeInHierarchy || b.pointer != None) continue;
                Vector2 c = area.InverseTransformPoint(b.rt.position);
                float dist = Vector2.Distance(p, c);
                if (dist <= b.radius * 1.18f && dist < best) { best = dist; hit = b; }
            }
            if (hit != null)
            {
                hit.pointer = e.pointerId;
                if (hit.aims) lookPointers.Add(e.pointerId);
                return;
            }

            bool stickSide = leftHanded ? p.x > r.xMax - r.width * moveZone : p.x < r.xMin + r.width * moveZone;
            if (fixedStick) stickSide = Vector2.Distance(p, r.min + HomeInArea()) <= stickRadius * 1.5f;
            if (stickPointer == None && stickSide)
            {
                stickPointer = e.pointerId;
                // Keep the whole ring on the screen.
                float m = stickRadius + 12f;
                stickOrigin = new Vector2(Mathf.Clamp(p.x, r.xMin + m, r.xMax - m), Mathf.Clamp(p.y, r.yMin + m, r.yMax - m));
                if (fixedStick) stickOrigin = r.min + HomeInArea();
                UpdateStick(p);
                return;
            }
            lookPointers.Add(e.pointerId);
        }

        public void OnDrag(PointerEventData e)
        {
            if (e.pointerId == stickPointer) { UpdateStick(Local(e)); return; }
            if (!lookPointers.Contains(e.pointerId)) return;
            // Same feel on every phone: measure the drag against a 1080-high screen.
            Vector2 d = e.delta * (1080f / Mathf.Max(1f, Screen.height));
            look += d;
            LookTravel += d.magnitude;
        }

        public void OnPointerUp(PointerEventData e)
        {
            if (e.pointerId == stickPointer)
            {
                stickPointer = None;
                Move = Vector2.zero;
            }
            lookPointers.Remove(e.pointerId);
            foreach (var b in buttons) if (b != null && b.pointer == e.pointerId) b.pointer = None;
        }

        void UpdateStick(Vector2 p)
        {
            Vector2 off = p - stickOrigin;
            float len = off.magnitude;
            if (len > stickRadius && fixedStick)
            {
                off = off / len * stickRadius;
            }
            else if (len > stickRadius)
            {
                // The thumb ran past the rim: drag the stick along so it never loses the thumb.
                stickOrigin += off - off / len * stickRadius;
                off = p - stickOrigin;
            }
            Move = off / stickRadius;
        }

        void LateUpdate()
        {
            float dt = Time.unscaledDeltaTime;
            if (stickRoot != null)
            {
                bool on = stickPointer != None;
                Vector2 rootPos = on ? stickOrigin - area.rect.min : HomeInArea();
                stickRoot.anchoredPosition = rootPos;
                knob.anchoredPosition = on ? Move * stickRadius : Vector2.zero;
                stickGroup.alpha = Mathf.MoveTowards(stickGroup.alpha, on ? 1f : 0.35f, dt * 6f);
                bool run = on && Move.magnitude >= RunAt;
                Color rim = run ? UiKit.Accent : new Color(0.949f, 0.937f, 0.902f, 0.5f);
                if (outerRing.color != rim) outerRing.color = rim;
            }
            foreach (var b in buttons)
            {
                if (b == null) continue;
                float target = b.pointer != None ? 0.92f : 1f;
                if (Mathf.Approximately(b.scale, target)) continue;
                b.scale = Mathf.MoveTowards(b.scale, target, dt * 1.6f);
                b.rt.localScale = new Vector3(b.scale, b.scale, 1f);
            }
        }

        // Safari can drop a touchend during a system gesture: let go of everything when the page loses focus.
        void OnApplicationFocus(bool focus)
        {
            if (!focus) OnDisable();
        }

        void OnDisable()
        {
            stickPointer = None;
            Move = Vector2.zero;
            look = Vector2.zero;
            lookPointers.Clear();
            foreach (var b in buttons) if (b != null) { b.pointer = None; b.scale = 1f; b.rt.localScale = Vector3.one; }
        }
    }
}
