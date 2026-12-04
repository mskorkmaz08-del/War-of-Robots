// Still, murky water on the new maps (the flooded city's streets, the mine's sump lake).
// Opaque so wading legs vanish into it; mirror-like where it is clear, matte where scum
// floats. Ripples come from two slowly drifting noise samples.
Shader "RobotArena/MapWater"
{
    Properties
    {
        _Color ("Water (linear)", Color) = (0.022, 0.030, 0.022, 1)
        _Scum ("Scum (linear)", Color) = (0.035, 0.05, 0.018, 1)
        _ScumAmount ("Scum amount", Range(0,1)) = 1
        _Ripple ("Ripple strength", Float) = 0.35
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        LOD 200

        CGPROGRAM
        #pragma surface surf Standard fullforwardshadows
        #pragma target 3.0
        #include "MapCommon.cginc"

        half4 _Color, _Scum;
        half _ScumAmount, _Ripple;

        struct Input { float3 worldPos; };

        half H(float2 uv) { return tex2D(_MapNoise, uv).g; }

        void surf(Input IN, inout SurfaceOutputStandard o)
        {
            float2 p = IN.worldPos.xz;
            float t = _Time.y;
            half scum = Range(tex2D(_MapNoise, p * 0.09 / 8).r * 0.66 + tex2D(_MapNoise, p * 0.19 / 8 + 3.7).r * 0.34, 0.6, 0.7) * _ScumAmount;
            float2 a = p * 0.11 + float2(t * 0.013, t * 0.007);
            float2 b = p * 0.23 + float2(-t * 0.011, t * 0.017);
            const float e = 0.02;
            half dx = (H(a + float2(e, 0)) - H(a - float2(e, 0))) + (H(b + float2(e, 0)) - H(b - float2(e, 0))) * 0.5;
            half dz = (H(a + float2(0, e)) - H(a - float2(0, e))) + (H(b + float2(0, e)) - H(b - float2(0, e))) * 0.5;
            o.Normal = normalize(half3(-dx * _Ripple * (1 - scum), -dz * _Ripple * (1 - scum), 1));
            o.Albedo = FromLin(lerp(_Color.rgb, _Scum.rgb, scum));
            o.Metallic = 0;
            o.Smoothness = lerp(0.95, 0.4, scum);
            o.Alpha = 1;
        }
        ENDCG
    }
    FallBack "Diffuse"
}
