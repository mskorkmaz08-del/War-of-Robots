using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// One table for how hard every weapon hits and how fast it reloads, used for
    /// every robot on both teams. Main weapons are tuned to roughly the same damage
    /// per second (about 150, counting reload pauses) and differ in how they deliver it; specials are big
    /// bursts on a long reload. Upgrades raise damage 10% and cut reload 3% per level.
    /// </summary>
    public static class WeaponStats
    {
        public const int MaxLevel = 5;

        public struct Stats
        {
            public float damage;     // per hit (per missile, per shell, per second for the flamethrower)
            public float cooldown;   // seconds between shots or salvos
            public int count;        // missiles or shells per salvo (specials), 0 = n/a
        }

        public static Stats Base(WeaponId id)
        {
            switch (id)
            {
                case WeaponId.HeavyCannon: return new Stats { damage = 400f, cooldown = 2.8f }; // single shot, long reload
                case WeaponId.PulseLaser: return new Stats { damage = 18f, cooldown = 0.12f };
                case WeaponId.Gatling: return new Stats { damage = 15f, cooldown = 0.07f };
                case WeaponId.RocketPods: return new Stats { damage = 72f, cooldown = 0.28f };
                case WeaponId.Flamethrower: return new Stats { damage = 240f, cooldown = 0.1f };
                // 360: it pays for its hit with a 0.7 s charge and a wide-open circle after each shot
                // (at 300 it did less per second than the cannon it is meant to out-hit).
                case WeaponId.RailRifle: return new Stats { damage = 360f, cooldown = 2.2f };
                case WeaponId.MissileSwarm: return new Stats { damage = 45f, cooldown = 8f, count = 10 };
                case WeaponId.PlasmaRailgun: return new Stats { damage = 420f, cooldown = 7f };
                case WeaponId.MortarBarrage: return new Stats { damage = 80f, cooldown = 8f, count = 6 };
                case WeaponId.Autocannon: return new Stats { damage = 70f, cooldown = 0.75f, count = 3 };
                case WeaponId.ScatterCannon: return new Stats { damage = 29f, cooldown = 1.15f, count = 9 };
                // Per second at the start of its heat ramp (x0.7 -> x1.5 over two seconds on one
                // target): about 155 over a five-second hold. At 150 it out-damaged every gun.
                case WeaponId.IonBeam: return new Stats { damage = 115f, cooldown = 0.1f };
                case WeaponId.GrenadeLauncher: return new Stats { damage = 165f, cooldown = 0.6f };
                case WeaponId.ClusterBomb: return new Stats { damage = 55f, cooldown = 9f, count = 12 };
                case WeaponId.EmpBlast: return new Stats { damage = 140f, cooldown = 12f };
                case WeaponId.Hellfire: return new Stats { damage = 230f, cooldown = 9f, count = 2 };
                default: return new Stats { damage = 160f, cooldown = 8f }; // Tesla Storm, per target
            }
        }

        public static float DamageMultiplier(int level) => 1f + 0.1f * Mathf.Clamp(level, 0, MaxLevel);
        public static float CooldownMultiplier(int level) => 1f - 0.03f * Mathf.Clamp(level, 0, MaxLevel);

        public static Stats At(WeaponId id, int level)
        {
            var s = Base(id);
            s.damage *= DamageMultiplier(level);
            s.cooldown *= CooldownMultiplier(level);
            return s;
        }

        /// <summary>Damage per second for the hangar (bursts spread over their reload).</summary>
        public static float Dps(WeaponId id, int level)
        {
            var s = At(id, level);
            switch (id)
            {
                case WeaponId.Flamethrower: return s.damage * Magazines.Sustain(id, 0.1f);
                case WeaponId.IonBeam: return s.damage * 1.3f; // average of the heat ramp over a few seconds on target
                case WeaponId.Autocannon: return s.damage * s.count / (s.cooldown + 0.18f) * Magazines.Sustain(id, s.cooldown + 0.18f);
                case WeaponId.ScatterCannon: return s.damage * s.count / s.cooldown * Magazines.Sustain(id, s.cooldown);
                case WeaponId.ClusterBomb:
                case WeaponId.Hellfire: return s.damage * s.count / s.cooldown;
                case WeaponId.RailRifle: return s.damage / (s.cooldown + 0.7f);
                case WeaponId.PlasmaRailgun: return s.damage / (s.cooldown + 1.3f);
                case WeaponId.MissileSwarm:
                case WeaponId.MortarBarrage: return s.damage * s.count / s.cooldown;
                default: return s.damage / s.cooldown * Magazines.Sustain(id, s.cooldown);
            }
        }

        /// <summary>Damage of one shot or salvo, for the hangar.</summary>
        public static float Hit(WeaponId id, int level)
        {
            var s = At(id, level);
            return s.count > 0 ? s.damage * s.count : s.damage;
        }

        /// <summary>Sets a fitted weapon's damage and reload from the table.</summary>
        public static void Apply(Weapon w, WeaponId id, int level)
        {
            if (w == null) return;
            var s = At(id, level);
            w.cooldown = s.cooldown;
            switch (w)
            {
                case HeavyCannon c: c.damage = s.damage; break;
                case PulseLaser l: l.damage = s.damage; break;
                case Gatling g: g.damage = s.damage; break;
                case RocketPods r: r.damage = s.damage; break;
                case Flamethrower f: f.damagePerSecond = s.damage; break;
                case PlasmaRailgun p: p.damage = s.damage; break;
                case MissileSwarm m: m.damagePerMissile = s.damage; if (s.count > 0) m.missilesPerSalvo = s.count; break;
                case MortarBarrage b: b.damage = s.damage; if (s.count > 0) b.shells = s.count; break;
                case TeslaStorm t: t.damage = s.damage; break;
                case Autocannon ac: ac.damage = s.damage; if (s.count > 0) ac.burst = s.count; break;
                case ScatterCannon sc: sc.damage = s.damage; if (s.count > 0) sc.pellets = s.count; break;
                case IonBeam ib: ib.damagePerSecond = s.damage; ib.tick = s.cooldown; break;
                case GrenadeLauncher gl: gl.damage = s.damage; break;
                case ClusterBomb cb: cb.damage = s.damage; if (s.count > 0) cb.bomblets = s.count; break;
                case EmpBlast eb: eb.damage = s.damage; break;
                case Hellfire hf: hf.damage = s.damage; if (s.count > 0) hf.rockets = s.count; break;
            }
        }
    }

    /// <summary>Armour of each machine: the bigger the robot, the more it can take.</summary>
    public static class Balance
    {
        public static float Health(RobotType type)
        {
            switch (type)
            {
                case RobotType.Goliath: return 7000f;    // the 50 m gun walker, biggest of all
                case RobotType.Colossus: return 4600f;   // the super-heavy
                case RobotType.Titan: return 4000f;
                case RobotType.Mammoth: return 3700f;
                case RobotType.Juggernaut: return 3400f;
                case RobotType.Scarab: return 3200f;
                case RobotType.Bastion: return 3100f;
                case RobotType.Warden: return 3000f;    // plus its shield
                case RobotType.Arachne: return 2700f;
                case RobotType.Vanguard: return 2600f;
                case RobotType.Raptor: return 2300f;
                case RobotType.Lancer: return 2100f;
                case RobotType.Zephyr: return 2200f;
                case RobotType.Strider: return 1900f;
                default: return 1800f;                   // Hornet, the smallest
            }
        }

        /// <summary>Seconds a robot can't be hurt after it (re)spawns, unless it opens fire.</summary>
        public const float SpawnShield = 5f;
    }

    /// <summary>
    /// Credits earned in battle and the weapon upgrade levels they buy, saved on the
    /// device. Upgrades belong to the weapon, so a Heavy Cannon upgrade helps every
    /// robot that carries one.
    /// </summary>
    public static class Upgrades
    {
        const string CreditsKey = "wor_credits";

        public static int Credits
        {
            get => PlayerPrefs.GetInt(CreditsKey, 0);
            set { PlayerPrefs.SetInt(CreditsKey, Mathf.Max(0, value)); PlayerPrefs.Save(); }
        }

        public static int Level(WeaponId id) => Mathf.Clamp(PlayerPrefs.GetInt("wup_" + id, 0), 0, WeaponStats.MaxLevel);

        static readonly int[] costs = { 300, 600, 1000, 1500, 2200 };

        /// <summary>Price of the next level, or -1 at max level.</summary>
        public static int NextCost(WeaponId id)
        {
            int l = Level(id);
            return l >= WeaponStats.MaxLevel ? -1 : costs[l];
        }

        public static bool TryBuy(WeaponId id)
        {
            int cost = NextCost(id);
            if (cost < 0 || Credits < cost) return false;
            Credits -= cost;
            PlayerPrefs.SetInt("wup_" + id, Level(id) + 1);
            PlayerPrefs.Save();
            return true;
        }

        public const int PerKill = 150;
        public const int PerWin = 500;
        public const int PerLoss = 150;
    }
}
