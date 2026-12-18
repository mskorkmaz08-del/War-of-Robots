using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Skill-based gunnery: how accurate each gun is, how its aim opens up while the robot
    /// moves, swings its guns or keeps firing and settles again when it holds still, and how
    /// armour takes a hit (front plates shrug, the back is thin, glancing shots bounce).
    /// Used the same way by the player and by the AI pilots.
    /// </summary>
    public static class Gunnery
    {
        /// <summary>How a gun's aim behaves. Angles are the radius of the aiming circle in degrees.</summary>
        public struct Spec
        {
            public float aimed;     // circle when fully aimed and still
            public float max;       // widest the circle gets
            public float aimTime;   // seconds to settle (about 95% of the way)
            public float move;      // degrees added per m/s of robot speed
            public float swing;     // degrees added per degree/second the guns swing
            public float shot;      // degrees added by each shot
            public float speed;     // shell speed m/s (0 = beam or instant hit)
            public bool gravity;    // shells drop: the guns elevate to reach the range
            public float splash;    // share of the shell's damage that goes into its blast
            public bool None => aimed <= 0f;
        }

        public static Spec For(Weapon w)
        {
            bool special = w.slot == Weapon.Slot.Special;
            switch (w)
            {
                case HeavyCannon _: return new Spec { aimed = 0.3f, max = 7f, aimTime = 2.1f, move = 0.32f, swing = 0.05f, shot = 4.5f, speed = 300f, gravity = true, splash = 0.3f };
                case Autocannon _: return new Spec { aimed = 0.45f, max = 6f, aimTime = 1.4f, move = 0.22f, swing = 0.04f, shot = 0.55f, speed = 230f, gravity = true, splash = 0.3f };
                case GrenadeLauncher _: return new Spec { aimed = 0.8f, max = 7f, aimTime = 1.6f, move = 0.25f, swing = 0.05f, shot = 2.2f, speed = 80f, gravity = true, splash = 0.6f };
                case RocketPods _: return new Spec { aimed = 0.9f, max = 7f, aimTime = 1.2f, move = 0.18f, swing = 0.04f, shot = 0.6f, speed = 95f };
                case PulseLaser _: return new Spec { aimed = 0.35f, max = 5f, aimTime = 1.3f, move = 0.2f, swing = 0.035f, shot = 0.15f };
                case Gatling _: return new Spec { aimed = 0.55f, max = 5f, aimTime = 1.1f, move = 0.15f, swing = 0.03f, shot = 0.09f };
                case ScatterCannon _: return new Spec { aimed = 0.7f, max = 6f, aimTime = 1.2f, move = 0.2f, swing = 0.04f, shot = 2.5f };
                case IonBeam _: return new Spec { aimed = 0.3f, max = 4f, aimTime = 1.3f, move = 0.18f, swing = 0.035f, shot = 0.03f };
                case PlasmaRailgun _:
                    return special
                        ? new Spec { aimed = 0.25f, max = 8f, aimTime = 2f, move = 0.35f, swing = 0.06f, shot = 6f }
                        : new Spec { aimed = 0.12f, max = 8f, aimTime = 2.6f, move = 0.45f, swing = 0.07f, shot = 6f };
                default: return new Spec(); // flame, missiles, artillery, tesla, EMP: their own rules
            }
        }

        // =====================================================================
        // Shot scatter
        // =====================================================================

        /// <summary>
        /// Turns a direction by a random amount inside the aiming circle. Like real guns the
        /// shots bunch toward the middle: most land in the inner half, a few reach the edge.
        /// </summary>
        public static Vector3 Scatter(Vector3 dir, float radiusDegrees)
        {
            if (radiusDegrees <= 0f) return dir;
            // A truncated normal: draws past the edge are drawn again (clamping them would
            // pile about 5% of all shots exactly on the rim of the circle).
            float g = Mathf.Abs(Gauss());
            for (int i = 0; i < 4 && g > 2f; i++) g = Mathf.Abs(Gauss());
            float r = radiusDegrees * Mathf.Min(1f, g * 0.5f);
            float a = Random.value * Mathf.PI * 2f;
            Vector3 side = Vector3.Cross(dir, Vector3.up);
            if (side.sqrMagnitude < 0.001f) side = Vector3.right;
            side.Normalize();
            Vector3 up = Vector3.Cross(side, dir).normalized;
            Vector3 axis = side * Mathf.Sin(a) + up * Mathf.Cos(a);
            return (Quaternion.AngleAxis(r, axis) * dir).normalized;
        }

        static float Gauss()
        {
            float u1 = 1f - Random.value, u2 = Random.value;
            return Mathf.Sqrt(-2f * Mathf.Log(Mathf.Max(1e-6f, u1))) * Mathf.Cos(2f * Mathf.PI * u2);
        }

        // =====================================================================
        // Ray casts for shots
        // =====================================================================

        static readonly RaycastHit[] Hits = new RaycastHit[24];
        /// <summary>Shots skip the Ignore Raycast layer (invisible cliff and edge guards) and other shots.</summary>
        public const int ShotMask = ~((1 << 2) | (1 << Shell.ShotLayer));

        /// <summary>Nearest thing a shot meets along a line, skipping its own robot.</summary>
        public static bool Cast(Vector3 from, Vector3 dir, float distance, Rigidbody ignore, out RaycastHit best)
        {
            best = default;
            // Triggers are tested so shots can strike walkers' legs (trigger capsules on their
            // own layer, see LegHitboxes); any other trigger is looked through as before.
            int n = Physics.RaycastNonAlloc(from, dir, Hits, distance, ShotMask, QueryTriggerInteraction.Collide);
            float bestDist = float.MaxValue;
            bool found = false;
            for (int i = 0; i < n; i++)
            {
                var h = Hits[i];
                if (ignore != null && h.rigidbody == ignore) continue;
                if (h.collider.isTrigger && h.collider.gameObject.layer != LegHitboxes.Layer) continue;
                if (h.distance < bestDist) { bestDist = h.distance; best = h; found = true; }
            }
            return found;
        }

        /// <summary>
        /// Where a shot leaving <paramref name="from"/> along <paramref name="dir"/> lands: a
        /// straight line for beams and rockets, a falling arc for shells.
        /// </summary>
        public static bool Predict(Vector3 from, Vector3 dir, float speed, bool gravity, float maxRange, Rigidbody ignore, out RaycastHit hit)
        {
            if (speed <= 0f || !gravity) return Cast(from, dir, maxRange, ignore, out hit);
            Vector3 p = from, v = dir * speed;
            float travelled = 0f;
            const float dt = 0.06f;
            for (int i = 0; i < 120 && travelled < maxRange * 1.2f; i++)
            {
                Vector3 nv = v + Physics.gravity * dt;
                Vector3 step = (v + nv) * 0.5f * dt;
                float len = step.magnitude;
                if (Cast(p, step / Mathf.Max(0.0001f, len), len, ignore, out hit)) return true;
                p += step;
                v = nv;
                travelled += len;
                if (p.y < -60f) break;
            }
            hit = default;
            hit.point = p;
            return false;
        }

        // =====================================================================
        // Armour
        // =====================================================================

        public enum Face { None, Front, Side, Rear, Top, Bottom, Part, Leg }
        public enum Kind { Kinetic, Energy }

        public struct Result
        {
            public Face face;
            public float mult;
            public bool ricochet;
            public float angle;     // degrees from square-on
        }

        /// <summary>Share of the damage a hit on a walker's thigh or shin does.</summary>
        public const float LegMult = 0.6f;

        /// <summary>Glancing hits steeper than this bounce off.</summary>
        public const float RicochetAngle = 70f;

        /// <summary>
        /// How a hit on a robot counts. The hull's armour boxes face the way the hull does:
        /// the front plates are thick, the sides normal, the back and roof thin. A shell
        /// that strikes a plate at a shallow angle has more armour to get through, and past
        /// 70 degrees it glances off. Beams just burn: no angle, no bounce.
        /// </summary>
        public static Result Evaluate(Damageable d, Collider col, Vector3 normal, Vector3 dir, Kind kind)
        {
            var r = new Result { face = Face.Part, mult = 1f };
            if (d == null) return r;
            r.angle = Vector3.Angle(-dir, normal);
            if (col != null && col.gameObject.layer == LegHitboxes.Layer)
            {
                // Thigh or shin: heavy structure, not the hull. It takes a reduced share and,
                // being round, never deflects a shell.
                r.face = Face.Leg;
                r.mult = LegMult;
                return r;
            }
            if (col == null || col.transform != d.transform)
            {
                // A shield or another separate part: it takes the hit as it is.
                return r;
            }
            // A walker's upper body turns on its hips: shots on the torso box count against the
            // way the torso faces (its chest is its front even while it walks backwards).
            Transform frame = d.transform;
            if (col == d.TorsoBox && d.Turret != null && d.Turret.yawPivot != null) frame = d.Turret.yawPivot;
            Vector3 n = frame.InverseTransformDirection(normal);
            if (n.z > 0.6f) { r.face = Face.Front; r.mult = 0.75f; }
            else if (n.z < -0.6f) { r.face = Face.Rear; r.mult = 1.5f; }
            else if (n.y > 0.6f) { r.face = Face.Top; r.mult = 1.35f; }
            else if (n.y < -0.6f) { r.face = Face.Bottom; r.mult = 1.2f; }
            else { r.face = Face.Side; r.mult = 1f; }
            if (kind == Kind.Kinetic)
            {
                if (r.angle > RicochetAngle) { r.ricochet = true; r.mult = 0f; return r; }
                r.mult *= Mathf.Lerp(1f, 0.7f, Mathf.InverseLerp(25f, RicochetAngle, r.angle));
            }
            return r;
        }

        /// <summary>A direct hit: armour decides the damage, the player gets told how it went.</summary>
        public static Result Hit(Damageable owner, Damageable target, RaycastHit hit, Vector3 dir, float damage, Kind kind, bool big)
        {
            var r = Evaluate(target, hit.collider, hit.normal, dir, kind);
            if (target == null || target.IsDead) return r;
            if (owner != null && target.team == owner.team && target != owner) return r;
            float dealt = damage * r.mult;
            // Report what really came off (after spawn shield, fortress, shields, overdrive).
            // An online client doesn't apply damage (the host does): it shows its estimate.
            float applied = dealt > 0f ? target.TakeDamage(dealt, hit.point, owner) : 0f;
            if (Damageable.NetClient) applied = dealt;
            Report(owner, target, applied, r, big);
            return r;
        }

        /// <summary>The player's hits, for the hit marker and armour readout (target, damage, result, big shot).</summary>
        public static event System.Action<Damageable, float, Result, bool> PlayerHit;

        static Damageable playerCache;
        static bool playerCacheIs;

        public static void Report(Damageable owner, Damageable target, float damage, Result r, bool big)
        {
            if (owner == null || PlayerHit == null) return;
            if (owner != playerCache)
            {
                playerCache = owner;
                playerCacheIs = owner.GetComponent<RobotInput>() != null;
            }
            if (playerCacheIs) PlayerHit(target, damage, r, big);
        }

        public static string FaceName(Face f)
        {
            switch (f)
            {
                case Face.Front: return "FRONT ARMOUR";
                case Face.Side: return "SIDE ARMOUR";
                case Face.Rear: return "REAR ARMOUR";
                case Face.Top: return "ROOF ARMOUR";
                case Face.Bottom: return "BELLY ARMOUR";
                case Face.Leg: return "LEG";
                default: return "HIT";
            }
        }
    }
}
