using UnityEngine;
using UnityEngine.UI;

namespace RobotArena
{
    /// <summary>
    /// First-battle hints on touch screens: short lines above the hull plate that name a
    /// control and go away for good once the player has used it (remembered on the device).
    /// At most two show at once, in the order a new player needs them. No tutorial screen.
    /// SETTINGS > CONTROLS > SHOW HINTS AGAIN brings them back. "?coach=1" always shows them.
    /// </summary>
    public partial class Hud
    {
        const string CoachKey = "coach";
        const int CoachMove = 1, CoachAim = 2, CoachFire = 4, CoachZoom = 8, CoachPower = 16, CoachAll = 31;
        static readonly int[] CoachOrder = { CoachMove, CoachAim, CoachFire, CoachZoom, CoachPower };
        static readonly string[] CoachText =
        {
            "LEFT THUMB  ·  DRAG TO MOVE, PUSH ALL THE WAY TO RUN",
            "RIGHT THUMB  ·  DRAG ANYWHERE TO AIM",
            "HOLD FIRE AND KEEP DRAGGING: THE SAME THUMB AIMS",
            "TAP ZOOM FOR LONG SHOTS",
            "POWER IS READY  ·  TAP POWER TO USE IT",
        };

        int coachDone = -1;
        float coachMoveTime, coachFireTime, coachAimStart = -1f;
        readonly RectTransform[] coachPlates = new RectTransform[2];
        readonly Text[] coachLabels = new Text[2];
        readonly CanvasGroup[] coachGroups = new CanvasGroup[2];
        readonly int[] coachShown = new int[2];
        readonly int[] coachWant = new int[2];

        void BuildCoach()
        {
            for (int i = 0; i < 2; i++)
            {
                // Bottom centre, above the hull plate (its top is at 134).
                var plate = UiKit.Plate("Coach", fightPanel.transform, new Vector2(0.5f, 0f), new Vector2(0f, 186f + i * 58f), new Vector2(800f, 50f), 0.72f);
                var edge = UiKit.Rect("Accent", plate, new Vector2(0f, 0.5f), new Vector2(4f, 0f), new Vector2(4f, 30f));
                UiKit.Image(edge, null, UiKit.Accent);
                coachLabels[i] = UiKit.Label(UiKit.Rect("T", plate, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(760f, 46f)), "", 30, UiKit.TextBright, TextAnchor.MiddleCenter, true);
                coachGroups[i] = plate.gameObject.AddComponent<CanvasGroup>();
                coachGroups[i].alpha = 0f;
                coachGroups[i].blocksRaycasts = false;
                coachPlates[i] = plate;
                plate.gameObject.SetActive(false);
            }
        }

        int CoachDone
        {
            get
            {
                if (coachDone < 0) coachDone = PerfStats.Param("coach") == "1" ? 0 : PlayerPrefs.GetInt(CoachKey, 0);
                return coachDone;
            }
        }

        void LearnCoach(int bit)
        {
            if ((CoachDone & bit) != 0) return;
            coachDone |= bit;
            PlayerPrefs.SetInt(CoachKey, coachDone);
            PlayerPrefs.Save();
        }

        /// <summary>SETTINGS: show the hints again in the next fight.</summary>
        void ResetCoach()
        {
            coachDone = 0;
            PlayerPrefs.SetInt(CoachKey, 0);
            PlayerPrefs.Save();
        }

        void UpdateCoach(Damageable p)
        {
            if (coachPlates[0] == null) return;
            bool on = ShowTouch && touch != null && touch.isActiveAndEnabled && p != null && !p.IsDead && CoachDone != CoachAll;
            // Nothing to learn or fade out (desktop, or every hint learned): skip the frame.
            if (!on && !coachPlates[0].gameObject.activeSelf && !coachPlates[1].gameObject.activeSelf) return;
            float dt = Time.unscaledDeltaTime;

            if (on)
            {
                // Learned once the player has really done it.
                if (touch.MoveActive && touch.Move.magnitude > 0.3f) coachMoveTime += dt;
                if (coachMoveTime > 1f) LearnCoach(CoachMove);
                if (touch.LookTravel > 300f) LearnCoach(CoachAim);
                bool firing = touch.Held(TouchControls.Act.Fire) || touch.Held(TouchControls.Act.Fire2);
                if (firing)
                {
                    if (coachAimStart < 0f) coachAimStart = touch.LookTravel;
                    coachFireTime += dt;
                    if (coachFireTime > 0.6f && touch.LookTravel - coachAimStart > 50f) LearnCoach(CoachFire);
                }
                else coachAimStart = -1f;
                if (FollowCamera.Main != null && FollowCamera.Main.Zoomed) LearnCoach(CoachZoom);
                if (touch.Held(TouchControls.Act.Power)) LearnCoach(CoachPower);
            }

            // The first two hints not yet learned (power only once it is ready to use).
            int n = 0;
            var want = coachWant;
            want[0] = want[1] = 0;
            if (on)
            {
                foreach (int bit in CoachOrder)
                {
                    if (n == 2) break;
                    if ((CoachDone & bit) != 0) continue;
                    if (bit == CoachPower && (playerPower == null || !playerPower.IsReady)) continue;
                    if (bit == CoachZoom && (CoachDone & (CoachMove | CoachAim)) != (CoachMove | CoachAim)) continue;
                    want[n++] = bit;
                }
            }
            for (int i = 0; i < 2; i++)
            {
                var g = coachGroups[i];
                if (want[i] != 0 && want[i] != coachShown[i] && g.alpha <= 0.01f)
                {
                    coachShown[i] = want[i];
                    string line = CoachText[System.Array.IndexOf(CoachOrder, want[i])];
                    // Left-handed layout: the stick is under the right thumb.
                    if (GameSettings.LeftHanded) line = line.Replace("LEFT THUMB", "RIGHT_").Replace("RIGHT THUMB", "LEFT THUMB").Replace("RIGHT_", "RIGHT THUMB");
                    coachLabels[i].text = line;
                }
                bool show = want[i] != 0 && want[i] == coachShown[i];
                float a = Mathf.MoveTowards(g.alpha, show ? 1f : 0f, dt * 3f);
                if (!Mathf.Approximately(a, g.alpha)) g.alpha = a;
                bool active = a > 0.001f;
                if (coachPlates[i].gameObject.activeSelf != active) coachPlates[i].gameObject.SetActive(active);
            }
        }
    }
}
