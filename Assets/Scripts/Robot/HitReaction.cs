using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// How a giant machine takes a hit. The shot's momentum is tiny next to a
    /// 30-60 t robot, so nothing gets thrown around; what you see is the
    /// structure absorbing it: the upper body rocks away from the impact on its
    /// waist bearing and springs back, the hull sways a little on its legs or
    /// suspension, and a heavy hit makes a walker sag at the knees before it
    /// recovers. Bigger hits and lighter robots react more.
    /// </summary>
    public class HitReaction : MonoBehaviour
    {
        Damageable dmg;
        Rigidbody rb;
        Turret turret;
        WalkerLocomotion walker;
        float cooldown;
        bool isPlayer;
        float pilotShake, lastPilotShake = -999f;
        Vector3 pilotShakeAt;

        void Start()
        {
            dmg = GetComponent<Damageable>();
            rb = GetComponent<Rigidbody>();
            turret = GetComponent<Turret>();
            walker = GetComponent<WalkerLocomotion>();
            isPlayer = GetComponent<RobotInput>() != null;
            if (dmg != null) dmg.Damaged += OnDamaged;
            // Shells can now strike the legs (trigger capsules that don't touch physics).
            if (walker != null) LegHitboxes.Add(walker);
        }

        void OnDestroy()
        {
            if (dmg != null) dmg.Damaged -= OnDamaged;
        }

        void Update()
        {
            cooldown -= Time.deltaTime;
            if (pilotShake > 0f && Time.time - lastPilotShake >= 0.1f) FlushPilotShake();
        }

        void FlushPilotShake()
        {
            lastPilotShake = Time.time;
            FollowCamera.Shake(Mathf.Clamp(pilotShake / Mathf.Max(1f, dmg.maxHealth) * 5f, 0.03f, 0.35f), pilotShakeAt, 200f);
            pilotShake = 0f;
        }

        void OnDamaged(float amount, Vector3 point)
        {
            if (dmg == null || dmg.IsDead || amount <= 0f) return;
            // 0..1.5: a hit worth ~8% of the robot's health is a solid 1.
            float severity = Mathf.Clamp(amount / Mathf.Max(1f, dmg.maxHealth) * 12f, 0f, 1.5f);
            // The pilot feels every hit on their own machine, beams and bullets included
            // (blasts already shake the view on their own). Part of shot weight (?kick=0).
            // Gathered over 0.1 s so a flamethrower's per-frame ticks shake the same at any frame rate.
            if (isPlayer && FollowCamera.ShotWeight)
            {
                pilotShake += amount;
                pilotShakeAt = point;
                // A big single hit shakes at once; small ticks wait for the window (see Update).
                if (Time.time - lastPilotShake >= 0.1f || amount >= dmg.maxHealth * 0.02f) FlushPilotShake();
            }
            if (severity < 0.05f) return;
            // Many small hits in a row (gatling) blend into a shudder instead of stacking up.
            if (cooldown > 0f) severity *= 0.35f;
            cooldown = 0.12f;

            float massScale = rb != null ? Mathf.Sqrt(30000f / Mathf.Max(5000f, rb.mass)) : 1f;
            Vector3 centre = rb != null ? rb.worldCenterOfMass : transform.position;
            Vector3 away = centre - point;
            away.y = 0f;
            if (away.sqrMagnitude < 0.01f) away = -transform.forward;
            away.Normalize();

            // The upper body rocks away from the impact: pitch back from a frontal hit,
            // roll from a side hit, and twist a little from an off-centre one.
            if (turret != null && turret.yawPivot != null)
            {
                Vector3 local = turret.yawPivot.InverseTransformDirection(away);
                Vector3 off = turret.yawPivot.InverseTransformPoint(point);
                float k = 70f * severity * massScale;
                turret.Flinch(new Vector3(-local.z * k * 0.8f, Mathf.Clamp(off.x, -1f, 1f) * -local.z * k * 0.6f, -local.x * k));
            }

            // The hull sways: a push at the hit point, so a high hit also tips it.
            if (rb != null && (walker == null || !walker.IsKnockedDown))
            {
                float dv = 0.9f * severity * massScale;
                Vector3 at = Vector3.Lerp(centre, point, 0.6f);
                rb.AddForceAtPosition(away * dv, at, ForceMode.VelocityChange);
            }

            if (walker != null && walker.IsKnockedDown) return;

            // Only a single, very heavy hit can put a walker on the ground, and even then
            // not every time: a heavier machine needs a bigger share of its armour blown away.
            if (walker != null && rb != null)
            {
                float needed = 0.1f + 0.06f * Mathf.Clamp(rb.mass / 50000f, 0.4f, 1.3f);
                if (amount >= dmg.maxHealth * needed && Random.value < 0.4f && walker.KnockDown(away))
                    return;
            }

            if (walker != null) walker.Stagger(away, severity);
        }
    }
}
