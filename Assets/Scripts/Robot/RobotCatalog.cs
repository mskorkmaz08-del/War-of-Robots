using System.Collections.Generic;

namespace RobotArena
{
    /// <summary>Everything the hangar screen shows about each robot.</summary>
    public class RobotInfo
    {
        public RobotType type;
        public string name;
        public string role;
        public string description;
        public string primary;
        public string special;
        public string mobility;
        // 0..1 for the stat bars.
        public float armour;
        public float speed;
        public float firepower;
        public float range;
        public float previewDistance = 40f;
        public float previewHeight = 9f;
        // Follow camera framing in a fight.
        public float camDistance = 24f;
        public float camHeight = 0f;
        public float camPivot = 2.5f;
        // How the AI drives this robot when it is an enemy.
        public float aiPreferredRange = 50f;
        public float aiFireRange = 150f;
        public float aiSpecialRange = 160f;
        public float aiAggression = 0.6f;
        public bool aiBoostCharge;
    }

    public static class RobotCatalog
    {
        public static readonly List<RobotInfo> All = new List<RobotInfo>
        {
            new RobotInfo
            {
                type = RobotType.Titan,
                name = "TITAN",
                role = "HEAVY WALKER",
                description = "A 21-metre walking fortress. Slow, huge, and the toughest machine on the field.",
                primary = "Twin heavy cannons",
                special = "12-missile homing swarm",
                mobility = "Thruster charge (sprint)",
                armour = 0.95f, speed = 0.35f, firepower = 0.85f, range = 0.7f,
                previewDistance = 42f, previewHeight = 9f,
                camDistance = 34f, camHeight = -2f, camPivot = 3f,
                aiPreferredRange = 70f, aiFireRange = 190f, aiSpecialRange = 160f, aiAggression = 0.5f
            },
            new RobotInfo
            {
                type = RobotType.Raptor,
                name = "RAPTOR",
                role = "ASSAULT TANK",
                description = "A gunner torso on an armoured six-wheel base. Fast, brutal up close.",
                primary = "Rapid pulse lasers",
                special = "Plasma railgun",
                mobility = "ULTRA THRUST rockets",
                armour = 0.7f, speed = 0.9f, firepower = 0.7f, range = 0.85f,
                previewDistance = 32f, previewHeight = 5f,
                camDistance = 27f, camHeight = -1f, camPivot = 3.2f,
                aiPreferredRange = 45f, aiFireRange = 150f, aiSpecialRange = 180f, aiAggression = 0.7f, aiBoostCharge = true
            },
            new RobotInfo
            {
                type = RobotType.Arachne,
                name = "ARACHNE",
                role = "SPIDER WALKER",
                description = "Four long legs and a spinning gun nest. Steady aim, rains shells from above.",
                primary = "Twin gatling guns",
                special = "6-shell mortar barrage",
                mobility = "Jump jets",
                armour = 0.75f, speed = 0.5f, firepower = 0.8f, range = 0.8f,
                previewDistance = 40f, previewHeight = 7f,
                camDistance = 30f, camHeight = -1f, camPivot = 3f,
                aiPreferredRange = 60f, aiFireRange = 170f, aiSpecialRange = 150f, aiAggression = 0.55f
            },
            new RobotInfo
            {
                type = RobotType.Hornet,
                name = "HORNET",
                role = "LIGHT RAIDER",
                description = "A light scout torso on a four-wheel racer. The fastest thing in the arena.",
                primary = "Rapid rocket pods",
                special = "Tesla storm (chains 3 targets)",
                mobility = "Afterburner boost",
                armour = 0.45f, speed = 1f, firepower = 0.65f, range = 0.6f,
                previewDistance = 28f, previewHeight = 4f,
                camDistance = 24f, camHeight = -0.5f, camPivot = 2.8f,
                aiPreferredRange = 40f, aiFireRange = 130f, aiSpecialRange = 120f, aiAggression = 0.8f, aiBoostCharge = true
            },
            new RobotInfo
            {
                type = RobotType.Juggernaut,
                name = "JUGGERNAUT",
                role = "SIEGE CRAWLER",
                description = "A huge torso on eight wheels, with a ram plate and flamethrowers. Gets close and burns everything.",
                primary = "Twin flamethrowers",
                special = "8-missile box launcher",
                mobility = "Ram boost",
                armour = 1f, speed = 0.4f, firepower = 0.95f, range = 0.35f,
                previewDistance = 38f, previewHeight = 6f,
                camDistance = 32f, camHeight = -1f, camPivot = 3.6f,
                aiPreferredRange = 22f, aiFireRange = 45f, aiSpecialRange = 170f, aiAggression = 0.9f, aiBoostCharge = true
            },
            new RobotInfo
            {
                type = RobotType.Lancer,
                name = "LANCER",
                role = "SNIPER WALKER",
                description = "A tall, quick walker on long armoured legs. Hits hard from very far away.",
                primary = "Charged rail rifle",
                special = "8-missile box",
                mobility = "Jump jets",
                armour = 0.55f, speed = 0.7f, firepower = 0.75f, range = 1f,
                previewDistance = 34f, previewHeight = 7f,
                camDistance = 27f, camHeight = -1f, camPivot = 3f,
                aiPreferredRange = 110f, aiFireRange = 260f, aiSpecialRange = 160f, aiAggression = 0.45f
            },
            new RobotInfo
            {
                type = RobotType.Bastion,
                name = "BASTION",
                role = "ARTILLERY TANK",
                description = "A six-wheeled gun platform behind a dozer shield. Cannons up front, mortars on the back.",
                primary = "Long-barrel cannon",
                special = "6-shell mortar barrage",
                mobility = "Engine boost",
                armour = 0.85f, speed = 0.5f, firepower = 0.9f, range = 0.9f,
                previewDistance = 36f, previewHeight = 5f,
                camDistance = 30f, camHeight = -1f, camPivot = 3.4f,
                aiPreferredRange = 90f, aiFireRange = 220f, aiSpecialRange = 170f, aiAggression = 0.5f
            },
            new RobotInfo
            {
                type = RobotType.Vanguard,
                name = "VANGUARD",
                role = "MEDIUM WALKER",
                description = "A knight-like all-rounder with a forearm shield and strong jump jets.",
                primary = "Pulse lasers",
                special = "Missile swarm",
                mobility = "Power jump jets",
                armour = 0.7f, speed = 0.6f, firepower = 0.7f, range = 0.75f,
                previewDistance = 36f, previewHeight = 8f,
                camDistance = 29f, camHeight = -1.5f, camPivot = 3f,
                aiPreferredRange = 55f, aiFireRange = 170f, aiSpecialRange = 160f, aiAggression = 0.65f
            },
            new RobotInfo
            {
                type = RobotType.Mammoth,
                name = "MAMMOTH",
                role = "HEAVY QUAD WALKER",
                description = "A four-legged siege beast. The toughest robot in the arena, slow but unstoppable.",
                primary = "Twin gatling guns",
                special = "Plasma railgun",
                mobility = "Thruster charge (sprint)",
                armour = 1f, speed = 0.25f, firepower = 0.9f, range = 0.8f,
                previewDistance = 44f, previewHeight = 9f,
                camDistance = 35f, camHeight = -2f, camPivot = 3.2f,
                aiPreferredRange = 65f, aiFireRange = 180f, aiSpecialRange = 190f, aiAggression = 0.55f
            },
            new RobotInfo
            {
                type = RobotType.Strider,
                name = "STRIDER",
                role = "SCOUT WALKER",
                description = "A light bird-legged hunter with a spinning radar. Sprints across the field and harasses from the flanks.",
                primary = "Twin gatling guns",
                special = "Missile swarm",
                mobility = "Long jump jets",
                armour = 0.45f, speed = 0.85f, firepower = 0.6f, range = 0.65f,
                previewDistance = 30f, previewHeight = 6f,
                camDistance = 24f, camHeight = -1f, camPivot = 2.8f,
                aiPreferredRange = 45f, aiFireRange = 140f, aiSpecialRange = 150f, aiAggression = 0.75f
            },
            new RobotInfo
            {
                type = RobotType.Colossus,
                name = "COLOSSUS",
                role = "SUPER-HEAVY WALKER",
                description = "The largest machine in the arena. Twin reactor turbines power heavy cannons and a plasma railgun.",
                primary = "Twin heavy cannons",
                special = "Plasma railgun",
                mobility = "Thruster charge (sprint)",
                armour = 1f, speed = 0.2f, firepower = 1f, range = 0.8f,
                previewDistance = 48f, previewHeight = 10f,
                camDistance = 38f, camHeight = -2f, camPivot = 3.4f,
                aiPreferredRange = 70f, aiFireRange = 200f, aiSpecialRange = 190f, aiAggression = 0.5f
            },
            new RobotInfo
            {
                type = RobotType.Scarab,
                name = "SCARAB",
                role = "SIX-LEG ARTILLERY",
                description = "A six-legged armoured crawler with a turret on top. Rock steady, it shells targets from behind cover.",
                primary = "Twin pulse lasers",
                special = "Mortar barrage",
                mobility = "Thruster charge (sprint)",
                armour = 0.85f, speed = 0.4f, firepower = 0.8f, range = 0.9f,
                previewDistance = 42f, previewHeight = 7f,
                camDistance = 32f, camHeight = -1f, camPivot = 3f,
                aiPreferredRange = 90f, aiFireRange = 210f, aiSpecialRange = 170f, aiAggression = 0.45f
            },
            new RobotInfo
            {
                type = RobotType.Warden,
                name = "WARDEN",
                role = "SHIELD WALKER",
                description = "A heavy walker that carries a slab shield on its left arm. It walks into fire and holds the line for its team.",
                primary = "Heavy autocannon",
                special = "12-missile homing swarm",
                mobility = "Thruster charge (sprint)",
                armour = 0.9f, speed = 0.3f, firepower = 0.6f, range = 0.65f,
                previewDistance = 42f, previewHeight = 9f,
                camDistance = 34f, camHeight = -2f, camPivot = 3f,
                aiPreferredRange = 55f, aiFireRange = 180f, aiSpecialRange = 160f, aiAggression = 0.7f
            },
            new RobotInfo
            {
                type = RobotType.Goliath,
                name = "GOLIATH",
                role = "50 M GUN WALKER",
                description = "A 50-metre walking gun platform on bird legs. Twin gun pods at its sides and missile boxes on its back. Slow, huge and very hard to stop.",
                primary = "Twin heavy cannons",
                special = "Missile swarm",
                mobility = "Long strides",
                armour = 1f, speed = 0.3f, firepower = 1f, range = 0.9f,
                previewDistance = 52f, previewHeight = 9f,
                camDistance = 78f, camHeight = -4f, camPivot = 9f,
                aiPreferredRange = 110f, aiFireRange = 260f, aiSpecialRange = 220f, aiAggression = 0.5f
            },
            new RobotInfo
            {
                type = RobotType.Zephyr,
                name = "ZEPHYR",
                role = "HOVER GUNSHIP",
                description = "Rides two metres up on four lift fans. It slides through turns and can climb high to shoot over cover.",
                primary = "Twin gatlings",
                special = "Tesla storm",
                mobility = "SKYLIFT climb",
                armour = 0.45f, speed = 0.8f, firepower = 0.65f, range = 0.6f,
                previewDistance = 34f, previewHeight = 5f,
                camDistance = 28f, camHeight = -1f, camPivot = 2.5f,
                aiPreferredRange = 60f, aiFireRange = 170f, aiSpecialRange = 140f, aiAggression = 0.65f
            },
        };

        public static RobotInfo Get(RobotType type)
        {
            foreach (var r in All) if (r.type == type) return r;
            return All[0];
        }
    }
}
