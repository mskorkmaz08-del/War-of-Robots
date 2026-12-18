using UnityEngine;

namespace RobotArena
{
    /// <summary>The ?rs=0 testing path: PostFx's previous OnRenderImage pipeline on the main camera.</summary>
    public class PostFxImage : MonoBehaviour
    {
        internal PostFx owner;
        void OnRenderImage(RenderTexture src, RenderTexture dst)
        {
            if (owner != null && owner.isActiveAndEnabled) owner.RenderImage(src, dst);
            else Graphics.Blit(src, dst);
        }
    }
}
