using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Picks the battle music state from what is happening around the player: Calm while
    /// exploring, Combat when shots are traded or enemies are close, Climax in a last stand
    /// or a close finish. It moves up quickly and down slowly (hysteresis) so the music does
    /// not flap. Ticked by GameAudio four times a second; silent until battle cues are approved.
    /// </summary>
    public static class MusicDirector
    {
        const float TickEvery = 0.25f, CombatMemory = 8f, ThreatRange = 180f;
        const float UpStep = 2f, DownAfter = 12f, MinStay = 10f;

        static float nextTick, lastCombat = -99f, stateSince, belowSince = -1f;
        static MusicCue state = MusicCue.None;
        static bool fighting;
        static Damageable boundPlayer;
        static bool hookedGunnery;

        /// <summary>Last state chosen (for debugging and the HUD).</summary>
        public static MusicCue State => state;

        public static void Tick()
        {
            float now = Time.unscaledTime;
            if (now < nextTick) return;
            nextTick = now + TickEvery;

            var mm = MatchManager.Instance;
            bool inFight = mm != null && mm.Current == MatchManager.State.Fighting;
            if (!inFight)
            {
                if (fighting) { fighting = false; state = MusicCue.None; Bind(null); }
                return;
            }
            if (!hookedGunnery) { hookedGunnery = true; Gunnery.PlayerHit += OnPlayerHit; }
            var player = mm.Player;
            if (player != boundPlayer) Bind(player);
            if (!fighting)
            {
                fighting = true;
                lastCombat = -99f;
                Go(MusicCue.Calm, now);
            }
            if (player == null) return;

            int near = 0, alive = 0;
            Vector3 pp = player.transform.position;
            foreach (var d in Damageable.All)
            {
                if (d == null || d.IsDead || d.team == player.team) continue;
                alive++;
                if ((d.transform.position - pp).sqrMagnitude < ThreatRange * ThreatRange) near++;
            }
            bool recent = now - lastCombat < CombatMemory;
            var rules = mm.Rules;
            float score = rules != null ? Mathf.Max(rules.AllyScore01, rules.EnemyScore01) : -1f;
            bool climax = player.HealthFraction < 0.3f || score > 0.85f || (alive > 0 && alive <= 2);

            MusicCue want = climax && recent ? MusicCue.Climax : (recent || near >= 2) ? MusicCue.Combat : MusicCue.Calm;
            if (want > state)
            {
                belowSince = -1f;
                if (now - stateSince >= UpStep) Go(want, now);
            }
            else if (want < state)
            {
                if (belowSince < 0f) belowSince = now;
                if (now - belowSince >= DownAfter && now - stateSince >= MinStay) Go(want, now);
            }
            else belowSince = -1f;
        }

        static void Go(MusicCue cue, float now)
        {
            state = cue;
            stateSince = now;
            belowSince = -1f;
            GameAudio.SetCue(cue, cue == MusicCue.Climax ? 1.5f : 3f);
        }

        static void Bind(Damageable p)
        {
            if (boundPlayer != null) boundPlayer.Damaged -= OnPlayerDamaged;
            boundPlayer = p;
            if (p != null) p.Damaged += OnPlayerDamaged;
        }

        static void OnPlayerDamaged(float amount, Vector3 from) => lastCombat = Time.unscaledTime;

        static void OnPlayerHit(Damageable target, float damage, Gunnery.Result r, bool big) => lastCombat = Time.unscaledTime;
    }
}
