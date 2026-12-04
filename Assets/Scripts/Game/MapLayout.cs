using UnityEngine;

namespace RobotArena
{
    /// <summary>Where things go on a map: team bases, capture points, depots, reactor.</summary>
    public class MapLayout
    {
        /// <summary>Main base slots (first spawns, and respawns while the base is safe).</summary>
        public Vector3[] allySpawns;
        public Vector3[] enemySpawns;
        /// <summary>Reserve bases on the flanks for respawning when the main base is contested.</summary>
        public Vector3[] allyReserve = new Vector3[0];
        public Vector3[] enemyReserve = new Vector3[0];
        public Vector3[] Spawns(int team) => team == 0 ? allySpawns : enemySpawns;
        public Vector3[] Reserve(int team) => team == 0 ? allyReserve : enemyReserve;
        /// <summary>The centre of a team's main base.</summary>
        public Vector3 Base(int team) => Spawns(team)[0];
        public Vector3[] zones;
        public float zoneRadius = 20f;
        public Vector3[] depots;
        /// <summary>Optional extra King of the Hill sites (otherwise 90 m either side of the middle zone).</summary>
        public Vector3[] hills;
        /// <summary>Optional Siege power core spots for team 0 (team 1 gets them mirrored through the centre).</summary>
        public Vector3[] cores;
        /// <summary>The map is mirrored north-south (x kept) rather than through its centre.</summary>
        public bool mirrorNorthSouth;
        public Vector3 reactor;
    
        public static MapLayout For(MapId map)
        {
            if (MapData.IsNew(map)) return ForNew(map);
            var l = new MapLayout
            {
                allySpawns = new[] { new Vector3(0f, 0f, -105f), new Vector3(-40f, 0f, -105f), new Vector3(40f, 0f, -105f), new Vector3(-68f, 0f, -112f), new Vector3(68f, 0f, -112f) },
                enemySpawns = new[] { new Vector3(0f, 0f, 100f), new Vector3(-40f, 0f, 100f), new Vector3(40f, 0f, 100f), new Vector3(-68f, 0f, 110f), new Vector3(68f, 0f, 110f) },
            };
            switch (map)
            {
                case MapId.Foundry:
                    l.zones = new[] { new Vector3(-75f, 0f, -35f), new Vector3(0f, 0f, 0f), new Vector3(78f, 0f, 15f) };
                    l.zoneRadius = 22f;
                    l.depots = new[] { new Vector3(-92f, 0f, 42f), new Vector3(0f, 0f, 82f), new Vector3(86f, 0f, 52f) };
                    l.reactor = new Vector3(0f, 0f, -80f);
                    break;
                case MapId.Dockyard:
                    l.zones = new[] { new Vector3(-80f, 0f, 0f), new Vector3(0f, 0f, 0f), new Vector3(80f, 0f, 0f) };
                    l.depots = new[] { new Vector3(-90f, 0f, 64f), new Vector3(0f, 0f, 82f), new Vector3(90f, 0f, 60f) };
                    l.reactor = new Vector3(0f, 0f, -82f);
                    break;
                default:
                    l.zones = new[] { new Vector3(-80f, 0f, 5f), new Vector3(0f, 0f, 0f), new Vector3(80f, 0f, -5f) };
                    l.depots = new[] { new Vector3(-84f, 0f, 56f), new Vector3(0f, 0f, 80f), new Vector3(84f, 0f, 56f) };
                    l.reactor = new Vector3(0f, 0f, -78f);
                    break;
            }
            // The battlefield is now over a kilometre across. Each team's main base sits
            // deep in its own end, 860 m from the other; two reserve bases on the flanks
            // take over when the enemy pushes into the main one. Objectives spread across
            // the middle so the fighting happens between the bases, not on them.
            float bz = Frontier.Half - 80f;
            l.allySpawns = BaseSlots(new Vector3(0f, 0f, -bz), 1f);
            l.enemySpawns = BaseSlots(new Vector3(0f, 0f, bz), -1f);
            l.allyReserve = new[] { new Vector3(-330f, 0f, -bz + 40f), new Vector3(330f, 0f, -bz + 40f), new Vector3(-360f, 0f, -bz + 70f), new Vector3(360f, 0f, -bz + 70f) };
            l.enemyReserve = new[] { new Vector3(330f, 0f, bz - 40f), new Vector3(-330f, 0f, bz - 40f), new Vector3(360f, 0f, bz - 70f), new Vector3(-360f, 0f, bz - 70f) };
            for (int i = 0; i < l.zones.Length; i++) l.zones[i] *= 2.4f;
            for (int i = 0; i < l.depots.Length; i++) l.depots[i] = new Vector3(l.depots[i].x * 2.4f, 0f, 150f + l.depots[i].z * 1.2f);
            l.reactor = new Vector3(0f, 0f, -200f);
            l.zoneRadius *= 1.4f;
            return l;
        }

        /// <summary>
        /// The new maps: bases, capture points and reserve bases exactly where the approved
        /// layout sheets put them (Tools/mapdesign mine.py, flood.py, snow.py). Each map is
        /// mirrored, so both teams get the same routes.
        /// </summary>
        static MapLayout ForNew(MapId map)
        {
            const float BZ = 520f;
            var l = new MapLayout
            {
                allySpawns = BaseSlots(new Vector3(0f, 0f, -BZ), 1f),
                enemySpawns = BaseSlots(new Vector3(0f, 0f, BZ), -1f),
                zoneRadius = 30f,
            };
            float rx, rz;
            switch (map)
            {
                case MapId.Mine:
                    // A: the crusher plant on the west rim, B: the pit floor, C: the Saddle rock spine.
                    l.zones = new[] { new Vector3(-450f, 0f, 0f), new Vector3(-40f, 0f, 0f), new Vector3(230f, 0f, 0f) };
                    l.depots = new[] { new Vector3(-300f, 0f, 262f), new Vector3(0f, 0f, 336f), new Vector3(300f, 0f, 262f) };
                    l.reactor = new Vector3(0f, 0f, -336f);
                    // King of the Hill: two more spots on the flat pit floor.
                    l.hills = new[] { new Vector3(-22f, 0f, 54f), new Vector3(-16f, 0f, -66f) };
                    l.cores = new[] { new Vector3(-90f, 0f, -427f), new Vector3(90f, 0f, -431f) };
                    rx = 420f; rz = 470f;
                    break;
                case MapId.Flood:
                    // A: the motorway bridge, B: the fallen tower across the river, C: the rail bridge.
                    l.zones = new[] { new Vector3(-400f, 0f, 28f * Mathf.Sin(-400f / 260f)), new Vector3(0f, 0f, 0f), new Vector3(395f, 0f, 28f * Mathf.Sin(395f / 260f)) };
                    // Depots and the reactor stand in open flooded streets, clear of the blocks.
                    l.depots = new[] { new Vector3(-276f, 0f, 300f), new Vector3(0f, 0f, 360f), new Vector3(216f, 0f, 312f) };
                    l.reactor = new Vector3(0f, 0f, -372f);
                    l.hills = new[] { new Vector3(6f, 0f, 78f), new Vector3(-30f, 0f, -84f) };
                    // Power cores on the dry base terrace, above the ramp down to the streets.
                    l.cores = new[] { new Vector3(-90f, 0f, -446f), new Vector3(90f, 0f, -446f) };
                    rx = 430f; rz = 500f;
                    break;
                case MapId.Coast:
                    // A: the farm on the plateau, B: the church square on the cliff top, C: the harbour quay
                    // (Tools/mapdesign/coast.py ZONES). Mirrored north-south, the sea to the east.
                    l.zones = new[] { new Vector3(-390f, 0f, 0f), new Vector3(-56f, 0f, 0f), new Vector3(112f, 0f, 0f) };
                    l.depots = new[] { new Vector3(-318f, 0f, 300f), new Vector3(-80f, 0f, 380f), new Vector3(126f, 0f, 324f) };
                    l.reactor = new Vector3(-92f, 0f, -380f);
                    l.hills = new[] { new Vector3(-62f, 0f, 150f), new Vector3(-104f, 0f, -114f) };
                    l.cores = new[] { new Vector3(-90f, 0f, -409f), new Vector3(90f, 0f, -415f) };
                    l.mirrorNorthSouth = true;
                    l.allyReserve = new[] { new Vector3(-200f, 0f, -505f), new Vector3(200f, 0f, -505f) };
                    l.enemyReserve = new[] { new Vector3(200f, 0f, 505f), new Vector3(-200f, 0f, 505f) };
                    return l;
                default:
                    // A: the log landing on the west ridge, B: the sawmill, C: the dam.
                    l.zones = new[] { new Vector3(-330f, 0f, 0f), new Vector3(0f, 0f, 0f), new Vector3(270f, 0f, 0f) };
                    l.depots = new[] { new Vector3(-90f, 0f, 300f), new Vector3(40f, 0f, 380f), new Vector3(150f, 0f, 300f) };
                    l.reactor = new Vector3(0f, 0f, -360f);
                    l.hills = new[] { new Vector3(-12f, 0f, 96f), new Vector3(12f, 0f, -96f) };
                    // The flanks are steep forest, so the reserve bases sit on the open valley
                    // floor either side of the main base.
                    l.allyReserve = new[] { new Vector3(-128f, 0f, -462f), new Vector3(152f, 0f, -480f) };
                    l.enemyReserve = new[] { new Vector3(-152f, 0f, 480f), new Vector3(128f, 0f, 462f) };
                    return l;
            }
            l.allyReserve = new[] { new Vector3(-rx, 0f, -rz), new Vector3(rx, 0f, -rz) };
            l.enemyReserve = new[] { new Vector3(rx, 0f, rz), new Vector3(-rx, 0f, rz) };
            return l;
        }

        /// <summary>Five slots of a base, in a shallow arc facing the enemy (dir +1 faces +z).</summary>
        static Vector3[] BaseSlots(Vector3 c, float dir)
        {
            return new[]
            {
                c, c + new Vector3(-34f, 0f, -6f * dir), c + new Vector3(34f, 0f, -6f * dir),
                c + new Vector3(-68f, 0f, -16f * dir), c + new Vector3(68f, 0f, -16f * dir)
            };
        }

    }
}
