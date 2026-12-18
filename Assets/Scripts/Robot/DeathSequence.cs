using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// How a robot dies. It is destroyed, not switched off: the killing hit sets it on fire
    /// inside, and for a few seconds the wreck keeps fighting while it comes apart.
    /// - The killing blow goes off inside the hull: a blast, a shower of sparks, and fire
    ///   that keeps burning out of the hole.
    /// - The machine tries to keep going (walkers: see WalkerDeath.cs, the legs give way
    ///   under it; wheeled and hover robots lurch and sputter as the suspension or fans fail).
    /// - Its lights stutter and die, the gun arms jerk and sag, wiring arcs, and things
    ///   inside go off one after another, tearing pieces of the machine away and starting
    ///   new fires.
    /// - Then the reactor goes up: the big fireball, the wreck is burnt black and goes down.
    /// - It lies there burning and crackling for a while, then smokes.
    /// Once the wreck has come to rest it is frozen in place, so nothing can send it
    /// sliding, spinning or flying away afterwards.
    /// </summary>
    public class DeathSequence : MonoBehaviour
    {
        const float MaxSettleTime = 6f;
        const float BurnAfterDeath = 10f;
        const int MaxFires = 3;

        Damageable robot;
        Locomotion loco;
        Renderer[] renderers;
        Turret turret;
        readonly List<ParticleSystem> fires = new List<ParticleSystem>();
        ParticleSystem smoke;

        // Lights that flicker and die.
        readonly List<Renderer> lamps = new List<Renderer>();
        readonly List<Material> lampOn = new List<Material>();
        Material lampOff;

        // Gun arms going limp.
        float armYaw, armPitch, armYawTarget, armPitchVel, armYawVel;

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
            turret = GetComponent<Turret>();
            FindLamps();
            if (turret != null)
            {
                if (turret.yawPivot != null) armYaw = armYawTarget = Mathf.DeltaAngle(0f, turret.yawPivot.localEulerAngles.y);
                if (turret.pitchPivot != null) armPitch = Mathf.DeltaAngle(0f, turret.pitchPivot.localEulerAngles.x);
            }

            Vector3 away = Random.insideUnitSphere;
            if (robot.LastAttacker != null) away = robot.Center - robot.LastAttacker.Center;
            away.y = 0f;
            if (away.sqrMagnitude < 0.01f) away = -transform.forward;
            away.Normalize();

            // ---- The killing blow goes off inside ----
            Vector3 wound = PointOnRobot(-away);
            Fx.SmallBlast(wound, 0.7f * robot.size);
            Fx.Sparks(wound, (-away + Vector3.up * 0.4f).normalized, 40, 24f, 90f);
            GameAudio.Play(Sfx.DeathWoundBlast, wound, 0.9f, 0.85f);
            GameAudio.Play(Sfx.DeathSparks, wound, 0.7f, 0.8f);
            FollowCamera.Shake(0.5f, wound, 140f);
            // Black smoke pours out of the wound with the fire.
            Transform woundFire = StartFire(wound, 1f);
            smoke = Fx.SmokeTrail(woundFire != null ? woundFire : transform, 2.6f * robot.size, new Color(0.07f, 0.07f, 0.07f, 0.8f));
            if (turret != null) armPitchVel -= 60f; // the arms are flung up by the hit

            if (loco != null) loco.Collapse(away);
            var walker = loco as WalkerLocomotion;
            float blastAt = loco != null ? loco.FinalBlastAt : 0.55f;

            // Inside it things keep going off, nearer and nearer the end.
            var secondaries = new List<float>();
            if (blastAt > 1.2f)
            {
                secondaries.Add(blastAt * Random.Range(0.3f, 0.38f));
                secondaries.Add(blastAt * Random.Range(0.6f, 0.7f));
                if (blastAt > 3f) secondaries.Add(blastAt * Random.Range(0.82f, 0.88f));
            }
            float[] lurches = walker == null ? new[] { 0.45f, 1.05f, 1.55f } : new float[0];

            // ---- The struggle ----
            float t = 0f, nextArc = 0.15f, nextFlicker = 0f, nextTwitch = 0.3f;
            int nextSecondary = 0, nextLurch = 0;
            while (t < blastAt)
            {
                float u = t / blastAt;
                if (t >= nextArc)
                {
                    nextArc = t + Random.Range(0.12f, 0.3f);
                    Vector3 p = PointOnRobot(Random.onUnitSphere);
                    Fx.Sparks(p, (p - robot.Center).normalized + Vector3.up * 0.5f, Random.Range(8, 18), 14f, 90f);
                    if (Random.value < 0.3f) GameAudio.Play(Sfx.DeathSparks, p, 0.45f, Random.Range(0.8f, 1.2f));
                }
                if (nextSecondary < secondaries.Count && t >= secondaries[nextSecondary])
                {
                    nextSecondary++;
                    Secondary(walker);
                }
                if (nextLurch < lurches.Length && t >= lurches[nextLurch])
                {
                    nextLurch++;
                    Lurch(1f - nextLurch * 0.25f);
                }
                if (t >= nextFlicker)
                {
                    nextFlicker = t + Random.Range(0.04f, 0.16f);
                    // More and more of the lights stay dark.
                    FlickerLamps(Mathf.Lerp(0.35f, 0.9f, u));
                }
                if (t >= nextTwitch)
                {
                    // The arms still try to aim: a jerk, then they sag.
                    nextTwitch = t + Random.Range(0.35f, 0.7f);
                    if (turret != null)
                    {
                        armPitchVel -= Random.Range(20f, 45f) * (1f - u);
                        armYawTarget = Mathf.Clamp(armYaw + Random.Range(-9f, 9f), -turret.maxYaw, turret.maxYaw);
                    }
                }
                ArmsGoLimp(Time.deltaTime, u);
                t += Time.deltaTime;
                yield return null;
            }

            // ---- The reactor goes up ----
            robot.Explode();
            LampsOff();
            if (walker != null && fires.Count < MaxFires) StartFire(PointOnRobot(Vector3.up), 1.3f);
            // The blast heaves a wheeled or hover hull over toward its broken side.
            if (walker == null && robot.Body != null && !robot.Body.isKinematic)
                robot.Body.AddTorque(Vector3.Cross(Vector3.up, away) * 0.4f, ForceMode.VelocityChange);

            // ---- Down it goes, then freeze the wreck where it lies ----
            float settle = 0f;
            while (settle < MaxSettleTime)
            {
                if (loco == null || loco.Settled) break;
                ArmsGoLimp(Time.deltaTime, 1f);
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

            // ---- It burns and crackles for a while, then just smokes ----
            float burn = 0f, nextCrackle = 0.5f;
            bool latePop = false;
            while (burn < BurnAfterDeath)
            {
                if (burn >= nextCrackle)
                {
                    nextCrackle = burn + Random.Range(0.6f, 1.4f);
                    Vector3 p = PointOnRobot(Random.onUnitSphere);
                    Fx.Sparks(p, Vector3.up, Random.Range(6, 14), 10f, 120f);
                    if (Random.value < 0.4f) GameAudio.Play(Sfx.DeathSparks, p, 0.35f, Random.Range(0.8f, 1.1f));
                }
                if (!latePop && burn > 2.5f)
                {
                    // Ammunition cooking off in the wreck.
                    latePop = true;
                    Vector3 p = PointOnRobot(Random.onUnitSphere);
                    Fx.SmallBlast(p, 0.4f * robot.size);
                    GameAudio.Play(Sfx.DeathPop, p, 0.6f, 1.25f);
                }
                burn += Time.deltaTime;
                yield return null;
            }
            for (int i = 0; i < fires.Count; i++)
            {
                // The fires die down one by one.
                Fx.Detach(fires[i], 2.5f);
                yield return new WaitForSeconds(1.5f);
            }
            fires.Clear();
        }

        /// <summary>Something inside goes off: a blast, a piece torn away, often a new fire.</summary>
        void Secondary(WalkerLocomotion walker)
        {
            Vector3 p = PointOnRobot(Random.onUnitSphere);
            Fx.SmallBlast(p, 0.6f * robot.size);
            Fx.Sparks(p, (p - robot.Center).normalized + Vector3.up * 0.3f, 30, 22f, 100f);
            GameAudio.Play(Sfx.DeathSecondary, p, 0.8f, Random.Range(0.9f, 1.1f));
            FollowCamera.Shake(0.4f, p, 130f);
            robot.TearOff(p, 1);
            if (fires.Count < MaxFires && Random.value < 0.75f) StartFire(p, 0.8f);
            if (turret != null) armPitchVel -= 35f;
            if (walker != null) walker.Stagger((robot.Center - p).normalized, 0.6f);
            else if (robot.Body != null && !robot.Body.isKinematic)
                robot.Body.AddForceAtPosition((robot.Center - p).normalized * 2f, p, ForceMode.VelocityChange);
        }

        /// <summary>Wheeled and hover robots: the drive catches for a moment and dies again.</summary>
        void Lurch(float strength)
        {
            var body = robot.Body;
            if (body == null || body.isKinematic) return;
            Vector3 fwd = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            body.AddForce(fwd * 2.6f * strength, ForceMode.VelocityChange);
            body.AddTorque(Vector3.up * Random.Range(-0.3f, 0.3f) + transform.right * -0.12f, ForceMode.VelocityChange);
            GameAudio.Play(Sfx.DeathGroan, robot.Center, 0.7f * strength, Random.Range(0.45f, 0.6f));
            Vector3 p = PointOnRobot(-fwd);
            Fx.Sparks(p, -fwd + Vector3.up * 0.5f, 16, 14f, 80f);
            Fx.SmallBlast(p, 0.3f * robot.size);
        }

        /// <summary>Sets a part burning at a point. Returns the fire's anchor on that part.</summary>
        Transform StartFire(Vector3 at, float scale)
        {
            // The fire hangs off the part, so it rides along when the wreck falls (or the part is torn off).
            Transform host = NearestPart(at);
            var anchor = new GameObject("Fire").transform;
            anchor.SetParent(host, true);
            anchor.position = at;
            var f = Fx.Burning(anchor, at, Mathf.Max(0.8f, robot.size) * scale);
            if (f != null) fires.Add(f);
            GameAudio.Play(Sfx.DeathFireBurst, at, 0.6f, 0.8f);
            return anchor;
        }

        Transform NearestPart(Vector3 p)
        {
            Transform best = null;
            float bestD = float.MaxValue;
            foreach (var r in renderers)
            {
                if (r == null || !r.enabled || !r.transform.IsChildOf(transform)) continue;
                float d = (r.bounds.ClosestPoint(p) - p).sqrMagnitude;
                if (d < bestD) { bestD = d; best = r.transform; }
            }
            return best != null ? best : transform;
        }

        /// <summary>A point on the robot's surface, preferring parts on the given side.</summary>
        Vector3 PointOnRobot(Vector3 side)
        {
            Vector3 c = robot.Center;
            Renderer best = null;
            float bestScore = float.MinValue;
            for (int i = 0; i < 5 && renderers != null && renderers.Length > 0; i++)
            {
                var r = renderers[Random.Range(0, renderers.Length)];
                if (r == null || !r.enabled || !r.transform.IsChildOf(transform)) continue;
                float score = Vector3.Dot((r.bounds.center - c).normalized, side) + Random.value * 0.5f;
                if (score > bestScore) { bestScore = score; best = r; }
            }
            if (best == null) return c + Random.insideUnitSphere * 2f * robot.size;
            var b = best.bounds;
            return b.center + Vector3.Scale(b.extents, Random.insideUnitSphere) * 0.8f;
        }

        void FindLamps()
        {
            var assets = GameAssets.Get();
            if (assets == null) return;
            lampOff = assets.Paint(new Color(0.05f, 0.05f, 0.055f), 0.5f, 0.35f, false);
            foreach (var r in GetComponentsInChildren<Renderer>())
            {
                if (r is ParticleSystemRenderer || !r.enabled) continue;
                var m = r.sharedMaterial;
                // Only the self-lit parts (visors, vents, team lights) built by GameAssets.Glow.
                if (m == null || !m.name.StartsWith("glow_")) continue;
                lamps.Add(r);
                lampOn.Add(m);
            }
        }

        void FlickerLamps(float darkChance)
        {
            for (int i = 0; i < lamps.Count; i++)
            {
                var r = lamps[i];
                if (r == null || r.sharedMaterial == null) continue;
                bool on = Random.value > darkChance;
                var want = on ? lampOn[i] : lampOff;
                if (r.sharedMaterial != want && (r.sharedMaterial == lampOn[i] || r.sharedMaterial == lampOff))
                {
                    r.sharedMaterial = want;
                    if (!on && Random.value < 0.25f) Fx.Sparks(r.bounds.center, Vector3.up + Random.insideUnitSphere * 0.5f, 5, 9f, 60f);
                }
            }
        }

        void LampsOff()
        {
            // Explode has burnt every surface black already; nothing is left glowing.
            lamps.Clear();
            lampOn.Clear();
        }

        /// <summary>
        /// The gun arms lose their drive: they jerk when something fires in them, then sag down
        /// under their own weight, never further than they can move without hitting the body.
        /// </summary>
        void ArmsGoLimp(float dt, float u)
        {
            if (turret == null || dt <= 0f) return;
            float down = -turret.minPitch * 0.95f;    // positive pitch points the guns down
            float k = 18f, c = 5f;
            armPitchVel += (k * (down * Mathf.Lerp(0.6f, 1f, u) - armPitch) - c * armPitchVel) * dt;
            armPitch = Mathf.Clamp(armPitch + armPitchVel * dt, -turret.maxPitch, down);
            if (armPitch >= down && armPitchVel > 0f) armPitchVel *= -0.25f; // clanks against the stop
            armYawVel += (30f * (armYawTarget - armYaw) - 7f * armYawVel) * dt;
            armYaw = Mathf.Clamp(armYaw + armYawVel * dt, -turret.maxYaw, turret.maxYaw);
            // (A pivot blown off the wreck flies on its own; leave it be.)
            if (turret.yawPivot != null && turret.yawPivot.IsChildOf(transform)) turret.yawPivot.localRotation = Quaternion.Euler(0f, armYaw, 0f);
            if (turret.pitchPivot != null && turret.pitchPivot.IsChildOf(transform)) turret.pitchPivot.localRotation = Quaternion.Euler(armPitch, 0f, 0f);
        }
    }
}
