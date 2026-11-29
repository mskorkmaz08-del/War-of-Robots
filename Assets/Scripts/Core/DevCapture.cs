using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Testing aid for the web build: opening the game with "?capture=30" in the address makes
    /// every rendered frame advance the game by exactly 1/30 s, however slowly the machine draws
    /// it. A slow software-rendered browser can then record smooth, true-speed footage of the
    /// walk cycle frame by frame. Without the parameters nothing changes.
    /// </summary>
    public static class DevCapture
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Init()
        {
            string url = Application.absoluteURL;
            if (string.IsNullOrEmpty(url)) return;
            // "?noassist": the camera stays where it is pointed, so footage can frame the legs.
            if (url.Contains("noassist")) FollowCamera.AssistOff = true;
            int i = url.IndexOf("capture=");
            if (i < 0) return;
            int j = i + 8, k = j;
            while (k < url.Length && char.IsDigit(url[k])) k++;
            if (k > j && int.TryParse(url.Substring(j, k - j), out int fps) && fps >= 10 && fps <= 120)
                Time.captureFramerate = fps;
        }
    }
}
