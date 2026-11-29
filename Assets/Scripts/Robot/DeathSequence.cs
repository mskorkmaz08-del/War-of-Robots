using System.Collections;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// How a robot dies. It is short, stays in place, and goes one of two ways:
    /// - Blown apart (most of the time): a brief shudder with sparks and one internal pop,
    ///   then the reactor goes up in a big fireball with a deep, long boom; armour and a few
    ///   of the robot's own parts are thrown off and the wreck is burnt black.
    /// - Shut down: the power dies at once. Its lights go out with a burst of sparks, the
    ///   machine goes limp and crashes to the ground as dead weight, and lies there smoking.
    /// Either way the body then collapses: walkers fall the way a knock-down does and never
    /// get up; wheeled robots' suspension gives out and the hull sags onto one side.
    /// Once the wreck has come to rest it is frozen in place, so nothing can send it
    /// sliding, spinning or flying away afterwards.
    /// </summary>
    public class DeathSequence : MonoBehaviour
    {
        const float BlastAt = 0.55f;
        const float BlastChance = 0.6f;
        const float MaxSettleTime = 5f;

        Damageable robot;
        Locomotion loco;
        Renderer[] renderers;

        public static void Begin(Damageable robot, Locomotion loco)
        {
            var seq = robot.gameObject.AddComponent<DeathSequence>();
            seq.robot = robot;
            seq.loco = loco;
            seq.StartCoroutine(seq.Run());
        }

        IEnumerator Run()
        {
            renderers = GetComponentsInChildren<MeshRenderer>();
            var walker = loco as WalkerLocomotion;
            Vector3 away = Random.insideUnitSphere;
            if (robot.LastAttacker != null) away = robot.Center - robot.LastAttacker.Center;
            away.y = 0f;
            if (away.sqrMagnitude < 0.01f) away = -transform.forward;
            away.Normalize();

            if (Random.value < BlastChance)
            {
                // ---- Blown apart: a short shudder, then the big one ----
                float t = 0f;
                float nextSpark = 0f;
                bool popped = false;
                while (t < BlastAt)
                {
                    if (t >= nextSpark)
                    {
                        nextSpark = t + Random.Range(0.08f, 0.16f);
                        Vector3 p = RandomPointOnRobot();
                        Vector3 n = (p - robot.Center).normalized + Vector3.up * 0.5f;
                        Fx.Sparks(p, n, 14, 16f, 80f);
                    }
                    if (!popped && t >= 0.2f)
                    {
                        popped = true;
                        Vector3 p = RandomPointOnRobot();
                        Fx.SmallBlast(p, 0.5f * robot.size);
                        GameAudio.Play(Sfx.Explosion, p, 0.7f, 1.2f);
                        FollowCamera.Shake(0.3f, p, 100f);
                        if (walker != null) walker.Stagger((p - robot.Center).normalized * -1f, 0.8f);
                        else if (robot.Body != null && !robot.Body.isKinematic)
                            robot.Body.AddTorque(Random.insideUnitSphere * 0.25f, ForceMode.VelocityChange);
                    }
                    t += Time.deltaTime;
                    yield return null;
                }
                robot.Explode();
            }
            else
            {
                // ---- Shut down: the power dies and it drops as dead weight ----
                robot.PowerDown();
            }
            if (loco != null) loco.Collapse(away);

            // ---- Collapse, then freeze the wreck where it lies ----
            float settle = 0f;
            while (settle < MaxSettleTime)
            {
                if (loco == null || loco.Settled) break;
                settle += Time.deltaTime;
                yield return null;
            }
            if (loco != null) loco.enabled = false;
            var body = robot.Body;
            if (body != null && !body.isKinematic)
            {
                Compat.SetVelocity(body, Vector3.zero);
                body.angularVelocity = Vector3.zero;
                body.isKinematic = true;
            }
        }

        Vector3 RandomPointOnRobot()
        {
            for (int i = 0; i < 4 && renderers != null && renderers.Length > 0; i++)
            {
                var r = renderers[Random.Range(0, renderers.Length)];
                if (r == null || !r.enabled) continue;
                var b = r.bounds;
                return b.center + Vector3.Scale(b.extents, Random.insideUnitSphere) * 0.8f;
            }
            return robot.Center + Random.insideUnitSphere * 2f * robot.size;
        }
    }
}
