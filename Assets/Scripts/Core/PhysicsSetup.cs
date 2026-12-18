using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// The physics settings, set once at boot so they are explicit and reviewable (the repo has
    /// no DynamicsManager asset: the cloud build would otherwise use whatever Unity's defaults
    /// are). The step rate (50 Hz) is set by MatchManager.
    /// ?phys=old: leave Unity's defaults and the old robot rigidbody setup (for A/B testing).
    /// </summary>
    public static class PhysicsSetup
    {
        static int legacy = -1;

        /// <summary>?phys=old: the old physics setup (robot collision modes and depenetration too).</summary>
        public static bool Legacy
        {
            get
            {
                if (legacy < 0) legacy = PerfStats.Param("phys") == "old" ? 1 : 0;
                return legacy == 1;
            }
        }

        /// <summary>How fast a robot may be pushed out of something it overlaps (m/s). Unity's
        /// default, 10 m/s, flings a 50 t machine after a spawn, a climb-out or a torn-off part.</summary>
        public const float RobotDepenetration = 3f;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Init()
        {
            if (Legacy) return;
            // Solver: Unity's defaults, written down. Robots rest on raycast springs, not on
            // contacts, so they don't need more; measure before lowering.
            Physics.defaultSolverIterations = 6;
            Physics.defaultSolverVelocityIterations = 1;
            // Everything else (debris, parts, missiles) keeps the default push-out speed.
            Physics.defaultMaxDepenetrationVelocity = 10f;
            // No handler keeps a Collision after its callback returns (Unstuck, Damageable,
            // Missile), so Unity may reuse one object instead of allocating one per contact
            // per step: less garbage with every robot touching something.
            Physics.reuseCollisionCallbacks = true;
            // Shells and missiles fly through the invisible edge/cliff walls (as CliffGuard sets),
            // and missiles of one salvo never blow each other up.
            Physics.IgnoreLayerCollision(Shell.ShotLayer, 2, true);
            Physics.IgnoreLayerCollision(Shell.ShotLayer, Shell.ShotLayer, true);
        }

        /// <summary>Rigidbody setup shared by every robot (RobotFactory.NewRoot).</summary>
        public static void SetupRobot(Rigidbody rb, bool fast)
        {
            if (Legacy)
            {
                rb.collisionDetectionMode = fast ? CollisionDetectionMode.ContinuousDynamic : CollisionDetectionMode.Continuous;
                return;
            }
            // Speculative CCD: cheap, works against moving bodies too, and is the only continuous
            // mode a kinematic body supports (climb-outs and frozen wrecks switch robots to
            // kinematic, which used to log a warning with Continuous/ContinuousDynamic). Even the
            // Hornet's 74 m/s boost is 1.5 m a step against hull boxes several metres across.
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousSpeculative;
            rb.maxDepenetrationVelocity = RobotDepenetration;
        }
    }
}
