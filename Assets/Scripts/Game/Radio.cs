using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// Text-only radio chatter: one short line under the objective plate, a few seconds at a
    /// time, on match events (start, teammate down, kills, points, waves, the commander).
    /// No audio. Local to this device: the host and offline games say it, online friends
    /// don't see it yet. "?radio=0" turns it off.
    ///
    /// Speakers: LANTERN (our command), our callsigns, INTERCEPT (overheard enemy net),
    /// ATLAS PRIME. Lines stay under ~60 characters so they fit a phone.
    /// </summary>
    public static class Radio
    {
        public const string Command = "LANTERN";
        public const string Intercept = "INTERCEPT";

        /// <summary>Lines per event key. "{n}" is replaced with a name; a line starting "{n}:" is said by that robot.</summary>
        static readonly Dictionary<string, string[]> Lines = new Dictionary<string, string[]>
        {
            { "start", new[] { "All units, contacts ahead. Weapons free.", "Patrol, you are cleared to engage.", "Stay together and keep moving." } },
            { "start_Mine", new[] { "Watch the bench edges. It's a long fall." } },
            { "start_Flood", new[] { "Deep channel in the middle. Use the crossings." } },
            { "start_Valley", new[] { "Visibility's poor in the trees. Check your corners." } },
            { "start_Coast", new[] { "Shallows are wadeable. The harbour is not cover." } },
            { "ally_down", new[] { "{n}: I'm out. Ejecting.", "{n} is down. Close up.", "{n}: Machine's gone. I'm out." } },
            { "kill", new[] { "Target down.", "Good hit.", "That one's finished." } },
            { "low_hp", new[] { "Your armour is failing. Get to cover." } },
            { "point_ours", new[] { "Point is ours. Hold it." } },
            { "point_lost", new[] { "We lost a point. Take it back." } },
            { "point_taken", new[] { "Enemy has taken a point. Push them off it." } },
            { "hill_move", new[] { "The hill is moving. Reposition now." } },
            { "core_lost", new[] { "We lost a core. Protect the other one." } },
            { "core_hit", new[] { "Their core is down. Keep pushing." } },
            { "wave", new[] { "Next wave coming in. Reload and hold.", "INTERCEPT: All units, push. Push now." } },
            { "vip_wait", new[] { "ATLAS PRIME: We can't move without an escort." } },
            { "warlord", new[] { "INTERCEPT: WARLORD to all units: nobody falls back." } },
            { "ace", new[] { "INTERCEPT: Leave this one to me." } },
            { "reveal", new[] { "We have their positions. Go and finish it." } },
            { "win", new[] { "Good work. Recovery crews are moving in." } },
            { "lose", new[] { "Pull back. Recovery crews are on their way." } },
        };

        static readonly bool Off = PerfStats.Param("radio") == "0";
        static readonly Dictionary<string, int> lastPick = new Dictionary<string, int>();

        /// <summary>The line on air now.</summary>
        public static string Speaker { get; private set; } = "";
        public static string Text { get; private set; } = "";
        public static float SaidAt { get; private set; } = -100f;

        // Lines can wait a moment (the match start waits for the big announcement).
        static readonly List<(string key, string name, float at)> pending = new List<(string, string, float)>();
        // Ordinary chatter repeats a key at most every 20 s.
        static readonly Dictionary<string, float> keySaidAt = new Dictionary<string, float>();

        public static void Clear()
        {
            Text = "";
            Speaker = "";
            SaidAt = -100f;
            pending.Clear();
            keySaidAt.Clear();
        }

        /// <summary>
        /// Says a line for this event. Ordinary chatter waits 6 s after the last line;
        /// urgent lines (objectives, results) always go through.
        /// </summary>
        public static void Say(string key, string name = null, bool urgent = false, float delay = 0f)
        {
            if (Off || !Lines.TryGetValue(key, out var pool) || pool.Length == 0) return;
            if (delay > 0f)
            {
                pending.Add((key, name, Time.unscaledTime + delay));
                return;
            }
            if (!urgent && Time.unscaledTime - SaidAt < 6f) return;
            if (!urgent && keySaidAt.TryGetValue(key, out float lastAt) && Time.unscaledTime - lastAt < 20f) return;
            keySaidAt[key] = Time.unscaledTime;
            lastPick.TryGetValue(key, out int last);
            int i = Random.Range(0, pool.Length);
            if (pool.Length > 1 && i == last) i = (i + 1) % pool.Length;
            lastPick[key] = i;
            string line = pool[i];
            string speaker = Command;
            if (line.StartsWith("{n}:")) { speaker = name ?? Command; line = line.Substring(4).TrimStart(); }
            else
            {
                int colon = line.IndexOf(':');
                // "INTERCEPT: ..." style: a named speaker in capitals before the colon.
                if (colon > 0 && colon < 14 && line.Substring(0, colon) == line.Substring(0, colon).ToUpperInvariant())
                {
                    speaker = line.Substring(0, colon);
                    line = line.Substring(colon + 1).TrimStart();
                }
            }
            if (name != null) line = line.Replace("{n}", name);
            Speaker = speaker;
            Text = line;
            SaidAt = Time.unscaledTime;
        }

        /// <summary>Runs the delayed line when its time comes (called by the HUD line every frame).</summary>
        internal static void Tick()
        {
            if (pending.Count == 0) return;
            // Once the match is decided, only the result line stays on air.
            var m = MatchManager.Instance;
            if (m == null || m.Current == MatchManager.State.Won || m.Current == MatchManager.State.Lost) { pending.Clear(); return; }
            if (m.Current != MatchManager.State.Fighting) return;
            for (int i = 0; i < pending.Count; i++)
            {
                if (Time.unscaledTime < pending[i].at) continue;
                var p = pending[i];
                pending.RemoveAt(i);
                Say(p.key, p.name, true);
                // Anything else due soon waits so this line can be read.
                for (int j = 0; j < pending.Count; j++)
                    if (pending[j].at < Time.unscaledTime + 4f) pending[j] = (pending[j].key, pending[j].name, Time.unscaledTime + 4f);
                break;
            }
        }

        /// <summary>The HUD line, built once under the objective plate.</summary>
        public static void BuildLine(Transform fightPanel)
        {
            Clear();
            if (Off) return;
            var rt = UiKit.Rect("Radio", fightPanel, new Vector2(0f, 1f), new Vector2(37f + 230f, -390f), new Vector2(460f, 52f));
            // The objective plate (Hud2) spans y -275..-359; this line (-364..-416) sits clear below it.
            var t = UiKit.Body(rt, "", 21, UiKit.TextDim, TextAnchor.UpperLeft);
            t.supportRichText = true;
            t.horizontalOverflow = HorizontalWrapMode.Wrap;
            var shadow = t.GetComponent<Shadow>();
            if (shadow == null) shadow = t.gameObject.AddComponent<Shadow>();
            shadow.effectColor = new Color(0f, 0f, 0f, 0.8f);
            var line = rt.gameObject.AddComponent<RadioLine>();
            line.text = t;
            line.group = rt.gameObject.AddComponent<CanvasGroup>();
            line.group.blocksRaycasts = false;
            line.group.interactable = false;
        }
    }

    /// <summary>Shows the radio line for 5 s, then fades it. Also watches the player's armour.</summary>
    public class RadioLine : MonoBehaviour
    {
        public Text text;
        public CanvasGroup group;
        float shownAt = -1f;
        Damageable warnedFor;
        static readonly string SpeakerHex = ColorUtility.ToHtmlStringRGB(UiKit.AccentSoft);

        void Update()
        {
            Radio.Tick();
            if (text == null) return;
            if (Radio.SaidAt != shownAt)
            {
                shownAt = Radio.SaidAt;
                text.text = Radio.Text.Length == 0 ? "" : "<color=#" + SpeakerHex + ">" + Radio.Speaker + "</color>  " + Radio.Text;
            }
            float age = Time.unscaledTime - Radio.SaidAt;
            float a = Mathf.Clamp01(6f - age);
            if (group != null && !Mathf.Approximately(group.alpha, a)) group.alpha = a;

            // Armour warning, once per life.
            var m = MatchManager.Instance;
            var p = m != null && m.Current == MatchManager.State.Fighting ? m.Player : null;
            if (p != null && !p.IsDead && p != warnedFor && p.HealthFraction < 0.3f)
            {
                warnedFor = p;
                Radio.Say("low_hp", null, true);
            }
        }
    }
}
