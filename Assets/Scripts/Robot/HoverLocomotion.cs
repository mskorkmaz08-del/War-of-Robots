using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// A hover machine riding on lift fans. Each fan is a damped spring pushing against
    /// the ground below it, so the hull floats a set height up, follows bumps and slopes
    /// with a slight lag, and bobs when it settles. There is no ground grip, only the
    /// fans' air: it builds speed slowly, slides on through turns and banks into them like
    /// a light aircraft, and the nose dips as it speeds up. Its power lifts it high for a
    /// few seconds (see Skylift). It moves any way like a walker (move and face commands).
    /// </summary>
    public class HoverLocomotion : Locomotion
    {
        public Transform[] pads = new Transform[0];
        public Transform[] thrusters = new Transform[0];

        [Header("Lift")]
        [Tooltip("Height of the fan mouths above the ground when hovering.")]
        public float hoverHeight = 2.1f;
        public float springStiffness = 14f;
        public float springDamping = 5.5f;
        [Tooltip("Gentle rise and fall at rest, metres.")]
        public float bobAmount = 0.18f;

        [Header("Flight")]
        public float maxSpeed = 15f;
        [Tooltip("How quickly it reaches the wanted speed: low numbers drift.")]
        public float acceleration = 2.4f;
        [Tooltip("How strongly sideways sliding is cancelled, against acceleration.")]
        public float sideGrip = 0.55f;
        public float turnRate = 1.25f;
        public float bankPerAccel = 2.6f;      // degrees of roll per m/s2 of sideways push
        public float maxBank = 22f;
        public float maxPitch = 9f;

        /// <summary>Extra height the power asks for (metres), eased in and out.</summary>
        [System.NonSerialized] public float liftTarget;
        float lift;
        public float Lift => lift;

        int padsDown;
        float bobPhase;
        float dustTimer;
        float airTime, lastVy;
        float smoothSteer;
        Vector3 lastPush;
        ParticleSystem[] downwash = new ParticleSystem[0];
        ParticleSystem[] flames = new ParticleSystem[0];
        AudioSource fanAudio, thrustAudio;
        float lastFanRate = -1f;

        public override bool IsGrounded => padsDown > 0;
        float SizeScale => Mathf.Max(0.5f, hoverHeight / 2.1f);

        protected override void Awake()
        {
            base.Awake();
            extraAirGravity = 0.25f;     // it glides down rather than dropping like a walker
            bobPhase = Random.value * 10f;
        }

        void Start()
        {
            rb.centerOfMass = Vector3.zero;
            downwash = new ParticleSystem[pads.Length];
            for (int i = 0; i < pads.Length; i++)
                downwash[i] = Fx.ThrusterFlame(pads[i], 1.1f * SizeScale, new Color(0.45f, 0.75f, 1f));
            flames = new ParticleSystem[thrusters.Length];
            for (int i = 0; i < thrusters.Length; i++)
                flames[i] = Fx.ThrusterFlame(thrusters[i], 1.3f * SizeScale, new Color(0.4f, 0.65f, 1f));

            fanAudio = gameObject.AddComponent<AudioSource>();
            GameAudio.Configure3D(fanAudio, 20f, 240f);
            fanAudio.clip = GameAudio.EngineLoop();
            fanAudio.loop = true;
            fanAudio.volume = 0.05f;
            fanAudio.pitch = 1.4f;
            fanAudio.Play();

            thrustAudio = gameObject.AddComponent<AudioSource>();
            GameAudio.Configure3D(thrustAudio, 25f, 300f);
            thrustAudio.clip = GameAudio.ThrustLoop();
            thrustAudio.loop = true;
            thrustAudio.volume = 0f;
            thrustAudio.Play();
        }

        void FixedUpdate()
        {
            float dt = Time.fixedDeltaTime;
            Vector3 velocity = Compat.GetVelocity(rb);
            bool wasDown = padsDown > 0;
            UpdateBoost(BoostInput);

            // Dying: the fans spin down and it drops onto its skids.
            float power01 = collapsing ? Mathf.Clamp01(1f - (Time.time - collapseTime) / 0.7f) : 1f;
            lift = Mathf.MoveTowards(lift, collapsing ? 0f : liftTarget, dt * (liftTarget > lift ? 9f : 6f) * SizeScale);
            float bob = Mathf.Sin((Time.time + bobPhase) * 1.4f) * bobAmount * SizeScale * Mathf.Clamp01(1f - Flat(velocity).magnitude / 8f);
            float target = hoverHeight + lift + bob;
            float reach = target * 1.6f + 3f;

            // Each fan is a spring with its own share of the weight.
            padsDown = 0;
            float share = 1f / Mathf.Max(1, pads.Length);
            float g = -Physics.gravity.y;
            foreach (var pad in pads)
            {
                if (pad == null) continue;
                Vector3 origin = pad.position + Vector3.up * 0.5f;
                if (!GroundProbe.Cast(origin, Vector3.down, reach + 0.5f, rb, out RaycastHit hit)) continue;
                padsDown++;
                float height = hit.distance - 0.5f;
                float vUp = rb.GetPointVelocity(pad.position).y;
                // Weight carried, plus a spring toward the ride height. Fans can't pull down.
                float a = g + springStiffness * (target - height) - springDamping * vUp;
                a = Mathf.Clamp(a, 0f, g * 3.2f) * power01;
                rb.AddForceAtPosition(Vector3.up * a * share * rb.mass, pad.position, ForceMode.Force);
            }
            if (padsDown == 0) ApplyExtraGravity(false);

            // Where it wants to go.
            Vector3 flatFwd = Flat(transform.forward).normalized;
            Vector3 wanted;
            if (commands.hasMove)
                wanted = Vector3.ClampMagnitude(Flat(commands.move), 1f) * maxSpeed;
            else
                wanted = flatFwd * commands.throttle * maxSpeed * (commands.throttle < 0f ? 0.6f : 1f);
            if (IsBoosting && power == null) wanted = (wanted.sqrMagnitude > 1f ? wanted.normalized : flatFwd) * maxSpeed * 1.6f;
            wanted *= moveScale * power01;

            // The fans push the hull toward that velocity. Speed along the push comes
            // quickly; sideways sliding bleeds off slowly, which is the drift.
            Vector3 flatVel = Flat(velocity);
            Vector3 change = wanted - flatVel;
            Vector3 dir = wanted.sqrMagnitude > 0.01f ? wanted.normalized : (flatVel.sqrMagnitude > 0.01f ? flatVel.normalized : flatFwd);
            Vector3 along = dir * Vector3.Dot(change, dir);
            Vector3 across = change - along;
            float air = padsDown > 0 ? 1f : 0.45f;
            Vector3 push = (along * acceleration + across * acceleration * sideGrip) * air * power01;
            push = Vector3.ClampMagnitude(push, 14f);
            rb.AddForce(push, ForceMode.Acceleration);
            lastPush = Vector3.Lerp(lastPush, push, 1f - Mathf.Exp(-6f * dt));

            // Turning: toward the aim direction, or by the stick.
            smoothSteer = Mathf.MoveTowards(smoothSteer, commands.steer, dt * 3f);
            float yawRate = Vector3.Dot(rb.angularVelocity, Vector3.up);
            float wantedYaw = smoothSteer * turnRate;
            if (commands.hasFace && commands.face.sqrMagnitude > 0.0001f)
            {
                float ang = Vector3.SignedAngle(flatFwd, Flat(commands.face), Vector3.up);
                wantedYaw = Mathf.Clamp(ang / 35f, -1f, 1f) * turnRate;
            }
            rb.AddTorque(Vector3.up * (wantedYaw - yawRate) * 2.2f * power01, ForceMode.Acceleration);

            // Attitude: bank into the push and the turn, nose down when speeding up.
            Vector3 right = Vector3.Cross(Vector3.up, flatFwd);
            float side = Vector3.Dot(lastPush, right) + yawRate * Flat(velocity).magnitude * 0.35f;
            float fwdPush = Vector3.Dot(lastPush, flatFwd);
            float roll = Mathf.Clamp(side * bankPerAccel, -maxBank, maxBank);
            float pitch = Mathf.Clamp(fwdPush * bankPerAccel * 0.7f, -maxPitch, maxPitch);
            Vector3 targetUp = Quaternion.AngleAxis(-roll, flatFwd) * Quaternion.AngleAxis(pitch, right) * Vector3.up;
            Vector3 tilt = Vector3.Cross(transform.up, targetUp);
            Vector3 av = rb.angularVelocity;
            Vector3 avNoYaw = av - Vector3.up * Vector3.Dot(av, Vector3.up);
            float k = 9f * power01 + (collapsing ? 0f : 1f);
            rb.AddTorque((tilt * k - avNoYaw * 2f * Mathf.Sqrt(k)), ForceMode.Acceleration);

            // Coming back down after a climb or a drop: the fans take the hit.
            if (padsDown > 0 && !wasDown && airTime > 0.4f && !collapsing) Touchdown(-lastVy);
            airTime = padsDown == 0 ? airTime + dt : 0f;
            lastVy = velocity.y;
        }

        void Update()
        {
            if (rb == null) return;
            Vector3 v = Compat.GetVelocity(rb);
            float speed = Flat(v).magnitude;
            bool dead = collapsing && Time.time - collapseTime > 0.7f;

            float liftRate = dead ? 0f : 35f + lift * 6f;
            if (Mathf.Abs(liftRate - lastFanRate) > 2f)
            {
                foreach (var d in downwash) Fx.SetRate(d, liftRate);
                lastFanRate = liftRate;
            }
            float thrustRate = dead ? 0f : 8f + Mathf.Clamp01(Vector3.Dot(lastPush, transform.forward) / 6f) * 180f;
            foreach (var f in flames) Fx.SetRate(f, thrustRate);

            if (fanAudio != null)
            {
                float targetPitch = dead ? 0.3f : 1.25f + speed / maxSpeed * 0.35f + lift * 0.02f;
                fanAudio.pitch = Mathf.MoveTowards(fanAudio.pitch, targetPitch, Time.deltaTime * (dead ? 0.6f : 2f));
                fanAudio.volume = dead ? Mathf.MoveTowards(fanAudio.volume, 0f, Time.deltaTime * 0.3f) : 0.05f;
            }
            if (thrustAudio != null)
                thrustAudio.volume = Mathf.MoveTowards(thrustAudio.volume, dead ? 0f : Mathf.Clamp01(lastPush.magnitude / 8f) * 0.15f + (lift > 1f ? 0.35f : 0f), Time.deltaTime * 3f);

            // Downwash: the fans blast dust off the ground underneath, more on sand.
            dustTimer -= Time.deltaTime;
            if (!dead && dustTimer <= 0f && pads.Length > 0)
            {
                dustTimer = 0.12f;
                var pad = pads[Random.Range(0, pads.Length)];
                if (pad != null && GroundProbe.Cast(pad.position, Vector3.down, hoverHeight * 3f + lift, rb, out RaycastHit hit, true))
                {
                    float close = 1f - Mathf.Clamp01(hit.distance / (hoverHeight * 3f + 2f));
                    if (close > 0.05f) Fx.Dust(hit.point, (0.6f + close) * SizeScale * Fx.FootDust * 0.8f);
                }
            }
        }

        void Touchdown(float fallSpeed)
        {
            if (fallSpeed < 5f) return;
            float strength = Mathf.Clamp01((fallSpeed - 5f) / 20f);
            Vector3 pos = rb.position;
            if (GroundProbe.Cast(pos, Vector3.down, 20f, rb, out RaycastHit g, true)) pos = g.point;
            GameAudio.Impact(pos, Mathf.Lerp(0.3f, 1f, strength), Mathf.Clamp01((SizeScale - 0.6f) / 0.9f));
            Fx.ImpactDust(pos, 1.4f * SizeScale, strength);
            FollowCamera.Shake(Mathf.Lerp(0.15f, 0.7f, strength), pos, 140f);
        }

        public override void Collapse(Vector3 awayFromHit)
        {
            base.Collapse(awayFromHit);
            // Lose a fan on the side the hit came from: it rolls off that way as it drops.
            rb.AddTorque(Vector3.Cross(Vector3.up, awayFromHit).normalized * 0.8f, ForceMode.VelocityChange);
        }

        static Vector3 Flat(Vector3 v) { v.y = 0f; return v; }

        protected override void OnDisable()
        {
            base.OnDisable();
            foreach (var d in downwash) Fx.SetRate(d, 0f);
            foreach (var f in flames) Fx.SetRate(f, 0f);
            if (fanAudio != null) fanAudio.Stop();
            if (thrustAudio != null) thrustAudio.Stop();
        }
    }
}
