using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Third-person chase camera for giant robots. It sits low and behind so the
    /// robot towers over the frame, follows heading smoothly, avoids walls,
    /// and shakes on footsteps, explosions and hits.
    /// Its LateUpdate runs before everyone else's, so the HUD places the reticle on the view
    /// as it is this frame (see Hud.LateUpdate).
    /// </summary>
    [DefaultExecutionOrder(-100)]
    public class FollowCamera : MonoBehaviour
    {
        public static FollowCamera Main { get; private set; }

        public Transform target;
        public float distance = 30f;
        public float height = 12f;
        public float lookHeight = 9f;
        public float lookAhead = 8f;
        public float followSharpness = 5f;
        public float rotateSharpness = 2.5f;
        public float baseFov = 55f;
        [Tooltip("Sideways offset: the camera looks over the robot's right shoulder.")]
        public float shoulder = 6f;
        public float speedFovBoost = 14f;

        [Header("Shake")]
        public float maxShakeAngle = 3.5f;
        public float maxShakeOffset = 0.8f;
        public float traumaDecay = 1.4f;

        [Header("Free look")]
        public float minPitch = -20f;
        public float maxPitch = 60f;
        public float defaultPitch = 7f;
        [Tooltip("Seconds without look input before the camera drifts back behind the robot while it moves.")]
        public float recenterDelay = 2.5f;

        [Header("Zoom (sniper view)")]
        [Tooltip("Field of view multiplier when zoomed in.")]
        public float zoomFovMul = 0.32f;

        /// <summary>Zoomed in for long-range aim: narrow view from just above the robot's head.</summary>
        public bool Zoomed { get; private set; }
        float zoomK;
        float robotHeight = 10f;
        /// <summary>Look input is scaled by this, so aiming zoomed in is as fine as the view.</summary>
        public float LookScale => Mathf.Lerp(1f, zoomFovMul * 1.15f, zoomK);

        public void SetZoom(bool on)
        {
            Zoomed = on && target != null;
        }

        float yaw;
        float pitch;
        float lastLookTime = -999f;
        float trauma;
        float smoothY = float.NaN;
        float seed;
        Camera cam;
        Rigidbody targetBody;
        bool recenter = true;

        void Awake()
        {
            Main = this;
            cam = GetComponent<Camera>();
            seed = Random.value * 100f;
        }

        public void SetTarget(Transform newTarget, float newDistance, float newHeight, float newLookHeight)
        {
            target = newTarget;
            distance = newDistance;
            height = newHeight;
            lookHeight = newLookHeight;
            targetBody = target != null ? target.GetComponent<Rigidbody>() : null;
            Zoomed = false;
            zoomK = 0f;
            // A walker's hips turn to face whichever way it walks while its upper body aims
            // where you look, so the view stays where you put it instead of swinging round.
            recenter = target == null || target.GetComponent<WalkerLocomotion>() == null;
            if (target != null) FrameRobot();
            if (target != null)
            {
                yaw = target.eulerAngles.y + DevYaw;
                pitch = float.IsNaN(DevPitch) ? defaultPitch : Mathf.Clamp(DevPitch, minPitch, maxPitch);
                transform.position = target.position + Quaternion.Euler(0f, yaw, 0f) * new Vector3(shoulder, lookHeight + height, -distance);
                aimPos = transform.position;
                hasAimPose = true;
            }
            kickRot = kickRotVel = Vector2.zero;
            kickBack = kickBackVel = 0f;
        }

        /// <summary>
        /// Cinematic framing worked out from the robot's real size: the camera sits a
        /// little above shoulder height, about one robot-height behind and off to the
        /// right, so the machine fills the left of the screen and towers over the
        /// street, while the crosshair in the middle stays clear.
        /// </summary>
        void FrameRobot()
        {
            var rs = target.GetComponentsInChildren<Renderer>();
            if (rs.Length == 0) return;
            Bounds b = rs[0].bounds;
            foreach (var r in rs) b.Encapsulate(r.bounds);
            float h = Mathf.Max(4f, b.size.y);
            robotHeight = h;
            float len = Mathf.Max(b.size.x, b.size.z);
            float top = b.max.y - target.position.y;
            lookHeight = top - h * 0.16f;
            distance = Mathf.Clamp(Mathf.Max(h * 0.9f, len * 1.05f), 13f, 30f);
            // High enough to see over the robot's shoulders instead of having it block the view.
            height = h * 0.22f;
            shoulder = Mathf.Clamp(h * 0.3f, 3f, 8f);
            if (DevLow)
            {
                // Testing aid: a low, centred, further-back view that shows the whole legs.
                lookHeight *= 0.45f;
                height = 0f;
                shoulder = 0f;
                distance *= 1.4f;
            }
        }

        /// <summary>Rotates the view (degrees). Called by mouse, touch drag and gamepad.</summary>
        public void AddLook(float yawDegrees, float pitchDegrees)
        {
            if (Mathf.Abs(yawDegrees) + Mathf.Abs(pitchDegrees) < 0.001f) return;
            yaw += yawDegrees;
            pitch = Mathf.Clamp(pitch + pitchDegrees, minPitch, maxPitch);
            lastLookTime = Time.unscaledTime;
        }

        /// <summary>Testing aid (DevCapture "?noassist"): kept for old links; there is no aim assist any more.</summary>
        public static bool AssistOff;
        /// <summary>Testing aid ("?campitch=" / "?camyaw="): starting view angle for filming the legs.</summary>
        public static float DevPitch = float.NaN, DevYaw;
        /// <summary>Testing aid ("?camlow"): frames the robot low and centred so the legs show.</summary>
        public static bool DevLow;

        /// <summary>The flat direction the camera faces; movement is relative to this.</summary>
        public Quaternion FlatRotation => Quaternion.Euler(0f, yaw, 0f);

        /// <summary>
        /// The ray through the centre of the screen (the crosshair). Built from the camera's
        /// pose before shake and firing kick are added (those only move the picture, never
        /// the aim) and from the view angles as they are now, so look input made earlier this
        /// frame already counts.
        /// </summary>
        public Ray AimRay => new Ray(hasAimPose ? aimPos : transform.position, Quaternion.Euler(pitch, yaw, 0f) * Vector3.forward);

        Vector3 aimPos;
        bool hasAimPose;

        // =====================================================================
        // Shot weight (?kick=0 turns it off for A/B testing)
        // =====================================================================

        static bool? shotWeight;
        /// <summary>Firing kick on the view, torso recoil and the slow rumble of big blasts. Off with ?kick=0.</summary>
        public static bool ShotWeight => shotWeight ??= PerfStats.Param("kick") != "0";

        // Critically damped springs (no overshoot): the view jumps with the shot and settles.
        const float KickOmega = 14f;
        Vector2 kickRot, kickRotVel;       // degrees: x = pitch (negative = up), y = yaw
        float kickBack, kickBackVel;       // metres pulled back along the view

        /// <summary>
        /// The player's own shot kicks the view: the muzzle climbs <paramref name="upDeg"/>
        /// degrees, swings <paramref name="yawDeg"/> sideways and the view is shoved back
        /// <paramref name="backM"/> metres, then all of it settles in about a quarter second.
        /// Purely visual: the aim ray ignores it.
        /// </summary>
        public static void Kick(float upDeg, float yawDeg, float backM)
        {
            if (Main == null || !ShotWeight || !GameSettings.CameraShake) return;
            // Zoomed in, the same kick would throw the narrow view far off.
            float z = Mathf.Lerp(1f, 0.4f, Main.zoomK);
            // For x(0)=0 a critically damped spring peaks at v0 / (omega * e).
            float k = KickOmega * 2.71828f * z;
            Main.kickRotVel += new Vector2(-upDeg, yawDeg) * k;
            Main.kickBackVel += backM * k;
        }

        void ApplyKick(float dt)
        {
            if (kickRotVel.sqrMagnitude + kickRot.sqrMagnitude < 1e-6f && Mathf.Abs(kickBack) + Mathf.Abs(kickBackVel) < 1e-4f) return;
            // Exact step of a critically damped spring: x(t) = (x0 + (v0 + w x0) t) e^(-w t).
            float e = Mathf.Exp(-KickOmega * dt);
            Vector2 b = kickRotVel + KickOmega * kickRot;
            kickRot = (kickRot + b * dt) * e;
            kickRotVel = (kickRotVel - KickOmega * b * dt) * e;
            float bb = kickBackVel + KickOmega * kickBack;
            kickBack = (kickBack + bb * dt) * e;
            kickBackVel = (kickBackVel - KickOmega * bb * dt) * e;
            transform.rotation *= Quaternion.Euler(kickRot.x, kickRot.y, 0f);
            transform.position -= transform.forward * kickBack;
        }

        // =====================================================================
        // Touch look response (?lookcurve=0 turns it off)
        // =====================================================================

        static bool? lookCurve;
        public static bool LookCurveOn => lookCurve ??= PerfStats.Param("lookcurve") != "0";
        float touchSpeed;

        /// <summary>
        /// Touch-drag aim response: slow, careful drags turn the view less (down to 55%) so
        /// the thumb can put a small aiming circle on a far target; quick swipes and flicks
        /// turn exactly as before. Not aim assist: nothing moves toward any target.
        /// <paramref name="drag"/> is this frame's drag (pixels of a 1080-high screen).
        /// </summary>
        public Vector2 TouchLookCurve(Vector2 drag, float dt)
        {
            if (!LookCurveOn || dt <= 0f) return drag;
            // Finger speed, smoothed over ~60 ms: touch events don't arrive every frame.
            float speed = drag.magnitude / dt;
            touchSpeed = Mathf.Lerp(touchSpeed, speed, 1f - Mathf.Exp(-dt / 0.06f));
            float v = Mathf.Max(speed, touchSpeed);
            float t = Mathf.InverseLerp(40f, 500f, v);
            t = t * t * (3f - 2f * t);
            return drag * Mathf.Lerp(0.55f, 1f, t);
        }

        /// <summary>Adds screen shake. Strength fades with distance from the camera.</summary>
        public static void Shake(float amount, Vector3 source, float radius = 120f)
        {
            if (Main == null || !GameSettings.CameraShake) return;
            float d = Vector3.Distance(Main.transform.position, source);
            float falloff = Mathf.Clamp01(1f - d / radius);
            Main.trauma = Mathf.Clamp01(Main.trauma + amount * falloff * 0.6f); // gentler overall
        }

        void LateUpdate()
        {
            if (target == null) return;
            float dt = Time.deltaTime;

            // Drift back behind the robot when the player stops looking around and drives.
            float speedNow = targetBody != null ? Compat.GetVelocity(targetBody).magnitude : 0f;
            if (recenter && Time.unscaledTime - lastLookTime > recenterDelay && speedNow > 3f)
            {
                Vector3 flatForward = Vector3.ProjectOnPlane(target.forward, Vector3.up);
                if (flatForward.sqrMagnitude > 0.01f)
                {
                    float targetYaw = Quaternion.LookRotation(flatForward).eulerAngles.y;
                    yaw = Mathf.LerpAngle(yaw, targetYaw, 1f - Mathf.Exp(-rotateSharpness * 0.5f * dt));
                    pitch = Mathf.Lerp(pitch, defaultPitch, 1f - Mathf.Exp(-1f * dt));
                }
            }

            Quaternion rotation = Quaternion.Euler(pitch, yaw, 0f);
            // Follow height slowly so the robot's stride and footfalls don't bob the view.
            float ty = target.position.y;
            smoothY = float.IsNaN(smoothY) || Mathf.Abs(smoothY - ty) > 15f ? ty : Mathf.Lerp(smoothY, ty, 1f - Mathf.Exp(-2.5f * dt));
            Vector3 pivot = new Vector3(target.position.x, smoothY, target.position.z) + Vector3.up * lookHeight;
            // Camera sits behind and above the pivot, so the robot stays in the lower
            // part of the screen and the crosshair in the middle is free to aim.
            // The player's settings move it further back or closer, and higher or lower.
            float zoom = GameSettings.CameraZoom;
            float useDistance = distance * zoom;
            float useHeight = height * GameSettings.CameraHeight * Mathf.Lerp(1f, zoom, 0.5f);
            Vector3 desired = pivot + rotation * new Vector3(shoulder * Mathf.Lerp(1f, zoom, 0.5f), 0f, -useDistance) + Vector3.up * useHeight;

            // Pull in if a wall or building is between the robot and the camera.
            Vector3 toCam = desired - pivot;
            if (Physics.SphereCast(pivot, 1.5f, toCam.normalized, out RaycastHit hit, toCam.magnitude, ~(1 << 2), QueryTriggerInteraction.Ignore)
                && hit.rigidbody == null)
            {
                desired = pivot + toCam.normalized * Mathf.Max(5f, hit.distance - 1f);
            }
            // Zoomed: a gunner's view from just above the head, so the robot is out of the way.
            zoomK = Mathf.MoveTowards(zoomK, Zoomed ? 1f : 0f, dt * 5f);
            if (zoomK > 0f)
            {
                Vector3 sight = pivot + Vector3.up * (robotHeight * 0.3f) + rotation * Vector3.forward * 1.5f;
                float k = zoomK * zoomK * (3f - 2f * zoomK);
                desired = Vector3.Lerp(desired, sight, k);
            }
            // Never go under the ground (hills included).
            desired.y = Mathf.Max(desired.y, BattleGround.HeightAt(desired.x, desired.z) + 2.5f);

            // Zoomed, the sight sits tight on the robot (no lag that would smear the aim).
            // Follow from last frame's steady pose, not the shaken/kicked one, or each frame's
            // offset would be kept and stacked by the smoothing.
            Vector3 from = hasAimPose ? aimPos : transform.position;
            transform.position = Vector3.Lerp(from, desired, 1f - Mathf.Exp(-Mathf.Lerp(followSharpness * 2f, 40f, zoomK) * dt));
            transform.rotation = rotation;
            // The aim comes from here: shake and kick below only move the picture.
            aimPos = transform.position;
            hasAimPose = true;

            if (cam != null)
            {
                float fov = baseFov + Mathf.Clamp01((speedNow - 15f) / 40f) * speedFovBoost;
                fov = Mathf.Lerp(fov, baseFov * zoomFovMul, zoomK);
                cam.fieldOfView = zoomK > 0f && zoomK < 1f || Zoomed ? fov : Mathf.Lerp(cam.fieldOfView, fov, 1f - Mathf.Exp(-3f * dt));
            }

            ApplyShake(dt);
            ApplyKick(dt);
        }

        float shakePhase;

        void ApplyShake(float dt)
        {
            if (trauma <= 0f) return;
            // Zoomed in, the same shake would throw the narrow view far off: damp it.
            float s = trauma * trauma * Mathf.Lerp(1f, 0.35f, zoomK);
            // Low-frequency rumble reads as something huge; fast jitter reads as a small toy.
            // Big blasts slow the shake to a heavy rumble (phase is accumulated, so changing
            // the rate never makes the view jump).
            float freq = ShotWeight ? Mathf.Lerp(11f, 4.5f, Mathf.InverseLerp(0.25f, 0.8f, trauma)) : 11f;
            shakePhase += Time.deltaTime * freq;
            float t = ShotWeight ? shakePhase : Time.time * 11f;
            float pitch = maxShakeAngle * s * (Mathf.PerlinNoise(seed, t) * 2f - 1f);
            float yawS = maxShakeAngle * s * (Mathf.PerlinNoise(seed + 1f, t) * 2f - 1f);
            float roll = maxShakeAngle * s * (Mathf.PerlinNoise(seed + 2f, t) * 2f - 1f);
            Vector3 offset = new Vector3(
                Mathf.PerlinNoise(seed + 3f, t) * 2f - 1f,
                Mathf.PerlinNoise(seed + 4f, t) * 2f - 1f,
                0f) * maxShakeOffset * s;

            transform.rotation *= Quaternion.Euler(pitch, yawS, roll);
            transform.position += transform.rotation * offset;
            trauma = Mathf.Max(0f, trauma - traumaDecay * dt);
        }
    }
}
