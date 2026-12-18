// Distant trees of the snow valley: two crossed cards per tree carrying a picture of
// that tree (Tools/mapdesign/render_cards.py). Near the camera the real 3D trees are
// drawn (MapScatter); the cards fade in with a dither just where those stop, so the
// switch is hard to see. Normals lean out of the crown so it lights as a soft cone.
Shader "RobotArena/TreeCards"
{
    Properties
    {
        _MainTex ("Tree cards (RGBA)", 2D) = "white" {}
        _Cutoff ("Alpha cutoff", Range(0,1)) = 0.5
        _Near ("Fade in from (m)", Float) = 120
        _Band ("Fade band (m)", Float) = 12
        _Grade ("Colour grade: saturation, brightness", Vector) = (1, 1, 0, 0)
    }
    SubShader
    {
        Tags { "Queue"="AlphaTest" "RenderType"="TransparentCutout" "IgnoreProjector"="True" }
        LOD 200
        Cull Off

        CGPROGRAM
        #pragma surface surf Lambert vertex:vert addshadow finalcolor:AtmFinal nofog
        #pragma target 3.0
        #include "Atmos.cginc"

        sampler2D _MainTex;
        half _Cutoff, _Near, _Band;
        half4 _Grade;
        half3 GradeCol(half3 c) { half l = dot(c, half3(0.2126, 0.7152, 0.0722)); return lerp(half3(l, l, l), c, _Grade.x) * _Grade.y; }

        struct Input
        {
            float2 uv_MainTex;
            float3 worldPos;
            float4 screenPos;
        };

        ATM_FINAL(SurfaceOutput, worldPos)

        void vert(inout appdata_full v, out Input o)
        {
            UNITY_INITIALIZE_OUTPUT(Input, o);
        }

        void surf(Input IN, inout SurfaceOutput o)
        {
            fixed4 t = tex2D(_MainTex, IN.uv_MainTex);
            float d = distance(IN.worldPos.xz, _WorldSpaceCameraPos.xz);
            float2 sp = IN.screenPos.xy / max(IN.screenPos.w, 1e-4) * _ScreenParams.xy;
            // 4x4 ordered dither for the fade between 3D trees and cards.
            float dither = frac(dot(floor(sp) , float2(0.75, 0.5625)) + frac(floor(sp.y) * 0.5) * 0.5);
            float fade = saturate((d - _Near) / max(_Band, 0.01));
            clip(min(t.a - _Cutoff, fade - dither * 0.999));
            o.Albedo = GradeCol(t.rgb);
            o.Emission = o.Albedo * 0.12 * unity_AmbientSky.rgb;
            o.Alpha = 1;
        }
        ENDCG
    }
    FallBack "Legacy Shaders/Transparent/Cutout/VertexLit"
}
