using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>Damage and kills of every robot in the current fight, for the results screen.</summary>
    public static class BattleStats
    {
        public class Row
        {
            public string name, robot;
            public int team;
            public bool player;
            public float damage;
            public int kills;
        }

        public static readonly List<Row> Rows = new List<Row>();
        static readonly Dictionary<Damageable, Row> byRobot = new Dictionary<Damageable, Row>();
        public static float StartTime { get; private set; }

        public static void Reset()
        {
            Rows.Clear();
            byRobot.Clear();
            StartTime = Time.time;
        }

        /// <summary>A respawned robot with the same name and team carries on its old row.</summary>
        public static void Register(Damageable d, string robot, bool player)
        {
            if (d == null) return;
            Row row = Rows.Find(r => r.team == d.team && r.name == d.displayName && r.player == player);
            if (row == null)
            {
                row = new Row { name = d.displayName, robot = robot, team = d.team, player = player };
                Rows.Add(row);
            }
            byRobot[d] = row;
        }

        public static Row Of(Damageable d) => d != null && byRobot.TryGetValue(d, out var r) ? r : null;

        public static void AddDamage(Damageable attacker, float amount)
        {
            var r = Of(attacker);
            if (r != null) r.damage += amount;
        }

        public static void AddKill(Damageable attacker)
        {
            var r = Of(attacker);
            if (r != null) r.kills++;
        }
    }
}
