using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// One value per gameplay moment. A moment never borrows another moment's sound: approving
    /// a recording for one row of <see cref="GameAudio"/>'s table changes exactly one thing
    /// in the game. Every event is silent until its row lists approved files.
    /// </summary>
    public enum Sfx
    {
        None,

        // Walking machines and vehicles
        Footfall, PushOff, LandLight, LandHeavy, LandRecover, VehicleLand,
        BodyFall, KnockFallStart, KnockRiseStart, KnockRiseStand, CollisionClang,

        // Loops (driven through GameAudio.LoopVoice)
        JumpJetLoop, ThrusterLoop, WheeledEngineLoop, HoverFanLoop, GatlingLoop, FlameLoop, AmbienceBattle,

        // Weapons
        CannonFire, AutocannonShot, ScatterFire, MortarFire, GrenadeLaunch, ClusterLaunch, ClusterBomblet,
        MissileLaunch, RocketPodLaunch, HellfireLaunch,
        LaserShot, LaserHit, RailCharge, RailFire, TeslaCharge, TeslaDischarge, TeslaArcHit,
        IonBeamHum, IonBeamBurn, EmpCharge, EmpBlast, FlameStart,
        ReloadStart, ReloadDone,

        // Hits and blasts
        ShellHitArmour, ShellPenetrate, Ricochet, PartTornOff,
        ExplosionSmall, ExplosionMedium, ExplosionLarge, ExplosionAftershock,

        // A robot dying
        RobotDestroyed, DeathWoundBlast, DeathSparks, DeathPop, DeathSecondary, DeathGroan, DeathFireBurst,
        DeathHullClang, KneeSlam, KneeBuckle, DeathStrain, ToppleGroan, DeathFootBrace,

        // Superpowers and shields
        FortressLock, FortressUnlock, RamIgnite, RamSmash, PounceLeap, PounceSlam, EmpBurst,
        SkyPerchLift, SkyliftLift, DozerShieldRaise, AegisCharge, AegisPulse, QuakeWindup, QuakeSlam,
        HunterSprint, ReactorOverdrive, SiegeBarrage, NanoRepair,
        ShieldOpen, ShieldLocked, ShieldBreak, ShieldBraceCharge,

        // The world
        CrushVehicle, CrushTruck, PoleSnap, TreeCrack, TreeSnap, TreeFall, HouseCrumble, BuildingCrack,
        PropToppleTree, PropToppleMetal, BuildingCollapse, BuildingImplode, ZoneCaptured, ZoneLost,

        // Interface and feedback (2D)
        UiClick, UiSelectRobot, UiFitWeapon, UiUpgrade, Deploy, Announce,
        HitTaken2D, HitConfirm2D, HitConfirmRicochet2D, ShowroomDrop,
    }

    /// <summary>Music states, crossfaded by GameAudio and picked in battle by MusicDirector.</summary>
    public enum MusicCue { None, Menu, Calm, Combat, Climax, Results }

    /// <summary>
    /// All game sound: a table with one row per event (files, level, distance, priority, caps),
    /// a voice manager for one-shots, script-driven distance attenuation for 50 m machines on a
    /// 1 km map, near/far versions, a listener between the camera and the player's robot, loops
    /// that only run while audible, and a two-deck music player with dB fades and ducking.
    ///
    /// The browser only honours a few AudioSource settings (no filters, no priority, no
    /// partial spatial blend, mixer = volume only), so everything here is done with volume,
    /// pitch, position and scheduling. Recordings: CC0 / CC BY from Freesound, see CREDITS.md.
    /// Every old effect was removed on 2026-12-04; sounds come back one event at a time after
    /// the owner has listened and approved. To add an approved sound: put the file in
    /// Resources/Audio, list its name in its row's near (and far) array, credit it.
    /// </summary>
    public class GameAudio : MonoBehaviour
    {
        // ---------------------------------------------------------------- event table

        /// <summary>Distance behaviour and priority shared by a family of events.</summary>
        enum Cat { HeavyGun, SmallArms, Energy, ArmourHit, Explosion, Footfall, Mech, Debris, Loop, Ui }

        sealed class SfxDef
        {
            public string[] near = None;     // approved files, close version
            public string[] far = None;      // optional distant version (dull, long tail)
            public float vol = 1f;
            public float pitchVar = 0.03f;   // random +- shift; recordings stay near their own pitch
            public float refDist, rolloff, cull;
            public float farFrom = 120f, farTo = 350f;
            public int priority;             // 0..10, higher survives voice stealing
            public int maxInst;              // simultaneous instances of this event
            public float coalesce = 0.03f;   // same event this soon and this close: louder, not a new voice
            public bool soundDelay;          // other robots' far events arrive at the speed of sound
            public float duckDb;             // lowers the world bed and the music when it plays near
            public float duckHold = 0.3f;
            public bool twoD;                // non-positional (UI, cockpit feedback)
            public float doppler;            // loops only; one-shots always 0

            public SfxDef(Cat c)
            {
                switch (c)
                {
                    case Cat.HeavyGun: Set(30f, 0.75f, 1100f, 9, 6); soundDelay = true; break;
                    case Cat.SmallArms: Set(20f, 0.9f, 600f, 6, 8); soundDelay = true; break;
                    case Cat.Energy: Set(20f, 0.9f, 600f, 6, 6); break;
                    case Cat.ArmourHit: Set(15f, 1f, 350f, 7, 6); break;
                    case Cat.Explosion: Set(30f, 0.75f, 1100f, 8, 4); soundDelay = true; break;
                    case Cat.Footfall: Set(18f, 1.1f, 260f, 4, 6); break;
                    case Cat.Mech: Set(12f, 1.1f, 180f, 3, 4); break;
                    case Cat.Debris: Set(10f, 1.2f, 200f, 3, 4); break;
                    case Cat.Loop: Set(20f, 1f, 400f, 5, 99); doppler = 0.4f; break;
                    case Cat.Ui: Set(1f, 0f, 1e6f, 10, 4); twoD = true; pitchVar = 0f; break;
                }
            }

            void Set(float r, float k, float c, int p, int m) { refDist = r; rolloff = k; cull = c; priority = p; maxInst = m; }
        }

        static readonly string[] None = new string[0];

        static SfxDef D(Cat c, float vol = 1f, int max = -1, float duck = 0f, float cull = -1f, int prio = -1)
        {
            var d = new SfxDef(c) { vol = vol, duckDb = duck };
            if (max > 0) d.maxInst = max;
            if (cull > 0f) d.cull = cull;
            if (prio >= 0) d.priority = prio;
            return d;
        }

        /// <summary>
        /// THE table. Approving a recording = adding its file names to near (and far) of
        /// exactly one row, e.g. { Sfx.CannonFire, D(Cat.HeavyGun, ...) with near = {"sfx_cannon_0"} }.
        /// Levels here are starting points; tune them with the approved files.
        /// </summary>
        static readonly Dictionary<Sfx, SfxDef> Defs = new Dictionary<Sfx, SfxDef>
        {
            // Walking machines: one designed, pre-layered file per moment (no stacking).
            { Sfx.Footfall, D(Cat.Footfall) },
            { Sfx.PushOff, D(Cat.Footfall, max: 3) },
            { Sfx.LandLight, D(Cat.Footfall, max: 3, cull: 400f) },
            { Sfx.LandHeavy, D(Cat.Explosion, max: 3, duck: -3f) },
            { Sfx.LandRecover, D(Cat.Mech, 0.6f) },
            { Sfx.VehicleLand, D(Cat.Footfall, max: 3, cull: 400f) },
            { Sfx.BodyFall, D(Cat.Explosion, max: 3) },
            { Sfx.KnockFallStart, D(Cat.Mech, 0.5f) },
            { Sfx.KnockRiseStart, D(Cat.Mech, 0.6f) },
            { Sfx.KnockRiseStand, D(Cat.Footfall, max: 3) },
            { Sfx.CollisionClang, D(Cat.ArmourHit, max: 3) },

            { Sfx.JumpJetLoop, D(Cat.Loop, cull: 500f) },
            { Sfx.ThrusterLoop, D(Cat.Loop, cull: 450f) },
            { Sfx.WheeledEngineLoop, D(Cat.Loop, cull: 300f) },
            { Sfx.HoverFanLoop, D(Cat.Loop, cull: 300f) },
            { Sfx.GatlingLoop, D(Cat.Loop, cull: 600f) },
            { Sfx.FlameLoop, D(Cat.Loop, cull: 300f) },
            { Sfx.AmbienceBattle, D(Cat.Ui) },

            { Sfx.CannonFire, D(Cat.HeavyGun, duck: -5f) },
            { Sfx.AutocannonShot, D(Cat.SmallArms) },
            { Sfx.ScatterFire, D(Cat.HeavyGun, duck: -4f) },
            { Sfx.MortarFire, D(Cat.HeavyGun, 0.85f) },
            { Sfx.GrenadeLaunch, D(Cat.SmallArms) },
            { Sfx.ClusterLaunch, D(Cat.HeavyGun) },
            { Sfx.ClusterBomblet, D(Cat.Explosion, 0.8f, max: 6) },
            { Sfx.MissileLaunch, D(Cat.SmallArms, max: 6) },
            { Sfx.RocketPodLaunch, D(Cat.SmallArms, max: 6) },
            { Sfx.HellfireLaunch, D(Cat.HeavyGun, max: 4) },
            { Sfx.LaserShot, D(Cat.Energy) },
            { Sfx.LaserHit, D(Cat.ArmourHit, 0.6f, max: 4) },
            { Sfx.RailCharge, D(Cat.Energy, max: 3) },
            { Sfx.RailFire, D(Cat.HeavyGun, duck: -5f) },
            { Sfx.TeslaCharge, D(Cat.Energy, max: 3) },
            { Sfx.TeslaDischarge, D(Cat.Energy, duck: -3f) },
            { Sfx.TeslaArcHit, D(Cat.ArmourHit, max: 4) },
            { Sfx.IonBeamHum, D(Cat.Energy, 0.6f, max: 3) },
            { Sfx.IonBeamBurn, D(Cat.ArmourHit, 0.6f, max: 3) },
            { Sfx.EmpCharge, D(Cat.Energy, max: 2) },
            { Sfx.EmpBlast, D(Cat.Explosion, duck: -6f) },
            { Sfx.FlameStart, D(Cat.Energy, max: 3) },
            // Reload sounds only exist for the player's own guns (callers check IsPlayer).
            { Sfx.ReloadStart, D(Cat.Mech, 0.5f, max: 1, prio: 6) },
            { Sfx.ReloadDone, D(Cat.Mech, 0.6f, max: 1, prio: 6) },

            { Sfx.ShellHitArmour, D(Cat.ArmourHit) },
            { Sfx.ShellPenetrate, D(Cat.ArmourHit, prio: 8) },
            { Sfx.Ricochet, D(Cat.ArmourHit) },
            { Sfx.PartTornOff, D(Cat.ArmourHit, max: 3) },
            { Sfx.ExplosionSmall, D(Cat.Explosion, 0.8f, max: 6, cull: 700f) },
            { Sfx.ExplosionMedium, D(Cat.Explosion, duck: -4f) },
            { Sfx.ExplosionLarge, D(Cat.Explosion, max: 3, duck: -8f) },
            { Sfx.ExplosionAftershock, D(Cat.Explosion, 0.7f, max: 4, cull: 700f, prio: 5) },

            { Sfx.RobotDestroyed, D(Cat.Explosion, max: 3, duck: -8f, prio: 10) },
            { Sfx.DeathWoundBlast, D(Cat.Explosion, 0.9f) },
            { Sfx.DeathSparks, D(Cat.Debris, 0.5f) },
            { Sfx.DeathPop, D(Cat.Explosion, 0.6f, max: 3, cull: 600f, prio: 5) },
            { Sfx.DeathSecondary, D(Cat.Explosion, 0.8f) },
            { Sfx.DeathGroan, D(Cat.Mech, 0.7f, cull: 300f) },
            { Sfx.DeathFireBurst, D(Cat.Energy, 0.6f, max: 3) },
            { Sfx.DeathHullClang, D(Cat.ArmourHit, max: 3) },
            { Sfx.KneeSlam, D(Cat.Explosion, max: 3) },
            { Sfx.KneeBuckle, D(Cat.Mech, cull: 300f) },
            { Sfx.DeathStrain, D(Cat.Mech, cull: 300f) },
            { Sfx.ToppleGroan, D(Cat.ArmourHit, max: 3, cull: 450f) },
            { Sfx.DeathFootBrace, D(Cat.Footfall, max: 3) },

            { Sfx.FortressLock, D(Cat.Mech, cull: 350f, prio: 6) },
            { Sfx.FortressUnlock, D(Cat.Mech, 0.8f, cull: 350f, prio: 6) },
            { Sfx.RamIgnite, D(Cat.Energy, max: 3) },
            { Sfx.RamSmash, D(Cat.ArmourHit, max: 3, duck: -3f) },
            { Sfx.PounceLeap, D(Cat.Footfall, max: 3) },
            { Sfx.PounceSlam, D(Cat.Explosion, max: 3, duck: -4f) },
            { Sfx.EmpBurst, D(Cat.Explosion, max: 3) },
            { Sfx.SkyPerchLift, D(Cat.Energy, max: 3) },
            { Sfx.SkyliftLift, D(Cat.Energy, max: 3) },
            { Sfx.DozerShieldRaise, D(Cat.Mech, cull: 350f, prio: 6) },
            { Sfx.AegisCharge, D(Cat.Energy, max: 3) },
            { Sfx.AegisPulse, D(Cat.Energy, max: 3) },
            { Sfx.QuakeWindup, D(Cat.Mech, cull: 350f, prio: 6) },
            { Sfx.QuakeSlam, D(Cat.Explosion, max: 3, duck: -6f) },
            { Sfx.HunterSprint, D(Cat.Energy, max: 3) },
            { Sfx.ReactorOverdrive, D(Cat.Energy, max: 3) },
            { Sfx.SiegeBarrage, D(Cat.HeavyGun, max: 3) },
            { Sfx.NanoRepair, D(Cat.Mech, cull: 300f, prio: 6) },
            { Sfx.ShieldOpen, D(Cat.Mech, 0.7f, cull: 300f) },
            { Sfx.ShieldLocked, D(Cat.ArmourHit, 0.7f, max: 3) },
            { Sfx.ShieldBreak, D(Cat.ArmourHit, max: 3) },
            { Sfx.ShieldBraceCharge, D(Cat.Energy, max: 3) },

            { Sfx.CrushVehicle, D(Cat.Debris, max: 3, cull: 300f, prio: 4) },
            { Sfx.CrushTruck, D(Cat.Debris, max: 3, cull: 350f, prio: 4) },
            { Sfx.PoleSnap, D(Cat.Debris, 0.6f) },
            { Sfx.TreeCrack, D(Cat.Debris, 0.5f) },
            { Sfx.TreeSnap, D(Cat.Debris, 0.5f) },
            { Sfx.TreeFall, D(Cat.Debris, 0.8f, cull: 300f) },
            { Sfx.HouseCrumble, D(Cat.Debris, max: 3, cull: 400f, prio: 5) },
            { Sfx.BuildingCrack, D(Cat.Explosion, 0.8f, max: 2) },
            { Sfx.PropToppleTree, D(Cat.Debris, 0.6f) },
            { Sfx.PropToppleMetal, D(Cat.Debris, 0.6f) },
            { Sfx.BuildingCollapse, D(Cat.Explosion, max: 2, prio: 6) },
            { Sfx.BuildingImplode, D(Cat.Explosion, max: 2, prio: 6) },
            { Sfx.ZoneCaptured, D(Cat.Ui, 0.8f) },
            { Sfx.ZoneLost, D(Cat.Ui, 0.8f) },

            { Sfx.UiClick, D(Cat.Ui, 0.5f) },
            { Sfx.UiSelectRobot, D(Cat.Ui, 0.5f) },
            { Sfx.UiFitWeapon, D(Cat.Ui, 0.6f) },
            { Sfx.UiUpgrade, D(Cat.Ui, 0.7f) },
            { Sfx.Deploy, D(Cat.Ui, 0.9f) },
            { Sfx.Announce, D(Cat.Ui, 0.6f) },
            { Sfx.HitTaken2D, new SfxDef(Cat.Ui) { duckDb = -3f, duckHold = 0.4f } },
            { Sfx.HitConfirm2D, D(Cat.Ui, 0.5f) },
            { Sfx.HitConfirmRicochet2D, D(Cat.Ui, 0.5f) },
            { Sfx.ShowroomDrop, D(Cat.Ui, 0.5f) },
        };

        static readonly SfxDef Fallback = new SfxDef(Cat.Mech);
        static SfxDef Def(Sfx e) => Defs.TryGetValue(e, out var d) ? d : Fallback;

        // ---------------------------------------------------------------- music table

        sealed class CueDef
        {
            public string file;     // null until a track is approved: the cue is silence
            public float trim = 1f; // level against the menu track (music sits lower under battle)
            public float overlap;   // > 0: loop by crossfading into a fresh start this many seconds before the end
            public float bar;       // > 0: start at a random whole bar so matches don't always open the same way
            public CueDef(string f, float t, float o = 0f, float b = 0f) { file = f; trim = t; overlap = o; bar = b; }
        }

        static readonly Dictionary<MusicCue, CueDef> Cues = new Dictionary<MusicCue, CueDef>
        {
            // The approved menu loop is seamless: plain looping, no overlap.
            { MusicCue.Menu, new CueDef("music_menu", 1f) },
            { MusicCue.Calm, new CueDef(null, 0.8f, 1.5f, 2f) },
            { MusicCue.Combat, new CueDef(null, 0.65f, 1.5f, 2f) },
            { MusicCue.Climax, new CueDef(null, 0.7f, 1.5f, 2f) },
            { MusicCue.Results, new CueDef(null, 1f, 1.5f) },
        };
        static readonly string StingerWin = null, StingerLose = null;   // "music_victory" / "music_defeat" when approved
        const float MusicBase = 0.45f;   // keeps the approved menu track at its current level
        const float FloorDb = -60f;

        // Every file name that may be loaded: derived from the two tables above.
        static HashSet<string> available;
        static HashSet<string> Available
        {
            get
            {
                if (available != null) return available;
                available = new HashSet<string>();
                foreach (var d in Defs.Values) { foreach (var n in d.near) available.Add(n); foreach (var n in d.far) available.Add(n); }
                foreach (var c in Cues.Values) if (!string.IsNullOrEmpty(c.file)) available.Add(c.file);
                if (StingerWin != null) available.Add(StingerWin);
                if (StingerLose != null) available.Add(StingerLose);
                return available;
            }
        }

        // ---------------------------------------------------------------- state

        const int WorldVoices = 24, SelfVoices = 4, UiVoices = 4;

        sealed class Voice
        {
            public AudioSource src;
            public Sfx ev;
            public SfxDef def;
            public bool active, self, twoD;
            public float baseVol, startAt, delay, basePitch;
            public Vector3 pos;
            public float gain;      // last applied, for stealing
        }

        sealed class Bag { public AudioClip[] clips; public int[] order; public int i; public int last = -1; }

        sealed class Deck { public AudioSource src; public MusicCue cue; public float db = FloorDb, target = FloorDb, rate = 30f; public bool handedOff; }

        /// <summary>Instant attack, hold, smooth release: the deepest request wins.</summary>
        sealed class Ducker
        {
            float wantDb, until, db;
            public void Push(float depthDb, float hold)
            {
                float now = Time.unscaledTime;
                if (now > until) wantDb = 0f;
                wantDb = Mathf.Min(wantDb, depthDb);
                until = Mathf.Max(until, now + hold);
            }
            public void Tick(float dt)
            {
                float target = Time.unscaledTime < until ? wantDb : 0f;
                db = target < db ? Mathf.MoveTowards(db, target, dt * 150f) : Mathf.MoveTowards(db, target, dt * 11f);
            }
            public float Gain => Db(db);
        }

        static GameAudio instance;
        static readonly Dictionary<string, AudioClip> loose = new Dictionary<string, AudioClip>();
        readonly Dictionary<Sfx, Bag> bags = new Dictionary<Sfx, Bag>();
        readonly Dictionary<Sfx, Bag> farBags = new Dictionary<Sfx, Bag>();
        readonly List<Voice> voices = new List<Voice>();
        readonly List<Voice> uiVoices = new List<Voice>();
        readonly Deck[] decks = new Deck[2];
        readonly Ducker worldDuck = new Ducker(), musicDuck = new Ducker();
        AudioSource ambienceSource, stingerSource;
        float ambienceDb = FloorDb, ambienceTargetDb = FloorDb;
        float musicLevel = 1f;
        MusicCue currentCue = MusicCue.None;
        bool prewarming;
        Transform ears;
        Camera earsCam;
        static bool? useEars, soundDelay;

        public static GameAudio Instance
        {
            get
            {
                if (instance == null)
                {
                    var go = new GameObject("GameAudio");
                    // Survives "fight again" scene reloads so sounds are only loaded once.
                    DontDestroyOnLoad(go);
                    instance = go.AddComponent<GameAudio>();
                    instance.Init();
                }
                return instance;
            }
        }

        /// <summary>?ears=0 keeps the listener on the camera (A/B against the listener near the robot).</summary>
        static bool UseEars { get { if (useEars == null) useEars = PerfStats.Param("ears") != "0"; return useEars.Value; } }
        /// <summary>?sdelay=0 turns off the speed-of-sound delay for far events.</summary>
        static bool SoundDelayOn { get { if (soundDelay == null) soundDelay = PerfStats.Param("sdelay") != "0"; return soundDelay.Value; } }

        void Init()
        {
            for (int i = 0; i < WorldVoices + SelfVoices; i++)
            {
                var child = new GameObject("Sfx " + i);
                child.transform.SetParent(transform, false);
                var src = child.AddComponent<AudioSource>();
                ConfigureScripted(src);
                src.playOnAwake = false;
                voices.Add(new Voice { src = src });
            }
            for (int i = 0; i < UiVoices; i++)
            {
                var src = gameObject.AddComponent<AudioSource>();
                src.spatialBlend = 0f;
                src.playOnAwake = false;
                src.ignoreListenerPause = true;
                uiVoices.Add(new Voice { src = src, twoD = true });
            }
            for (int i = 0; i < 2; i++)
            {
                var src = gameObject.AddComponent<AudioSource>();
                src.spatialBlend = 0f;
                src.playOnAwake = false;
                src.ignoreListenerPause = true;
                src.volume = 0f;
                decks[i] = new Deck { src = src };
            }
            stingerSource = gameObject.AddComponent<AudioSource>();
            stingerSource.spatialBlend = 0f;
            stingerSource.playOnAwake = false;
            stingerSource.ignoreListenerPause = true;

            ambienceSource = gameObject.AddComponent<AudioSource>();
            ambienceSource.spatialBlend = 0f;
            ambienceSource.loop = true;
            ambienceSource.playOnAwake = false;
            ambienceSource.volume = 0f;

            if (UseEars)
            {
                ears = new GameObject("Ears").transform;
                ears.SetParent(transform, false);
                ears.gameObject.AddComponent<AudioListener>();
            }
            WebAudioKeepAlive();
        }

        // ---------------------------------------------------------------- loading

        static AudioClip Load(string name)
        {
            if (string.IsNullOrEmpty(name) || !Available.Contains(name)) return null;
            if (loose.TryGetValue(name, out var c) && c != null) return c;
            c = Resources.Load<AudioClip>("Audio/" + name);
            if (c == null) Debug.LogWarning("Missing sound: " + name);
            loose[name] = c;
            return c;
        }

        Bag GetBag(Dictionary<Sfx, Bag> cache, Sfx e, string[] names)
        {
            if (cache.TryGetValue(e, out var b)) return b;
            var loaded = new List<AudioClip>();
            foreach (var n in names) { var c = Load(n); if (c != null) loaded.Add(c); }
            b = new Bag { clips = loaded.ToArray(), order = new int[loaded.Count] };
            for (int i = 0; i < b.order.Length; i++) b.order[i] = i;
            b.i = b.order.Length;
            cache[e] = b;
            return b;
        }

        /// <summary>Shuffled round robin: every variation plays once before any repeats, never twice in a row.</summary>
        static AudioClip Next(Bag b)
        {
            int n = b.clips.Length;
            if (n == 0) return null;
            if (n == 1) return b.clips[0];
            if (b.i >= n)
            {
                for (int i = n - 1; i > 0; i--) { int j = Random.Range(0, i + 1); int t = b.order[i]; b.order[i] = b.order[j]; b.order[j] = t; }
                if (b.order[0] == b.last) { int t = b.order[0]; b.order[0] = b.order[n - 1]; b.order[n - 1] = t; }
                b.i = 0;
            }
            b.last = b.order[b.i++];
            return b.clips[b.last];
        }

        AudioClip NearClip(Sfx e) => Next(GetBag(bags, e, Def(e).near));
        AudioClip FarClip(Sfx e) => Next(GetBag(farBags, e, Def(e).far));

        /// <summary>Loads the sound bank a little at a time (one event per frame).</summary>
        public static void Prewarm()
        {
            var a = Instance;
            if (!a.prewarming) a.StartCoroutine(a.PrewarmRoutine());
        }

        System.Collections.IEnumerator PrewarmRoutine()
        {
            prewarming = true;
            foreach (var kv in Defs)
            {
                if (kv.Value.near.Length == 0 && kv.Value.far.Length == 0) continue;
                GetBag(bags, kv.Key, kv.Value.near);
                GetBag(farBags, kv.Key, kv.Value.far);
                yield return null;
            }
            foreach (var c in Cues.Values)
            {
                if (string.IsNullOrEmpty(c.file)) continue;
                Load(c.file);
                yield return null;
            }
        }

        // ---------------------------------------------------------------- distance

        /// <summary>All 3D sources pan in Unity but are attenuated here: same curve on Web, iOS and Android.</summary>
        static void ConfigureScripted(AudioSource src)
        {
            src.spatialBlend = 1f;
            src.rolloffMode = AudioRolloffMode.Linear;
            src.minDistance = 5000f;
            src.maxDistance = 5001f;
            src.dopplerLevel = 0f;
        }

        /// <summary>Kept for old callers: a 3D source with scripted distance (arguments are ignored).</summary>
        public static void Configure3D(AudioSource src, float minDistance, float maxDistance) => ConfigureScripted(src);

        static float Atten(SfxDef d, float dist)
        {
            if (d.twoD) return 1f;
            if (dist > d.cull) return 0f;
            float g = Mathf.Pow(d.refDist / Mathf.Max(dist, d.refDist), d.rolloff);
            // Fade the last 15 % before the cull distance so nothing pops out.
            float edge = Mathf.InverseLerp(d.cull, d.cull * 0.85f, dist);
            return g * edge;
        }

        Vector3 ListenerPos => ears != null ? ears.position : (earsCam != null ? earsCam.transform.position : Vector3.zero);

        static Transform PlayerRobot => FollowCamera.Main != null ? FollowCamera.Main.target : null;

        static bool IsSelf(Vector3 p)
        {
            var t = PlayerRobot;
            return t != null && (p - t.position).sqrMagnitude < 14f * 14f;
        }

        static float SlowPitch => Time.timeScale < 0.95f && Time.timeScale > 0f ? 0.8f : 1f;
        static float Effects => GameSettings.EffectsVolume;

        public static float Db(float db) => db <= FloorDb ? 0f : Mathf.Pow(10f, db / 20f);

        // ---------------------------------------------------------------- one-shots

        /// <summary>
        /// Plays the event at a world position. volume (0..1) scales the row's level for this
        /// instance (intensity). The pitch argument is ignored: pitch belongs to the approved
        /// recording and its row, so a call can't bend it into something else.
        /// </summary>
        public static void Play(Sfx sfx, Vector3 position, float volume = 1f, float pitch = 1f)
        {
            var def = Def(sfx);
            if (def.near.Length == 0 && def.far.Length == 0) return;   // not approved yet: silent, no work
            if (def.twoD) { Play2D(sfx, volume); return; }
            Instance.Emit(sfx, def, position, Mathf.Clamp01(volume));
        }

        void Emit(Sfx e, SfxDef def, Vector3 pos, float scale)
        {
            bool self = IsSelf(pos);
            float dist = Vector3.Distance(ListenerPos, pos);
            if (!self && dist > def.cull) return;
            float att = Atten(def, dist);
            if (def.vol * scale * Mathf.Max(att, self ? 1f : 0f) < 0.03f) return;   // under -30 dB: skip

            float now = Time.unscaledTime;
            // Coalesce: the same event right on top of one just started becomes a louder single hit.
            int count = 0;
            Voice quietestSame = null;
            foreach (var v in voices)
            {
                if (!v.active || v.ev != e) continue;
                if (now - v.startAt < def.coalesce && (v.pos - pos).sqrMagnitude < 36f)
                {
                    v.baseVol = Mathf.Min(1.5f * def.vol, v.baseVol + def.vol * scale * 0.5f);
                    return;
                }
                count++;
                if (quietestSame == null || v.gain < quietestSame.gain) quietestSame = v;
            }

            // Near/far versions: equal-power crossfade over distance.
            float nearG = 1f, farG = 0f;
            bool hasFar = def.far.Length > 0, hasNear = def.near.Length > 0;
            if (hasFar && hasNear && !self)
            {
                float t = Mathf.InverseLerp(def.farFrom, def.farTo, dist);
                nearG = Mathf.Cos(t * Mathf.PI * 0.5f);
                farG = Mathf.Sin(t * Mathf.PI * 0.5f);
                if (nearG < 0.15f) { nearG = 0f; farG = 1f; }
                else if (farG < 0.15f) { farG = 0f; nearG = 1f; }
            }
            else if (!hasNear) { nearG = 0f; farG = 1f; }

            float delay = def.soundDelay && !self && SoundDelayOn && dist > 80f ? Mathf.Min(dist / 343f, 1.5f) : 0f;
            float pitch = 1f + Random.Range(-def.pitchVar, def.pitchVar);

            if (nearG > 0f)
            {
                var v = count >= def.maxInst ? quietestSame : Allocate(def, self, att * def.vol * scale);
                if (v != null) StartVoice(v, e, def, NearClip(e), pos, scale * nearG, self, delay, pitch);
            }
            if (farG > 0f)
            {
                var v = Allocate(def, self, att * def.vol * scale);
                if (v != null) StartVoice(v, e, def, FarClip(e), pos, scale * farG, self, delay, pitch);
            }
            if (def.duckDb < 0f && (self || dist < 60f))
            {
                worldDuck.Push(def.duckDb, def.duckHold);
                musicDuck.Push(def.duckDb, def.duckHold);
            }
        }

        /// <summary>Free voice, else steal the least important one. Self voices are reserved for the player.</summary>
        Voice Allocate(SfxDef def, bool self, float gain)
        {
            int first = self ? 0 : SelfVoices;
            for (int i = first; i < voices.Count; i++)
                if (!voices[i].active) return voices[i];
            Voice best = null;
            float bestScore = def.priority * 10f + gain;
            for (int i = first; i < voices.Count; i++)
            {
                var v = voices[i];
                if (v.self && !self) continue;   // never steal the player's own sounds for someone else's
                float score = v.def.priority * 10f + v.gain;
                if (score < bestScore) { bestScore = score; best = v; }
            }
            return best;
        }

        void StartVoice(Voice v, Sfx e, SfxDef def, AudioClip clip, Vector3 pos, float scale, bool self, float delay, float pitch)
        {
            if (clip == null) return;
            v.src.Stop();
            v.ev = e; v.def = def; v.self = self; v.pos = pos;
            v.baseVol = def.vol * scale;
            v.basePitch = pitch;
            v.startAt = Time.unscaledTime;
            v.delay = delay;
            v.active = true;
            v.src.transform.position = pos;
            v.src.clip = clip;
            v.src.pitch = pitch * SlowPitch;
            v.src.dopplerLevel = 0f;
            Apply(v);
            if (delay > 0f) v.src.PlayDelayed(delay); else v.src.Play();
        }

        void Apply(Voice v)
        {
            float att = v.twoD ? 1f : (v.self ? 1f : Atten(v.def, Vector3.Distance(ListenerPos, v.pos)));
            // Events that duck the bed are not ducked by it (the cannon must not lower itself).
            float duck = v.self || v.twoD || v.def.duckDb < 0f ? 1f : worldDuck.Gain;
            v.gain = v.baseVol * att * duck;
            v.src.volume = Mathf.Clamp01(v.gain * Effects);
        }

        /// <summary>Non-positional sound (interface, cockpit feedback).</summary>
        public static void Play2D(Sfx sfx, float volume = 1f)
        {
            var def = Def(sfx);
            if (def.near.Length == 0) return;
            var a = Instance;
            var clip = a.NearClip(sfx);
            if (clip == null) return;
            Voice v = null;
            foreach (var u in a.uiVoices) if (!u.active) { v = u; break; }
            if (v == null) { v = a.uiVoices[0]; foreach (var u in a.uiVoices) if (u.startAt < v.startAt) v = u; }
            v.src.Stop();
            v.ev = sfx; v.def = def; v.self = true; v.active = true;
            v.baseVol = def.vol * Mathf.Clamp01(volume);
            v.startAt = Time.unscaledTime; v.delay = 0f;
            v.src.clip = clip;
            v.src.pitch = 1f + Random.Range(-def.pitchVar, def.pitchVar);
            a.Apply(v);
            v.src.Play();
            if (def.duckDb < 0f) { a.worldDuck.Push(def.duckDb, def.duckHold); a.musicDuck.Push(def.duckDb, def.duckHold); }
        }

        // ---------------------------------------------------------------- moment helpers

        /// <summary>A walking machine's foot coming down. heavy 0..1 = machine size.</summary>
        public static void Footfall(Vector3 position, float heavy) => Play(Sfx.Footfall, position, Mathf.Lerp(0.75f, 1f, heavy));

        /// <summary>The legs kicking off for a jump.</summary>
        public static void PushOff(Vector3 position, float heavy) => Play(Sfx.PushOff, position, Mathf.Lerp(0.75f, 1f, heavy));

        /// <summary>Coming down from a jump or a drop: strength 0 = a hop, 1 = off a cliff.</summary>
        public static void Land(Vector3 position, float strength, float heavy)
        {
            float s = Mathf.Clamp01(strength);
            Play(s > 0.55f ? Sfx.LandHeavy : Sfx.LandLight, position, Mathf.Lerp(0.7f, 1f, Mathf.Max(s, heavy)));
        }

        /// <summary>A robot crashing down on its hull (knocked over, or dead).</summary>
        public static void BodyFall(Vector3 position, float heavy) => Play(Sfx.BodyFall, position, Mathf.Lerp(0.8f, 1f, heavy));

        /// <summary>A robot's reactor going up. One designed event; size scales its level.</summary>
        public static void RobotBlast(Vector3 position, float size)
        {
            Play(Sfx.RobotDestroyed, position, Mathf.Lerp(0.85f, 1f, Mathf.Clamp01((size - 1f) / 2f)));
            var d = Def(Sfx.RobotDestroyed);
            if (d.near.Length > 0 && Vector3.Distance(Instance.ListenerPos, position) < 120f) Instance.musicDuck.Push(-8f, 1f);
        }

        // ---------------------------------------------------------------- loops

        /// <summary>
        /// A looping sound on a robot or weapon. It only plays while its level is above zero
        /// (no idle Web Audio nodes), starts at a random point so identical loops don't phase,
        /// and is attenuated like the one-shots.
        /// </summary>
        public sealed class LoopVoice
        {
            readonly AudioSource src;
            readonly SfxDef def;
            readonly Sfx ev;
            AudioClip clip;
            bool looked;
            float level;
            public float pitch = 1f;
            public float Level => level;

            internal LoopVoice(AudioSource s, Sfx e) { src = s; ev = e; def = Def(e); }

            /// <summary>Moves the level toward target at rate per second and applies it. Call every frame.</summary>
            public void Drive(float target, float rate)
            {
                level = Mathf.MoveTowards(level, Mathf.Max(0f, target), Time.deltaTime * rate);
                if (src == null) return;
                if (!looked) { looked = true; clip = def.near.Length > 0 ? Instance.NearClip(ev) : null; }
                if (clip == null) return;
                var a = Instance;
                float att = Atten(def, Vector3.Distance(a.ListenerPos, src.transform.position));
                if (IsSelf(src.transform.position)) att = 1f;
                float g = level * def.vol * att * (IsSelf(src.transform.position) ? 1f : a.worldDuck.Gain) * Effects;
                if (g < 0.002f)
                {
                    if (src.isPlaying) src.Stop();
                    return;
                }
                if (!src.isPlaying)
                {
                    src.clip = clip;
                    src.time = Random.Range(0f, clip.length * 0.9f);
                    src.Play();
                }
                src.volume = Mathf.Clamp01(g);
                src.pitch = Mathf.Max(0.05f, pitch * SlowPitch);
            }

            public void Stop()
            {
                level = 0f;
                if (src != null && src.isPlaying) src.Stop();
            }
        }

        /// <summary>Creates a loop voice on host (silent until driven above zero and approved).</summary>
        public static LoopVoice Loop3D(GameObject host, Sfx ev)
        {
            var src = host.AddComponent<AudioSource>();
            ConfigureScripted(src);
            src.dopplerLevel = Def(ev).doppler;
            src.loop = true;
            src.playOnAwake = false;
            src.volume = 0f;
            return new LoopVoice(src, ev);
        }

        // ---------------------------------------------------------------- ambience

        /// <summary>The battle ambience bed (silent until a recording is approved).</summary>
        public static void PlayAmbience(bool on)
        {
            var a = Instance;
            a.ambienceTargetDb = on ? Mathf.Log10(0.32f) * 20f : FloorDb;
            if (!on) return;
            var def = Def(Sfx.AmbienceBattle);
            if (def.near.Length == 0) return;
            var clip = a.NearClip(Sfx.AmbienceBattle);
            if (clip == null) return;
            a.ambienceSource.clip = clip;
            if (!a.ambienceSource.isPlaying) { a.ambienceSource.time = Random.Range(0f, clip.length * 0.9f); a.ambienceSource.Play(); }
        }

        // ---------------------------------------------------------------- music

        /// <summary>Menu music; level 0 fades it out. Kept for the menu screens.</summary>
        public static void PlayMusic(float level = 1f)
        {
            var a = Instance;
            if (level <= 0f) { SetCue(MusicCue.None, 2.5f); return; }
            a.musicLevel = level;
            SetCue(MusicCue.Menu, 1.5f);
        }

        public static void StopMusic() => PlayMusic(0f);

        public static MusicCue CurrentCue => instance != null ? instance.currentCue : MusicCue.None;

        /// <summary>Crossfades to a cue. A cue without an approved file fades to silence.</summary>
        public static void SetCue(MusicCue cue, float fadeSec = 2f)
        {
            var a = Instance;
            if (cue == a.currentCue) return;
            a.currentCue = cue;
            fadeSec = Mathf.Max(0.05f, fadeSec);
            foreach (var d in a.decks) if (d.cue != MusicCue.None || d.src.isPlaying) FadeDeck(d, FloorDb, fadeSec);
            if (cue == MusicCue.None) return;
            a.StartDeck(cue, -1f, fadeSec * 0.75f);
        }

        static void FadeDeck(Deck d, float targetDb, float sec)
        {
            d.target = targetDb;
            d.rate = Mathf.Abs(d.target - d.db) / Mathf.Max(0.05f, sec);
            if (targetDb <= FloorDb) d.cue = MusicCue.None;
        }

        void StartDeck(MusicCue cue, float startTime, float fadeIn)
        {
            if (!Cues.TryGetValue(cue, out var c) || string.IsNullOrEmpty(c.file)) return;
            var clip = Load(c.file);
            if (clip == null) return;
            // Use the quieter (or idle) deck.
            var d = decks[0].db <= decks[1].db ? decks[0] : decks[1];
            d.src.Stop();
            d.src.clip = clip;
            d.src.loop = c.overlap <= 0f;
            if (startTime < 0f)
            {
                startTime = 0f;
                if (c.bar > 0f && clip.length > c.bar * 8f)
                    startTime = Random.Range(0, Mathf.FloorToInt((clip.length - c.overlap - 4f * c.bar) / c.bar)) * c.bar;
            }
            d.src.time = Mathf.Max(0f, startTime);
            d.cue = cue;
            d.handedOff = false;
            d.db = FloorDb;
            FadeDeck(d, 0f, fadeIn);
            d.cue = cue;
            d.src.Play();
        }

        /// <summary>End-of-match sting on the deciding moment; the battle music fades under it.</summary>
        public static void Stinger(bool won)
        {
            var a = Instance;
            SetCue(MusicCue.None, 0.8f);
            var clip = Load(won ? StingerWin : StingerLose);
            if (clip == null) return;
            a.stingerSource.clip = clip;
            a.stingerSource.volume = Mathf.Clamp01(GameSettings.MusicVolume * MusicBase * a.musicLevel * 1.6f);
            a.stingerSource.Play();
        }

        /// <summary>Lowers the music (sidechain) by db for hold seconds, then releases over ~0.7 s.</summary>
        public static void Duck(float db, float holdSec) => Instance.musicDuck.Push(db, holdSec);

        void UpdateMusic(float dt)
        {
            musicDuck.Tick(dt);
            float bus = GameSettings.MusicVolume * MusicBase * musicLevel * musicDuck.Gain;
            for (int i = 0; i < 2; i++)
            {
                var d = decks[i];
                d.db = Mathf.MoveTowards(d.db, d.target, dt * d.rate);
                if (d.db <= FloorDb && d.target <= FloorDb)
                {
                    if (d.src.isPlaying) d.src.Stop();
                    d.src.volume = 0f;
                    continue;
                }
                var cue = Cues.TryGetValue(d.cue, out var c) ? c : null;
                d.src.volume = Mathf.Clamp01(Db(d.db) * bus * (cue != null ? cue.trim : 1f));
                // Overlap looping: hides the AAC loop click and lets reverb tails ring out.
                if (cue != null && cue.overlap > 0f && !d.handedOff && d.src.clip != null && d.src.isPlaying
                    && d.src.time >= d.src.clip.length - cue.overlap && d.cue == currentCue)
                {
                    d.handedOff = true;
                    var other = decks[1 - i];
                    FadeDeck(d, FloorDb, cue.overlap);
                    other.db = FloorDb;
                    var keep = currentCue;
                    StartDeckOn(other, keep, cue.overlap);
                }
            }
        }

        void StartDeckOn(Deck d, MusicCue cue, float fadeIn)
        {
            if (!Cues.TryGetValue(cue, out var c) || string.IsNullOrEmpty(c.file)) return;
            var clip = Load(c.file);
            if (clip == null) return;
            d.src.Stop();
            d.src.clip = clip;
            d.src.loop = false;
            d.src.time = 0f;
            d.handedOff = false;
            d.db = FloorDb;
            FadeDeck(d, 0f, fadeIn);
            d.cue = cue;
            d.src.Play();
        }

        // ---------------------------------------------------------------- frame

        void Update()
        {
            float dt = Time.unscaledDeltaTime;
            worldDuck.Tick(dt);
            UpdateMusic(dt);
            MusicDirector.Tick();

            ambienceDb = Mathf.MoveTowards(ambienceDb, ambienceTargetDb, dt * (ambienceTargetDb > ambienceDb ? 20f : 24f));
            ambienceSource.volume = Mathf.Clamp01(Db(ambienceDb) * worldDuck.Gain * Effects);
            if (ambienceSource.isPlaying && ambienceDb <= FloorDb) ambienceSource.Stop();

            float now = Time.unscaledTime, slow = SlowPitch;
            foreach (var v in voices)
            {
                if (!v.active) continue;
                if (!v.src.isPlaying && now - v.startAt > v.delay + 0.1f) { v.active = false; v.gain = 0f; continue; }
                v.src.pitch = v.basePitch * slow;
                Apply(v);
            }
            foreach (var v in uiVoices)
                if (v.active && !v.src.isPlaying && now - v.startAt > 0.1f) v.active = false;
        }

        void LateUpdate()
        {
            if (ears == null) return;
            var cam = Camera.main;
            if (cam == null) return;
            if (cam != earsCam)
            {
                earsCam = cam;
                // One listener only: ours.
                var l = cam.GetComponent<AudioListener>();
                if (l != null) l.enabled = false;
            }
            // Between the camera and the robot: the player's own machine sounds close,
            // and the camera's swing or shake hardly moves the stereo picture.
            var ct = cam.transform;
            var fc = FollowCamera.Main;
            Vector3 p = ct.position;
            if (fc != null && fc.target != null && fc.gameObject == cam.gameObject)
                p = Vector3.Lerp(ct.position, fc.target.position + Vector3.up * fc.lookHeight, 0.6f);
            ears.SetPositionAndRotation(p, ct.rotation);
        }

        // ---------------------------------------------------------------- web

#if UNITY_WEBGL && !UNITY_EDITOR
        [System.Runtime.InteropServices.DllImport("__Internal")] static extern void WorAudioKeepAlive();
#endif
        /// <summary>Resumes the browser's audio after a call, Siri or switching apps (iOS leaves it "interrupted").</summary>
        static void WebAudioKeepAlive()
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            try { WorAudioKeepAlive(); } catch { }
#endif
        }
    }
}
