using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// The gamepad, read once per frame from whichever input backend the build has.
    /// The builds run with both backends on (CIBuild sets activeInputHandler = 2), which
    /// defines ENABLE_LEGACY_INPUT_MANAGER, so the old "Input System only" branch in
    /// RobotInput never compiled and a pad could only walk. Here the new Input System is
    /// used whenever it is in the build (sticks, triggers, every button, on WebGL too
    /// through the browser's standard gamepad mapping); the classic joystick buttons are
    /// the fallback.
    ///   Left stick move, right stick aim, RT / A fire, LT / X special, LB / RB / B power,
    ///   Y or right-stick click zoom, START pause; in menus the stick or d-pad moves the
    ///   selection, A presses, B goes back.
    /// "?pad=0" in the address ignores the gamepad.
    /// </summary>
    public static class PadInput
    {
        const float Deadzone = 0.15f;
        static int frame = -1;
        static bool present, fire, special, boost, zoom, pause, back, any;
        static Vector2 move, look;
        static readonly bool off = PerfStats.Param("pad") == "0";

        /// <summary>A gamepad is connected (through the new Input System).</summary>
        public static bool Present { get { Poll(); return present; } }
        /// <summary>Left stick, dead zone removed, length 0 to 1.</summary>
        public static Vector2 Move { get { Poll(); return move; } }
        /// <summary>Right stick with a dead zone and a soft centre (small pushes for fine aim), -1 to 1.</summary>
        public static Vector2 Look { get { Poll(); return look; } }
        public static bool Fire { get { Poll(); return fire; } }
        public static bool Special { get { Poll(); return special; } }
        public static bool Boost { get { Poll(); return boost; } }
        public static bool ZoomPressed { get { Poll(); return zoom; } }
        public static bool PausePressed { get { Poll(); return pause; } }
        public static bool BackPressed { get { Poll(); return back; } }
        /// <summary>Any button or stick was used this frame (to give menus a selection).</summary>
        public static bool AnyUsed { get { Poll(); return any; } }

        static Vector2 Dead(Vector2 v, bool curve)
        {
            float m = v.magnitude;
            if (m < Deadzone) return Vector2.zero;
            float k = Mathf.Clamp01((m - Deadzone) / (1f - Deadzone));
            if (curve) k *= k;
            return v / m * k;
        }

        static void Poll()
        {
            if (frame == Time.frameCount) return;
            frame = Time.frameCount;
            present = fire = special = boost = zoom = pause = back = any = false;
            move = look = Vector2.zero;
            if (off) return;
#if ENABLE_INPUT_SYSTEM
            var pad = UnityEngine.InputSystem.Gamepad.current;
            if (pad != null)
            {
                present = true;
                move = Dead(pad.leftStick.ReadValue(), false);
                look = Dead(pad.rightStick.ReadValue(), true);
                fire = pad.rightTrigger.isPressed || pad.buttonSouth.isPressed;
                special = pad.leftTrigger.isPressed || pad.buttonWest.isPressed;
                boost = pad.leftShoulder.isPressed || pad.rightShoulder.isPressed || pad.buttonEast.isPressed;
                zoom = pad.rightStickButton.wasPressedThisFrame || pad.buttonNorth.wasPressedThisFrame;
                pause = pad.startButton.wasPressedThisFrame;
                back = pad.buttonEast.wasPressedThisFrame;
                any = pad.buttonSouth.wasPressedThisFrame || pad.buttonEast.wasPressedThisFrame || pad.startButton.wasPressedThisFrame
                    || pad.dpad.ReadValue().sqrMagnitude > 0.25f || move.sqrMagnitude > 0.25f;
                return;
            }
#endif
#if ENABLE_LEGACY_INPUT_MANAGER
            // Classic backend: standard browser mapping, 1 = B, 9 = START. Sticks come
            // through the default Horizontal / Vertical axes in RobotInput.
            pause = Input.GetKeyDown(KeyCode.JoystickButton9);
            back = Input.GetKeyDown(KeyCode.JoystickButton1);
            any = pause || back || Input.GetKeyDown(KeyCode.JoystickButton0);
#endif
        }
    }
}
