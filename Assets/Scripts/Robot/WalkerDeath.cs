using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// How a destroyed walker goes down. It is not switched off: it is a machine of hundreds
    /// of tonnes that has been wrecked and keeps fighting its own broken legs for a few
    /// seconds before the last of it gives out.
    ///
    /// Two legs:
    ///   - the killing hit rocks it back on its heels;
    ///   - the knee on the side the hit came from starts to give: it slips in jerks, bursts
    ///     hydraulic lines and showers sparks;
    ///   - it still tries to walk on: the good leg makes one short, laboured step and slams
    ///     down, the hull strains back up, trembling;
    ///   - the broken leg tries to follow, drags its foot across the ground, and folds;
    ///     the knee hits the ground and it hangs there on one knee, shaking;
    ///   - the reactor blows (DeathSequence) and the blast throws it over onto its side,
    ///     where it lands as dead weight and lies burning.
    /// More legs: the legs on the hit side fail one after another, sliding out from under the
    /// body as that corner drops; the others scrabble to hold it up; then the belly slams down.
    ///
    /// Physics still carries the hull; the script only says where the body is heading, like
    /// the knock-down does.
    /// </summary>
    public partial class WalkerLocomotion
    {
        enum DeathStage { Struggle, Topple, Down }

        bool dying;
        DeathStage deathStage;
        float deathT;          // seconds since death, before tempo scaling
        float deathTempo = 1f; // bigger machines do everything a little slower
        int beats;             // one-off moments of the script that have happened
        Vector3 deathAway;     // flat, away from the killer
        Vector3 deathDrive;    // flat, the way it is trying to keep going
        Vector3 failSide;      // flat, toward the leg(s) giving way
        Vector3 fallDir;       // flat, the way it finally goes over
        int failLeg = -1, braceLeg = -1;
        float kneelHeight;
        float lowHeight;
        float toppleT, toppleFrom, toppleTime, toppleTilt;
        float[] legFailAt = new float[0];
        Vector3 kneelFrom, kneelFoot, dragFrom;
        bool kneelSet;
        float nextScrape, nextScrabble;
        int scrabbleLeg;

        bool DeathDown => dying && deathStage == DeathStage.Down;

        /// <summary>
        /// Seconds after death when the reactor should go up: while kneeling (two legs) or once
        /// the legs have failed (more legs). A robot that died already lying down blows at once.
        /// </summary>
        public override float FinalBlastAt => dying ? (Biped ? 3.55f : 2.9f) * deathTempo : 0.55f;

        // ---- The script for two legs, in seconds (before tempo) ----
        const float SlipA = 0.4f, StepFrom = 0.6f, SlipB = 1.0f, StepTo = 1.45f;
        const float StrainFrom = 1.5f, StrainTo = 2.0f, DragFrom = 2.05f, SlipC = 2.45f, DragTo = 2.6f;
        const float KneelHit = 3.0f, BipedTopple = 3.6f;
        const float MultiTopple = 2.95f;
        static readonly float[] LegFailTimes = { 0.4f, 1.25f, 2.2f };

        // How far it has sunk from standing (0) to kneeling (1).
        static readonly float[] BipedSag = { 0f, 0f, 0.3f, 0.12f, 0.4f, 0.14f, 0.48f, 0.32f, 0.95f, 0.3f, 1.05f, 0.47f, 1.45f, 0.5f,
                                             2.0f, 0.3f, 2.4f, 0.33f, 2.52f, 0.58f, 2.6f, 0.6f, 3.0f, 1f, 3.6f, 0.96f };
        // Roll toward the failing leg, degrees (negative: rocked away by the hit).
        static readonly float[] BipedRoll = { 0f, 0f, 0.25f, -5f, 0.48f, 3f, 1.05f, 8f, 1.45f, 9f, 2.0f, 4f, 2.52f, 9f, 3.0f, 13f, 3.6f, 12f };
        // Pitch forward, degrees (negative: rocked back on its heels).
        static readonly float[] BipedPitch = { 0f, 0f, 0.25f, -4f, 0.6f, 2f, 1.45f, 5f, 2.0f, 1f, 2.52f, 4f, 3.0f, 9f, 3.6f, 8f };
        // Ground speed it manages while trying to walk on, metres per second.
        static readonly float[] BipedDrive = { 0f, 0f, 0.35f, 0f, 0.6f, 0f, 0.9f, 1.6f, 1.45f, 0.5f, 1.6f, 0f, 2.05f, 0f, 2.3f, 0.8f, 2.6f, 0f };
        // More legs: ground speed while scrabbling.
        static readonly float[] MultiDrive = { 0f, 0f, 0.35f, 0f, 0.6f, 1.2f, 1.2f, 0.3f, 1.5f, 1f, 2.1f, 0.2f, 2.5f, 0.6f, 2.9f, 0f };

        /// <summary>Piecewise smooth curve through (time, value) pairs.</summary>
        static float Track(float[] k, float t)
        {
            if (t <= k[0]) return k[1];
            for (int i = 0; i + 3 < k.Length; i += 2)
            {
                if (t <= k[i + 2])
                {
                    float u = (t - k[i]) / Mathf.Max(1e-4f, k[i + 2] - k[i]);
                    u = u * u * (3f - 2f * u);
                    return Mathf.Lerp(k[i + 1], k[i + 3], u);
                }
            }
            return k[k.Length - 1];
        }

        /// <summary>True once, the first time the script passes <paramref name="at"/>.</summary>
        bool Beat(int id, float at)
        {
            if (deathT < at || (beats & (1 << id)) != 0) return false;
            beats |= 1 << id;
            return true;
        }

        void BeginDeath(Vector3 awayFromHit)
        {
            dying = true;
            deathStage = DeathStage.Struggle;
            deathT = 0f;
            beats = 0;
            kneelSet = false;
            deathTempo = Mathf.Lerp(0.95f, 1.2f, Heavy);
            jumpCrouch = 0f; legPush = false; dipTarget = 0f; jetThrottle = 0f;

            Vector3 flatForward = Flat(transform.forward).normalized;
            deathAway = Flat(awayFromHit);
            if (deathAway.sqrMagnitude < 0.01f) deathAway = -flatForward;
            deathAway.Normalize();
            // It keeps going the way it was going; standing still, it tries to go forward.
            Vector3 v = Flat(Compat.GetVelocity(rb));
            deathDrive = v.sqrMagnitude > 1f ? v.normalized : flatForward;

            // The legs nearest the killer are the ones that were hit.
            Vector3 hitSide = -deathAway;
            float hipY = 0f;
            foreach (var leg in legs) hipY += leg.hip.position.y;
            float hipDrop = legs.Length > 0 ? rb.position.y - hipY / legs.Length : 0f;

            if (Biped && legs.Length == 2)
            {
                float d0 = Vector3.Dot(legs[0].hip.position - rb.position, hitSide);
                float d1 = Vector3.Dot(legs[1].hip.position - rb.position, hitSide);
                failLeg = d0 >= d1 ? 0 : 1;
                // A hit square from the front or back: pick a leg at random.
                if (Mathf.Abs(d0 - d1) < 0.2f) failLeg = Random.value < 0.5f ? 0 : 1;
                braceLeg = 1 - failLeg;
                failSide = Flat(legs[failLeg].hip.position - legs[braceLeg].hip.position).normalized;
                if (failSide.sqrMagnitude < 0.01f) failSide = Flat(transform.right);
                kneelHeight = Mathf.Clamp(hipDrop + thighLength * 0.8f + ankleHeight, standHeight * 0.38f, standHeight * 0.82f);
                lowHeight = standHeight * 0.36f;
                // Over onto its side, a little forward: the way the bad knee and the blast push it.
                fallDir = (failSide * 0.8f + deathDrive * 0.5f).normalized;
                toppleTilt = 74f;
                toppleTime = 1.05f;
            }
            else
            {
                failLeg = braceLeg = -1;
                legFailAt = new float[legs.Length];
                for (int i = 0; i < legFailAt.Length; i++) legFailAt[i] = -1f;
                // Legs on the hit side fail first; never all of them before the end.
                var order = new int[legs.Length];
                for (int i = 0; i < order.Length; i++) order[i] = i;
                System.Array.Sort(order, (a, b) =>
                    Vector3.Dot(legs[b].hip.position - rb.position, hitSide).CompareTo(Vector3.Dot(legs[a].hip.position - rb.position, hitSide)));
                int failing = Mathf.Min(LegFailTimes.Length, Mathf.Max(1, legs.Length - 1));
                for (int i = 0; i < failing; i++) legFailAt[order[i]] = LegFailTimes[i] + Random.Range(-0.08f, 0.08f);
                failSide = hitSide;
                kneelHeight = standHeight * 0.55f;
                lowHeight = standHeight * 0.36f;
                fallDir = hitSide;
                toppleTilt = 17f;
                toppleTime = 0.6f;
                nextScrabble = 0.6f;
                scrabbleLeg = 0;
            }

            foreach (var leg in legs) { leg.swinging = false; leg.stepT = 1f; leg.planted = true; }
            // The killing hit shoves the hull and twists it a little.
            rb.AddForce(deathAway * 1.2f * Mathf.Sqrt(SizeScale), ForceMode.VelocityChange);
            rb.AddTorque(Vector3.up * Random.Range(-0.25f, 0.25f), ForceMode.VelocityChange);
            GameAudio.Play(Sfx.MetalHit, rb.worldCenterOfMass, 1f, 0.55f);
        }

        // =====================================================================
        // Body
        // =====================================================================

        void UpdateDeath(float dt, Vector3 velocity, float height, bool hasGround)
        {
            Vector3 flatVel = Flat(velocity);
            jetThrottle = 0f;

            // Killed in the air: it drops like a stone first, then the struggle starts.
            if (deathStage == DeathStage.Struggle && !grounded)
            {
                ApplyExtraGravity(false);
                deathT = Mathf.Min(deathT + dt / deathTempo, 0.3f);
                HoldTilt(Vector3.up, 20f);
                return;
            }

            deathT += dt / deathTempo;
            float target;
            Vector3 targetUp;
            float drive = 0f;
            float k = 16f;
            float gravityShare = 1f;

            if (deathStage == DeathStage.Struggle)
            {
                float sag, roll, pitch;
                if (Biped && failLeg >= 0)
                {
                    sag = Track(BipedSag, deathT);
                    roll = Track(BipedRoll, deathT);
                    pitch = Track(BipedPitch, deathT);
                    drive = Track(BipedDrive, deathT);
                    BipedBeats();
                    if (deathT >= BipedTopple) StartTopple();
                }
                else
                {
                    int failed = 0;
                    Vector3 toward = Vector3.zero;
                    for (int i = 0; i < legs.Length; i++)
                    {
                        if (legFailAt[i] < 0f || deathT < legFailAt[i]) continue;
                        failed++;
                        toward += Flat(legs[i].hip.position - rb.position).normalized;
                        if (Beat(8 + i, legFailAt[i])) KneeGives(legs[i], 1f);
                    }
                    if (toward.sqrMagnitude > 0.01f) failSide = toward.normalized;
                    // Each failed leg drops its corner; between failures the others push it back up a little.
                    float sinceFail = 9f;
                    for (int i = 0; i < legs.Length; i++)
                        if (legFailAt[i] >= 0f && deathT >= legFailAt[i]) sinceFail = Mathf.Min(sinceFail, deathT - legFailAt[i]);
                    float recover = Mathf.Clamp01((sinceFail - 0.25f) / 0.5f) * 0.12f;
                    sag = Mathf.Clamp01(0.3f * failed - recover * (failed > 0 ? 1f : 0f));
                    if (deathT < 0.35f) sag = 0.1f * deathT / 0.35f;
                    roll = Mathf.Min(6f * failed, 15f);
                    pitch = deathT < 0.3f ? -3f * deathT / 0.3f : 0f;
                    drive = Track(MultiDrive, deathT);
                    if (deathT >= MultiTopple) StartTopple();
                }

                // Straining against its own weight: the hull trembles.
                float strain = Biped
                    ? Mathf.Max(Window(deathT, StrainFrom, StrainTo), Window(deathT, KneelHit + 0.1f, BipedTopple))
                    : Mathf.Clamp01(deathT - 0.5f) * 0.6f;
                float n1 = Mathf.PerlinNoise(Time.time * 9f, 3.1f) - 0.5f;
                float n2 = Mathf.PerlinNoise(4.7f, Time.time * 11f) - 0.5f;
                roll += n1 * 2.4f * strain;
                pitch += n2 * 1.6f * strain;
                target = Mathf.Lerp(standHeight, kneelHeight, sag) + n2 * 0.12f * SizeScale * strain;

                Vector3 flatForward = Flat(transform.forward).normalized;
                targetUp = Quaternion.AngleAxis(pitch, Vector3.Cross(Vector3.up, flatForward)) *
                           Quaternion.AngleAxis(roll, Vector3.Cross(Vector3.up, failSide)) * Vector3.up;
            }
            else if (deathStage == DeathStage.Topple)
            {
                toppleT += dt;
                float u = Mathf.Clamp01(toppleT / (toppleTime * deathTempo));
                float g = u * u; // it goes over slowly, then faster and faster
                float tilt = Mathf.Lerp(toppleFrom, toppleTilt, g);
                targetUp = Quaternion.AngleAxis(tilt, Vector3.Cross(Vector3.up, fallDir)) * Vector3.up;
                target = Mathf.Lerp(kneelHeight, lowHeight, g);
                gravityShare = 0.7f;
                k = 12f;
                // It has landed when the body has gone all the way over, or the ground has stopped it.
                bool over = Biped ? Vector3.Angle(transform.up, Vector3.up) >= toppleTilt - 5f : height <= lowHeight + 0.5f;
                bool stopped = u > 0.75f && (Biped ? rb.angularVelocity.magnitude < 0.3f : velocity.y > -0.6f);
                if ((u > 0.5f && (over || stopped)) || toppleT > toppleTime * deathTempo + 0.6f) HitGround();
            }
            else
            {
                deadDownTime += dt;
                // A small rebound right after the impact, then it lies still.
                float t = deadDownTime;
                float bounce = Mathf.Sin(Mathf.Clamp01(t / 0.4f) * Mathf.PI) * 0.07f;
                targetUp = Quaternion.AngleAxis(toppleTilt * (1f - bounce), Vector3.Cross(Vector3.up, fallDir)) * Vector3.up;
                target = lowHeight * (1f + bounce * 0.6f);
            }

            // Height: a spring toward the scripted height; the hull's weight does the rest.
            float c = 1.8f * Mathf.Sqrt(k);
            float acc = k * (target - height) - c * velocity.y + Physics.gravity.magnitude * gravityShare;
            if (hasGround) rb.AddForce(Vector3.up * Mathf.Max(0f, acc), ForceMode.Acceleration);
            ApplyExtraGravity(grounded);

            HoldTilt(targetUp, deathStage == DeathStage.Topple ? 24f : 28f);

            // Ground speed: the steps it still manages, and a slide the way it falls.
            Vector3 wanted = deathDrive * drive * Mathf.Sqrt(SizeScale);
            if (deathStage == DeathStage.Topple) wanted = fallDir * 1.4f * (1f - toppleT / (toppleTime * deathTempo));
            else if (deathStage == DeathStage.Down) wanted = Vector3.zero;
            rb.AddForce((wanted - flatVel) * 2.2f, ForceMode.Acceleration);
        }

        static float Window(float t, float from, float to) =>
            Mathf.Clamp01((t - from) / 0.15f) * Mathf.Clamp01((to - t) / 0.15f);

        void HoldTilt(Vector3 targetUp, float kt)
        {
            Vector3 err = Vector3.Cross(transform.up, targetUp);
            Vector3 av = rb.angularVelocity;
            float yaw = Vector3.Dot(av, Vector3.up);
            Vector3 avNoYaw = av - Vector3.up * yaw;
            rb.AddTorque(err * kt - avNoYaw * 2f * Mathf.Sqrt(kt) - Vector3.up * yaw * 2.5f, ForceMode.Acceleration);
        }

        void BipedBeats()
        {
            var fail = legs[failLeg];
            if (Beat(0, SlipA)) KneeGives(fail, 0.7f);
            if (Beat(1, StepFrom)) Strain(0.7f);
            if (Beat(2, SlipB)) KneeGives(fail, 0.85f);
            if (Beat(3, StrainFrom)) Strain(0.8f);
            if (Beat(4, SlipC)) KneeGives(fail, 1f);
            if (Beat(5, KneelHit))
            {
                // The knee hits the ground with the whole machine behind it.
                Vector3 knee = KneeOf(fail);
                knee.y = groundY;
                GameAudio.Impact(knee, 0.8f, Heavy);
                GameAudio.Play(Sfx.MetalHit, knee, 1f, 0.5f);
                Fx.ImpactDust(knee, 1.2f * Mathf.Sqrt(SizeScale), 0.7f);
                Fx.GroundCrack(knee, 2.2f * SizeScale);
                Fx.Sparks(knee + Vector3.up * 0.4f, Vector3.up + failSide, 26, 18f, 120f);
                FollowCamera.Shake(0.6f, knee, 150f);
            }
            if (Beat(6, KneelHit + 0.2f)) Strain(1f);
        }

        /// <summary>A joint lets go: it drops, sprays fluid and sparks, and groans.</summary>
        void KneeGives(Leg leg, float severity)
        {
            Vector3 knee = KneeOf(leg);
            Vector3 outward = (Flat(knee - rb.position).normalized + Vector3.up * 0.4f).normalized;
            Fx.Sparks(knee, outward, Mathf.RoundToInt(18 + 16 * severity), 16f, 100f);
            Fx.Spurt(knee, (outward + Random.insideUnitSphere * 0.3f).normalized, Mathf.Sqrt(SizeScale));
            GameAudio.Play(Sfx.Hiss, knee, 0.8f * severity, Random.Range(0.6f, 0.75f));
            GameAudio.Play(Sfx.MetalHit, knee, 0.9f, Random.Range(0.45f, 0.6f));
            FollowCamera.Shake(0.25f + 0.25f * severity, knee, 120f);
            // The hull drops before the next joint catches it.
            rb.AddForce(Vector3.down * (1.1f + 0.8f * severity) * Mathf.Sqrt(SizeScale), ForceMode.VelocityChange);
        }

        /// <summary>The drives whine as it tries to lift itself.</summary>
        void Strain(float amount)
        {
            Vector3 p = rb.worldCenterOfMass;
            GameAudio.Play(Sfx.Servo, p, 0.7f * amount, Random.Range(0.5f, 0.6f));
            GameAudio.Play(Sfx.Hiss, p, 0.35f * amount, 0.55f);
        }

        Vector3 KneeOf(Leg leg)
        {
            if (leg.knee != null) return leg.knee.position;
            if (leg.thigh != null) return leg.thigh.position * 2f - leg.hip.position;
            return Vector3.Lerp(leg.hip.position, leg.footPos, 0.5f);
        }

        void StartTopple()
        {
            deathStage = DeathStage.Topple;
            toppleT = 0f;
            toppleFrom = Vector3.Angle(transform.up, Vector3.up);
            if (!Biped)
            {
                fallDir = failSide.sqrMagnitude > 0.01f ? failSide : fallDir;
            }
            else
            {
                // Go over the way it is already leaning.
                Vector3 lean = Flat(transform.up);
                if (lean.sqrMagnitude > 0.004f) fallDir = (lean.normalized * 0.6f + fallDir * 0.4f).normalized;
            }
            foreach (var leg in legs) { leg.swinging = false; leg.planted = true; leg.stepT = 1f; }
            GameAudio.Play(Sfx.MetalHit, rb.worldCenterOfMass, 1f, 0.42f);
        }

        void HitGround()
        {
            deathStage = DeathStage.Down;
            deadDownTime = 0f;
            Vector3 pos = rb.worldCenterOfMass;
            pos.y = groundY;
            float reach = Biped ? standHeight * 0.5f : standHeight * 0.25f;
            GameAudio.Impact(pos, 1f, Heavy);
            GameAudio.Play(Sfx.MetalHit, pos, 1f, 0.4f);
            GameAudio.Play(Sfx.Debris, pos, 1f, 0.7f);
            Fx.ImpactDust(pos, 1.8f * Mathf.Sqrt(SizeScale), 1f);
            Fx.Dust(pos + fallDir * reach, 4f * SizeScale);
            Fx.Dust(pos - fallDir * reach * 0.5f, 3f * SizeScale);
            Fx.GroundCrack(pos + fallDir * reach * 0.6f, 3.6f * SizeScale);
            Fx.Sparks(pos + fallDir * reach + Vector3.up, Vector3.up - fallDir, 30, 20f, 120f);
            FollowCamera.Shake(1.1f, pos, 200f);
            Explosions.ApplyForce(pos, 14f * SizeScale, 6f, GetComponent<Damageable>());
            Compat.SetVelocity(rb, Compat.GetVelocity(rb) * 0.3f);
        }

        // =====================================================================
        // Legs
        // =====================================================================

        void UpdateDeathLegs(float dt)
        {
            gaitBob = 0f; weightShift = 0f; gaitSurge = 0f; gaitPitch = 0f;
            if (deathStage != DeathStage.Struggle)
            {
                // Limp: the legs fall with the body and lie where they land.
                foreach (var leg in legs)
                {
                    Vector3 want;
                    if (Biped) want = leg.hip.position - transform.up * (thighLength + shinLength) * 0.8f;
                    else
                    {
                        Vector3 home = FootHome(leg, Vector3.zero);
                        Vector3 outward = Flat(home - rb.position);
                        want = home + outward.normalized * Mathf.Min(outward.magnitude, 3f * SizeScale) * 0.8f;
                    }
                    if (GroundProbe.Cast(new Vector3(want.x, leg.hip.position.y + 3f, want.z), Vector3.down, 40f, rb, out RaycastHit h, true) && want.y < h.point.y)
                        want.y = h.point.y;
                    leg.footPos = Vector3.Lerp(leg.footPos, want, 1f - Mathf.Exp(-(Biped ? 2.5f : 6f) * dt));
                    leg.planted = true;
                }
                return;
            }

            if (Biped && failLeg >= 0) BipedDeathLegs(dt);
            else MultiDeathLegs(dt);
        }

        void BipedDeathLegs(float dt)
        {
            var fail = legs[failLeg];
            var brace = legs[braceLeg];
            float t = deathT;

            // The good leg tries one step on: a slow, low, short swing that slams down.
            if (t >= StepFrom && t < StepTo)
            {
                if (!brace.swinging)
                {
                    brace.swinging = true;
                    brace.stepFrom = brace.footPos;
                    brace.stepTo = FootHome(brace, deathDrive * strideLength * 0.4f);
                }
                float s = (t - StepFrom) / (StepTo - StepFrom);
                Vector3 p = Vector3.Lerp(brace.stepFrom, brace.stepTo, Smooth(s));
                p.y = Mathf.Lerp(brace.stepFrom.y, brace.stepTo.y, s) + Mathf.Sin(s * Mathf.PI) * stepHeight * 0.3f;
                brace.footPos = p;
                brace.stepT = s;
                brace.planted = false;
            }
            else if (brace.swinging)
            {
                brace.swinging = false;
                brace.footPos = brace.stepTo;
                brace.stepT = 1f;
                Footfall(brace);
                GameAudio.Impact(brace.footPos, 0.45f, Heavy);
            }

            // The broken leg tries to follow: it can't lift, so the foot drags and scrapes.
            if (t >= DragFrom && t < DragTo)
            {
                if (!fail.swinging)
                {
                    fail.swinging = true;
                    dragFrom = fail.footPos;
                    fail.stepTo = FootHome(fail, deathDrive * strideLength * 0.3f);
                    nextScrape = 0f;
                }
                float s = (t - DragFrom) / (DragTo - DragFrom);
                Vector3 p = Vector3.Lerp(dragFrom, fail.stepTo, Smooth(s) * 0.8f);
                p.y = Mathf.Lerp(dragFrom.y, fail.stepTo.y, s) + Mathf.Sin(s * Mathf.PI) * 0.25f;
                fail.footPos = p;
                fail.planted = true;
                nextScrape -= dt;
                if (nextScrape <= 0f)
                {
                    nextScrape = 0.1f;
                    Fx.Sparks(p, deathDrive + Vector3.up * 0.6f, 10, 12f, 70f);
                    Fx.Dust(p, 0.7f * Fx.FootDust);
                }
            }

            // It folds: the foot is pushed out behind as the knee goes down to the ground.
            if (t >= DragTo)
            {
                if (!kneelSet)
                {
                    kneelSet = true;
                    fail.swinging = false;
                    kneelFrom = fail.footPos;
                    Vector3 bend = Flat(fail.bendHint == Vector3.zero ? transform.forward : transform.TransformDirection(fail.bendHint));
                    if (bend.sqrMagnitude < 0.01f) bend = Flat(transform.forward);
                    Vector3 hip = fail.hip.position;
                    Vector3 spot = Flat(hip) - bend.normalized * shinLength * 0.85f + failSide * 0.3f;
                    kneelFoot = GroundProbe.Cast(spot + Vector3.up * (hip.y + 2f), Vector3.down, 60f, rb, out RaycastHit h, true)
                        ? h.point : new Vector3(spot.x, groundY, spot.z);
                }
                float s = Smooth((t - DragTo) / (KneelHit - DragTo));
                fail.footPos = Vector3.Lerp(kneelFrom, kneelFoot, s);
                fail.planted = true;
                fail.stepT = 1f;
            }
        }

        void MultiDeathLegs(float dt)
        {
            float t = deathT;
            // The good legs scrabble for footing: short, hurried steps, one at a time.
            if (t >= nextScrabble && t < MultiTopple - 0.3f)
            {
                for (int tries = 0; tries < legs.Length; tries++)
                {
                    scrabbleLeg = (scrabbleLeg + 1) % legs.Length;
                    var cand = legs[scrabbleLeg];
                    if (cand.swinging || (legFailAt[scrabbleLeg] >= 0f && t >= legFailAt[scrabbleLeg])) continue;
                    cand.swinging = true;
                    cand.stepT = 0f;
                    cand.stepFrom = cand.footPos;
                    cand.stepTo = FootHome(cand, (deathDrive * 0.25f + Random.insideUnitSphere * 0.1f) * strideLength);
                    break;
                }
                nextScrabble = t + Random.Range(0.4f, 0.6f);
            }

            for (int i = 0; i < legs.Length; i++)
            {
                var leg = legs[i];
                bool failed = legFailAt[i] >= 0f && t >= legFailAt[i];
                if (failed)
                {
                    // Slides out from under the body.
                    leg.swinging = false;
                    Vector3 home = FootHome(leg, Vector3.zero);
                    Vector3 outward = Flat(home - rb.position);
                    float splay = Smooth((t - legFailAt[i]) / 0.3f);
                    Vector3 want = home + outward.normalized * Mathf.Min(outward.magnitude, 3f * SizeScale) * 0.8f * splay;
                    if (GroundProbe.Cast(want + Vector3.up * 6f, Vector3.down, 30f, rb, out RaycastHit h, true)) want = h.point;
                    leg.footPos = Vector3.Lerp(leg.footPos, want, 1f - Mathf.Exp(-10f * dt));
                    leg.planted = true;
                    leg.stepT = 1f;
                }
                else if (leg.swinging)
                {
                    leg.stepT += dt / 0.35f;
                    float s = Mathf.Clamp01(leg.stepT);
                    Vector3 p = Vector3.Lerp(leg.stepFrom, leg.stepTo, Smooth(s));
                    p.y = Mathf.Lerp(leg.stepFrom.y, leg.stepTo.y, s) + Mathf.Sin(s * Mathf.PI) * stepHeight * 0.25f;
                    leg.footPos = p;
                    leg.planted = false;
                    if (s >= 1f) { leg.swinging = false; leg.stepT = 1f; Footfall(leg); }
                }
            }
        }
    }
}
