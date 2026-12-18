// Particles, alpha-blended (smoke, dust, decals): Unity's legacy particle look with
// near-camera and ground fades and the map's haze (ParticleCommon.cginc). GameAssets puts it
// on the particle materials at start (not with ?pfx=0).
Shader "RobotArena/ParticleAlpha"
{
    Properties
    {
        _TintColor ("Tint Color", Color) = (0.5, 0.5, 0.5, 0.5)
        _MainTex ("Particle Texture", 2D) = "white" {}
        _NearFade ("Near fade: start (m), length (m)", Vector) = (1.5, 4, 0, 0)
        _GroundY ("Ground height", Float) = -100000
        _GroundSoft ("Ground fade (m)", Float) = 1.5
    }
    SubShader
    {
        Tags { "Queue"="Transparent" "IgnoreProjector"="True" "RenderType"="Transparent" "PreviewType"="Plane" }
        Blend SrcAlpha OneMinusSrcAlpha
        ColorMask RGB
        Cull Off Lighting Off ZWrite Off

        Pass
        {
            CGPROGRAM
            #pragma vertex vert_p
            #pragma fragment frag
            #pragma target 3.0
            #include "ParticleCommon.cginc"

            fixed4 frag(v2f_p i) : SV_Target
            {
                fixed4 col = frag_p_base(i);
                col.rgb = lerp(col.rgb, i.fog.rgb, i.fog.a);
                return col;
            }
            ENDCG
        }
    }
    Fallback Off
}
