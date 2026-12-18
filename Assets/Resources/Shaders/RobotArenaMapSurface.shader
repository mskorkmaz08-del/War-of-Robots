// Everything built on the new maps (Tools/mapdesign scenes exported by export_map.py):
// machines, buildings, rocks, debris. Vertex colour = the paint (sRGB) with smoothness
// in alpha; texcoord1 = (metallic, weathering amount, -, -). The weathering is the same
// recipe as the approved Blender renders, chosen per map with _Weather:
//   1 mine   : rust blotches, rust streaks running down, dust settled on top faces
//   2 flood  : grime streaks, moss on tops and low down, flood water line
//   3 valley : snow lying on everything that faces up, frost on the sides
// A triplanar photo texture adds surface detail. GPU instancing: rocks, berms, shrubs.
Shader "RobotArena/MapSurface"
{
    Properties
    {
        _MainTex ("Detail albedo", 2D) = "white" {}
        _MaskTex ("Rough (R) AO (G)", 2D) = "white" {}
        _Tiling ("Metres per texture tile", Float) = 3
        _Detail ("Texture strength", Range(0,1)) = 0.45
        _Weather ("Weathering recipe", Float) = 0
        _WaterLevel ("Flood water level", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        LOD 200

        CGPROGRAM
        #pragma surface surf Standard vertex:vert addshadow nolightmap nodynlightmap nodirlightmap finalcolor:AtmFinal nofog
        #pragma multi_compile_instancing
        #pragma target 3.0
        #include "MapCommon.cginc"
        #include "Atmos.cginc"

        sampler2D _MainTex, _MaskTex;
        half _Tiling, _Detail, _Weather, _WaterLevel;

        // World position and normal come from Unity's own interpolators (worldPos,
        // worldNormal): extra ones of our own overflow WebGL's limit of 10.
        struct Input
        {
            float3 worldPos;
            float3 worldNormal;
            float4 color : COLOR;
            float2 extra;
        };

        void vert(inout appdata_full v, out Input o)
        {
            UNITY_INITIALIZE_OUTPUT(Input, o);
            o.color = v.color;
            o.extra = v.texcoord1.xy;
        }

        ATM_FINAL(SurfaceOutputStandard, worldPos)

        void surf(Input IN, inout SurfaceOutputStandard o)
        {
            float3 p = IN.worldPos;
            half3 n = normalize(IN.worldNormal);
            half3 w = pow(abs(n), 4);
            w /= (w.x + w.y + w.z);
            float3 q = p / max(_Tiling, 0.01);
            half4 albedo = tex2D(_MainTex, q.zy) * w.x + tex2D(_MainTex, q.xz) * w.y + tex2D(_MainTex, q.xy) * w.z;
            half4 mask = tex2D(_MaskTex, q.zy) * w.x + tex2D(_MaskTex, q.xz) * w.y + tex2D(_MaskTex, q.xy) * w.z;
            half lum = dot(albedo.rgb, half3(0.3, 0.59, 0.11));
            half detail = lerp(1, lum * 1.6, _Detail);

            half3 c = ToLin(IN.color.rgb);
            half smooth = IN.color.a;
            half amount = IN.extra.y;
            half mode = _Weather;

            if (mode > 0.5 && mode < 1.5)
            {
                // Mine: rust blotches, rust streaks, dust on top faces (render_mine.weathered_material)
                half rust = Range(Noise3D(p * 0.22 / 8, w), 0.6, 0.7);
                c = lerp(c, half3(0.19, 0.065, 0.022), rust * amount);
                half st = Range(Noise3(float3(p.x * 3, p.y * 0.08, p.z * 3) / 8, w), 0.5, 0.7) * 0.75;
                c = lerp(c, c * half3(0.22, 0.1, 0.05), st * amount);
                half dust = Range(n.y, 0.45, 0.95) * 0.75;
                c = lerp(c, half3(0.36, 0.25, 0.16), dust * amount);
                smooth = lerp(smooth, 0.12, dust * amount);
            }
            else if (mode > 1.5 && mode < 2.5)
            {
                // Flooded city: grime streaks everywhere, moss (on tops and low floors) where amount > 0, water line
                half st = Range(Noise3(float3(p.x * 0.9, p.y * 0.06, p.z * 0.9) / 8, w), 0.45, 0.75) * 0.55;
                c = lerp(c, c * half3(0.10, 0.10, 0.085), st);
                half patch = Range(Noise3D(p * 0.18 / 8, w), 0.42, 0.56);
                half up = Range(n.y, 0.3, 0.8);
                half low = Range(p.y, 22, 2) * 0.9;
                half moss = patch * max(up, low) * amount;
                half fine = Noise3(p * 3.0 / 8, w);
                c = lerp(c, lerp(half3(0.05, 0.075, 0.02), half3(0.12, 0.14, 0.04), fine), moss);
                half h = p.y - _WaterLevel;
                half band = Range(h, 3.4, 3.0) * Range(h, 2.0, 2.4);
                half wet = Range(h, 1.6, 0.0) * 0.6;
                c = lerp(c, half3(0.06, 0.06, 0.05), max(band * 0.55, wet));
                smooth = lerp(smooth, 0.4, wet);
            }
            else if (mode > 2.5)
            {
                // Snow valley: snow on everything facing up, drifted by noise, thin frost on the sides
                half dn = Noise3D(p * 0.35 / 8, w);
                half cover = Range(n.y, 0.35, 0.75) * lerp(0.35, 1.0, Range(dn, 0.3, 0.5)) * amount;
                half frost = Range(dn, 0.6, 0.75) * 0.07 * amount;
                half wn = Noise3(p * 0.7 / 8, w);
                c = lerp(c, c * half3(0.55, 0.52, 0.5), wn * 0.6);
                half s = max(cover, frost);
                c = lerp(c, half3(0.82, 0.85, 0.9), s);
                smooth = lerp(smooth, 0.15, cover);
                detail = lerp(detail, 1, cover * 0.7);
            }

            o.Albedo = FromLin(c) * detail;
            // Old weathered metal: half the Blender metalness and capped gloss, so wrecks and
            // girders don't flash the sky photo back like new chrome.
            o.Metallic = IN.extra.x * 0.5;
            o.Smoothness = min(smooth, 0.42) * lerp(1, 1 - mask.r * 0.5, _Detail);
            o.Occlusion = lerp(1, mask.g, 0.5);
            o.Alpha = 1;
        }
        ENDCG
    }
    FallBack "Diffuse"
}
