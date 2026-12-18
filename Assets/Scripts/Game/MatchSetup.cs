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
        /// <summary>The place's name in the story, shown small under the map name.</summary>
        public string site;
        public string description;
        /// <summary>One line on why the place matters, on the deploy card.</summary>
        public string briefing;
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
                description = "Patrol clash. You and two allies against three Concession machines. Destroy them all." },
            new ModeInfo { mode = GameMode.Domination, name = "DOMINATION", tagline = "CAPTURE POINTS",
                description = "Hold points A, B and C. Robots respawn at points you hold. First to 100 wins." },
            new ModeInfo { mode = GameMode.KingOfTheHill, name = "KING OF THE HILL", tagline = "ONE MOVING ZONE",
                description = "Hold the hill to score. It moves every 80 seconds. Robots respawn. First to 100." },
            new ModeInfo { mode = GameMode.Siege, name = "SIEGE", tagline = "BASE ASSAULT",
                description = "Destroy both enemy power cores while you protect your own. Robots respawn." },
            new ModeInfo { mode = GameMode.Escort, name = "ESCORT", tagline = "PROTECT THE WALKER",
                description = "Walk our damaged command walker ATLAS PRIME to extraction. It moves only with you near." },
            new ModeInfo { mode = GameMode.FreeForAll, name = "FREE FOR ALL", tagline = "6 MACHINES",
                description = "Salvage trial: six free pilots, one wreck field. First to 8 kills, or most kills at time." },
            new ModeInfo { mode = GameMode.Survival, name = "SURVIVAL", tagline = "5 WAVES",
                description = "Hold out with two allies against five growing waves of Concession machines." },
            new ModeInfo { mode = GameMode.Mission, name = "MISSIONS", tagline = "CAMPAIGN",
                description = "Fourteen operations in the war for the works sites, from first contact to the final assault." },
        };

        // The December 2026 maps, built from the approved Blender designs (MapData). The
        // ten older maps were retired; their builders are kept in MapBuilder*.cs for now.
        public static readonly List<MapInfo> Maps = new List<MapInfo>
        {
            new MapInfo { map = MapId.Mine, name = "OPEN-PIT MINE", site = "GRAYLING PIT",
                description = "A copper pit 70 m deep. Fight down the benches over the crusher plant, the floor and the Saddle.",
                briefing = "Copper buys reactor cores. Whoever holds the crusher plant sets the price." },
            new MapInfo { map = MapId.Flood, name = "FLOODED CITY", site = "LOWER MERIDIAN",
                description = "The river took downtown twenty years ago. Wade the streets between towers; three crossings over the deep channel.",
                briefing = "The towers carry the region's last relay masts. Hold them and you hold every radio net." },
            new MapInfo { map = MapId.Valley, name = "SNOW VALLEY", site = "ASKEL VALLEY",
                description = "Timber country under snow: spruce forest, the old sawmill, the log landing and the iced dam. Machines frost over.",
                briefing = "Every rebuilt roof comes from this valley. The dam above it holds back the spring melt." },
            new MapInfo { map = MapId.Coast, name = "CLIFF HARBOUR", site = "PORT HEWEN",
                description = "A fishing town climbing from its harbour to the cliff-top church. Farm fields above, a shallow sea to wade below.",
                briefing = "The last deep harbour on this coast. Fuel and parts come in here, or not at all." },
        };

        public static readonly List<MissionInfo> Missions = new List<MissionInfo>
        {
            new MissionInfo { name = "FIRST CONTACT", map = MapId.Mine, goal = MissionGoal.EliminateAll, allies = 1,
                enemies = new[] { RobotType.Hornet, RobotType.Hornet },
                briefing = "Two Concession scouts are mapping the haul roads of Grayling Pit. Find them before they report back." },
            new MissionInfo { name = "SUPPLY RAID", map = MapId.Flood, goal = MissionGoal.DestroyDepots, allies = 1,
                enemies = new[] { RobotType.Raptor, RobotType.Arachne },
                briefing = "The Concession fuels its machines from three tanks in the drowned streets. Burn them. Expect guards." },
            new MissionInfo { name = "HOLD THE LINE", map = MapId.Mine, goal = MissionGoal.DefendReactor, allies = 2, amount = 150f,
                enemies = new[] { RobotType.Hornet, RobotType.Raptor, RobotType.Titan, RobotType.Bastion },
                briefing = "They want the pit back. Keep the camp reactor running until the relief column gets here." },
            new MissionInfo { name = "UPLINK", map = MapId.Valley, goal = MissionGoal.HoldUplink, allies = 2, amount = 60f,
                enemies = new[] { RobotType.Arachne, RobotType.Lancer, RobotType.Vanguard },
                briefing = "Their relay at the old sawmill jams our valley net. Take the uplink and hold it for 60 seconds." },
            new MissionInfo { name = "HEADHUNTER", map = MapId.Flood, goal = MissionGoal.KillCommander, allies = 2,
                enemies = new[] { RobotType.Bastion, RobotType.Lancer, RobotType.Mammoth },
                briefing = "Their field commander, callsign WARLORD, is running the city fight in person. Find him and end it." },
            new MissionInfo { name = "LAST STAND", map = MapId.Mine, goal = MissionGoal.SurviveWaves, allies = 1, amount = 6f,
                enemies = new RobotType[0],
                briefing = "The haul road collapsed behind you. Six waves are coming down the benches. Hold out." },
            new MissionInfo { name = "IRON CONVOY", map = MapId.Valley, goal = MissionGoal.EscortVip, allies = 2,
                briefing = "ATLAS PRIME is crippled with the field staff aboard. Walk it up the frozen valley. It moves only with you." },
            new MissionInfo { name = "BLACKOUT", map = MapId.Flood, goal = MissionGoal.Sabotage, allies = 2,
                enemies = new[] { RobotType.Raptor, RobotType.Vanguard, RobotType.Scarab, RobotType.Strider },
                briefing = "Two power cores feed every enemy gun in Lower Meridian. Break through and shut them down." },
            new MissionInfo { name = "SIGNAL FIRE", map = MapId.Mine, goal = MissionGoal.HoldUplink, allies = 2, amount = 90f,
                enemies = new[] { RobotType.Hornet, RobotType.Strider, RobotType.Titan, RobotType.Raptor, RobotType.Vanguard },
                briefing = "Retake the uplink on the pit floor and hold it 90 seconds, so the valley towns can hear us again." },
            new MissionInfo { name = "ACE DUEL", map = MapId.Flood, goal = MissionGoal.Duel, allies = 0,
                enemies = new[] { RobotType.Lancer },
                briefing = "Their best contract pilot wants a clean fight in the ruins. One machine each. No help." },
            new MissionInfo { name = "EXTRACTION", map = MapId.Valley, goal = MissionGoal.Extraction, allies = 1,
                enemies = new[] { RobotType.Hornet, RobotType.Raptor, RobotType.Arachne, RobotType.Hornet, RobotType.Juggernaut, RobotType.Raptor },
                briefing = "Your unit is cut off below the dam. Fight down the valley to the pickup before they close the road." },
            new MissionInfo { name = "FORTRESS", map = MapId.Valley, goal = MissionGoal.DefendReactor, allies = 2, amount = 210f,
                enemies = new[] { RobotType.Raptor, RobotType.Titan, RobotType.Strider, RobotType.Colossus, RobotType.Arachne, RobotType.Bastion },
                briefing = "Everything they have left is coming for the valley reactor. Hold it for three and a half minutes." },
            new MissionInfo { name = "SCORCHED EARTH", map = MapId.Mine, goal = MissionGoal.DestroyDepots, allies = 2,
                enemies = new[] { RobotType.Bastion, RobotType.Scarab, RobotType.Arachne, RobotType.Vanguard },
                briefing = "Their whole army runs on the fuel stored in the pit. Burn all three tanks. Heavy guard." },
            new MissionInfo { name = "FINAL ASSAULT", map = MapId.Flood, goal = MissionGoal.Sabotage, allies = 2, boss = true,
                enemies = new[] { RobotType.Colossus, RobotType.Juggernaut, RobotType.Scarab, RobotType.Strider, RobotType.Titan },
                briefing = "WARLORD has dug in around the power cores in Lower Meridian. Take the cores, and him with them. End this." },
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
