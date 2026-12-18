// Contact shadow: one soft dark blob on the ground under each robot (RobotWear.cs), the
// ambient occlusion a machine standing on dirt has and the sun's shadow alone does not give
// (and on Low quality, where there are no shadows at all, the only grounding). The shape is
// worked out from the quad's UV, so no texture; multiplied over the ground (darkens only).
// Fades with distance, so it never darkens the haze far off.
Shader "RobotArena/ContactShadow"
{
    Properties
    {
        _Strength ("Darkening at the centre", Range(0, 1)) = 0.45
    }
    SubShader
    {
        Tags { "Queue"="Transparent-20" "IgnoreProjector"="True" "RenderType"="Transparent" "ForceNoShadowCasting"="True" }
        Blend DstColor Zero
        ZWrite Off
        Cull Off
        Offset -2, -2

        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #pragma target 3.0
            #include "UnityCG.cginc"

            half _Strength;

            UNITY_INSTANCING_BUFFER_START(Props)
                UNITY_DEFINE_INSTANCED_PROP(float, _Fade)
            UNITY_INSTANCING_BUFFER_END(Props)

            struct appdata { float4 vertex : POSITION; float2 uv : TEXCOORD0; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct v2f
            {
                float4 pos : SV_POSITION;
                float3 uvf : TEXCOORD0;   // xy: -1..1 across the blob, z: strength here
                UNITY_VERTEX_OUTPUT_STEREO
            };

            v2f vert(appdata v)
            {
                v2f o;
                UNITY_SETUP_INSTANCE_ID(v);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
                o.pos = UnityObjectToClipPos(v.vertex);
                float3 w = mul(unity_ObjectToWorld, v.vertex).xyz;
                float d = distance(w, _WorldSpaceCameraPos.xyz);
                half far = saturate((160.0 - d) / 80.0);
                o.uvf = float3(v.uv * 2.0 - 1.0, _Strength * far * UNITY_ACCESS_INSTANCED_PROP(Props, _Fade));
                return o;
            }

            fixed4 frag(v2f i) : SV_Target
            {
                half r = length(i.uvf.xy);
                half a = 1.0 - smoothstep(0.15, 1.0, r);
                a *= a * i.uvf.z;
                return fixed4(1.0 - a, 1.0 - a, 1.0 - a, 1.0);
            }
            ENDCG
        }
    }
    Fallback Off
}
