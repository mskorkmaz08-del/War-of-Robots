using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Third-person chase camera for giant robots. It sits low and behind so the
    /// robot towers over the frame, follows heading smoothly, avoids walls,
    /// and shakes on footsteps, explosions and hits.
    /// </summary>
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
            }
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

        float lastAssistTime = -999f;

        /// <summary>
        /// Aim assist: gently turns the view to keep a locked enemy under the crosshair,
        /// so strafing or backing up doesn't slide the aim off it. Only pulls when the
        /// enemy is already near the centre, so it never yanks the view around.
        /// </summary>
        /// <summary>Testing aid (DevCapture "?noassist"): the view never swings toward targets by itself.</summary>
        public static bool AssistOff;
        /// <summary>Testing aid ("?campitch=" / "?camyaw="): starting view angle for filming the legs.</summary>
        public static float DevPitch = float.NaN, DevYaw;
        /// <summary>Testing aid ("?camlow"): frames the robot low and centred so the legs show.</summary>
        public static bool DevLow;

        public void Assist(Vector3 point, float strength)
        {
            if (AssistOff) return;
            Vector3 dir = point - transform.position;
            if (dir.sqrMagnitude < 1f) return;
            dir.Normalize();
            float off = Vector3.Angle(transform.forward, dir);
            if (off > 30f) return;
            float wantedYaw = Mathf.Atan2(dir.x, dir.z) * Mathf.Rad2Deg;
            float wantedPitch = Mathf.Clamp(-Mathf.Asin(Mathf.Clamp(dir.y, -1f, 1f)) * Mathf.Rad2Deg, minPitch, maxPitch);
            float k = 1f - Mathf.Exp(-6f * strength * Time.unscaledDeltaTime);
            yaw = Mathf.LerpAngle(yaw, wantedYaw, k);
            pitch = Mathf.Lerp(pitch, wantedPitch, k * 0.6f);
            lastAssistTime = Time.unscaledTime;
        }

        /// <summary>The flat direction the camera faces; movement is relative to this.</summary>
        public Quaternion FlatRotation => Quaternion.Euler(0f, yaw, 0f);

        /// <summary>The ray through the centre of the screen (the crosshair).</summary>
        public Ray AimRay => new Ray(transform.position, transform.forward);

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
            if (recenter && Time.unscaledTime - lastLookTime > recenterDelay && Time.unscaledTime - lastAssistTime > 1f && speedNow > 3f)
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
            transform.position = Vector3.Lerp(transform.position, desired, 1f - Mathf.Exp(-Mathf.Lerp(followSharpness * 2f, 40f, zoomK) * dt));
            transform.rotation = rotation;

            if (cam != null)
            {
                float fov = baseFov + Mathf.Clamp01((speedNow - 15f) / 40f) * speedFovBoost;
                fov = Mathf.Lerp(fov, baseFov * zoomFovMul, zoomK);
                cam.fieldOfView = zoomK > 0f && zoomK < 1f || Zoomed ? fov : Mathf.Lerp(cam.fieldOfView, fov, 1f - Mathf.Exp(-3f * dt));
            }

            ApplyShake(dt);
        }

        void ApplyShake(float dt)
        {
            if (trauma <= 0f) return;
            // Zoomed in, the same shake would throw the narrow view far off: damp it.
            float s = trauma * trauma * Mathf.Lerp(1f, 0.35f, zoomK);
            // Low-frequency rumble reads as something huge; fast jitter reads as a small toy.
            float t = Time.time * 11f;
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
