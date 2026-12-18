using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Giant walker. The hull is held up by a heavy, springy "stance" force and
    /// steered with physics. The legs follow a steady gait cycle (legs in
    /// alternating groups, fixed rhythm, stride scaled to speed) solved with
    /// two-bone IK so the feet plant on the ground. There is one walk cycle, always
    /// stepping forward: to go another way the hips turn to face it (the upper body
    /// keeps aiming on its own), so the legs never side-step or back-pedal. Uphill the
    /// hull leans in; downhill it leans back. In the air the legs hold
    /// still poses: crouch before a jump, tucked while rising, trailing while
    /// flying forward, reaching down while falling.
    /// Every footstep thuds, kicks up dust and shakes the camera.
    /// Boost fires jump jets; landing from a jump causes a shockwave.
    ///
    /// Weight (scaling research: a 10-15 m machine walks at well under one step a
    /// second and can't change speed quickly): the hull leans into every change of
    /// speed and direction; each footfall drops the hull a little on bending knees
    /// (a damped spring that overshoots slightly, like a real suspension); the feet
    /// push off on the toes and come down heel first; jumps start with a deep crouch
    /// and thrusters that take a moment to spool up; landings compress the legs in
    /// proportion to the fall and leave the robot briefly sluggish while it recovers;
    /// boosting pitches the body into the thrust.
    /// </summary>
    public partial class WalkerLocomotion : Locomotion
    {
        [System.Serializable]
        public class Leg
        {
            public Transform hip;
            public Transform thigh;
            public Transform knee;
            public Transform shin;
            public Transform foot;
            public float side = 1f;
            [Tooltip("Where the foot rests relative to the hip (local, flat). Zero = just under the hip.")]
            public Vector3 footOffset;
            [Tooltip("Which way the knee bends (local). Zero = forward, like a person.")]
            public Vector3 bendHint;
            [System.NonSerialized] public Vector3 footPos;
            [System.NonSerialized] public Vector3 stepFrom;
            [System.NonSerialized] public Vector3 stepTo;
            [System.NonSerialized] public float stepT = 1f;
            [System.NonSerialized] public bool planted = true;
            [System.NonSerialized] public float phaseOffset;
            [System.NonSerialized] public bool swinging;
            [System.NonSerialized] public Vector3 airPose;
            [System.NonSerialized] public Vector3 lastBend;
            [System.NonSerialized] public Vector3 groundNormal = Vector3.up;   // slope under the planted foot
            [System.NonSerialized] public Vector3 stepNormal = Vector3.up;     // slope where the swinging foot will land
            [System.NonSerialized] public float stance01;                      // 0 just planted .. 1 about to lift

            // ---- Three-joint bird leg (Goliath): thigh, shank (the shin), cannon bone (meta), foot ----
            // The cannon bone stays at a fixed angle to the thigh (a pantograph, as in a bird's leg),
            // so thigh + cannon bone act as one virtual bone and the usual two-bone IK solves the leg.
            public Transform hock;
            public Transform meta;
            [System.NonSerialized] public float birdThigh, birdMeta, birdThighAngle, birdMetaAngle;

            /// <summary>Sets up a bird leg from its rest pose (model space). Returns the virtual bone length.</summary>
            public float SetBirdLeg(Transform hockT, Transform metaT, Vector3 h, Vector3 k, Vector3 hk, Vector3 a)
            {
                hock = hockT; meta = metaT;
                Vector3 t = k - h, m = a - hk, v = t + m;
                Vector3 q = h + v;
                Vector3 ax = Vector3.Cross(v, a - q).normalized;
                birdThigh = t.magnitude;
                birdMeta = m.magnitude;
                birdThighAngle = Vector3.SignedAngle(v, t, ax);
                birdMetaAngle = Vector3.SignedAngle(v, m, ax);
                return v.magnitude;
            }
        }

        public Leg[] legs = new Leg[0];
        public Transform[] jetNozzles = new Transform[0];

        [Header("Body")]
        public float standHeight = 7f;
        public float heightStiffness = 9f;
        public float heightDamping = 10f;
        public float uprightStiffness = 14f;
        public float uprightDamping = 6f;

        [Header("Walking")]
        public float walkSpeed = 7.5f;
        public float acceleration = 3.2f;
        public float turnRate = 0.75f;
        public float strideLength = 4.2f;
        public float stepDuration = 0.55f;
        public float stepHeight = 1.8f;
        public float thighLength = 4.2f;
        public float shinLength = 4.4f;
        [Tooltip("Height of the ankle pivot above the sole.")]
        public float ankleHeight = 0.35f;

        [Header("Gait feel")]
        [Tooltip("0 = a heavy plodding walk; 1 = a light machine that bounds from step to step, still heavy on landing.")]
        public float bounce = 0.3f;

        [Header("Weight")]
        [Tooltip("Degrees of lean per m/s² of acceleration.")]
        public float leanPerAccel = 1.1f;
        public float maxLean = 6f;

        [Header("Jump jets")]
        public float jetAccel = 22f;
        [Tooltip("Heavy walkers: boost is a thruster-assisted charge along the ground instead of a jump.")]
        public bool sprintBoost;
        public float sprintMultiplier = 1.9f;
        public float landingShockSpeed = 7f;

        ParticleSystem[] jets = new ParticleSystem[0];
        AudioSource jetAudio;
        AudioSource humAudio;
        bool grounded = true;
        float groundY;
        Vector3 groundNormal = Vector3.up;
        float airTime;
        float lastFallSpeed;
        int nextLeg;
        float idleTimer;
        float bodyDip;
        float gaitBob;
        float gaitPhase;
        float uphill;
        float jumpCrouch;
        bool boostHeld;
        float weightShift;   // -1 leaning on the left foot, +1 on the right
        float dipVel;        // body-dip spring velocity
        float dipTarget;     // where the dip spring pulls to (crouch before a jump)
        float jetThrottle;   // thrusters spool up and down rather than switching
        float landStun;      // seconds of sluggish control after a hard landing
        float staggerTime;
        Vector3 prevFlatVel, smoothAccel;
        bool legPush;
        bool airJetted;      // the jets lifted it off this time: it is coming down from a jump
        float SizeScale => Mathf.Max(0.6f, standHeight / 7f);
        float gaitBobVel;    // how fast the walk cycle is moving the hull up or down (fed to the stance spring)
        float gaitSurge;     // -1..1: braking on the heel strike, driving on the push-off
        float gaitPitch;     // degrees the hull nods forward with each push-off

        // ---- Ground under the hull (a ring of probes fitted to a plane, so faceted slopes,
        // small rocks and the swap from one planted foot to the other never jolt the body) ----
        float terrainY = float.NaN;
        float terrainVelY;   // how fast the ground under the hull is rising (walking uphill) or falling
        float unsupported;   // seconds the ground has been out of reach (coyote time before "airborne")
        // Slope along the way we're walking: + uphill, - downhill (rise over run).
        float grade;
        // Stride geometry this step: how far ahead a foot lands and how far behind it lifts,
        // worked out from leg length, hip height and the slope, so a foot never has to reach
        // further than the leg can.
        float strideFront = 3f, strideBack = 3f;
        float strideSpeedCap = float.MaxValue;
        float backward01;    // 0 walking forward, 1 walking straight backwards
        float gaitMoving;    // 0 standing .. 1 walking: how much the feet roll through each step
        // ---- Bounding stride and weight transfer ----
        float run01;         // 0 walking .. 1 full-speed bounding stride
        float gaitBobAcc;    // the walk cycle's vertical acceleration, fed forward to the stance spring
        float sway, swayVel, swayAcc;   // sideways shift of the hull over the standing leg (m, m/s, m/s²)
        float walkCrouch;    // knees bend while walking: longer reach, heavier look
        float hipAlign = 1f; // 0 hips facing away from the way it wants to walk .. 1 facing it
        float HipSpread;     // how far out to the side the hips (and feet) sit, on average
        float FootRadius;    // how far the feet stand from the middle of the body
        float slopeRaise;    // the hull rides higher across and up steep ground so no leg folds up under it

        // ---- Landing: the legs take the weight, the machine stops dead and settles, then rises ----
        float landHold, landHoldTotal, landStrength, landNod;
        bool landRiseCued;
        float jetTime;       // seconds the jump jets have been firing

        // ---- The walk cycle, authored as keyframe curves (time, value pairs) over one leg's swing ----
        // Foot height: peels off the toes behind the body and rises early in the swing (the heel
        // kicks up behind, as in a real stride), then skims forward low and comes down on the heel.
        static readonly float[] SwingLift = { 0f, 0f, 0.2f, 0.72f, 0.38f, 1f, 0.6f, 0.72f, 0.84f, 0.25f, 1f, 0f };
        // Foot travel: the knee leads. The thigh swings forward while the foot hangs back folded under
        // it, then the shin swings through fast, reaches and plants.
        static readonly float[] SwingTravel = { 0f, 0f, 0.2f, 0.02f, 0.46f, 0.3f, 0.72f, 0.82f, 0.88f, 0.97f, 1f, 1f };
        // Hull height: vaults up over the standing leg, drops as the swinging foot lands.
        static readonly float[] BodyRise = { 0f, 0.15f, 0.25f, 0.75f, 0.5f, 1f, 0.72f, 0.6f, 0.9f, 0.05f, 1f, -0.15f };
        // Drive along the ground: a shove from the push-off, a check as the heel strikes.
        static readonly float[] Surge = { 0f, 0.7f, 0.2f, 1f, 0.45f, 0.35f, 0.7f, -0.25f, 0.9f, -0.7f, 1f, -0.5f };

        /// <summary>
        /// Reads a keyframe curve with a smooth monotone spline through the keys (Fritsch-Carlson):
        /// it keeps moving through each key instead of easing to a stop at every one, which made the
        /// legs move in stop-start jerks, and it never overshoots between keys.
        /// </summary>
        static float Key(float[] k, float t)
        {
            t = Mathf.Clamp01(t);
            int n = k.Length / 2;
            if (t <= k[0]) return k[1];
            if (t >= k[(n - 1) * 2]) return k[n * 2 - 1];
            int i = 0;
            while (i < n - 2 && t > k[(i + 1) * 2]) i++;
            float x0 = k[i * 2], y0 = k[i * 2 + 1], x1 = k[i * 2 + 2], y1 = k[i * 2 + 3];
            float h = Mathf.Max(1e-4f, x1 - x0);
            float d = (y1 - y0) / h;
            float m0 = Slope(k, i, n), m1 = Slope(k, i + 1, n);
            if (Mathf.Abs(d) < 1e-6f) { m0 = 0f; m1 = 0f; }
            else
            {
                float a = m0 / d, b = m1 / d;
                if (a < 0f) m0 = 0f;
                if (b < 0f) m1 = 0f;
                float s2 = a * a + b * b;
                if (s2 > 9f) { float tau = 3f / Mathf.Sqrt(s2); m0 = tau * a * d; m1 = tau * b * d; }
            }
            float u = (t - x0) / h, u2 = u * u, u3 = u2 * u;
            return (2f * u3 - 3f * u2 + 1f) * y0 + (u3 - 2f * u2 + u) * h * m0 + (-2f * u3 + 3f * u2) * y1 + (u3 - u2) * h * m1;
        }

        /// <summary>The curve's slope at key j: the mean of the segments either side, flat at a peak or dip.</summary>
        static float Slope(float[] k, int j, int n)
        {
            float dl = j > 0 ? (k[j * 2 + 1] - k[j * 2 - 1]) / Mathf.Max(1e-4f, k[j * 2] - k[j * 2 - 2]) : float.NaN;
            float dr = j < n - 1 ? (k[j * 2 + 3] - k[j * 2 + 1]) / Mathf.Max(1e-4f, k[j * 2 + 2] - k[j * 2]) : float.NaN;
            if (float.IsNaN(dl)) return dr;
            if (float.IsNaN(dr)) return dl;
            return dl * dr <= 0f ? 0f : 0.5f * (dl + dr);
        }

        // Knock-down: only a very heavy hit puts a giant on the ground.
        enum Knock { None, Falling, Down, Rising }
        Knock knock = Knock.None;
        float knockT;
        Vector3 knockAway = Vector3.back;
        float lastKnock = -999f;
        bool risePlaced;
        public bool IsKnockedDown => knock != Knock.None;
        bool Biped => legs.Length <= 2;
        float FallTime => Biped ? 1.05f + 0.1f * SizeScale : 0.7f;
        float DownTime => Biped ? 1.3f : 0.9f;
        float RiseTime => Biped ? 2.6f + 0.3f * SizeScale : 2.0f;
        float KnockTilt => Biped ? 64f : (dead ? 14f : 9f);
        float KnockLow => standHeight * (Biped ? 0.4f : (dead ? 0.42f : 0.5f));

        // Destroyed: the last fall, with no getting up.
        bool dead;
        float deadDownTime;
        /// <summary>Destroyed and finished falling: the wreck can be frozen where it lies.</summary>
        public override bool Settled => dead && grounded && (knock == Knock.Down || DeathDown) && deadDownTime > 0.8f;
        // Share of the cycle a foot spends in the air. Walking (as people do) each foot is down for
        // about 60% of the cycle, so both feet are on the ground around each step. Running, each
        // foot is down for a little under half, so between steps there is a brief moment with
        // both feet off the ground: a short float, not a jump (a jog's duty factor is ~0.4-0.45).
        float SwingFraction => Mathf.Lerp(Biped ? 0.40f + 0.03f * bounce : Mathf.Lerp(0.40f, 0.48f, bounce),
                                          Biped ? 0.6f : 0.5f, run01);
        float LegLength => thighLength + shinLength;

        public override bool IsGrounded => grounded;
        /// <summary>Falling, getting up, landing, crouching for a jump or dying: it can't walk now,
        /// so not moving is not being stuck (Unstuck).</summary>
        public bool Busy => dying || knock != Knock.None || landHold > 0f || landStun > 0f || jumpCrouch > 0f;
        /// <summary>The ground speed it is trying to walk at this step (after hills, wading and stride limits).</summary>
        public float ExpectedSpeed { get; private set; }

        /// <summary>
        /// Drive acceleration limit (m/s², off unless the page has ?wacc): with it on, a heavy machine
        /// can't brake or change course at more than a few m/s², instead of the walk's own
        /// up-to-3 g. ?wacc=1 uses the default (3.2 m/s² light .. 2.0 heavy, braking 1.4x);
        /// ?wacc=&lt;number&gt; (any other value, m/s²) sets the light walkers' value (heavier ones get 5/8 of it).
        /// </summary>
        static float wacc = float.NaN;
        static float WaccSetting
        {
            get
            {
                if (float.IsNaN(wacc))
                {
                    string v = PerfStats.Param("wacc");
                    wacc = 0f;
                    if (v != null && v != "0" && v != "off")
                        wacc = v == "1" || v == "" || !float.TryParse(v, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float f) || f <= 0f ? 3.2f : f;
                }
                return wacc;
            }
        }
        /// <summary>Testing readout (?perf): the stance state.</summary>
        public string DebugState => "landHold " + landHold.ToString("F2") + " air " + airTime.ToString("F2") + " unsupported " + unsupported.ToString("F2") + " knock " + knock + " stand " + standHeight.ToString("F1") + " ground " + groundY.ToString("F1");

        void Start()
        {
            // A 30-60 t machine on two or more planted legs: knocks against props and
            // other robots barely tip it. (The upright and lean control below is set as
            // an acceleration, so it is not slowed down by this.)
            if (rb != null) rb.inertiaTensor = rb.inertiaTensor * 5f;
            AssignGaitGroups();
            foreach (var leg in legs) HipSpread += Mathf.Abs(transform.InverseTransformPoint(leg.hip.position).x) + 0.5f * Mathf.Abs(leg.footOffset.x);
            HipSpread /= Mathf.Max(1, legs.Length);
            foreach (var leg in legs)
            {
                Vector3 h = transform.InverseTransformPoint(leg.hip.position) + leg.footOffset;
                FootRadius = Mathf.Max(FootRadius, Mathf.Sqrt(h.x * h.x + h.z * h.z));
            }
            // The upper body aims all the way round on its own: the hips go where it walks.
            var turret = GetComponent<Turret>();
            if (turret != null) turret.maxYaw = 180f;
            // Two legs stand tall, the knees only a little bent (hip to ankle about 0.86 of the
            // leg), as a heavy machine carries its weight on its bones, not its knee actuators.
            if (Biped && legs.Length > 0)
            {
                float hipY = 0f;
                foreach (var leg in legs) hipY += leg.hip.position.y - transform.position.y;
                hipY /= legs.Length;
                float reach = standHeight + hipY - ankleHeight;
                float want = 0.86f * LegLength;
                if (reach > 0f && reach < want) standHeight += want - reach;
            }
            foreach (var leg in legs)
            {
                Vector3 home = FootHome(leg, Vector3.zero);
                leg.footPos = home;
                leg.stepTo = home;
                leg.stepFrom = home;
                leg.stepT = 1f;
                leg.planted = true;
            }

            jets = new ParticleSystem[jetNozzles.Length];
            for (int i = 0; i < jetNozzles.Length; i++)
                jets[i] = Fx.ThrusterFlame(jetNozzles[i], 1.4f, new Color(1f, 0.55f, 0.2f));

            jetAudio = gameObject.AddComponent<AudioSource>();
            GameAudio.Configure3D(jetAudio, 25f, 320f);
            jetAudio.clip = GameAudio.ThrustLoop();
            jetAudio.loop = true;
            jetAudio.volume = 0f;
            jetAudio.Play();

            // No motor hum: a walker is heard through its footfalls, not an engine drone.
        }

        void FixedUpdate()
        {
            float dt = Time.fixedDeltaTime;
            bool boosting = UpdateBoost(BoostInput);
            Vector3 velocity = Compat.GetVelocity(rb);

            // Find the ground under the hull.
            Vector3 probeOrigin = rb.position + Vector3.up * 2f;
            bool hasGround = GroundProbe.Cast(probeOrigin, Vector3.down, standHeight + 4.5f, rb, out RaycastHit hit, true);
            float height = hasGround ? probeOrigin.y - 2f - hit.point.y : float.MaxValue;
            bool wasGrounded = grounded;
            if (hasGround)
            {
                groundY = hit.point.y;
                // The ground the body stands over: a plane fitted to a ring of probes around
                // the hull (a single ray on a faceted slope flicks its normal every metre).
                SampleTerrain(hit.point.y, out float planeY, out Vector3 planeNormal);
                if (float.IsNaN(terrainY) || !wasGrounded || Mathf.Abs(planeY - terrainY) > 6f) { terrainY = planeY; terrainVelY = 0f; }
                float before = terrainY;
                terrainY = Mathf.Lerp(terrainY, planeY, 1f - Mathf.Exp(-18f * dt));
                terrainVelY = Mathf.Lerp(terrainVelY, (terrainY - before) / Mathf.Max(dt, 0.001f), 1f - Mathf.Exp(-10f * dt));
                groundNormal = Vector3.Slerp(groundNormal, planeNormal, 1f - Mathf.Exp(-8f * dt));
                height = probeOrigin.y - 2f - terrainY;
            }

            // On the ground or in the air. Once standing, a walker stays on its feet over
            // bumps, crests and steep faces (a little more slack, and a moment's grace) and is
            // only airborne when the ground has really dropped away or the jets lift it.
            bool jetting = !sprintBoost && (jetThrottle > 0.02f || jumpCrouch > 0f);
            float slack = wasGrounded && !jetting ? Mathf.Max(2.5f, standHeight * 0.3f) : 1.2f;
            bool reach = hasGround && height < standHeight + slack;
            unsupported = reach ? 0f : unsupported + dt;
            grounded = reach || (wasGrounded && !jetting && hasGround && unsupported < 0.12f && height < standHeight + slack * 2f);
            // Jets lit and climbing: the feet have left the ground.
            if (jetting && (velocity.y > 2f || (!wasGrounded && velocity.y > -1f))) grounded = false;

            if (dying)
            {
                UpdateDeath(dt, velocity, hasGround ? height : standHeight, hasGround);
                lastFallSpeed = velocity.y;
                return;
            }
            if (knock != Knock.None)
            {
                UpdateKnock(dt, velocity, hasGround ? height : standHeight);
                lastFallSpeed = velocity.y;
                return;
            }

            // Across a steep slope the uphill hip is much nearer its ground than the middle of the
            // hull is, and that leg would fold up to the chest: ride higher by part of the
            // difference (the downhill leg still reaches). Climbing, a little higher too, so the
            // belly clears the slope ahead.
            // (Spider legs splay out and up anyway, and their downhill legs need all their reach.)
            {
                Vector3 fwd = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
                Vector3 grad = Vector3.ProjectOnPlane(groundNormal, Vector3.up) / Mathf.Max(0.3f, groundNormal.y);
                float gSide = Mathf.Abs(Vector3.Dot(grad, Vector3.Cross(Vector3.up, fwd)));
                float gFwd = Mathf.Abs(Vector3.Dot(grad, fwd));
                float want = grounded ? (Biped ? HipSpread * Mathf.Min(gSide, 1.2f) * 0.45f + standHeight * 0.05f * Mathf.Min(gFwd, 1f) : 0f) : 0f;
                slopeRaise = Mathf.Lerp(slopeRaise, want, 1f - Mathf.Exp(-3f * dt));
            }

            if (grounded)
            {
                // Stance: the legs hold the hull at its height over the ground, firmly enough to
                // carry the walk cycle's rise and fall and the knees giving on every footfall,
                // and damped against the ground's own rise and fall so climbing doesn't bounce.
                float targetHeight = standHeight - bodyDip + gaitBob - walkCrouch + slopeRaise;
                float error = targetHeight - height;
                float k = heightStiffness * 5f;
                float c = 1.7f * Mathf.Sqrt(k) * (heightDamping / 10f);
                float accel = k * error + c * (gaitBobVel + terrainVelY - velocity.y) + Physics.gravity.magnitude + gaitBobAcc;
                // Legs push, they don't pull: the hull can only be let down (a little faster than a
                // free fall when it is stepping down a slope), and the push is capped so no bump
                // can throw 40 tonnes into the air.
                accel = Mathf.Clamp(accel, error < 0f ? -0.4f * Physics.gravity.magnitude : 0f, Physics.gravity.magnitude + (jetting ? 6f : landHold > 0f ? 45f : 22f));
                rb.AddForce(Vector3.up * accel, ForceMode.Acceleration);
            }

            // A blip off the ground (a foot over the gap between two roofs, a kerb) is not a landing:
            // only a real drop or a jump makes it stop on bent knees.
            if (!wasGrounded && grounded && (airTime > 0.3f || -lastFallSpeed > 3f || airJetted)) Land(-lastFallSpeed);
            lastFallSpeed = velocity.y;
            airTime = grounded ? 0f : airTime + dt;

            Vector3 flatForward = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            Vector3 flatVel = new Vector3(velocity.x, 0f, velocity.z);
            Vector3 flatAcc = (flatVel - prevFlatVel) / Mathf.Max(dt, 0.001f);
            prevFlatVel = flatVel;
            // (The side-to-side weight shift is the gait, not a change of course: it doesn't lean the hull.)
            if (grounded) flatAcc -= Vector3.Cross(Vector3.up, Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized) * swayAcc;
            smoothAccel = Vector3.Lerp(smoothAccel, Vector3.ClampMagnitude(flatAcc, 12f), 1f - Mathf.Exp(-5f * dt));

            // Slope along the way we're walking: lean into climbs, back on descents.
            uphill = 0f;
            if (grounded && flatVel.sqrMagnitude > 1f)
                uphill = -Vector3.Dot(Vector3.ProjectOnPlane(groundNormal, Vector3.up), flatVel.normalized);
            grade = grounded && flatVel.sqrMagnitude > 0.25f ? GradeAlong(flatVel) : 0f;
            Vector3 targetUp = Vector3.up;
            if (grounded && flatVel.sqrMagnitude > 1f)
            {
                Vector3 axis = Vector3.Cross(Vector3.up, flatVel.normalized);
                targetUp = Quaternion.AngleAxis(Mathf.Clamp(uphill * 40f, -7f, 7f), axis) * Vector3.up;
            }
            // Heavy side-to-side weight shift onto the standing foot.
            if (grounded)
                targetUp = Quaternion.AngleAxis(-weightShift * (legs.Length <= 2 ? Mathf.Lerp(0.9f, 0.6f, run01) : 0.7f), flatForward) * targetUp;
            // Backing up, the hull leans forward over its knees as a counterweight, feeling for the ground behind.
            if (grounded && backward01 > 0.01f)
                targetUp = Quaternion.AngleAxis(3.5f * backward01 * gaitMoving, Vector3.Cross(Vector3.up, flatForward)) * targetUp;
            // The walk cycle nods the hull forward on each push-off and back as the heel strikes.
            if (grounded && Mathf.Abs(gaitPitch) > 0.01f)
                targetUp = Quaternion.AngleAxis(gaitPitch, Vector3.Cross(Vector3.up, flatForward)) * targetUp;
            // A hard landing pitches the hull forward over its knees, and it rights itself as it rises.
            if (landNod > 0.01f)
                targetUp = Quaternion.AngleAxis(landNod, Vector3.Cross(Vector3.up, flatForward)) * targetUp;
            // Lean into acceleration: forward when setting off, back when braking, inward on turns.
            if (smoothAccel.sqrMagnitude > 0.04f)
            {
                float lean = Mathf.Min(smoothAccel.magnitude * leanPerAccel, maxLean) * (grounded ? 1f : 0.5f);
                targetUp = Quaternion.AngleAxis(lean, Vector3.Cross(Vector3.up, smoothAccel.normalized)) * targetUp;
            }
            // In the air under thrust the body pitches into the push.
            if (!grounded && jetThrottle > 0.1f && commands.hasMove && commands.move.sqrMagnitude > 0.01f)
            {
                Vector3 push = Vector3.ProjectOnPlane(commands.move, Vector3.up).normalized;
                targetUp = Quaternion.AngleAxis(9f * jetThrottle, Vector3.Cross(Vector3.up, push)) * targetUp;
            }

            // Stay upright (or leaning as above), allow yaw. Firm and well damped so it doesn't wobble.
            Vector3 tilt = Vector3.Cross(transform.up, targetUp);
            Vector3 angVel = rb.angularVelocity;
            Vector3 angNoYaw = angVel - Vector3.up * Vector3.Dot(angVel, Vector3.up);
            float uprightScale = grounded ? 1f : 0.6f;
            // Firm and close to critically damped: the body goes where the gait and the
            // leans put it, without swinging back and forth as if hung from a rope.
            float kUp = uprightStiffness * 3f;
            float cUp = 1.9f * Mathf.Sqrt(kUp);
            float off = Vector3.Angle(transform.up, targetUp);
            if (off > 12f) kUp *= 1f + (off - 12f) / 6f; // something shoved it hard: plant the legs and straighten
            rb.AddTorque((tilt * kUp - angNoYaw * cUp) * uprightScale, ForceMode.Acceleration);

            // Walk: push the hull toward the wanted ground speed.
            Vector3 wanted;
            Vector3 travel = Vector3.zero;   // the way the hips should face: where it is walking
            if (commands.hasMove)
            {
                Vector3 m = Vector3.ClampMagnitude(new Vector3(commands.move.x, 0f, commands.move.z), 1f);
                if (m.sqrMagnitude > 0.0025f) travel = m.normalized;
                // One walk cycle, always forward: the hips turn toward where it is going and it only
                // gets going as they come round (a reversal is a stop, a turn on the spot, and off).
                float facing = travel != Vector3.zero ? Vector3.Dot(travel, flatForward) : 1f;
                hipAlign = Smooth((facing - 0.1f) / 0.8f);
                wanted = m * walkSpeed * hipAlign;
            }
            else
            {
                float speedLimit = walkSpeed * (commands.throttle < 0f ? 0.6f : 1f);
                wanted = flatForward * commands.throttle * speedLimit;
            }
            if (jumpCrouch > 0f) wanted *= 0.3f;
            // Momentum from the gait: each push-off drives the hull on, each heel strike checks it.
            if (grounded) wanted *= 1f + gaitSurge * (Biped ? 0.025f + 0.01f * bounce : 0.08f + 0.04f * bounce);
            if (sprintBoost && jetThrottle > 0.01f && grounded)
            {
                // Charge: a longer, faster stride driven by the back thrusters as they spool up.
                if (wanted.sqrMagnitude < 0.01f) wanted = flatForward * walkSpeed;
                wanted *= Mathf.Lerp(1f, sprintMultiplier, jetThrottle);
            }
            if (grounded && wanted.sqrMagnitude > 0.01f)
            {
                // Hills: a heavy machine climbs slowly, short-stepping and leaning in, and comes
                // down a steep face carefully. Its legs also can't stride faster than they can step.
                float g = GradeAlong(wanted);
                wanted *= g > 0f ? Mathf.Lerp(1f, 0.42f, g / 0.9f) : Mathf.Lerp(1f, 0.62f, -g / 0.9f);
                // Wading: the water drags at the legs (never deep enough to stop a machine).
                wanted *= Wading.SpeedFactor(transform.position);
                wanted = Vector3.ClampMagnitude(wanted, strideSpeedCap);
            }
            wanted *= moveScale;
            ExpectedSpeed = wanted.magnitude;
            float control = grounded ? acceleration : acceleration * 0.35f;
            // After a hard landing the legs are busy absorbing it: barely any drive for a moment.
            if (landStun > 0f) control *= 0.25f;
            if (landHold > 0f)
            {
                // Landed: the machine stops dead on its bent legs. The feet bite and the momentum
                // goes into the ground; no drive at all until the legs have taken the weight.
                control = 0f;
                rb.AddForce(-flatVel * Mathf.Lerp(4.5f, 7.5f, landStrength), ForceMode.Acceleration);
            }
            if (staggerTime > 0f) control *= 0.6f;
            // Weight transfer: the hull moves sideways over whichever leg it is standing on.
            bool swaying = grounded && landHold <= 0f && staggerTime <= 0f && knock == Knock.None;
            Vector3 flatRight = Vector3.Cross(Vector3.up, flatForward);
            if (swaying) wanted += flatRight * swayVel;
            Vector3 change = Vector3.ClampMagnitude(wanted - flatVel, 50f) * control;
            float aLim = WaccSetting;
            if (aLim > 0f && grounded)
            {
                // A heavy machine can't stop or swing round on the spot: cap the drive, braking a little harder.
                float aMax = Mathf.Lerp(aLim, aLim * 0.625f, Heavy) * (Vector3.Dot(change, flatVel) < 0f ? 1.4f : 1f);
                change = Vector3.ClampMagnitude(change, aMax);
            }
            if (swaying) change += flatRight * swayAcc;
            rb.AddForce(change, ForceMode.Acceleration);

            // Turn: the hips swing round to face the way it walks (the upper body aims on its own,
            // see Turret). Standing still they stay put. Without a move command (old-style
            // throttle and steer), the steering input turns it.
            float yawRate = Vector3.Dot(rb.angularVelocity, Vector3.up);
            float wantedYaw = commands.steer * turnRate;
            if (travel != Vector3.zero && landHold <= 0f)
            {
                float ang = Vector3.SignedAngle(flatForward, travel, Vector3.up);
                // Straight behind: keep swinging round the way it is already turning.
                if (Mathf.Abs(ang) > 165f && Mathf.Abs(yawRate) > 0.05f) ang = Mathf.Abs(ang) * Mathf.Sign(yawRate);
                // A giant pivots on its feet a little quicker than it can steer a curve at speed.
                float hipRate = Biped ? Mathf.Max(turnRate * 1.5f, 1.25f) : Mathf.Max(turnRate * 1.1f, 1.0f);
                wantedYaw = Mathf.Clamp(ang / 28f, -1f, 1f) * hipRate;
            }
            else if (!commands.hasMove && commands.hasFace && commands.face.sqrMagnitude > 0.0001f)
            {
                float ang = Vector3.SignedAngle(flatForward, Vector3.ProjectOnPlane(commands.face, Vector3.up), Vector3.up);
                wantedYaw = Mathf.Clamp(ang / 30f, -1f, 1f) * turnRate * 1.3f;
            }
            rb.AddTorque(Vector3.up * (wantedYaw - yawRate) * 3f, ForceMode.Acceleration);

            // Jump jets: a short crouch first, then lift off.
            bool boostIn = BoostInput;
            bool pressed = boostIn && !boostHeld;
            boostHeld = boostIn;
            if (!sprintBoost && pressed && grounded && (power != null || Fuel01 > 0.2f) && landStun <= 0f && landHold <= 0f)
            {
                // Anticipation: a heavy machine sinks deep into its knees before it can leave the ground.
                jumpCrouch = 0.2f + 0.08f * SizeScale;
                dipTarget = Mathf.Min(1.3f * SizeScale, standHeight * 0.22f);
                legPush = true;
            }
            if (jumpCrouch > 0f)
            {
                jumpCrouch -= dt;
                if (jumpCrouch <= 0f)
                {
                    dipTarget = 0f;
                    // The legs straighten hard and throw the hull up as the jets light.
                    if (legPush && grounded)
                    {
                        rb.AddForce(Vector3.up * (3.2f + 0.6f * SizeScale), ForceMode.VelocityChange);
                        // The ground takes the push-off: a deep thump as the legs kick.
                        GameAudio.Impact(new Vector3(rb.position.x, groundY, rb.position.z), 0.15f, Heavy);
                        FollowCamera.Shake(0.15f + 0.05f * SizeScale, rb.position, 120f);
                    }
                    legPush = false;
                }
            }
            // Thrusters spool up over a third of a second and wind down a little faster.
            bool thrusting = boosting && (sprintBoost || jumpCrouch <= 0f);
            jetThrottle = Mathf.MoveTowards(jetThrottle, thrusting ? 1f : 0f, dt * (thrusting ? 3f : 4.5f));
            jetTime = thrusting ? jetTime + dt : 0f;
            if (!sprintBoost && thrusting) airJetted = true;
            if (!sprintBoost && jetThrottle > 0.001f && jumpCrouch <= 0f && (boosting || !grounded))
            {
                // Extra push for the first moments of a jump, while the legs are still kicking off.
                float lift = (grounded || jetTime < 0.5f ? jetAccel * 1.6f : jetAccel) * jetThrottle;
                Vector3 push = commands.hasMove ? Vector3.ClampMagnitude(commands.move, 1f) : flatForward * Mathf.Max(0.3f, commands.throttle);
                rb.AddForce(Vector3.up * lift + push * 7f * jetThrottle, ForceMode.Acceleration);
            }

            ApplyExtraGravity(grounded);

            // The body-dip spring: footfalls, landings and hits push it; it settles with a slight overshoot.
            float kDip = 30f / SizeScale;
            // Damped a little more while the legs are soaking up a landing: they sink, hold, and
            // push the weight back up slowly instead of springing.
            float cDip = 2f * (landHold > 0f || landStun > 0f ? 0.95f : 0.5f) * Mathf.Sqrt(kDip);
            dipVel += (-kDip * (bodyDip - dipTarget) - cDip * dipVel) * dt;
            bodyDip += dipVel * dt;
            float maxDip = standHeight * 0.32f;
            if (bodyDip > maxDip) { bodyDip = maxDip; dipVel = Mathf.Min(dipVel, 0f); }
            if (bodyDip < -0.5f) { bodyDip = -0.5f; dipVel = Mathf.Max(dipVel, 0f); }
            landStun -= dt;
            staggerTime -= dt;
            UpdateLanding(dt);
        }

        void Land(float fallSpeed)
        {
            bool fromJump = airJetted && airTime > 0.5f;
            airJetted = false;
            if (fallSpeed < 3f && !fromJump) return;
            Vector3 pos = new Vector3(rb.position.x, groundY, rb.position.z);
            // How hard it came down: from the fall speed (a hop ~0, a drop off a hill 1). Coming
            // down from a jump, the full weight of the machine slams in: always a big landing.
            float strength = Mathf.Clamp01((fallSpeed - 3f) / 17f);
            float impact = fromJump ? Mathf.Max(strength, Mathf.Lerp(0.75f, 1f, strength)) : strength;
            // The weight behind it: bigger robots are far heavier (mass grows with size cubed),
            // so their landings throw more dust, break more ground and boom deeper.
            float mass = Mathf.Pow(SizeScale, 0.75f);
            float huge = fromJump ? 1.35f : 1f;
            // The legs take the impact: the hull keeps sinking on bending knees, low over its
            // legs, holds there while the weight settles, then the hydraulics push it back up
            // (see UpdateLanding).
            // The legs stop the fall: most of the speed goes into the ground in the first instant,
            // the rest into bending knees (the dip spring and the stance below).
            float keep = Mathf.Min(fallSpeed, 4f + 2f * SizeScale);
            float vy = Compat.GetVelocity(rb).y;
            if (vy < -keep) rb.AddForce(Vector3.up * (-keep - vy), ForceMode.VelocityChange);
            dipVel += Mathf.Max(fallSpeed, 6f) * 0.6f;
            dipTarget = Mathf.Lerp(0.12f, 0.29f, impact) * standHeight;
            landStrength = impact;
            landHoldTotal = landHold = Mathf.Lerp(0.45f, 0.95f, impact) * Mathf.Sqrt(SizeScale / 1.4f);
            landRiseCued = false;
            landNod = Mathf.Max(landNod, Mathf.Lerp(3f, 9f, impact));
            jumpCrouch = 0f; legPush = false;
            landStun = landHold + Mathf.Lerp(0.15f, 0.45f, impact);

            // The higher the fall and the heavier the robot, the bigger the boom, the shake,
            // the dust and the broken ground. Even a short hop lands with a real boom; a jump
            // shakes the whole area.
            GameAudio.Impact(pos, Mathf.Lerp(0.4f, 1f, impact), Heavy);
            if (impact > 0.25f) GameAudio.Play(Sfx.MetalHit, pos + Vector3.up * standHeight * 0.5f, Mathf.Lerp(0.35f, 0.85f, impact), 0.5f);
            if (impact > 0.5f)
                GameAudio.Play(Sfx.BigExplosion, pos, Mathf.Lerp(0.35f, 0.9f, (impact - 0.5f) / 0.5f) * Mathf.Lerp(0.8f, 1f, Heavy),
                               Mathf.Lerp(0.7f, 0.5f, Heavy) * Random.Range(0.95f, 1.03f));
            Fx.ImpactDust(pos, (1.4f + 1.6f * impact) * mass * huge, impact);
            if (fromJump || impact > 0.6f)
                Fx.Dust(pos + Vector3.up * standHeight * 0.15f, (2.5f + 3f * impact) * mass * huge);   // the cloud billowing up behind
            FollowCamera.Shake(Mathf.Lerp(0.35f, 1.6f, impact) * huge, pos, (160f + 140f * impact) * Mathf.Sqrt(mass));

            // Clods of earth and broken ground thrown up around the feet.
            if (impact > 0.2f)
            {
                Color dc = Fx.DustTint;
                landPalette[0] = new Color32((byte)(dc.r * 150), (byte)(dc.g * 150), (byte)(dc.b * 150), 255);
                landPalette[1] = new Color32((byte)(dc.r * 110), (byte)(dc.g * 110), (byte)(dc.b * 110), 255);
                landPalette[2] = new Color32((byte)(dc.r * 80), (byte)(dc.g * 80), (byte)(dc.b * 80), 255);
                int count = Mathf.RoundToInt((6f + 34f * impact) * mass * (fromJump ? 1.5f : 1f));
                Rubble.Burst(Rubble.Shape.Chunk, pos + Vector3.up * 0.6f, new Vector3(2.5f, 0.4f, 2.5f) * mass, count, landPalette, 3,
                             0.25f * mass, 0.9f * mass, (8f + 14f * impact) * Mathf.Sqrt(mass), Vector3.zero, 0.85f);
            }

            foreach (var leg in legs)
            {
                Vector3 above = new Vector3(leg.footPos.x, leg.hip.position.y + 2f, leg.footPos.z);
                if (GroundProbe.Cast(above, Vector3.down, 40f, rb, out RaycastHit h, true)) { leg.footPos = h.point; leg.groundNormal = h.normal; }
                else leg.footPos = FootHome(leg, Vector3.zero);
                leg.stepT = 1f;
                leg.stance01 = 0f;
                leg.planted = true;
                leg.swinging = false;
                // Each foot breaks the ground it slams into.
                if (impact > 0.12f) Fx.GroundCrack(leg.footPos, Mathf.Lerp(1.2f, 3.4f, impact) * SizeScale * huge);
            }
            // A hard enough landing caves in the ground between the feet as well.
            if (impact > 0.45f) Fx.GroundCrack(pos, Mathf.Lerp(2.8f, 5.5f, impact) * SizeScale * huge);

            if (fallSpeed > landingShockSpeed || fromJump)
            {
                var self = GetComponent<Damageable>();
                float radius = 18f * Mathf.Sqrt(mass) * huge;
                Explosions.ApplyForce(pos, radius * 1.2f, (10f * impact + 4f) * mass, self);
                foreach (var d in Damageable.All)
                {
                    if (d == self || d.IsDead || (self != null && d.team == self.team)) continue;
                    float dist = Vector3.Distance(d.Center, pos);
                    if (dist < radius) d.TakeDamage(Mathf.Lerp(120f, 20f, dist / radius) * impact, d.Center, self);
                }
            }
        }

        static readonly Color32[] landPalette = new Color32[3];

        /// <summary>
        /// After the impact: the hull hangs low on its bent legs for a moment, then the hydraulics
        /// hiss and push it back up to standing, and only then does it walk on.
        /// </summary>
        void UpdateLanding(float dt)
        {
            landNod = Mathf.MoveTowards(landNod, 0f, dt * (landHold > 0f ? 4f : 10f));
            if (landHold <= 0f) return;
            landHold -= dt;
            if (!landRiseCued && landHold < landHoldTotal * 0.45f)
            {
                landRiseCued = true;
                dipTarget = 0f;
                if (landStrength > 0.2f)
                    GameAudio.Play(Sfx.Hiss, rb.position, Mathf.Lerp(0.12f, 0.3f, landStrength), 0.65f);
            }
            if (landHold <= 0f) dipTarget = 0f;
        }

        /// <summary>
        /// Height and slope of the ground under the hull: probes in a ring around it, the odd
        /// one sitting on a rock or a crate thrown out, the rest fitted to a plane.
        /// </summary>
        readonly float[] ringY = new float[5];
        readonly bool[] ringOk = new bool[5];
        void SampleTerrain(float centreY, out float planeY, out Vector3 normal)
        {
            float r = Mathf.Max(2.5f, standHeight * 0.35f);
            Vector3 f = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            if (f.sqrMagnitude < 0.01f) f = Vector3.forward;
            Vector3 rt = Vector3.Cross(Vector3.up, f);
            Vector3 c = rb.position;
            ringY[0] = centreY; ringOk[0] = true;
            Vector3[] dirs = { f, -f, rt, -rt };
            for (int i = 0; i < 4; i++)
            {
                Vector3 o = c + dirs[i] * r + Vector3.up * (4f + r);
                ringOk[i + 1] = GroundProbe.Cast(o, Vector3.down, standHeight + 12f + 2f * r, rb, out RaycastHit h, true);
                ringY[i + 1] = ringOk[i + 1] ? h.point.y : centreY;
            }
            // A probe landing on something well above the others (a rock, a crate) doesn't count.
            float lowest = ringY[0];
            for (int i = 1; i < 5; i++) if (ringOk[i]) lowest = Mathf.Min(lowest, ringY[i]);
            for (int i = 1; i < 5; i++) if (ringOk[i] && ringY[i] > lowest + 1.6f * r && ringY[i] > centreY + 1.2f * r) ringOk[i] = false;
            float gF = 0f, gR = 0f;
            if (ringOk[1] && ringOk[2]) gF = (ringY[1] - ringY[2]) / (2f * r);
            else if (ringOk[1]) gF = (ringY[1] - centreY) / r;
            else if (ringOk[2]) gF = (centreY - ringY[2]) / r;
            if (ringOk[3] && ringOk[4]) gR = (ringY[3] - ringY[4]) / (2f * r);
            else if (ringOk[3]) gR = (ringY[3] - centreY) / r;
            else if (ringOk[4]) gR = (centreY - ringY[4]) / r;
            // Height at the centre of the fitted plane: the mean of the pairs smooths the facets.
            float sum = centreY, n = 1f;
            if (ringOk[1] && ringOk[2]) { sum += (ringY[1] + ringY[2]) * 0.5f; n += 1f; }
            if (ringOk[3] && ringOk[4]) { sum += (ringY[3] + ringY[4]) * 0.5f; n += 1f; }
            planeY = sum / n;
            Vector3 grad = f * gF + rt * gR;
            normal = new Vector3(-grad.x, 1f, -grad.z).normalized;
        }

        /// <summary>Rise over run of the ground along a direction (+ uphill).</summary>
        float GradeAlong(Vector3 dir)
        {
            dir.y = 0f;
            if (dir.sqrMagnitude < 1e-4f || groundNormal.y < 0.2f) return 0f;
            return -Vector3.Dot(Vector3.ProjectOnPlane(groundNormal, Vector3.up), dir.normalized) / groundNormal.y;
        }

        void Update()
        {
            float dt = Time.deltaTime;
            Vector3 velocity = Compat.GetVelocity(rb);
            Vector3 flatVel = new Vector3(velocity.x, 0f, velocity.z);

            if (dead && humAudio != null) humAudio.volume = Mathf.MoveTowards(humAudio.volume, 0f, dt * 0.3f);
            if (dying) { gaitMoving = 0f; UpdateDeathLegs(dt); }
            else if (knock != Knock.None) UpdateKnockLegs(dt);
            else if (grounded && landHold > 0f) UpdateLanded(dt);
            else if (grounded) UpdateSteps(flatVel, dt);
            else UpdateAirPose(velocity, flatVel, dt);

            foreach (var leg in legs) SolveLeg(leg);

            foreach (var j in jets) Fx.SetRate(j, jetThrottle > 0.05f ? 260f * jetThrottle : 0f);
            if (jetAudio != null) jetAudio.volume = Mathf.MoveTowards(jetAudio.volume, jetThrottle * 0.45f, dt * 4f);
            if (humAudio != null) humAudio.pitch = Mathf.Lerp(0.6f, 0.9f, flatVel.magnitude / walkSpeed);
        }

        /// <summary>
        /// Legs are split into two groups (left/right for two legs, diagonals or tripods for more)
        /// that take turns. One gait phase drives everything, so the rhythm is even at any speed.
        /// </summary>
        void AssignGaitGroups()
        {
            var zs = new System.Collections.Generic.List<float>();
            foreach (var leg in legs)
            {
                float z = Mathf.Round(leg.footOffset.z * 2f) / 2f;
                if (!zs.Contains(z)) zs.Add(z);
            }
            zs.Sort((x, y) => y.CompareTo(x));
            foreach (var leg in legs)
            {
                int zr = zs.IndexOf(Mathf.Round(leg.footOffset.z * 2f) / 2f);
                int sideIdx = leg.side > 0f ? 1 : 0;
                leg.phaseOffset = ((zr + sideIdx) % 2) * 0.5f;
            }
        }

        void UpdateSteps(Vector3 flatVel, float dt)
        {
            float speed = flatVel.magnitude;
            // Turning on the spot the feet have to keep up with the hips swinging round over them.
            float yawFootSpeed = Mathf.Abs(Vector3.Dot(rb.angularVelocity, Vector3.up)) * Mathf.Max(4f, FootRadius);
            float drive = Mathf.Max(speed, yawFootSpeed);

            bool anySwing = false, needSettle = false;
            foreach (var leg in legs)
            {
                if (leg.swinging) anySwing = true;
                else if (Vector3.Distance(Flat(leg.footPos), FootHomeFlat(leg)) > strideLength * 0.3f) needSettle = true;
            }

            Vector3 lv = transform.InverseTransformDirection(flatVel);
            float forwardness = speed > 0.5f ? Mathf.Clamp(lv.z / speed, -1f, 1f) : 1f;
            float sideness = speed > 0.5f ? Mathf.Clamp01(Mathf.Abs(lv.x) / speed) : 0f;
            // (The hips turn to face the way it walks, so this is only ever brief: a shove, a knock.)
            backward01 = Mathf.Lerp(backward01, Mathf.Clamp01(-forwardness), 1f - Mathf.Exp(-4f * dt));
            float moving01 = Mathf.Clamp01(speed / 2.5f);
            gaitMoving = moving01;
            // From about two thirds of full speed on fairly level ground the walk becomes a heavy
            // run: the same stride, weight dropping into each leg, a brief float between steps.
            float runTarget = Mathf.Clamp01((speed / Mathf.Max(1f, walkSpeed * moveScale) - 0.55f) / 0.3f)
                              * Mathf.Clamp01(forwardness * 1.5f - 0.2f) * Mathf.Clamp01(1.4f - Mathf.Abs(GradeAlong(flatVel)) / 0.35f);
            run01 = Mathf.Lerp(run01, runTarget, 1f - Mathf.Exp(-1.5f * dt));
            // Walking, the knees stay a little bent under the weight (people walk on nearly straight
            // legs; a machine this heavy sags a touch more). Not a crouch: that reads as tiptoeing.
            walkCrouch = Mathf.Lerp(walkCrouch, moving01 * (Biped ? 0.012f : 0.035f) * standHeight, 1f - Mathf.Exp(-2.5f * dt));

            // Stride: as long as the legs allow without splaying (the leg swings no further than
            // about 28 degrees either side of straight down walking, 33 running, much as people's do),
            // at a slow, heavy cadence: few big steps that let the weight land on each one.
            Vector3 dir = speed > 0.3f ? flatVel / speed : Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            StrideLimits(GradeAlong(dir), Mathf.Lerp(28f, 33f, run01), out float front, out float back);
            float sf = SwingFraction;
            float dirK = Mathf.Lerp(1f, 0.55f, sideness) * Mathf.Lerp(1f, 0.58f, Mathf.Clamp01(-forwardness));
            float stanceMax = Mathf.Min((front + back) * (Biped ? 0.96f : 0.88f), strideLength * 2.9f * (1f - sf) * 1.6f) * dirK;
            stanceMax = Mathf.Max(stanceMax, 0.8f);
            float minRate = 0.2f;
            float maxRate = 1f / (Mathf.Max(stepDuration, 0.4f) * 2.1f);
            // Climbing or descending, the steps get shorter: so does the pace, rather than
            // scurrying. A heavy machine slows down on a hill.
            maxRate *= Mathf.Lerp(1f, 0.55f, Mathf.Clamp01(Mathf.Abs(GradeAlong(dir)) / 0.7f));
            if (sprintBoost && IsBoosting) maxRate *= 1.45f;
            // Fastest the body can go with these legs: steeper ground, shorter strides, slower walk.
            strideSpeedCap = Mathf.Max(2f, stanceMax * maxRate / (1f - sf) * 1.05f);
            float rate = 0f;
            if (drive > 0.4f) rate = Mathf.Clamp(drive * (1f - sf) / stanceMax, minRate, maxRate);
            else if (anySwing || needSettle) rate = 0.4f;
            // A planted foot left behind (setting off, a shove, a sudden turn) would stretch its
            // leg straight: hurry the rhythm so it lifts and steps before the leg runs out.
            float strain = 0f, legMax = LegLength;
            foreach (var leg in legs)
                if (!leg.swinging)
                    strain = Mathf.Max(strain, Vector3.Distance(leg.hip.position, leg.footPos + Vector3.up * ankleHeight) / legMax);
            if (strain > 0.93f && rate > 0f) rate *= 1f + (strain - 0.93f) * 14f;
            gaitPhase = Mathf.Repeat(gaitPhase + rate * dt, 1f);

            // Foot lift: just enough to clear the ground, as in a real gait (the toe rises to about
            // a seventh of the leg's length early in the swing, then skims forward and reaches).
            // The knee never comes up toward the chest: that is a march, or a leap.
            float lift = (Biped ? Mathf.Min(stepHeight, 0.14f * legMax) : stepHeight * 1.25f) * (1f + Mathf.Clamp01(uphill * 2f) * 0.3f)
                         * Mathf.Lerp(1f, 0.7f, backward01) * Mathf.Lerp(1f, 1.2f, run01);
            // However the ground lies, the ankle stays at least half a leg below the hip, so the
            // thigh never rises much past 60 degrees from hanging straight down.
            float minDrop = (Biped ? 0.5f : 0.15f) * legMax;   // spider legs splay up and out by design
            // The ground the body covers while a foot is down, and where in that a foot lands:
            // the split follows what the legs can reach (on a climb, short ahead and long behind).
            float stanceLen = rate > 0.01f ? Mathf.Min(speed * (1f - sf) / rate, stanceMax) : 0f;
            float frontShare = Mathf.Clamp(front / Mathf.Max(0.01f, front + back) + 0.03f * bounce, 0.2f, 0.8f);
            Vector3 leadLocal = transform.InverseTransformDirection(dir * stanceLen * frontShare);
            leadLocal.y = 0f;
            float rise = -0.15f;   // no foot in the air: the hull sits down on both legs
            float surge = 0f; int swingers = 0;

            foreach (var leg in legs)
            {
                float p = Mathf.Repeat(gaitPhase + leg.phaseOffset, 1f);
                bool inSwing = rate > 0f && p < sf;
                if (inSwing)
                {
                    float s = p / sf;
                    if (!leg.swinging)
                    {
                        leg.swinging = true;
                        leg.planted = false;
                        // It leaves from where the rolled-up foot is (heel raised, on its toes),
                        // not from where it stood flat, so the ankle carries straight on.
                        leg.stepFrom = StanceAnkle(leg) - Vector3.up * ankleHeight;
                    }
                    leg.stepT = s;
                    Vector3 legLead = leadLocal;
                    // Stepping toward the other leg: small step. Stepping outward: moderate.
                    legLead.x *= leg.side * legLead.x < 0f ? 0.3f : 0.55f;
                    // Where it lands: the ground ahead, unless that is up at hip height (a steep bank,
                    // a ledge): then a shorter step, onto ground the leg can stand on.
                    Vector3 lead = transform.TransformDirection(legLead);
                    float hipY = leg.hip.position.y;
                    for (int tries = 0; ; tries++)
                    {
                        leg.stepTo = FootHome(leg, lead, out leg.stepNormal);
                        // Also within the leg's reach (with the knee still a little bent): a foot
                        // sent further would land with the leg locked straight and then snap.
                        bool tooHigh = hipY - (leg.stepTo.y + ankleHeight) < minDrop;
                        bool tooFar = Vector3.Distance(leg.hip.position, leg.stepTo + Vector3.up * ankleHeight) > 0.95f * legMax;
                        if (tries >= 6 || (!tooHigh && !tooFar)) break;
                        lead *= tooHigh ? 0.6f : 0.85f;
                    }
                    // Over the edge of a drop the ground can be out of reach: the foot reaches
                    // as far as the leg goes instead of stretching down to the bottom.
                    Vector3 hipToStep = leg.stepTo + Vector3.up * ankleHeight - leg.hip.position;
                    if (hipToStep.magnitude > legMax)
                        leg.stepTo = leg.hip.position + hipToStep.normalized * legMax - Vector3.up * ankleHeight;
                    // The authored step: the foot peels off behind, rises early, skims through
                    // under the body and reaches, then comes down on the heel.
                    Vector3 pos = Vector3.LerpUnclamped(leg.stepFrom, leg.stepTo, Key(SwingTravel, s));
                    float up = Key(SwingLift, s) * lift * Mathf.Clamp(drive / 3f, 0.45f, 1f);
                    pos.y += up;
                    // Over a crest or up a slope the straight path from foot to foot runs into the
                    // hill: keep the swinging foot above the ground it passes over.
                    if (s > 0.05f && s < 0.95f &&
                        GroundProbe.Cast(new Vector3(pos.x, Mathf.Max(pos.y, hipY) + 2f, pos.z), Vector3.down, standHeight * 2f + 8f, rb, out RaycastHit under, true))
                        pos.y = Mathf.Max(pos.y, under.point.y + 0.15f + up * 0.45f);
                    pos.y = Mathf.Min(pos.y, Mathf.Max(hipY - minDrop - ankleHeight, Mathf.Max(leg.stepTo.y, leg.stepFrom.y)));
                    leg.footPos = pos;
                    // The hull vaults over the standing leg and sinks as the foot comes down.
                    if (swingers == 0) rise = -1f;
                    rise = Mathf.Max(rise, Key(BodyRise, s));
                    surge += Key(Surge, s); swingers++;
                }
                else
                {
                    if (leg.swinging)
                    {
                        leg.swinging = false;
                        leg.stepT = 1f;
                        leg.footPos = leg.stepTo;
                        leg.groundNormal = leg.stepNormal;
                        leg.stance01 = 0f;
                        Footfall(leg);
                    }
                    if (rate > 0f) leg.stance01 = Mathf.Clamp01((p - sf) / (1f - sf));
                }
            }
            // Walking: the hull vaults over each standing leg and sinks between steps (an inverted
            // pendulum), by about 4% of the leg's length, as a person's hips do.
            // (Measured against the hip height for spider legs, which reach far out to the side.)
            float bobRef = Mathf.Min(legMax, standHeight);
            float amp = (Biped ? Mathf.Lerp(0.008f, 0.022f, Mathf.Clamp01(Mathf.Abs(grade) / 0.25f)) : 0.022f) * bobRef * moving01 * Mathf.Lerp(1f, 1.1f, backward01);
            // Running: the weight drops into the leg as it lands (lowest at mid-stance, the knee
            // taking the load), the leg drives it back up and off the toes into a short float, and
            // it comes down on the other leg: about 6% of the leg's length from low to high.
            float u = Mathf.Repeat((gaitPhase - sf) * 2f, 1f);   // 0 = a foot lands .. 1 = the next one lands
            float runRise = RunRise(u, 2f * (1f - sf));
            float runAmp = (Biped ? 0.038f : 0.034f) * bobRef * moving01;   // running it does leave the ground a little each stride
            float wantBob = Mathf.Lerp(rise * amp, runRise * runAmp, run01);
            float newBob = Mathf.Lerp(gaitBob, wantBob, 1f - Mathf.Exp(-14f * dt));
            float newBobVel = dt > 0f ? (newBob - gaitBob) / dt : 0f;
            gaitBobAcc = Mathf.Lerp(gaitBobAcc, Mathf.Clamp(dt > 0f ? (newBobVel - gaitBobVel) / dt : 0f, -18f, 18f), 1f - Mathf.Exp(-20f * dt));
            gaitBobVel = newBobVel;
            gaitBob = newBob;
            UpdateSway(rate, sf, moving01, dt);
            float wantSurge = swingers > 0 ? surge / swingers * moving01 : 0f;
            gaitSurge = Mathf.Lerp(gaitSurge, wantSurge, 1f - Mathf.Exp(-12f * dt));
            // The hull nods into each push-off (backing up, it rocks back over the reaching leg).
            gaitPitch = gaitSurge * (Biped ? 0.3f + 0.15f * bounce : 1.1f + 0.6f * bounce) * Mathf.Lerp(1f, -0.6f, backward01);
        }

        /// <summary>Hull height through one step of the bounding stride (-1 deepest .. +1 highest).</summary>
        static float RunRise(float u, float stance)
        {
            if (u < stance)
            {
                // Foot down: the weight drops into the knee, then the leg straightens and drives it up.
                float x = u / stance;
                return -Mathf.Sin(Mathf.PI * Mathf.Pow(x, 0.85f)) + 0.6f * Smooth((x - 0.5f) / 0.5f);
            }
            // Both feet off the ground: carried up a little further, then down onto the next foot.
            float v = (u - stance) / Mathf.Max(0.01f, 1f - stance);
            return Mathf.Lerp(0.6f, 0f, v) + 1.4f * v * (1f - v);
        }

        /// <summary>
        /// The hull's weight moves sideways onto the standing leg, peaking as the body passes over
        /// that foot, and rolls with it. Worked out from the gait rhythm, so position, speed and
        /// acceleration all agree and the physics can follow it exactly.
        /// </summary>
        void UpdateSway(float rate, float sf, float moving01, float dt)
        {
            float s = 0f, ds = 0f, n = 0f, lat = 0f, roll = 0f;
            float mid = (sf + 1f) * 0.5f;                  // middle of a leg's stance
            float w = 2f * Mathf.PI;
            foreach (var leg in legs)
            {
                float p = Mathf.Repeat(gaitPhase + leg.phaseOffset, 1f);
                s += leg.side * Mathf.Cos(w * (p - mid));
                ds += -leg.side * Mathf.Sin(w * (p - mid)) * w * rate;
                // The roll is asked for a little early: the hull takes a moment to tip over.
                roll += leg.side * Mathf.Cos(w * (p - mid + 0.12f));
                n += 1f;
                lat += Mathf.Abs(transform.InverseTransformPoint(leg.hip.position).x);
            }
            if (n < 1f) return;
            s /= n; ds /= n; lat /= n; roll /= n;
            // Two legs: the whole hull shifts well over each foot. More legs: a slight shift.
            // Running, the feet land nearer the middle and the shift is smaller.
            float amp = lat * (Biped ? Mathf.Lerp(0.07f, 0.045f, run01) : 0.07f) * Mathf.Lerp(1f, 1.15f, backward01) * moving01;
            float k = rate > 0.01f ? 1f : 0f;
            sway = s * amp * k;
            swayVel = Mathf.Lerp(swayVel, ds * amp * k, 1f - Mathf.Exp(-20f * dt));
            swayAcc = Mathf.Lerp(swayAcc, -w * w * rate * rate * sway, 1f - Mathf.Exp(-20f * dt));
            float wantShift = Mathf.Clamp(roll * moving01 * k, -1f, 1f);
            weightShift = Mathf.Lerp(weightShift, wantShift, 1f - Mathf.Exp(-8f * dt));
        }

        /// <summary>
        /// How far ahead of and behind its hip a foot can stand on ground sloping by
        /// <paramref name="g"/> (rise over run, + uphill) without the leg straining to full
        /// stretch, or the foot ending up level with the hip on a climb.
        /// </summary>
        void StrideLimits(float g, float maxSwingDeg, out float front, out float back)
        {
            float ty = float.IsNaN(terrainY) ? groundY : terrainY;
            float h = 0f, lat = 0f, along = 0f;
            foreach (var leg in legs)
            {
                h += leg.hip.position.y - ty - ankleHeight;
                lat += Mathf.Abs(leg.footOffset.x);
                along += Mathf.Abs(leg.footOffset.z);
            }
            int n = Mathf.Max(1, legs.Length);
            h = Mathf.Max(1f, h / n); lat /= n; along /= n;
            float reach = (thighLength + shinLength) * 0.97f;
            float r2 = Mathf.Max(1f, reach * reach - lat * lat);
            // |(x, h - g x)| <= reach  ->  (1 + g²) x² - 2 h g x + h² - r² <= 0
            float a = 1f + g * g;
            float disc = r2 * a - h * h;
            float root = Mathf.Sqrt(Mathf.Max(0f, disc));
            front = Mathf.Max(0.4f, (h * g + root) / a);
            back = Mathf.Max(0.4f, (root - h * g) / a);
            // The leg swings no further than maxSwingDeg either side of straight down (hip to
            // ankle), measured against the slope: |x| / (h - g x) <= tan.
            // (Spider legs splay out from the body by design, so this is for legs that hang under it.)
            if (Biped)
            {
                float tan = Mathf.Tan(maxSwingDeg * Mathf.Deg2Rad);
                front = Mathf.Min(front, h * tan / Mathf.Max(0.2f, 1f + g * tan));
                back = Mathf.Min(back, h * tan / Mathf.Max(0.2f, 1f - g * tan));
            }
            // The foot also stays well below the hip: knees can't fold up past the hull.
            float keepBelow = Mathf.Max(0.5f, h - 0.5f * (thighLength + shinLength));
            if (g > 0.05f) front = Mathf.Min(front, keepBelow / g);
            if (g < -0.05f) back = Mathf.Min(back, keepBelow / -g);
            // Spider legs rest ahead of or behind their hips: that much of the reach is used up
            // one way, so take it off both (the gait is the same whichever way it walks).
            front = Mathf.Max(0.4f, front - along);
            back = Mathf.Max(0.4f, back - along);
        }

        /// <summary>Holds the legs where they landed while the machine absorbs a landing.</summary>
        void UpdateLanded(float dt)
        {
            float k = 1f - Mathf.Exp(-8f * dt);
            gaitBob = Mathf.Lerp(gaitBob, 0f, k); gaitBobVel = 0f; gaitBobAcc = 0f; swayVel = 0f; swayAcc = 0f; run01 = 0f;
            gaitSurge = Mathf.Lerp(gaitSurge, 0f, k); gaitPitch = Mathf.Lerp(gaitPitch, 0f, k);
            weightShift = Mathf.Lerp(weightShift, 0f, k);
            walkCrouch = Mathf.Lerp(walkCrouch, 0f, 1f - Mathf.Exp(-2f * dt));
            gaitMoving = 0f;
            foreach (var leg in legs) { leg.planted = true; leg.swinging = false; leg.stepT = 1f; leg.stance01 = 0f; }
        }

        /// <summary>Still leg poses in the air, held relative to the hull and blended smoothly.</summary>
        void UpdateAirPose(Vector3 velocity, Vector3 flatVel, float dt)
        {
            gaitBob = 0f; gaitBobVel = 0f; gaitSurge = 0f; gaitPitch = 0f; gaitBobAcc = 0f;
            weightShift = 0f; gaitMoving = 0f; swayVel = 0f; swayAcc = 0f;
            float reach = thighLength + shinLength;
            Vector3 localVel = transform.InverseTransformDirection(flatVel);
            foreach (var leg in legs)
            {
                if (leg.planted || leg.swinging)
                {
                    // Just left the ground: start from where the foot is.
                    leg.airPose = transform.InverseTransformPoint(leg.footPos);
                    leg.planted = false;
                    leg.swinging = false;
                }
                Vector3 hip = transform.InverseTransformPoint(leg.hip.position);
                Vector3 spread = leg.footOffset == Vector3.zero
                    ? new Vector3(leg.side * 0.35f, 0f, 0f)
                    : new Vector3(leg.footOffset.x * 0.75f, 0f, leg.footOffset.z * 0.75f);
                Vector3 pose;
                if (IsBoosting && localVel.magnitude > 4f)
                {
                    // Flying forward: legs trail behind the motion.
                    Vector3 back = -localVel.normalized * reach * 0.3f;
                    pose = hip + spread + new Vector3(back.x, -reach * 0.74f, back.z);
                }
                else if (velocity.y > 1.5f)
                    pose = hip + spread * 0.8f + new Vector3(0f, -reach * 0.58f, reach * 0.1f); // tucked, rising
                else
                    pose = hip + spread + new Vector3(0f, -reach * 0.88f, reach * 0.04f); // reaching down to land
                leg.airPose = Vector3.Lerp(leg.airPose, pose, 1f - Mathf.Exp(-6f * dt));
                leg.footPos = transform.TransformPoint(leg.airPose);
                leg.stepT = 1f;
            }
        }

        /// <summary>0 for the lightest walkers, 1 for the giants: how deep their footfalls boom.</summary>
        float Heavy => Mathf.Clamp01((SizeScale - 0.6f) / 0.9f);

        void Footfall(Leg leg)
        {
            leg.planted = true;
            Vector3 p = leg.footPos;
            // A low boom with every footfall: bigger machines sound deeper.
            float heavy = Heavy;
            float pace = Mathf.Clamp01(new Vector3(Compat.GetVelocity(rb).x, 0f, Compat.GetVelocity(rb).z).magnitude / Mathf.Max(1f, walkSpeed));
            GameAudio.Impact(p, 0f, heavy);
            Fx.Dust(p, (1.0f + 0.6f * heavy + 0.4f * bounce * pace) * Fx.FootDust);
            FollowCamera.Shake((0.025f + 0.02f * SizeScale) * (1f + 0.3f * bounce * pace), p, 100f);
            // The hull settles under its weight on every footfall (heavier robots, harder steps;
            // bouncy ones come down from higher and sink deeper).
            dipVel += (Biped ? 0.45f : 1f) * (0.35f + 0.4f * pace) * SizeScale * (1f + 0.2f * bounce) * Mathf.Lerp(1f, 0.6f, run01) * Mathf.Lerp(1f, 1.4f, backward01);
            Explosions.ApplyForce(p, 5f, 3f, GetComponent<Damageable>());
            // The foot comes down on whatever is under it: a car, a lamp post, a fence.
            if (Crushables.Instance != null) Crushables.Instance.StepOn(p, Mathf.Max(1.5f, 1.2f * SizeScale), rb.position);
        }

        Vector3 FootHome(Leg leg, Vector3 lead) => FootHome(leg, lead, out _);

        /// <summary>Where the foot rests, flat (y = 0): the same x and z as FootHome with no lead,
        /// without the ground ray (the ray only finds the height).</summary>
        Vector3 FootHomeFlat(Leg leg)
        {
            Vector3 flatForward = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            Vector3 flatRight = Vector3.Cross(Vector3.up, flatForward);
            Vector3 offset = leg.footOffset == Vector3.zero
                ? flatRight * leg.side * 0.4f
                : flatRight * leg.footOffset.x + flatForward * leg.footOffset.z;
            return Flat(leg.hip.position + offset);
        }

        Vector3 FootHome(Leg leg, Vector3 lead, out Vector3 normal)
        {
            normal = Vector3.up;
            Vector3 hip = leg.hip.position;
            Vector3 flatForward = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            Vector3 flatRight = Vector3.Cross(Vector3.up, flatForward);
            Vector3 offset = leg.footOffset == Vector3.zero
                ? flatRight * leg.side * 0.4f
                : flatRight * leg.footOffset.x + flatForward * leg.footOffset.z;
            // Start well above the hip: on a steep climb the ground ahead is higher than the hip.
            Vector3 start = hip + offset + lead + Vector3.up * (4f + lead.magnitude);
            if (GroundProbe.Cast(start, Vector3.down, 34f + 2f * lead.magnitude, rb, out RaycastHit hit, true))
            {
                normal = hit.normal;
                return hit.point;
            }
            return new Vector3(start.x, groundY, start.z);
        }

        static Vector3 Flat(Vector3 v) => new Vector3(v.x, 0f, v.z);

        // Foot pitch through the swing (degrees, + toes down): rolled up on the toes as it leaves,
        // tipping level as it swings through, toes raised to reach, and down on the heel.
        static readonly float[] FootPitch = { 0f, 26f, 0.18f, 34f, 0.5f, 4f, 0.82f, -16f, 1f, -7f };

        /// <summary>
        /// The foot through its stance: it slaps flat after the heel strike, carries the weight,
        /// then the heel lifts and the machine levers itself forward over the toes. Backing up,
        /// it is the other way round: toes first, and the toes peel up as the foot leaves.
        /// </summary>
        float StancePitch(Leg leg)
        {
            float sp = leg.stance01;
            float slap = -7f * (1f - Smooth(sp / 0.12f));
            float heel = 26f * Smooth((sp - 0.6f) / 0.4f);
            return (slap + heel) * gaitMoving * Mathf.Lerp(1f, -0.7f, backward01);
        }

        /// <summary>Where the ankle of a planted foot is, with the foot rolled on its toe or heel.</summary>
        Vector3 StanceAnkle(Leg leg)
        {
            Vector3 ankle = leg.footPos + Vector3.up * ankleHeight;
            if (!grounded) return ankle;
            float pitch = StancePitch(leg);
            if (Mathf.Abs(pitch) <= 0.1f) return ankle;
            Vector3 flatForward = Vector3.ProjectOnPlane(transform.forward, Vector3.up);
            Quaternion yaw = Quaternion.LookRotation(flatForward.sqrMagnitude > 0.001f ? flatForward : Vector3.forward, Vector3.up);
            Quaternion ground = Quaternion.FromToRotation(Vector3.up, leg.groundNormal) * yaw;
            Quaternion footRot = ground * Quaternion.Euler(pitch, 0f, 0f);
            float toe = Mathf.Max(0.6f, ankleHeight * 0.95f);
            Vector3 pivot = leg.footPos + ground * new Vector3(0f, 0f, pitch > 0f ? toe : -toe * 0.8f);
            return pivot + (footRot * Quaternion.Inverse(ground)) * (ankle - pivot);
        }

        /// <summary>Two-bone IK: places thigh, knee, shin and foot between hip and foot target.</summary>
        void SolveLeg(Leg leg)
        {
            Vector3 hip = leg.hip.position;
            Vector3 flatForward = Vector3.ProjectOnPlane(transform.forward, Vector3.up);
            Quaternion yaw = Quaternion.LookRotation(flatForward.sqrMagnitude > 0.001f ? flatForward : Vector3.forward, Vector3.up);
            Vector3 footTarget = leg.footPos + Vector3.up * ankleHeight;
            Quaternion footRot;
            if (leg.planted && grounded)
            {
                Quaternion ground = Quaternion.FromToRotation(Vector3.up, leg.groundNormal) * yaw;
                float pitch = StancePitch(leg);
                footRot = ground * Quaternion.Euler(pitch, 0f, 0f);
                if (Mathf.Abs(pitch) > 0.1f)
                {
                    // The foot rolls about its toe (heel lifting) or its heel (toes lifting):
                    // the ankle rises with it and the leg straightens into the push.
                    float toe = Mathf.Max(0.6f, ankleHeight * 0.95f);
                    Vector3 pivot = leg.footPos + ground * new Vector3(0f, 0f, pitch > 0f ? toe : -toe * 0.8f);
                    footTarget = pivot + (footRot * Quaternion.Inverse(ground)) * (footTarget - pivot);
                }
            }
            else if (!grounded || leg.planted)
                footRot = yaw * Quaternion.Euler(8f, 0f, 0f);
            else
            {
                // Toe-off then heel strike, tilted from the slope it left to the slope it lands on.
                Quaternion slope = Quaternion.Slerp(Quaternion.FromToRotation(Vector3.up, leg.groundNormal),
                                                    Quaternion.FromToRotation(Vector3.up, leg.stepNormal), Smooth(leg.stepT));
                float pitch = Key(FootPitch, leg.stepT) * Mathf.Lerp(0.5f, 1f, gaitMoving) * Mathf.Lerp(1f, -0.7f, backward01);
                footRot = slope * yaw * Quaternion.Euler(pitch, 0f, 0f);
            }

            Vector3 toFoot = footTarget - hip;
            float maxReach = thighLength + shinLength - 0.05f;
            float d = Mathf.Clamp(toFoot.magnitude, 0.5f, maxReach);
            Vector3 dir = toFoot.sqrMagnitude > 0.0001f ? toFoot.normalized : -transform.up;
            Vector3 foot = hip + dir * d;

            float a = (thighLength * thighLength - shinLength * shinLength + d * d) / (2f * d);
            float h = Mathf.Sqrt(Mathf.Max(0f, thighLength * thighLength - a * a));
            Vector3 hint = leg.bendHint == Vector3.zero ? transform.forward : transform.TransformDirection(leg.bendHint);
            // Which way the knee points. When the leg lines up with the hint (a foot far ahead
            // up a slope) the projection vanishes and would flip the knee: hold the last one.
            Vector3 bend = Vector3.ProjectOnPlane(hint, dir);
            if (leg.lastBend.sqrMagnitude > 0.5f)
            {
                Vector3 prev = Vector3.ProjectOnPlane(leg.lastBend, dir);
                float w = Mathf.Clamp01((bend.magnitude - 0.15f) / 0.25f);
                bend = Vector3.Lerp(prev.normalized, bend.normalized, w);
            }
            bend = bend.sqrMagnitude > 1e-6f ? bend.normalized : Vector3.ProjectOnPlane(transform.forward, dir).normalized;
            leg.lastBend = bend;
            Vector3 knee = hip + dir * a + bend * h;

            if (leg.meta != null)
            {
                // Bird leg: "knee" above is the end of the virtual bone (thigh + cannon bone).
                Vector3 v = knee - hip;
                Vector3 ax = Vector3.Cross(v, foot - knee);
                ax = ax.sqrMagnitude > 1e-6f ? ax.normalized : transform.right;
                Vector3 vd = v.normalized;
                Vector3 realKnee = hip + Quaternion.AngleAxis(leg.birdThighAngle, ax) * vd * leg.birdThigh;
                Vector3 hock = foot - Quaternion.AngleAxis(leg.birdMetaAngle, ax) * vd * leg.birdMeta;
                PlaceSegment(leg.thigh, hip, realKnee);
                PlaceSegment(leg.shin, realKnee, hock);
                PlaceSegment(leg.meta, hock, foot);
                if (leg.knee != null) { leg.knee.position = realKnee; leg.knee.rotation = transform.rotation; }
                if (leg.hock != null) { leg.hock.position = hock; leg.hock.rotation = transform.rotation; }
            }
            else
            {
                PlaceSegment(leg.thigh, hip, knee);
                PlaceSegment(leg.shin, knee, foot);
                if (leg.knee != null) leg.knee.position = knee;
                if (leg.knee != null) leg.knee.rotation = transform.rotation;
            }

            if (leg.foot != null)
            {
                leg.foot.position = foot;
                leg.foot.rotation = footRot;
            }
        }

        // =====================================================================
        // Knock-down and getting up
        // =====================================================================

        /// <summary>
        /// A very heavy hit can put the robot on the ground. Returns false when it can't
        /// fall right now (in the air, already down, or it got up only moments ago).
        /// </summary>
        public bool KnockDown(Vector3 awayFromHit)
        {
            if (knock != Knock.None || !grounded || Time.time - lastKnock < 20f) return false;
            StartFall(awayFromHit);
            return true;
        }

        /// <summary>
        /// The robot is destroyed. Already on the ground from a knock-down: it never gets up.
        /// Otherwise it fights its failing legs before it goes down (see WalkerDeath.cs).
        /// </summary>
        public override void Collapse(Vector3 awayFromHit)
        {
            dead = true;
            deadDownTime = 0f;
            if (knock == Knock.Down || knock == Knock.Falling) return;
            if (knock == Knock.Rising) { StartFall(awayFromHit); return; }
            BeginDeath(awayFromHit);
        }

        void StartFall(Vector3 awayFromHit)
        {
            awayFromHit.y = 0f;
            if (awayFromHit.sqrMagnitude < 0.01f) awayFromHit = -transform.forward;
            knockAway = awayFromHit.normalized;
            if (!Biped)
            {
                // Legged bodies drop onto their belly and roll a little away from the hit.
                Vector3 side = Vector3.Dot(knockAway, transform.right) >= 0f ? transform.right : -transform.right;
                knockAway = Vector3.ProjectOnPlane(side, Vector3.up).normalized;
            }
            knock = Knock.Falling;
            knockT = 0f;
            lastKnock = Time.time;
            jumpCrouch = 0f; legPush = false; dipTarget = 0f; jetThrottle = 0f;
            foreach (var leg in legs) { leg.swinging = false; leg.stepT = 1f; leg.planted = true; }
            GameAudio.Play(Sfx.Hiss, transform.position + Vector3.up * standHeight, 0.1f, 0.7f);
        }

        static float Smooth(float x) { x = Mathf.Clamp01(x); return x * x * (3f - 2f * x); }

        /// <summary>
        /// The scripted part of a fall. Physics still carries the hull (it can be pushed and
        /// it lands on whatever is there); these springs only say where the body is heading:
        /// gravity takes it down faster and faster, it hits the ground, lies there a moment,
        /// then gets up the way its body allows.
        /// Two legs: it goes over backwards or sideways onto its back and hips, rolls up onto
        /// its knees with the feet pulled in under it, then pushes up to standing.
        /// More legs: the legs buckle outwards and the belly drops; then the legs walk back in
        /// under the body and lift it.
        /// </summary>
        void UpdateKnock(float dt, Vector3 velocity, float height)
        {
            knockT += dt;
            float tilt, low;
            switch (knock)
            {
                case Knock.Falling:
                {
                    float u = knockT / FallTime;
                    float g = u * u; // speeds up like a fall
                    tilt = KnockTilt * g;
                    low = Mathf.Lerp(0f, 1f, g);
                    if (u >= 1f)
                    {
                        knock = Knock.Down; knockT = 0f;
                        Vector3 pos = rb.worldCenterOfMass;
                        pos.y = groundY;
                        GameAudio.Impact(pos, dead ? 1f : 0.75f, Heavy);
                        GameAudio.Play(Sfx.MetalHit, pos, 1f, 0.6f);
                        Fx.Dust(pos, 4f * SizeScale);
                        Fx.Dust(pos + knockAway * standHeight * 0.5f, 3f * SizeScale);
                        FollowCamera.Shake(0.7f, pos, 140f);
                        dipVel = 0f; bodyDip = 0f;
                    }
                    break;
                }
                case Knock.Down:
                {
                    // Settled on the ground; a small rebound right after the impact.
                    float bounce = Mathf.Sin(Mathf.Clamp01(knockT / 0.35f) * Mathf.PI) * 0.06f;
                    tilt = KnockTilt * (1f - bounce);
                    low = 1f - bounce * 0.5f;
                    if (dead) { deadDownTime += dt; break; }
                    if (knockT >= DownTime)
                    {
                        knock = Knock.Rising; knockT = 0f; risePlaced = false;
                        GameAudio.Play(Sfx.Hiss, transform.position, 0.1f, 0.8f);
                    }
                    break;
                }
                default:
                {
                    float u = knockT / RiseTime;
                    if (Biped)
                    {
                        // 0-40%: roll up onto the knees, feet drawn in. 40-100%: push up to stand.
                        float a = Smooth(u / 0.4f), b = Smooth((u - 0.4f) / 0.6f);
                        tilt = KnockTilt * Mathf.Lerp(1f, 0.28f, a) * (1f - b);
                        low = Mathf.Lerp(1f, 0.82f, a) * (1f - b);
                    }
                    else
                    {
                        // 0-45%: legs walk back in under the body. 45-100%: lift.
                        float a = Smooth(u / 0.45f), b = Smooth((u - 0.45f) / 0.55f);
                        tilt = KnockTilt * (1f - a);
                        low = 1f - b;
                    }
                    if (u >= 0.4f && !risePlaced)
                    {
                        risePlaced = true;
                    }
                    if (u >= 1f)
                    {
                        knock = Knock.None;
                        terrainY = float.NaN;
                        foreach (var leg in legs) { leg.planted = true; leg.swinging = false; leg.stepT = 1f; }
                        GameAudio.Impact(new Vector3(transform.position.x, groundY, transform.position.z), 0.2f, Heavy);
                    }
                    break;
                }
            }

            // Height: the hull drops from standing to resting on its hips/belly.
            float target = Mathf.Lerp(standHeight, KnockLow, low);
            float k = 14f, c = 2f * Mathf.Sqrt(k);
            float acc = k * (target - height) - c * velocity.y + Physics.gravity.magnitude * (knock == Knock.Falling ? 0.75f : 1f);
            rb.AddForce(Vector3.up * Mathf.Max(0f, acc), ForceMode.Acceleration);

            // Tilt toward the way it is falling (and back up when it rises).
            Vector3 axis = Vector3.Cross(Vector3.up, knockAway);
            Vector3 targetUp = Quaternion.AngleAxis(tilt, axis) * Vector3.up;
            Vector3 err = Vector3.Cross(transform.up, targetUp);
            Vector3 av = rb.angularVelocity;
            float kt = 30f, ct = 2f * Mathf.Sqrt(kt);
            rb.AddTorque(err * kt - av * ct, ForceMode.Acceleration);

            // No walking while down: the feet grip and the body drifts to a stop.
            Vector3 flatVel = new Vector3(velocity.x, 0f, velocity.z);
            Vector3 drift = knock == Knock.Falling ? knockAway * Mathf.Lerp(1.5f, 0f, knockT / FallTime) : Vector3.zero;
            rb.AddForce((drift - flatVel) * 3f, ForceMode.Acceleration);
            jetThrottle = 0f;
        }

        /// <summary>Where the feet go while the robot is down or getting up.</summary>
        void UpdateKnockLegs(float dt)
        {
            gaitBob = 0f; weightShift = 0f; gaitMoving = 0f;
            float u = knock == Knock.Rising ? knockT / RiseTime : 0f;
            foreach (var leg in legs)
            {
                Vector3 home = FootHome(leg, Vector3.zero);
                Vector3 hip = leg.hip.position;
                Vector3 outward = Vector3.ProjectOnPlane(home - new Vector3(transform.position.x, home.y, transform.position.z), Vector3.up);
                if (Biped)
                {
                    if (knock == Knock.Rising)
                    {
                        // Draw each foot back in under the hips, one after the other, then plant it.
                        float start = leg.side > 0f ? 0.05f : 0.18f;
                        float s = Mathf.Clamp01((u - start) / 0.22f);
                        if (s > 0f && s < 1f && !leg.swinging) { leg.swinging = true; leg.stepFrom = leg.footPos; }
                        if (leg.swinging)
                        {
                            Vector3 to = home;
                            Vector3 p = Vector3.Lerp(leg.stepFrom, to, Smooth(s));
                            p.y = Mathf.Lerp(leg.stepFrom.y, to.y, s) + Mathf.Sin(s * Mathf.PI) * stepHeight * 0.4f;
                            leg.footPos = p;
                            leg.stepT = s;
                            leg.planted = false;
                            if (s >= 1f) { leg.swinging = false; leg.planted = true; leg.stepT = 1f; Footfall(leg); }
                        }
                    }
                    // Falling and lying: the feet stay where they were; the knees fold as the hips come down.
                }
                else
                {
                    // Legs buckle outwards as the belly drops, and walk back in to lift it.
                    float splay = knock == Knock.Falling ? Smooth(knockT / FallTime) : knock == Knock.Down ? 1f : 1f - Smooth(u / 0.45f);
                    Vector3 want = home + outward.normalized * Mathf.Min(outward.magnitude, 3f * SizeScale) * (dead ? 0.75f : 0.45f) * splay;
                    if (GroundProbe.Cast(want + Vector3.up * 6f, Vector3.down, 30f, rb, out RaycastHit h, true)) want = h.point;
                    float rate = knock == Knock.Rising ? 4f : 6f;
                    leg.footPos = Vector3.Lerp(leg.footPos, want, 1f - Mathf.Exp(-rate * dt));
                    leg.planted = true;
                }
            }
        }

        /// <summary>A hit: the knees give a little and drive falters; a big hit forces a recovery step.</summary>
        public void Stagger(Vector3 awayFromHit, float severity)
        {
            dipVel += severity * 1.1f;
            staggerTime = Mathf.Max(staggerTime, 0.25f * severity);
            weightShift = Mathf.Clamp(weightShift + Vector3.Dot(awayFromHit, transform.right) * severity * 0.8f, -1f, 1f);
        }

        /// <summary>Stands the legs on the ground without physics (for the hangar preview).</summary>
        public void PoseLegs()
        {
            if (rb == null) rb = GetComponent<Rigidbody>();
            foreach (var leg in legs)
            {
                leg.footPos = FootHome(leg, Vector3.zero);
                leg.planted = true;
                leg.stepT = 1f;
                SolveLeg(leg);
            }
        }

        void PlaceSegment(Transform seg, Vector3 from, Vector3 to)
        {
            if (seg == null) return;
            Vector3 v = to - from;
            seg.position = (from + to) * 0.5f;
            if (v.sqrMagnitude > 0.0001f) seg.rotation = Quaternion.LookRotation(v, transform.forward);
        }

        protected override void OnDisable()
        {
            base.OnDisable();
            foreach (var j in jets) Fx.SetRate(j, 0f);
            if (jetAudio != null) jetAudio.Stop();
            if (humAudio != null) humAudio.Stop();
        }
    }
}
