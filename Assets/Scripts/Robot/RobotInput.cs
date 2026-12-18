using UnityEngine;
#if !ENABLE_LEGACY_INPUT_MANAGER && ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace RobotArena
{
    /// <summary>
    /// Player controls: keyboard + mouse, gamepad and on-screen touch controls.
    /// Movement is relative to the camera (push the stick toward where you want
    /// to go and the robot turns and heads there). Looking around is free:
    /// mouse, right stick, or dragging anywhere on the right of the screen.
    /// Writes into the robot's RobotCommands every frame.
    /// </summary>
    [RequireComponent(typeof(RobotCommands))]
    public class RobotInput : MonoBehaviour
    {
        public TouchControls touch;
        bool zoomWasHeld;

        [Header("Look sensitivity")]
        public float mouseSensitivity = 0.12f;
        public float stickLookSpeed = 140f;
        public float touchSensitivity = 0.16f;

        RobotCommands commands;
        Turret turret;
        bool walker;
        bool legged;   // walks on legs (not hovering): a light push walks, a full push runs
        bool reversing;
        Vector3 latchedDir;
        Vector2 latchedStick;

        void Awake()
        {
            commands = GetComponent<RobotCommands>();
            turret = GetComponent<Turret>();
            walker = GetComponent<WalkerLocomotion>() != null || GetComponent<HoverLocomotion>() != null;
            legged = GetComponent<WalkerLocomotion>() != null;
            // The player's guns swing a bit quicker than an AI pilot's, but still at the
            // machine's own pace: a heavy robot takes a moment to bring its guns round.
            if (turret != null)
            {
                turret.yawSpeed *= 1.5f;
                turret.pitchSpeed *= 1.5f;
            }
        }

        void OnDisable()
        {
            if (FollowCamera.Main != null) FollowCamera.Main.SetZoom(false);
            Cursor.lockState = CursorLockMode.None;
            Cursor.visible = true;
            if (commands != null) commands.Clear();
        }

        void Update()
        {
            Vector2 move = Vector2.zero;
            Vector2 look = Vector2.zero;
            bool fire = false, special = false, boost = false;
            bool zoomToggle = false;
            int zoomSet = -1;
            bool overUi = PointerOverUi();
            bool locked = Cursor.lockState == CursorLockMode.Locked;

#if !ENABLE_LEGACY_INPUT_MANAGER && ENABLE_INPUT_SYSTEM
            var kb = Keyboard.current;
            if (kb != null)
            {
                if (kb.wKey.isPressed || kb.upArrowKey.isPressed) move.y += 1f;
                if (kb.sKey.isPressed || kb.downArrowKey.isPressed) move.y -= 1f;
                if (kb.dKey.isPressed || kb.rightArrowKey.isPressed) move.x += 1f;
                if (kb.aKey.isPressed || kb.leftArrowKey.isPressed) move.x -= 1f;
                fire |= kb.spaceKey.isPressed || kb.jKey.isPressed;
                special |= kb.eKey.isPressed || kb.kKey.isPressed;
                boost |= kb.leftShiftKey.isPressed || kb.lKey.isPressed;
                if (kb.qKey.isPressed) look.x -= stickLookSpeed * 0.8f * Time.unscaledDeltaTime;
                if (kb.rKey.isPressed) look.x += stickLookSpeed * 0.8f * Time.unscaledDeltaTime;
                zoomToggle |= kb.zKey.wasPressedThisFrame || kb.cKey.wasPressedThisFrame;
            }
            var mouse = Mouse.current;
            if (mouse != null)
            {
                if (locked)
                {
                    Vector2 d = mouse.delta.ReadValue();
                    look += new Vector2(d.x, -d.y) * mouseSensitivity;
                    fire |= mouse.leftButton.isPressed;
                    special |= mouse.rightButton.isPressed;
                    float wheel = mouse.scroll.ReadValue().y;
                    if (wheel > 0.1f) zoomSet = 1; else if (wheel < -0.1f) zoomSet = 0;
                    zoomToggle |= mouse.middleButton.wasPressedThisFrame;
                }
                else if (mouse.leftButton.wasPressedThisFrame && !overUi && !TouchUiActive())
                {
                    LockCursor();
                }
            }
#else
            if (PadInput.Present)
            {
                // The pad's left stick comes from PadInput below; the classic axes would add it twice.
                if (Input.GetKey(KeyCode.W) || Input.GetKey(KeyCode.UpArrow)) move.y += 1f;
                if (Input.GetKey(KeyCode.S) || Input.GetKey(KeyCode.DownArrow)) move.y -= 1f;
                if (Input.GetKey(KeyCode.D) || Input.GetKey(KeyCode.RightArrow)) move.x += 1f;
                if (Input.GetKey(KeyCode.A) || Input.GetKey(KeyCode.LeftArrow)) move.x -= 1f;
            }
            else
            {
                move.y += Input.GetAxisRaw("Vertical");
                move.x += Input.GetAxisRaw("Horizontal");
            }
            fire |= Input.GetKey(KeyCode.Space) || Input.GetKey(KeyCode.J);
            special |= Input.GetKey(KeyCode.E) || Input.GetKey(KeyCode.K);
            boost |= Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.L);
            if (Input.GetKey(KeyCode.Q)) look.x -= stickLookSpeed * 0.8f * Time.unscaledDeltaTime;
            if (Input.GetKey(KeyCode.R)) look.x += stickLookSpeed * 0.8f * Time.unscaledDeltaTime;
            zoomToggle |= Input.GetKeyDown(KeyCode.Z) || Input.GetKeyDown(KeyCode.C);

            if (!Input.touchSupported || Input.touchCount == 0)
            {
                if (locked)
                {
                    look += new Vector2(Input.GetAxisRaw("Mouse X"), -Input.GetAxisRaw("Mouse Y")) * mouseSensitivity * 10f;
                    fire |= Input.GetMouseButton(0);
                    special |= Input.GetMouseButton(1);
                    float wheel = Input.mouseScrollDelta.y;
                    if (wheel > 0.1f) zoomSet = 1; else if (wheel < -0.1f) zoomSet = 0;
                    zoomToggle |= Input.GetMouseButtonDown(2);
                }
                else if (Input.GetMouseButtonDown(0) && !overUi && !TouchUiActive() && !Application.isMobilePlatform)
                {
                    LockCursor();
                }
            }
#endif

            // Gamepad (both input backends; see PadInput).
            if (PadInput.Present)
            {
                move += PadInput.Move;
                Vector2 rs = PadInput.Look;
                look += new Vector2(rs.x, -rs.y) * stickLookSpeed * Time.unscaledDeltaTime;
                fire |= PadInput.Fire;
                special |= PadInput.Special;
                boost |= PadInput.Boost;
                zoomToggle |= PadInput.ZoomPressed;
            }

            if (touch != null && touch.isActiveAndEnabled)
            {
                if (touch.MoveActive) move += touch.Move;
                // Slow drags aim finer, flicks turn as before (FollowCamera.TouchLookCurve, ?lookcurve=0 = off).
                Vector2 drag = touch.ConsumeLook();
                if (FollowCamera.Main != null) drag = FollowCamera.Main.TouchLookCurve(drag, Time.unscaledDeltaTime);
                look += drag * touchSensitivity;
                fire |= touch.Held(TouchControls.Act.Fire) || touch.Held(TouchControls.Act.Fire2);
                special |= touch.Held(TouchControls.Act.Special);
                boost |= touch.Held(TouchControls.Act.Power);
            }

            if (touch != null && touch.isActiveAndEnabled)
            {
                bool held = touch.Held(TouchControls.Act.Zoom);
                if (held && !zoomWasHeld) zoomToggle = true;
                zoomWasHeld = held;
            }

            var cam = FollowCamera.Main;
            if (cam != null)
            {
                if (zoomToggle) cam.SetZoom(!cam.Zoomed);
                else if (zoomSet >= 0) cam.SetZoom(zoomSet == 1);
            }
            look *= GameSettings.LookSensitivity;
            // Zoomed in, the same thumb movement turns the view less, for fine aim.
            if (cam != null) look *= cam.LookScale;
            if (cam != null && cam.Zoomed) look *= GameSettings.ZoomSensitivity * 2f;
            if (GameSettings.InvertY) look.y = -look.y;
            // No aim assist: the view only moves when you move it.
            if (cam != null) cam.AddLook(look.x, look.y);

            bool looking = look.sqrMagnitude > 0.0001f;
            DriveTowards(Vector2.ClampMagnitude(move, 1f), cam, fire || special, looking);

            commands.primary = fire;
            commands.special = special;
            commands.boost = boost;
        }

        /// <summary>
        /// How hard a walker is driven for a stick push: most of the stick's travel is a walk
        /// (half speed at about three quarters out), and only pushing it all the way runs.
        /// </summary>
        static float WalkerStick(float mag)
        {
            float s = Mathf.Clamp01((mag - 0.12f) / 0.83f);
            return s < 0.7f ? Mathf.Lerp(0.15f, 0.5f, s / 0.7f) : Mathf.Lerp(0.5f, 1f, (s - 0.7f) / 0.3f);
        }

        /// <summary>
        /// Turns the stick (relative to the camera) into movement. Walkers walk in that direction
        /// (forward, back or sideways), their hips turning to face it, while the upper body
        /// aims where you look. Wheeled robots
        /// steer toward it, or reverse when it is behind them. The direction is fixed in the world
        /// while the stick is held, so the robot doesn't chase the camera round in circles.
        /// </summary>
        void DriveTowards(Vector2 move, FollowCamera cam, bool shooting, bool looking)
        {
            Vector3 fwd = Vector3.ProjectOnPlane(transform.forward, Vector3.up).normalized;
            Quaternion camYaw = cam != null ? cam.FlatRotation : Quaternion.LookRotation(fwd);
            Vector3 camFwd = camYaw * Vector3.forward;
            float mag = move.magnitude;

            if (mag < 0.12f)
            {
                latchedStick = Vector2.zero;
                commands.throttle = 0f;
                commands.steer = 0f;
                if (walker)
                {
                    commands.hasMove = true;
                    commands.move = Vector3.zero;
                    // Shooting turns the hull toward where you look; otherwise stand still.
                    commands.hasFace = shooting;
                    commands.face = camFwd;
                    return;
                }
                // Standing still and shooting behind? Turn to face where the camera looks.
                if (shooting && turret != null)
                {
                    float a = Vector3.SignedAngle(fwd, camFwd, Vector3.up);
                    if (Mathf.Abs(a) > turret.maxYaw * 0.8f) commands.steer = Mathf.Clamp(a / 40f, -1f, 1f);
                }
                return;
            }

            // Re-read the direction when the stick moves a lot, or while the player looks around.
            if (latchedStick == Vector2.zero || looking || Vector2.Angle(latchedStick, move) > 20f)
            {
                latchedStick = move;
                latchedDir = camYaw * new Vector3(move.x, 0f, move.y).normalized;
            }
            Vector3 wanted = latchedDir;

            if (walker)
            {
                commands.hasMove = true;
                commands.move = wanted * (legged ? WalkerStick(mag) : mag);
                // The hips turn to face the way the stick points and the legs always walk
                // forward (sideways and back too); the torso keeps aiming where you look.
                commands.hasFace = true;
                commands.face = camFwd;
                commands.throttle = Vector3.Dot(wanted, fwd) * (legged ? WalkerStick(mag) : mag);
                commands.steer = 0f;
                return;
            }

            // Wheeled robots drive like tanks: stick up/down is forward/reverse, stick
            // left/right always turns the hull that way (also while reversing). This
            // never depends on the camera, so turning can't flip left and right.
            {
                float x = move.x, y = move.y;
                commands.steer = Mathf.Clamp(x * (0.55f + 0.45f * Mathf.Abs(x)) * 1.15f, -1f, 1f);
                commands.throttle = Mathf.Abs(y) < 0.15f ? 0f : Mathf.Clamp(y * 1.1f, -1f, 1f);
                return;
            }
#pragma warning disable CS0162
            float angle = Vector3.SignedAngle(fwd, wanted, Vector3.up);
            // Reverse when the wanted direction is behind; keep reversing until it's well in front.
            if (reversing) { if (Mathf.Abs(angle) < 70f) reversing = false; }
            else if (Mathf.Abs(angle) > 120f) reversing = true;

            if (reversing)
            {
                float backAngle = Vector3.SignedAngle(-fwd, wanted, Vector3.up);
                commands.throttle = -mag * Mathf.Clamp01(1.15f - Mathf.Abs(backAngle) / 110f);
                commands.steer = Mathf.Clamp(backAngle / 35f, -1f, 1f);
                return;
            }

            commands.steer = Mathf.Clamp(angle / 35f, -1f, 1f);
            commands.throttle = mag * Mathf.Clamp01(1.15f - Mathf.Abs(angle) / 110f);
        }

        static void LockCursor()
        {
            Cursor.lockState = CursorLockMode.Locked;
            Cursor.visible = false;
        }

        static bool PointerOverUi()
        {
            var es = UnityEngine.EventSystems.EventSystem.current;
            return es != null && es.IsPointerOverGameObject();
        }

        bool TouchUiActive()
        {
            return touch != null && touch.isActiveAndEnabled && touch.AnyActive;
        }
    }
}
