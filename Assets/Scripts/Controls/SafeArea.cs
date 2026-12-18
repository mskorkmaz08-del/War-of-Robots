using UnityEngine;

namespace RobotArena
{
    /// <summary>Keeps a full-screen UI panel inside the phone's safe area (away from the notch and corners).</summary>
    [RequireComponent(typeof(RectTransform))]
    public class SafeArea : MonoBehaviour
    {
        Rect applied;
        Vector2Int screen;

        void Update()
        {
            Rect safe = Current;
            if (safe == applied && screen.x == Screen.width && screen.y == Screen.height) return;
            applied = safe;
            screen = new Vector2Int(Screen.width, Screen.height);
            if (Screen.width <= 0 || Screen.height <= 0) return;
            var rt = (RectTransform)transform;
            rt.anchorMin = new Vector2(safe.xMin / Screen.width, safe.yMin / Screen.height);
            rt.anchorMax = new Vector2(safe.xMax / Screen.width, safe.yMax / Screen.height);
            rt.offsetMin = Vector2.zero;
            rt.offsetMax = Vector2.zero;
        }

#if UNITY_WEBGL && !UNITY_EDITOR
        /// <summary>The page's CSS env(safe-area-inset-*) in canvas pixels: 0 left, 1 right, 2 top, 3 bottom (WorBridge.jslib).</summary>
        [System.Runtime.InteropServices.DllImport("__Internal")] static extern float WorSafeInset(int side);

        static Rect shared;
        static float nextPoll = float.NegativeInfinity;
        static Vector2Int polledFor;
#endif

        /// <summary>
        /// The safe area in screen pixels. In the browser Unity's Screen.safeArea is always the
        /// whole canvas, so the page measures the iPhone's notch and home bar with CSS and the
        /// game asks it, at most twice a second (one answer is shared by every panel).
        /// Left and right are kept equal so the layout stays centred. "?sa=0" turns it off;
        /// "?sa=47" pretends a notch of 47 CSS px, for testing on a desktop.
        /// </summary>
        public static Rect Current
        {
            get
            {
#if UNITY_WEBGL && !UNITY_EDITOR
                var size = new Vector2Int(Screen.width, Screen.height);
                if (Time.unscaledTime < nextPoll && size == polledFor) return shared;
                nextPoll = Time.unscaledTime + 0.5f;
                polledFor = size;
                float l = 0f, r = 0f, t = 0f, b = 0f;
                try
                {
                    l = WorSafeInset(0); r = WorSafeInset(1); t = WorSafeInset(2); b = WorSafeInset(3);
                }
                catch (System.Exception) { }
                float side = Mathf.Clamp(Mathf.Max(l, r), 0f, size.x * 0.2f);
                t = Mathf.Clamp(t, 0f, size.y * 0.2f);
                b = Mathf.Clamp(b, 0f, size.y * 0.2f);
                shared = new Rect(side, b, Mathf.Max(1f, size.x - side * 2f), Mathf.Max(1f, size.y - t - b));
                return shared;
#else
                return Screen.safeArea;
#endif
            }
        }
    }
}
