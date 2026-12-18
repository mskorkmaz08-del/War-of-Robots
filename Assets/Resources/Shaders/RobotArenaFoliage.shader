// Leaf cards of the map trees and bushes (Tools/props). The atlas holds photo-scanned
// leaf and fir-twig clusters with alpha; the vertex colour tints them (x2, so 0.5 keeps
// the scan's colour) and carries the crown's baked occlusion; vertex alpha is how far
// the vertex sways in the wind. Cards are two-sided and cut out, and their normals
// point out of the crown, so a whole crown is lit as one soft mass.
// UV u > 1 marks snow lying on the needles: drawn white in the twig's shape.
// Drawn GPU-instanced on the new maps (MapScatter).
Shader "RobotArena/Foliage"
{
    Properties
    {
        _MainTex ("Leaf atlas (RGBA)", 2D) = "white" {}
        _Cutoff ("Alpha cutoff", Range(0,1)) = 0.5
        _Wind ("Wind sway (m)", Float) = 0.12
        _Translucency ("Back light through leaves", Range(0,1)) = 0.35
        _Grade ("Colour grade: saturation, brightness", Vector) = (1, 1, 0, 0)
    }
    SubShader
    {
        Tags { "Queue"="AlphaTest" "RenderType"="TransparentCutout" "IgnoreProjector"="True" }
        LOD 200
        Cull Off

        CGPROGRAM
        #pragma surface surf Lambert vertex:vert alphatest:_Cutoff addshadow finalcolor:AtmFinal nofog
        #pragma multi_compile_instancing
        #pragma target 3.0
        #include "Atmos.cginc"

        sampler2D _MainTex;
        half _Wind, _Translucency;
        half4 _Grade;
        half3 GradeCol(half3 c) { half l = dot(c, half3(0.2126, 0.7152, 0.0722)); return lerp(half3(l, l, l), c, _Grade.x) * _Grade.y; }

        struct Input
        {
            float2 uv_MainTex;
            float4 color : COLOR;
            float snow;
            float3 worldPos;
        };

        ATM_FINAL(SurfaceOutput, worldPos)

        void vert(inout appdata_full v, out Input o)
        {
            UNITY_INITIALIZE_OUTPUT(Input, o);
            o.snow = step(1.0, v.texcoord.x);
            v.texcoord.x = frac(v.texcoord.x);
            // Gentle two-frequency sway, phase from world position so trees don't move in step.
            float3 wp = mul(unity_ObjectToWorld, v.vertex).xyz;
            float ph = dot(wp, float3(0.11, 0.0, 0.07));
            float s = sin(_Time.y * 1.3 + ph) * 0.7 + sin(_Time.y * 3.1 + ph * 2.3) * 0.3;
            v.vertex.xyz += float3(s, 0, s * 0.6) * _Wind * v.color.a;
        }

        void surf(Input IN, inout SurfaceOutput o)
        {
            fixed4 t = tex2D(_MainTex, IN.uv_MainTex);
            half3 leaf = GradeCol(t.rgb * IN.color.rgb * 2.0);
            half lum = dot(t.rgb, half3(0.3, 0.59, 0.11));
            half3 snow = half3(0.86, 0.89, 0.93) * (0.82 + 0.3 * lum);
            o.Albedo = lerp(leaf, snow, IN.snow);
            // Light coming through the leaves from behind keeps shaded sides from going black.
            o.Emission = o.Albedo * _Translucency * 0.25 * unity_AmbientSky.rgb;
            o.Alpha = t.a;
        }
        ENDCG
    }
    FallBack "Legacy Shaders/Transparent/Cutout/VertexLit"
}
