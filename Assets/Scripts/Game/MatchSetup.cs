using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    public enum GameMode { TeamBattle, Domination, Survival, Mission, KingOfTheHill, Siege, Escort, FreeForAll }
    public enum MapId { Foundry, Dockyard, Canyon, FrozenPass, RuinedCity, Refinery, Highlands, LaunchSite, Airbase, DrySea, Mine, Flood, Valley, Coast }

    public class ModeInfo
    {
        public GameMode mode;
        public string name;
        public string tagline;
        public string description;
    }

    public class MapInfo
    {
        public MapId map;
        public string name;
        public string description;
    }

    /// <summary>What kind of objective a mission uses.</summary>
    public enum MissionGoal { EliminateAll, DestroyDepots, DefendReactor, HoldUplink, KillCommander, SurviveWaves, EscortVip, Sabotage, Extraction, Duel }

    public class MissionInfo
    {
        public string name;
        public string briefing;
        public MapId map;
        public MissionGoal goal;
        public int allies;
        public RobotType[] enemies = new RobotType[0];
        /// <summary>Seconds to hold or defend, or the number of waves.</summary>
        public float amount;
        /// <summary>The enemy commander WARLORD takes the field too.</summary>
        public bool boss;
    }

    /// <summary>
    /// The chosen mode, map and mission. Static so it survives the scene reload used
    /// for "fight again". Also the catalogue of modes, maps and missions shown in the menus.
    /// </summary>
    public static class MatchSetup
    {
        public static GameMode Mode = GameMode.TeamBattle;
        public static MapId Map = MapId.Mine;
        public static int MissionIndex;

        public static MissionInfo Mission => Missions[Mathf.Clamp(MissionIndex, 0, Missions.Count - 1)];

        public static readonly List<ModeInfo> Modes = new List<ModeInfo>
        {
            new ModeInfo { mode = GameMode.TeamBattle, name = "TEAM BATTLE", tagline = "3 VS 3",
                description = "You and two allies against three enemies. Destroy the whole enemy team." },
            new ModeInfo { mode = GameMode.Domination, name = "DOMINATION", tagline = "CAPTURE POINTS",
                description = "Capture and hold points A, B and C. Robots respawn. First to 100 points wins." },
            new ModeInfo { mode = GameMode.KingOfTheHill, name = "KING OF THE HILL", tagline = "ONE MOVING ZONE",
                description = "Hold the hill to score. It moves every 80 seconds. Robots respawn. First to 100." },
            new ModeInfo { mode = GameMode.Siege, name = "SIEGE", tagline = "BASE ASSAULT",
                description = "Destroy both enemy power cores while you defend your own. Robots respawn." },
            new ModeInfo { mode = GameMode.Escort, name = "ESCORT", tagline = "PROTECT THE WALKER",
                description = "Walk the damaged command walker ATLAS PRIME to extraction. It moves only with you near." },
            new ModeInfo { mode = GameMode.FreeForAll, name = "FREE FOR ALL", tagline = "6 MACHINES",
                description = "Every robot for itself. First to 8 kills, or the most kills when time runs out." },
            new ModeInfo { mode = GameMode.Survival, name = "SURVIVAL", tagline = "5 WAVES",
                description = "Stand with two allies against five growing waves of enemy robots." },
            new ModeInfo { mode = GameMode.Mission, name = "MISSIONS", tagline = "CAMPAIGN",
                description = "Fourteen missions: raids, sabotage, escort, defence, duels and a final assault." },
        };

        // The December 2026 maps, built from the approved Blender designs (MapData). The
        // ten older maps were retired; their builders are kept in MapBuilder*.cs for now.
        public static readonly List<MapInfo> Maps = new List<MapInfo>
        {
            new MapInfo { map = MapId.Mine, name = "OPEN-PIT MINE", description = "An abandoned copper pit 70 m deep. Haul roads spiral down the benches; fight over the crusher plant, the floor and the Saddle." },
            new MapInfo { map = MapId.Flood, name = "FLOODED CITY", description = "Downtown under water. Wade the streets between broken towers; three crossings over the deep river." },
            new MapInfo { map = MapId.Valley, name = "SNOW VALLEY", description = "A frozen logging valley: spruce forest, an old sawmill, the log landing and an iced-up dam. Machines frost over." },
            new MapInfo { map = MapId.Coast, name = "CLIFF HARBOUR", description = "A fishing town climbing from its harbour to the cliff-top church; farm fields above, a shallow sea to wade below." },
        };

        public static readonly List<MissionInfo> Missions = new List<MissionInfo>
        {
            new MissionInfo { name = "FIRST CONTACT", map = MapId.Mine, goal = MissionGoal.EliminateAll, allies = 1,
                enemies = new[] { RobotType.Hornet, RobotType.Hornet },
                briefing = "Two enemy scouts are probing the old mine. Hunt them down in the pit." },
            new MissionInfo { name = "SUPPLY RAID", map = MapId.Flood, goal = MissionGoal.DestroyDepots, allies = 1,
                enemies = new[] { RobotType.Raptor, RobotType.Arachne },
                briefing = "Destroy the three enemy fuel tanks in the flooded city. Expect guards." },
            new MissionInfo { name = "HOLD THE LINE", map = MapId.Mine, goal = MissionGoal.DefendReactor, allies = 2, amount = 150f,
                enemies = new[] { RobotType.Hornet, RobotType.Raptor, RobotType.Titan, RobotType.Bastion },
                briefing = "Keep the mine camp reactor alive until reinforcements arrive." },
            new MissionInfo { name = "UPLINK", map = MapId.Valley, goal = MissionGoal.HoldUplink, allies = 2, amount = 60f,
                enemies = new[] { RobotType.Arachne, RobotType.Lancer, RobotType.Vanguard },
                briefing = "Capture the uplink at the old sawmill and hold it for 60 seconds." },
            new MissionInfo { name = "HEADHUNTER", map = MapId.Flood, goal = MissionGoal.KillCommander, allies = 2,
                enemies = new[] { RobotType.Bastion, RobotType.Lancer, RobotType.Mammoth },
                briefing = "The enemy commander WARLORD is somewhere in the drowned streets. Destroy him." },
            new MissionInfo { name = "LAST STAND", map = MapId.Mine, goal = MissionGoal.SurviveWaves, allies = 1, amount = 6f,
                enemies = new RobotType[0],
                briefing = "Cut off at the bottom of the pit. Survive six waves." },
            new MissionInfo { name = "IRON CONVOY", map = MapId.Valley, goal = MissionGoal.EscortVip, allies = 2,
                briefing = "ATLAS PRIME is crippled. Walk it up the frozen valley to extraction. It only moves with you beside it." },
            new MissionInfo { name = "BLACKOUT", map = MapId.Flood, goal = MissionGoal.Sabotage, allies = 2,
                enemies = new[] { RobotType.Raptor, RobotType.Vanguard, RobotType.Scarab, RobotType.Strider },
                briefing = "Two power cores feed the enemy positions in the city. Break through and destroy both." },
            new MissionInfo { name = "SIGNAL FIRE", map = MapId.Mine, goal = MissionGoal.HoldUplink, allies = 2, amount = 90f,
                enemies = new[] { RobotType.Hornet, RobotType.Strider, RobotType.Titan, RobotType.Raptor, RobotType.Vanguard },
                briefing = "Seize the uplink on the mine floor and hold it for 90 seconds against a counter-attack." },
            new MissionInfo { name = "ACE DUEL", map = MapId.Flood, goal = MissionGoal.Duel, allies = 0,
                enemies = new[] { RobotType.Lancer },
                briefing = "Their best pilot has challenged you. One machine against one, in the ruins. No help." },
            new MissionInfo { name = "EXTRACTION", map = MapId.Valley, goal = MissionGoal.Extraction, allies = 1,
                enemies = new[] { RobotType.Hornet, RobotType.Raptor, RobotType.Arachne, RobotType.Hornet, RobotType.Juggernaut, RobotType.Raptor },
                briefing = "Your unit is surrounded. Fight down the valley to the extraction point before they cut you off." },
            new MissionInfo { name = "FORTRESS", map = MapId.Valley, goal = MissionGoal.DefendReactor, allies = 2, amount = 210f,
                enemies = new[] { RobotType.Raptor, RobotType.Titan, RobotType.Strider, RobotType.Colossus, RobotType.Arachne, RobotType.Bastion },
                briefing = "Hold the valley reactor for three and a half minutes. The enemy is coming in force." },
            new MissionInfo { name = "SCORCHED EARTH", map = MapId.Mine, goal = MissionGoal.DestroyDepots, allies = 2,
                enemies = new[] { RobotType.Bastion, RobotType.Scarab, RobotType.Arachne, RobotType.Vanguard },
                briefing = "Their whole army runs on the fuel stored at the mine. Burn all three tanks. Heavy guards." },
            new MissionInfo { name = "FINAL ASSAULT", map = MapId.Flood, goal = MissionGoal.Sabotage, allies = 2, boss = true,
                enemies = new[] { RobotType.Colossus, RobotType.Juggernaut, RobotType.Scarab, RobotType.Strider, RobotType.Titan },
                briefing = "Storm their stronghold in the flooded city. Their commander WARLORD guards the power cores. End this war." },
        };

        // ---- Saved progress ----

        const string ProgressKey = "wor_missions_done";

        /// <summary>Number of missions completed (mission N is unlocked when N-1 is done).</summary>
        public static int MissionsCompleted
        {
            get => PlayerPrefs.GetInt(ProgressKey, 0);
            private set { PlayerPrefs.SetInt(ProgressKey, value); PlayerPrefs.Save(); }
        }

        public static bool IsUnlocked(int index) => index <= MissionsCompleted;
        public static bool IsDone(int index) => index < MissionsCompleted;

        public static void CompleteMission(int index)
        {
            if (index + 1 > MissionsCompleted) MissionsCompleted = index + 1;
        }
    }
}
