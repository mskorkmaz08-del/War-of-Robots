using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Swings the upper body (yaw) and gun arms (pitch) toward the aim point at their own
    /// speed. The player aims by hand: the aim point is whatever sits under the crosshair,
    /// the guns elevate for the range when their shells drop, and nothing leads or locks on
    /// for you. AI pilots aim at their chosen enemy like a person would: they lead it as best
    /// they can and their aim wanders and settles while they hold it.
    /// </summary>
    public class Turret : MonoBehaviour, IDisableOnDeath
    {
        public Transform yawPivot;
        public Transform pitchPivot;
        public float yawSpeed = 60f;
        public float pitchSpeed = 35f;
        public float maxYaw = 100f;
        public float minPitch = -25f;
        public float maxPitch = 30f;

        [Header("Targeting")]
        public float range = 260f;
        [Tooltip("Half-angle in front of the hull where targets are picked up.")]
        public float acquireCone = 80f;
        [Tooltip("Speed of the main gun's projectile, used to elevate for range (and by AI to lead). 0 = instant.")]
        public float projectileSpeed;
        public bool compensateGravity;
        [Tooltip("Player robots aim where this camera looks.")]
        public FollowCamera aimCamera;
        public float crosshairLockAngle = 13f;

        /// <summary>Online: aim comes from the network instead of targeting here.</summary>
        public bool netControlled;
        public Vector3 netAim;

        /// <summary>
        /// Player: the enemy under the crosshair (homing specials lock onto it, the HUD reads
        /// it out). AI: the enemy it is shooting at.
        /// </summary>
        public Damageable Target { get; private set; }
        /// <summary>AI robots: the enemy the pilot chose. The turret tracks it whichever way the hull faces.</summary>
        public Damageable preferred;
        /// <summary>The point being aimed at (under the crosshair, or the AI's chosen spot).</summary>
        public Vector3 AimPoint { get; private set; }
        /// <summary>Where the guns point to reach the aim point (above it when shells drop).</summary>
        public Vector3 GunAimPoint { get; private set; }

        /// <summary>Where the guns pivot.</summary>
        public Vector3 GunOrigin => pitchPivot != null ? pitchPivot.position : yawPivot != null ? yawPivot.position : transform.position;
        /// <summary>The way the guns actually point right now (they lag behind the crosshair).</summary>
        public Vector3 GunForward => pitchPivot != null ? pitchPivot.forward : yawPivot != null ? yawPivot.forward : transform.forward;
        /// <summary>The range the guns are set to: shots from the arms converge there.</summary>
        public float GunRange { get; private set; } = 150f;

        Damageable self;
        float retargetTimer;
        float keepLockUntil;
        float yaw;
        float pitch;
        float lastHullYaw;
        bool hasHullYaw;

        // AI aim: how well this pilot leads, and an error that wanders and settles.
        float leadSkill = 0.85f;
        float aimError = 1.6f;
        Damageable errorFor;
        Vector3 noiseSeed;

        void Awake()
        {
            self = GetComponent<Damageable>();
            leadSkill = Random.Range(0.55f, 1.05f);
            noiseSeed = new Vector3(Random.value, Random.value, Random.value) * 100f;
        }

        void Update()
        {
            retargetTimer -= Time.deltaTime;
            Vector3 origin = GunOrigin;
            if (netControlled)
            {
                Target = null;
                retargetTimer = 1f;
                AimPoint = netAim;
            }
            else if (aimCamera != null)
            {
                AimByHand();
            }
            else
            {
                if (preferred != null && !preferred.IsDead) Target = preferred;
                else if (retargetTimer <= 0f || Target == null || Target.IsDead)
                {
                    retargetTimer = 0.3f;
                    Target = FindTarget();
                }
                if (Target != null) AimPoint = PilotAim(Target, origin);
                else
                {
                    Vector3 flatForward = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
                    AimPoint = origin + flatForward * 120f;
                }
            }

            // Shells that drop need the guns raised for the range.
            GunAimPoint = AimPoint;
            float dist = Vector3.Distance(origin, AimPoint);
            if (compensateGravity && projectileSpeed > 0f && dist > 5f)
            {
                Vector3 launch = GrenadeLauncher.Ballistic(origin, AimPoint, projectileSpeed);
                GunAimPoint = origin + launch.normalized * dist;
            }
            GunRange = Mathf.Clamp(dist, 20f, 1200f);

            if (yawPivot != null)
            {
                // The upper body holds its aim in the world while the hull turns under it (a
                // walker's hips swing round to face the way it walks), then tracks at its own speed.
                Vector3 hullFwd = transform.forward;
                float hullYaw = Mathf.Atan2(hullFwd.x, hullFwd.z) * Mathf.Rad2Deg;
                if (hasHullYaw) yaw = Mathf.Clamp(Mathf.DeltaAngle(0f, yaw - Mathf.DeltaAngle(lastHullYaw, hullYaw)), -maxYaw, maxYaw);
                lastHullYaw = hullYaw; hasHullYaw = true;
                Vector3 local = transform.InverseTransformDirection(GunAimPoint - yawPivot.position);
                float wantedYaw = Mathf.Clamp(Mathf.Atan2(local.x, local.z) * Mathf.Rad2Deg, -maxYaw, maxYaw);
                yaw = Mathf.MoveTowardsAngle(yaw, wantedYaw, yawSpeed * Time.deltaTime);
                // Hit flinch: a damped spring that rocks the upper body and settles back.
                flinchVel += (-flinch * 90f - flinchVel * 9f) * Time.deltaTime;
                flinch += flinchVel * Time.deltaTime;
                yawPivot.localRotation = Quaternion.Euler(flinch.x, yaw + flinch.y, flinch.z);
            }

            if (pitchPivot != null)
            {
                Transform space = yawPivot != null ? yawPivot : transform;
                Vector3 local = space.InverseTransformDirection(GunAimPoint - pitchPivot.position);
                float wantedPitch = -Mathf.Atan2(local.y, new Vector2(local.x, local.z).magnitude) * Mathf.Rad2Deg;
                wantedPitch = Mathf.Clamp(wantedPitch, -maxPitch, -minPitch);
                pitch = Mathf.MoveTowardsAngle(pitch, wantedPitch, pitchSpeed * Time.deltaTime);
                pitchPivot.localRotation = Quaternion.Euler(pitch, 0f, 0f);
            }
        }

        Vector3 flinch, flinchVel;

        /// <summary>Kicks the upper body (degrees per second of pitch, yaw, roll); it rocks and settles back.</summary>
        public void Flinch(Vector3 kick)
        {
            flinchVel += kick;
        }

        /// <summary>Angle in degrees between where the guns point and where they need to point.</summary>
        public float AimError(Transform muzzle)
        {
            return Vector3.Angle(GunForward, GunAimPoint - GunOrigin);
        }

        /// <summary>
        /// The player: aim at whatever is under the crosshair, near or far. The enemy under it
        /// (or right beside it, legs included) becomes the target for homing specials and the
        /// HUD readout. Nothing pulls the view or the guns onto anyone.
        /// </summary>
        void AimByHand()
        {
            Ray ray = aimCamera.AimRay;
            Damageable under = null;
            // The camera sits a robot-length behind: a lamp post, tree or crate between it and the
            // robot must not become the aim point (the guns would swing round backwards). Look
            // past small things that are nearer than the robot; walls, buildings and robots
            // there still count.
            Rigidbody ownBody = self != null ? self.Body : null;
            float near = self != null ? Mathf.Max(0f, Vector3.Dot(self.Center - ray.origin, ray.direction) - 4f) : 0f;
            Vector3 from = ray.origin;
            float left = 1500f;
            bool found = Gunnery.Cast(from, ray.direction, left, ownBody, out RaycastHit hit);
            for (int i = 0; i < 3 && found; i++)
            {
                float along = Vector3.Dot(hit.point - ray.origin, ray.direction);
                if (along >= near || !SmallProp(hit.collider)) break;
                float step = hit.distance + 0.05f;
                from += ray.direction * step;
                left -= step;
                found = Gunnery.Cast(from, ray.direction, left, ownBody, out hit);
            }
            if (found)
            {
                AimPoint = hit.point;
                under = hit.collider.GetComponentInParent<Damageable>();
                if (under != null && (under.IsDead || under == self || (self != null && under.team == self.team))) under = null;
            }
            else AimPoint = ray.origin + ray.direction * 1500f;

            if (under == null)
            {
                // The crosshair over a walker's legs (which have no armour box) still counts.
                float best = 0f;
                float maxDist = Vector3.Distance(ray.origin, AimPoint) + 10f;
                foreach (var d in Damageable.All)
                {
                    if (d == null || d == self || d.IsDead || (self != null && d.team == self.team)) continue;
                    Vector3 to = d.Center - ray.origin;
                    float dist = to.magnitude;
                    if (dist > maxDist || dist > 1500f) continue;
                    float off = Vector3.Angle(ray.direction, to) - Mathf.Atan2(d.size * 2.2f, dist) * Mathf.Rad2Deg;
                    if (off < best) { best = off; under = d; }
                }
            }
            if (under != null)
            {
                Target = under;
                keepLockUntil = Time.time + 0.35f;
            }
            else if (Target != null && (Target.IsDead || Time.time > keepLockUntil)) Target = null;
        }

        /// <summary>Something small enough to look past when it is between the camera and the robot.</summary>
        static bool SmallProp(Collider c)
        {
            if (c == null || c.GetComponentInParent<Damageable>() != null) return false;
            // By footprint, whatever the height: tall trees and lamp posts are thin.
            Vector3 e = c.bounds.extents;
            return Mathf.Max(e.x, e.z) < 4f;
        }

        /// <summary>
        /// Where an AI pilot aims: the enemy's centre, led by its own guess of the shell's
        /// flight time, plus an error that wanders and shrinks while it holds the same enemy
        /// (and grows while it walks).
        /// </summary>
        static readonly bool AiRangeError = PerfStats.Param("aierr") != "0";

        Vector3 PilotAim(Damageable t, Vector3 origin)
        {
            if (t != errorFor) { errorFor = t; aimError = 1.6f; }
            float mySpeed = self != null && self.Body != null ? Compat.GetVelocity(self.Body).magnitude : 0f;
            float settle = 0.3f + mySpeed * 0.05f;
            aimError = Mathf.MoveTowards(aimError, settle, Time.deltaTime * 0.55f);
            Vector3 aim = t.Center;
            if (projectileSpeed > 0f)
            {
                float time = Vector3.Distance(origin, aim) / projectileSpeed;
                Vector3 v = t.Body != null ? Compat.GetVelocity(t.Body) : Vector3.zero;
                aim += v * time * leadSkill;
            }
            float tt = Time.time * 0.45f;
            Vector3 wander = new Vector3(
                Mathf.PerlinNoise(noiseSeed.x, tt) - 0.5f,
                (Mathf.PerlinNoise(noiseSeed.y, tt) - 0.5f) * 0.7f,
                Mathf.PerlinNoise(noiseSeed.z, tt) - 0.5f) * 2f;
            // Error grows with range (x1 inside 80 m, x2.2 at 350 m+), so long shots reward the player's own aim. "?aierr=0" = flat.
            float rangeErr = AiRangeError ? Mathf.Lerp(1f, 2.2f, Mathf.InverseLerp(80f, 350f, Vector3.Distance(origin, t.Center))) : 1f;
            return aim + wander * t.size * 3f * aimError * 0.6f * rangeErr;
        }

        Damageable FindTarget()
        {
            Damageable best = null;
            float bestScore = float.MaxValue;
            Vector3 pos = transform.position;
            Vector3 fwd = Vector3.ProjectOnPlane(transform.forward, Vector3.up);
            foreach (var d in Damageable.All)
            {
                if (d == null || d == self || d.IsDead) continue;
                if (self != null && d.team == self.team) continue;
                Vector3 to = d.Center - pos;
                float dist = to.magnitude;
                if (dist > range) continue;
                float angle = Vector3.Angle(fwd, Vector3.ProjectOnPlane(to, Vector3.up));
                if (angle > acquireCone) continue;
                float score = dist + angle * 1.5f;
                if (score < bestScore)
                {
                    bestScore = score;
                    best = d;
                }
            }
            return best;
        }
    }
}
