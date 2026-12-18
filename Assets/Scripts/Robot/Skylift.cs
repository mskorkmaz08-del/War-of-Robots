using UnityEngine;

namespace RobotArena
{
    // ======================================================================
    // ZEPHYR: the lift fans go to full power and it climbs high above the
    // fight, guns steady, to fire over cover. When the power ends it glides
    // back down to its ride height.
    // ======================================================================
    public class Skylift : Superpower
    {
        HoverLocomotion hover;
        const float Height = 20f;

        protected override void Awake()
        {
            base.Awake();
            title = "SKYLIFT"; button = "SKYLIFT"; cooldown = 16f; duration = 6f;
            hover = GetComponent<HoverLocomotion>();
        }

        protected override bool CanStart() => hover != null && hover.IsGrounded;

        protected override void Begin()
        {
            hover.liftTarget = Height * Mathf.Max(0.6f, Size / 1.9f);
            // A kick of air under the hull as the fans spool up.
            if (rb != null) rb.AddForce(Vector3.up * 4f, ForceMode.VelocityChange);
            Vector3 c = transform.position;
            if (GroundProbe.Cast(c, Vector3.down, 30f, rb, out RaycastHit g, true))
            {
                PowerFx.Shockwave(g.point, 18f * Size / 1.9f, new Color(0.6f, 0.8f, 1f), 0.5f);
                Fx.Dust(g.point, 3.5f * Fx.FootDust);
            }
            GameAudio.Play(Sfx.SkyliftLift, transform.position, 1f, 0.7f);
        }

        protected override void Tick(float dt)
        {
            // Hold steady up high: damp the bobbing so the guns stay on target.
            if (rb != null && hover.Lift > Height * 0.5f)
            {
                Vector3 v = Compat.GetVelocity(rb);
                rb.AddForce(new Vector3(0f, -v.y * 0.8f, 0f), ForceMode.Acceleration);
            }
        }

        protected override void End()
        {
            if (hover != null) hover.liftTarget = 0f;
        }

        public override bool AiWants(Damageable target, float dist)
        {
            if (target == null) return false;
            // Climb to fire over whatever is in the way, or to get out of a brawl.
            if (dist < 45f) return HealthFraction < 0.6f;
            if (dist > 200f) return false;
            Vector3 eye = transform.position + Vector3.up * 3f;
            Vector3 to = target.Center - eye;
            if (!Physics.Raycast(eye, to.normalized, out RaycastHit hit, to.magnitude - 4f, ~(1 << 2), QueryTriggerInteraction.Ignore)) return false;
            var d = hit.collider.GetComponentInParent<Damageable>();
            return d != self && d != target;
        }
    }
}
