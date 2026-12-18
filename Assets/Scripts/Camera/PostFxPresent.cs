using UnityEngine;

namespace RobotArena
{
    /// <summary>Runs PostFx's final pass from the presenter camera, after the scene has rendered.</summary>
    public class PostFxPresent : MonoBehaviour
    {
        internal PostFx owner;
        void OnPostRender() { if (owner != null) owner.Present(); }
    }
}
