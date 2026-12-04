using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// On the snow maps every robot, weapon and structure wears hoarfrost: a frost film,
    /// snow on its top faces and an ice glaze (RobotArena/Triplanar reads the global
    /// _RobotFrost). The machines still work at full strength; it is only the look.
    /// </summary>
    public static class Frost
    {
        public static bool On { get; private set; }

        public static void Apply(bool on)
        {
            On = on;
            Shader.SetGlobalFloat("_RobotFrost", on ? 1f : 0f);
        }
    }
}
