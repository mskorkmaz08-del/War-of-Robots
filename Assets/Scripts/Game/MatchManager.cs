using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace RobotArena
{
    /// <summary>
    /// Runs a match: robot selection, building the map, handing the rules to the
    /// chosen game mode, ending the match, slow-motion finishing blows and restarting.
    /// </summary>
    public class MatchManager : MonoBehaviour
    {
        public enum State { Menu, Hangar, Deploying, Fighting, Won, Lost }
        public enum Screen { Menu, Hangar, Redeploy, Lobby }

        public static MatchManager Instance { get; private set; }

        // Kept for the scene built by ArenaBuilder; spawn points now come from MapBuilder.Layout.
        public Transform playerSpawn;
        public Transform[] enemySpawns = new Transform[0];

        public State Current { get; private set; } = State.Menu;
        public bool Paused { get; private set; }
        public Damageable Player { get; private set; }
        public readonly List<Damageable> Enemies = new List<Damageable>();

        Hud hud;
        NetMatch net;
        const float BaseFixedDelta = 0.02f;
        /// <summary>Robots of other human players (online), with their player id.</summary>
        readonly Dictionary<Damageable, ulong> remoteHumans = new Dictionary<Damageable, ulong>();

        // Remembered across scene reloads: where to go next, and the last robot picked.
        static Screen nextScreen = Screen.Menu;
        static RobotType lastType = RobotType.Titan;
        Showroom showroom;

        void Awake()
        {
            Instance = this;
            net = gameObject.AddComponent<NetMatch>();
            Damageable.NetClient = false;
            Time.timeScale = 1f;
            Time.fixedDeltaTime = BaseFixedDelta;
            Performance.Apply();
            Performance.TuneCamera(Camera.main);
            Performance.AddWorldReflections(transform);
        }

        void Start()
        {
            hud = gameObject.AddComponent<Hud>();
            hud.Build(this);
            showroom = Showroom.Create();
            // The Foundry's baked blocks get windows, doors and roofs.
            BuildingKit.DressFoundry();
            // Fill the effect pools and compile effect shaders out of sight.
            FxPool.Prewarm(new Vector3(0f, -40f, 0f));

            var screen = nextScreen;
            nextScreen = Screen.Menu;
            if (NetSession.I != null)
            {
                NetSession.I.StartRequested -= OnOnlineStart;
                NetSession.I.StartRequested += OnOnlineStart;
                NetSession.I.BackToLobby -= OnBackToLobby;
                NetSession.I.BackToLobby += OnBackToLobby;
                NetSession.I.Disconnected -= OnDisconnected;
                NetSession.I.Disconnected += OnDisconnected;
            }
            if (screen == Screen.Lobby && !NetSession.Online) screen = Screen.Menu;
            switch (screen)
            {
                case Screen.Lobby:
                    showroom.Open(RobotCatalog.Get(NetSession.I.LocalType), true);
                    hud.ShowLobby();
                    GameAudio.Prewarm();
                    break;
                case Screen.Redeploy:
                    Current = State.Hangar;
                    StartMatch(lastType);
                    break;
                case Screen.Hangar:
                    OpenHangar();
                    GameAudio.Prewarm();
                    break;
                default:
                    OpenHangar();
                    GameAudio.Prewarm();
                    break;
            }
        }

        public RobotType PlayerType { get; private set; }

        public void OpenHangar()
        {
            if (Current != State.Menu && Current != State.Hangar) return;
            Current = State.Hangar;
            showroom.Open(RobotCatalog.Get(lastType), true);
            hud.ShowHangar(RobotCatalog.Get(lastType));
        }

        /// <summary>Hangar back button: return to the mode / map / mission choice.</summary>
        public void BackToMenu()
        {
            if (Current != State.Hangar) return;
            OpenHangar();
        }

        public void PreviewRobot(RobotInfo info)
        {
            lastType = info.type;
            showroom.Show(info);
        }

        public void SpinPreview(float degrees) => showroom.Drag(degrees);

        /// <summary>Online lobby: show the picked robot in the hangar behind the room screen.</summary>
        public void LobbyPreview(RobotType type)
        {
            lastType = type;
            showroom.Open(RobotCatalog.Get(type), true);
        }

        // ---- Online ----

        /// <summary>Hooks up the online session (created on first use) to this scene.</summary>
        public NetSession Online()
        {
            var s = NetSession.Ensure();
            s.StartRequested -= OnOnlineStart;
            s.StartRequested += OnOnlineStart;
            s.BackToLobby -= OnBackToLobby;
            s.BackToLobby += OnBackToLobby;
            s.Disconnected -= OnDisconnected;
            s.Disconnected += OnDisconnected;
            return s;
        }

        void OnOnlineStart()
        {
            if (Current == State.Deploying || Current == State.Fighting) return;
            var s = NetSession.I;
            MatchSetup.Mode = s.Mode;
            MatchSetup.Map = s.Map;
            Current = State.Deploying;
            PlayerType = s.LocalType;
            lastType = s.LocalType;
            showroom.Close();
            hud.ShowDeploying();
            StartCoroutine(Deploy(s.LocalType));
        }

        void OnDestroy()
        {
            var s = NetSession.I;
            if (s == null) return;
            s.StartRequested -= OnOnlineStart;
            s.BackToLobby -= OnBackToLobby;
            s.Disconnected -= OnDisconnected;
        }

        void OnBackToLobby()
        {
            NetMatch.ClearPending();
            nextScreen = Screen.Lobby;
            Reload();
        }

        void OnDisconnected(string reason)
        {
            nextScreen = Screen.Menu;
            Reload();
        }

        /// <summary>Host, after a match: everyone back to the room.</summary>
        public void ReturnToLobby()
        {
            if (NetSession.IsHost) NetSession.I.ReturnToLobby();
        }

        public void LeaveOnline()
        {
            if (NetSession.I != null) NetSession.I.Leave();
            QuitToMenu();
        }

        public bool IsHuman(Damageable d) => d != null && (d == Player || remoteHumans.ContainsKey(d));

        public bool IsRemoteHuman(Damageable d, out ulong owner) => remoteHumans.TryGetValue(d, out owner);

        public bool AllHumansDown()
        {
            if (Player != null && !Player.IsDead) return false;
            foreach (var kv in remoteHumans) if (kv.Key != null && !kv.Key.IsDead) return false;
            return true;
        }

        /// <summary>Host: builds a friend's robot, driven by what their device sends.</summary>
        public Damageable SpawnRemotePlayer(ulong owner, RobotType type, Vector3 pos, string name)
        {
            // The friend's chosen weapons, sent with their robot pick in the lobby.
            int packed = -1;
            var np = NetSession.I != null ? NetSession.I.Players.Find(p => p.id == owner) : null;
            if (np != null && np.type == type) packed = np.loadout;
            pos = OnGround(ClearSpot(pos));
            var go = RobotFactory.Build(type, pos, FacingCentre(pos, 0), 0, Livery.Player, true, name, LoadoutFrom(type, packed), RobotFactory.BattleScale, 0);
            go.AddComponent<NetProxy>();
            var d = go.GetComponent<Damageable>();
            Shield(d);
            d.Died += OnRobotDied;
            types[d] = type;
            remoteHumans[d] = owner;
            Allies.Add(d);
            net.Register(d, owner, type, 0, packed);
            return d;
        }

        static Loadout LoadoutFrom(RobotType type, int packed) => packed < 0 ? Loadout.Default(type) : Loadout.Unpack(packed, Loadout.Default(type));

        static Livery LiveryFor(int index) => index == 0 ? Livery.Player : index == 1 ? Livery.Ally : index == 3 ? Livery.Enemy2 : Livery.Enemy;

        /// <summary>Joining player: builds a robot the host announced (our own, or someone else's).</summary>
        public Damageable SpawnFromNet(NetMatch.SpawnInfo info, bool mine)
        {
            var type = (RobotType)Mathf.Clamp(info.type, 0, RobotCatalog.All.Count - 1);
            if (mine)
            {
                PlayerType = type;
                var p = SpawnPlayer(info.pos);
                p.displayName = info.name;
                return p;
            }
            var go = RobotFactory.Build(type, info.pos, Quaternion.Euler(0f, info.yaw, 0f), info.team, LiveryFor(info.livery), info.livery == 0, info.name, LoadoutFrom(type, info.loadout));
            go.AddComponent<NetProxy>();
            var d = go.GetComponent<Damageable>();
            d.Died += OnRobotDied;
            types[d] = type;
            if (info.owner != NetMatch.AiOwner) remoteHumans[d] = info.owner;
            (info.team == 0 ? Allies : Enemies).Add(d);
            return d;
        }

        public void StartMatch(RobotType type)
        {
            if (Current != State.Hangar) return;
            Current = State.Deploying;
            PlayerType = type;
            lastType = type;
            showroom.Close();
            hud.ShowDeploying();
            StartCoroutine(Deploy(type));
        }

        public MapLayout Layout { get; private set; }
        public ModeController Rules { get; private set; }
        public readonly List<Damageable> Allies = new List<Damageable>();
        readonly Dictionary<Damageable, RobotType> types = new Dictionary<Damageable, RobotType>();
        float lastKillSlowMo = -10f;

        static ModeController CreateRules()
        {
            switch (MatchSetup.Mode)
            {
                case GameMode.Domination: return new DominationMode();
                case GameMode.Survival: return new SurvivalMode(5, 2);
                case GameMode.KingOfTheHill: return new KingOfTheHillMode();
                case GameMode.Siege: return new SiegeMode();
                case GameMode.Escort: return new EscortMode();
                case GameMode.FreeForAll: return new FreeForAllMode();
                case GameMode.Mission:
                    var m = MatchSetup.Mission;
                    int idx = Mathf.Clamp(MatchSetup.MissionIndex, 0, MatchSetup.Missions.Count - 1);
                    if (m.goal == MissionGoal.SurviveWaves) return new SurvivalMode(Mathf.RoundToInt(m.amount), m.allies, idx);
                    if (m.goal == MissionGoal.EscortVip) return new EscortMode(idx);
                    return new ObjectiveMode(m.goal, m.allies, m.enemies, m.amount, idx);
                default: return ObjectiveMode.TeamBattle();
            }
        }

        public static MapId CurrentMap => MatchSetup.Mode == GameMode.Mission ? MatchSetup.Mission.map : MatchSetup.Map;

        /// <summary>Builds the map, then one robot per frame so the screen never freezes on a tap.</summary>
        IEnumerator Deploy(RobotType type)
        {
            BattleStats.Reset();
            // Let the "deploying" screen draw before the heavy work starts.
            yield return null;
            yield return null;

            var map = CurrentMap;
            yield return MapBuilder.BuildSteps(map);
            Layout = MapBuilder.Layout(map);
            yield return null;

            if (NetSession.IsClient)
            {
                // The host runs the rules; we build what it tells us to.
                Damageable.NetClient = true;
                Rules = new NetClientMode();
                Rules.Init(this, Layout);
                yield return Rules.Setup();
                net.FlushPending();
                float wait = 20f;
                while (Player == null && wait > 0f && NetSession.Online)
                {
                    wait -= Time.unscaledDeltaTime;
                    yield return null;
                }
                if (Player == null)
                {
                    LeaveOnline();
                    yield break;
                }
                yield return FxPool.WarmLightShaders();
                Current = State.Fighting;
                hud.ShowFight();
                hud.Announce(Rules.ModeName, UiKit.Orange);
                GameAudio.Prewarm();
                yield break;
            }
            Damageable.NetClient = false;

            Rules = CreateRules();
            Rules.Init(this, Layout);
            yield return Rules.Setup();
            yield return FxPool.WarmLightShaders();

            Current = State.Fighting;
            hud.ShowFight();
            hud.Announce(Rules.ModeName, UiKit.Orange);
            // Radio: a map line or a general one once the big title has faded.
            Radio.Say(Random.value < 0.5f ? "start_" + map : "start", null, true, 3.2f);
            GameAudio.Prewarm();
        }

        static Quaternion FacingCentre(Vector3 pos, int team)
        {
            Vector3 to = new Vector3(-pos.x * 0.3f, 0f, -pos.z);
            if (to.sqrMagnitude < 1f) to = team == 0 ? Vector3.forward : Vector3.back;
            return Quaternion.LookRotation(to.normalized, Vector3.up);
        }

        /// <summary>Builds the player's robot (also used to respawn it).</summary>
        /// <summary>
        /// Never put a robot on top of another one: if anything stands at pos (a robot,
        /// a wreck, a base structure), the nearest open ground around it with room to stand.
        /// </summary>
        /// <summary>Lifts a spawn spot onto the map's ground: layout spots carry y = 0, but
        /// the new maps' bases sit on high ground (the harbour's plateau is ~46 m up), and a
        /// robot built at y = 0 there starts inside the hill and falls out of the world.</summary>
        public static Vector3 OnGround(Vector3 pos)
        {
            pos.y = Mathf.Max(pos.y, BattleGround.HeightAt(pos.x, pos.z));
            return pos;
        }

        public static Vector3 ClearSpot(Vector3 pos)
        {
            if (SpotFree(pos)) return pos;
            float a0 = Random.value * 360f;
            for (int ring = 1; ring <= 10; ring++)
            {
                float r = ring * 12f;
                int n = 8 + ring * 3;
                for (int k = 0; k < n; k++)
                {
                    float a = (a0 + k * 360f / n) * Mathf.Deg2Rad;
                    var c = new Vector3(pos.x + Mathf.Sin(a) * r, pos.y, pos.z + Mathf.Cos(a) * r);
                    if (!NavGrid.Walkable(c, 2)) continue;
                    if (SpotFree(c)) return c;
                }
            }
            return pos;
        }

        static bool SpotFree(Vector3 p)
        {
            foreach (var d in Damageable.All)
            {
                if (d == null) continue;
                bool robot = d.GetComponent<Locomotion>() != null;
                // Living robots need the most room (a titan is ~20 m across), wrecks and
                // base structures a bit less.
                float need = robot ? (d.IsDead ? 16f : 26f) : 20f;
                if (!robot && d.IsDead) continue;
                Vector3 q = d.transform.position;
                float dx = q.x - p.x, dz = q.z - p.z;
                if (dx * dx + dz * dz < need * need) return false;
            }
            return true;
        }

        public Damageable SpawnPlayer(Vector3 pos)
        {
            // Testing aid: "?tp=x,z" starts the player's robot at that spot of the map.
            var tp = PerfStats.Param("tp");
            if (!string.IsNullOrEmpty(tp))
            {
                var xz = tp.Split(',');
                if (xz.Length == 2 && float.TryParse(xz[0], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float tx)
                    && float.TryParse(xz[1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float tz))
                    pos = new Vector3(tx, 0f, tz);
            }
            pos = OnGround(ClearSpot(pos));
            var type = PlayerType;
            var loadout = Loadout.ForPlayer(type);
            var playerGo = RobotFactory.Build(type, pos, FacingCentre(pos, 0), 0, Livery.Player, true, RobotCatalog.Get(type).name, loadout);
            var input = playerGo.AddComponent<RobotInput>();
            hud.ConnectControls(input);
            WeaponHalo.AttachAll(playerGo);
            var playerTurret = playerGo.GetComponent<Turret>();
            if (playerTurret != null) playerTurret.aimCamera = FollowCamera.Main;
            Player = playerGo.GetComponent<Damageable>();
            BattleStats.Register(Player, RobotCatalog.Get(type).name, true);
            Player.Died += OnRobotDied;
            Shield(Player);
            types[Player] = type;
            net.Register(Player, NetSession.LocalId, type, 0, loadout.Pack());

            var cam = FollowCamera.Main;
            if (cam != null)
            {
                var pi = RobotCatalog.Get(type);
                cam.SetTarget(playerGo.transform, pi.camDistance, pi.camHeight, pi.camPivot);
            }
            // Teammates that follow the old wreck follow the new robot.
            foreach (var a in Allies)
            {
                var b = a != null ? a.GetComponent<AIBrain>() : null;
                if (b != null && b.follow != null && b.follow.GetComponent<RobotInput>() != null) b.follow = playerGo.transform;
            }
            if (Current == State.Fighting) hud.BindPlayer();
            return Player;
        }

        /// <summary>Builds an AI robot for either team.</summary>
        public Damageable SpawnRobot(RobotType type, int team, Vector3 pos, string name, bool altLivery = false)
        {
            pos = OnGround(ClearSpot(pos));
            var info = RobotCatalog.Get(type);
            Livery livery = team == 0 ? Livery.Ally : (altLivery || Enemies.Count % 2 == 1 ? Livery.Enemy2 : Livery.Enemy);
            // Not every enemy of a type carries the same guns: some field one of the other fits.
            var loadout = Loadout.Default(type);
            if (Random.value < 0.45f) loadout = Loadout.RandomFor(type);
            var go = RobotFactory.Build(type, pos, FacingCentre(pos, team), team, livery, false, name, loadout);
            var brain = go.AddComponent<AIBrain>();
            brain.preferredRange = info.aiPreferredRange;
            brain.fireRange = info.aiFireRange;
            brain.specialRange = info.aiSpecialRange;
            brain.aggression = info.aiAggression;
            brain.usesBoostToCharge = info.aiBoostCharge;
            var d = go.GetComponent<Damageable>();
            d.Died += OnRobotDied;
            Shield(d);
            types[d] = type;
            if (team != 0) WatchForAssist(d);
            BattleStats.Register(d, info.name, false);
            (team == 0 ? Allies : Enemies).Add(d);
            net.Register(d, NetMatch.AiOwner, type, team == 0 ? 1 : livery.Equals(Livery.Enemy2) ? 3 : 2, loadout.Pack());
            return d;
        }

        /// <summary>A few seconds of protection after (re)spawning, shown as a shimmer.</summary>
        static void Shield(Damageable d)
        {
            if (d == null) return;
            d.StartSpawnShield(Balance.SpawnShield);
            if (d.GetComponent<SpawnShieldFx>() == null) d.gameObject.AddComponent<SpawnShieldFx>();
        }

        /// <summary>Kills by the player's own robot this match (for credits).</summary>
        public int PlayerKills { get; private set; }
        /// <summary>Enemy robots the player damaged that someone else finished.</summary>
        public int PlayerAssists { get; private set; }
        /// <summary>Capture points taken with the player inside the ring.</summary>
        public int PlayerCaptures { get; private set; }
        /// <summary>Mission objectives (tanks, cores) the player did at least a quarter of the damage to.</summary>
        public int PlayerObjectives { get; private set; }
        /// <summary>One line for the results screen: how the credits were made up.</summary>
        public string EarnedLine { get; private set; } = "";

        // Pay for play, not only last hits. "?pay=old" restores kills + result only.
        static readonly bool OldPay = PerfStats.Param("pay") == "old";
        public const float PayPerDamage = 0.08f;
        public const int PayPerKill = 100, PayPerAssist = 40, PayPerCapture = 25, PayPerObjective = 150;
        static int KillPay => OldPay ? Upgrades.PerKill : PayPerKill;

        readonly HashSet<Damageable> hitByPlayer = new HashSet<Damageable>();
        readonly Dictionary<Damageable, float> objectiveShare = new Dictionary<Damageable, float>();

        /// <summary>Remembers enemy robots the player has hit, for assists.</summary>
        void WatchForAssist(Damageable d)
        {
            d.Damaged += (amt, at) => { if (Player != null && d.LastAttacker == Player) hitByPlayer.Add(d); };
        }

        /// <summary>A mission building: destroying it pays when the player did at least 25% of its damage.</summary>
        public void WatchObjective(Damageable d)
        {
            if (d == null) return;
            d.Damaged += (amt, at) =>
            {
                if (Player == null || d.LastAttacker != Player) return;
                objectiveShare.TryGetValue(d, out float f);
                objectiveShare[d] = f + amt;
            };
            d.Died += _ =>
            {
                if (Current != State.Fighting) return;
                objectiveShare.TryGetValue(d, out float f);
                if (f >= d.maxHealth * 0.25f)
                {
                    PlayerObjectives++;
                    if (!OldPay) ShowAnnouncement("+" + PayPerObjective + " CREDITS", UiKit.Yellow);
                }
            };
        }

        /// <summary>A capture point changed hands: pays the player when they were in it.</summary>
        public void CreditCapture(CaptureZone z, int team)
        {
            if (z == null || team != 0 || Player == null || Player.IsDead || Current != State.Fighting) return;
            Vector3 off = Player.transform.position - z.transform.position;
            off.y = 0f;
            if (off.magnitude <= z.radius + 4f) PlayerCaptures++;
        }
        /// <summary>Credits paid out at the end of the last match.</summary>
        public int LastEarned { get; private set; }

        public RobotType TypeOf(Damageable d) => d != null && types.TryGetValue(d, out var t) ? t : RobotType.Titan;

        /// <summary>Clears a wreck off the field (respawns).</summary>
        public void RemoveWreck(Damageable d)
        {
            if (d == null) return;
            net.Unregister(d);
            Allies.Remove(d);
            Enemies.Remove(d);
            types.Remove(d);
            remoteHumans.Remove(d);
            if (d == Player) Player = null;
            Destroy(d.gameObject);
        }

        /// <summary>
        /// A respawning robot's wreck: it stops counting as a robot of the match now (lists,
        /// network) but stays on the field burning for 20 s before it is cleared, so the
        /// death fire never pops out of existence on screen. "?wreck=0" clears at once.
        /// </summary>
        public void RetireWreck(Damageable d)
        {
            if (d == null) return;
            if (PerfStats.Param("wreck") == "0") { RemoveWreck(d); return; }
            net.Unregister(d);
            Allies.Remove(d);
            Enemies.Remove(d);
            types.Remove(d);
            remoteHumans.Remove(d);
            if (d == Player) Player = null;
            StartCoroutine(ClearRetired(d, 20f));
        }

        IEnumerator ClearRetired(Damageable d, float delay)
        {
            yield return new WaitForSeconds(delay);
            if (d != null && d.IsDead) Destroy(d.gameObject);
        }

        /// <summary>Rebuilds fallen teammates at the base (between survival waves).</summary>
        public void ReviveAllies()
        {
            // Fallen human players come back too.
            if (Player != null && Player.IsDead)
            {
                RemoveWreck(Player);
                SpawnPlayer(Layout.allySpawns[0]);
            }
            for (int i = Allies.Count - 1; i >= 0; i--)
            {
                var a = Allies[i];
                if (a == null || !a.IsDead) continue;
                var type = TypeOf(a);
                string name = a.displayName;
                if (remoteHumans.TryGetValue(a, out ulong owner))
                {
                    RemoveWreck(a);
                    SpawnRemotePlayer(owner, type, Layout.allySpawns[(i + 1) % Layout.allySpawns.Length], name);
                    continue;
                }
                RemoveWreck(a);
                var n = SpawnRobot(type, 0, Layout.allySpawns[(i + 1) % Layout.allySpawns.Length], name);
                if (Player != null) n.GetComponent<AIBrain>().follow = Player.transform;
                n.GetComponent<AIBrain>().startDelay = 0.5f;
            }
        }

        /// <summary>Big message for everyone (sent to friends when hosting).</summary>
        public void Announce(string text, Color color)
        {
            ShowAnnouncement(text, color);
            net.Announce(text, color);
        }

        /// <summary>Big message on this device only.</summary>
        public void ShowAnnouncement(string text, Color color)
        {
            if (hud != null) hud.Announce(text, color);
        }

        void Update()
        {
            if (Current == State.Fighting && Rules != null) Rules.Tick(Time.deltaTime);
        }

        void OnRobotDied(Damageable d)
        {
            if (Current != State.Fighting) return;
            if (NetSession.IsClient) return;
            if (!NetSession.Online && d.team == 1 && Player != null && !Player.IsDead && Time.unscaledTime - lastKillSlowMo > 4f
                && Vector3.Distance(d.transform.position, Player.transform.position) < 130f)
            {
                lastKillSlowMo = Time.unscaledTime;
                // No slow motion on kills: the fight keeps its pace.
            }
            if (d.team == 0) Announce(d.displayName + " DOWN", UiKit.Red);
            if (d.team == 0 && d != Player && !remoteHumans.ContainsKey(d) && Locomotion(d)) Radio.Say("ally_down", d.displayName);
            if (d.team != 0 && Player != null && d.LastAttacker == Player)
            {
                PlayerKills++;
                ShowAnnouncement("+" + KillPay + " CREDITS", UiKit.Yellow);
                Radio.Say("kill");
            }
            else if (d.team != 0 && hitByPlayer.Contains(d)) PlayerAssists++;
            hitByPlayer.Remove(d);
            Rules?.RobotDied(d);
            // Old enemy wrecks are cleared away so long fights don't fill up with scrap.
            if (d.team == 1) StartCoroutine(ClearWreck(d, 25f));
        }

        static bool Locomotion(Damageable d) => d != null && d.GetComponent<RobotArena.Locomotion>() != null;

        IEnumerator ClearWreck(Damageable d, float delay)
        {
            yield return new WaitForSeconds(delay);
            if (d != null && d.IsDead && d != Player) RemoveWreck(d);
        }

        /// <summary>Called by the rules when the match is decided.</summary>
        public void EndMatch(bool won, string title, string sub)
        {
            if (Current != State.Fighting) return;
            Current = won ? State.Won : State.Lost;
            Radio.Say(won ? "win" : "lose", null, true);
            int result = won ? Upgrades.PerWin : Upgrades.PerLoss;
            if (OldPay)
            {
                LastEarned = PlayerKills * Upgrades.PerKill + result;
                EarnedLine = (won ? "VICTORY " : "BATTLE ") + result + "   ·   KILLS " + PlayerKills + " × " + Upgrades.PerKill;
            }
            else
            {
                var row = BattleStats.Rows.Find(r => r.player);
                int dmg = Mathf.RoundToInt((row != null ? row.damage : 0f) * PayPerDamage);
                int kills = PlayerKills * PayPerKill, assists = PlayerAssists * PayPerAssist;
                int caps = PlayerCaptures * PayPerCapture, objs = PlayerObjectives * PayPerObjective;
                LastEarned = result + dmg + kills + assists + caps + objs;
                var sb = new System.Text.StringBuilder();
                sb.Append(won ? "WIN " : "BATTLE ").Append(result);
                sb.Append("   ·   DMG ").Append(dmg);
                if (kills > 0) sb.Append("   ·   KILLS ").Append(kills);
                if (assists > 0) sb.Append("   ·   ASSISTS ").Append(assists);
                if (caps + objs > 0) sb.Append("   ·   OBJ ").Append(caps + objs);
                EarnedLine = sb.ToString();
            }
            Upgrades.Credits += LastEarned;
            GameAudio.Stinger(won);
            net.End(won, title, (string.IsNullOrEmpty(sub) ? "" : sub + "\n") + "+" + LastEarned + " CREDITS  (" + PlayerKills + " KILLS)");
            StartCoroutine(ShowEndAfter(won ? 2.2f : 2.5f, won, title, sub));
        }

        IEnumerator SlowMotion(float realSeconds)
        {
            Time.timeScale = 0.3f;
            Time.fixedDeltaTime = BaseFixedDelta * Time.timeScale;
            yield return new WaitForSecondsRealtime(realSeconds);
            if (!Paused)
            {
                Time.timeScale = 1f;
                Time.fixedDeltaTime = BaseFixedDelta;
            }
        }

        IEnumerator ShowEndAfter(float realSeconds, bool won, string title, string sub)
        {
            yield return new WaitForSecondsRealtime(realSeconds);
            bool next = won && Rules != null && Rules.IsMission && MatchSetup.MissionIndex + 1 < MatchSetup.Missions.Count;
            hud.ShowEnd(won, title, sub, next);
        }

        /// <summary>Straight into the next mission with the same robot.</summary>
        public void NextMission()
        {
            MatchSetup.MissionIndex++;
            Restart();
        }

        public void SetPaused(bool pause)
        {
            if (Current != State.Fighting && pause) return;
            Paused = pause;
            // Online the fight goes on while the menu is open.
            if (NetSession.Online) return;
            Time.timeScale = pause ? 0f : 1f;
            Time.fixedDeltaTime = BaseFixedDelta;
            AudioListener.pause = pause;
            if (pause)
            {
                Cursor.lockState = CursorLockMode.None;
                Cursor.visible = true;
            }
        }

        /// <summary>Same robot again, straight into the fight.</summary>
        public void Restart()
        {
            nextScreen = Screen.Redeploy;
            Reload();
        }

        /// <summary>Back to the hangar to pick a robot.</summary>
        public void ChangeRobot()
        {
            nextScreen = Screen.Hangar;
            Reload();
        }

        public void QuitToMenu()
        {
            if (NetSession.Online) NetSession.I.Leave();
            nextScreen = Screen.Menu;
            Reload();
        }

        bool reloading;

        void Reload()
        {
            if (reloading) return;
            reloading = true;
            Paused = false;
            AudioListener.pause = false;
            Time.timeScale = 1f;
            Time.fixedDeltaTime = BaseFixedDelta;
            StartCoroutine(ReloadNextFrame());
        }

        IEnumerator ReloadNextFrame()
        {
            // Let the "loading" screen draw first so the tap feels instant.
            yield return null;
            yield return null;
            SceneManager.LoadScene(SceneManager.GetActiveScene().buildIndex);
        }
    }
}
