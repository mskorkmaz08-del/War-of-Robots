// The map's sky photo (lat-long panorama, the same sums as Unity's Skybox/Panoramic, so
// the sky above looks as before) fading into the same haze the ground fades into
// (Atmos.cginc) at the horizon, so there is no hard band where the fogged land meets
// the un-fogged sky, and the glow around the sun matches the haze on the land.
// Frontier.Sky puts it on the map's sky material (not with ?atm=0).
Shader "RobotArena/Sky"
{
    Properties
    {
        _Tint ("Tint Color", Color) = (.5, .5, .5, .5)
        [Gamma] _Exposure ("Exposure", Range(0, 8)) = 1.0
        _Rotation ("Rotation", Range(0, 360)) = 0
        [NoScaleOffset] _MainTex ("Spherical (HDR)", 2D) = "grey" {}
    }
    SubShader
    {
        Tags { "Queue"="Background" "RenderType"="Background" "PreviewType"="Skybox" }
        Cull Off ZWrite Off

        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"
            #include "Atmos.cginc"

            sampler2D _MainTex;
            half4 _MainTex_HDR;
            half4 _Tint;
            half _Exposure;
            float _Rotation;

            struct appdata { float4 vertex : POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct v2f
            {
                float4 pos : SV_POSITION;
                float3 tex : TEXCOORD0;   // direction in the photo
                float3 dir : TEXCOORD1;   // direction in the world
                float4 scr : TEXCOORD2;   // screen position (dither)
                UNITY_VERTEX_OUTPUT_STEREO
            };

            float3 RotateY(float3 v, float degrees)
            {
                float a = degrees * UNITY_PI / 180.0;
                float s, c;
                sincos(a, s, c);
                return float3(c * v.x - s * v.z, v.y, s * v.x + c * v.z);
            }

            v2f vert(appdata v)
            {
                v2f o;
                UNITY_SETUP_INSTANCE_ID(v);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
                float3 r = RotateY(v.vertex.xyz, _Rotation);
                o.pos = UnityObjectToClipPos(float4(r, 1.0));
                o.tex = v.vertex.xyz;
                o.dir = r;
                o.scr = ComputeScreenPos(o.pos);
                return o;
            }

            half4 frag(v2f i) : SV_Target
            {
                float3 t = normalize(i.tex);
                float2 uv = float2(0.5 - atan2(t.z, t.x) * (0.5 / UNITY_PI), 1.0 - acos(clamp(t.y, -1.0, 1.0)) / UNITY_PI);
                // Level 0: the panorama has no mipmaps, and this keeps the seam where atan2 wraps clean if one ever does.
                half3 c = DecodeHDR(tex2Dlod(_MainTex, float4(uv, 0.0, 0.0)), _MainTex_HDR);
                c = c * _Tint.rgb * unity_ColorSpaceDouble.rgb * _Exposure;

                float3 d = normalize(i.dir);
                // Haze: all of it at and below the horizon, thinning out over a band above it,
                // and a light veil over the whole sky.
                half band = 1.0 - smoothstep(0.0, max(_AtmExtra.y, 1e-3), d.y);
                half f = lerp(_AtmExtra.z, 1.0, band);
                c = lerp(c, AtmColor(d), f);
                c = AtmDither(c, i.scr.xy / max(i.scr.w, 1e-5) * _ScreenParams.xy);
                return half4(c, 1.0);
            }
            ENDCG
        }
    }
    Fallback Off
}
