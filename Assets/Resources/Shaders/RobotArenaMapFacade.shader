// Walls of the flooded city's buildings: a grid of windows drawn from the wall's own
// metre coordinates (texcoord0: along the wall, up the wall), the same as the Blender
// facade material. texcoord1 = (mortar / 2, moss, window width / 64, broken share).
// Each window is intact grey glass or a black hole where the glass is gone; soot is
// already in the vertex colour. Then the flooded city's grime, moss and water line.
Shader "RobotArena/MapFacade"
{
    Properties
    {
        _MainTex ("Detail albedo", 2D) = "white" {}
        _Tiling ("Metres per texture tile", Float) = 3
        _Detail ("Texture strength", Range(0,1)) = 0.4
        _FloorH ("Storey height", Float) = 3.6
        _Glass ("Glass colour (linear)", Color) = (0.05, 0.06, 0.065, 1)
        _WaterLevel ("Flood water level", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        LOD 200

        CGPROGRAM
        #pragma surface surf Standard vertex:vert addshadow nolightmap nodynlightmap nodirlightmap finalcolor:AtmFinal nofog
        #pragma target 3.0
        #include "MapCommon.cginc"
        #include "Atmos.cginc"

        sampler2D _MainTex;
        half _Tiling, _Detail, _FloorH, _WaterLevel;
        half4 _Glass;

        // World position and normal come from Unity's own interpolators, and the wall
        // UV shares one with the first two extras: WebGL allows only 10 interpolators.
        struct Input
        {
            float3 worldPos;
            float3 worldNormal;
            float4 color : COLOR;
            // wall u, wall v, then two bytes packed in each of z and w:
            // z = mortar byte * 256 + window width byte, w = moss byte * 256 + broken byte.
            // One interpolator fewer than storing them apart (the same count as MapSurface).
            float4 wallA;
        };

        void vert(inout appdata_full v, out Input o)
        {
            UNITY_INITIALIZE_OUTPUT(Input, o);
            o.color = v.color;
            float4 b = floor(v.texcoord1 * 255 + 0.5);
            o.wallA = float4(v.texcoord.xy, b.x * 256 + b.z, b.y * 256 + b.w);
        }

        // Splits a packed pair back into two 0-1 values (high byte, low byte).
        float2 Unpack(float z)
        {
            float hi = floor((z + 0.5) / 256);
            float lo = floor(z - hi * 256 + 0.5);
            return float2(hi, lo) / 255;
        }

        float Hash(float2 c) { return frac(sin(dot(c, float2(12.9898, 78.233))) * 43758.5453); }

        ATM_FINAL(SurfaceOutputStandard, worldPos)

        void surf(Input IN, inout SurfaceOutputStandard o)
        {
            float3 p = IN.worldPos;
            half3 n = normalize(IN.worldNormal);
            half3 w = pow(abs(n), 4);
            w /= (w.x + w.y + w.z);
            float3 q = p / max(_Tiling, 0.01);
            half4 albedo = tex2D(_MainTex, q.zy) * w.x + tex2D(_MainTex, q.xz) * w.y + tex2D(_MainTex, q.xy) * w.z;
            half detail = lerp(1, dot(albedo.rgb, half3(0.3, 0.59, 0.11)) * 1.6, _Detail);

            float2 mw = Unpack(IN.wallA.z);
            float2 mb = Unpack(IN.wallA.w);
            half mortar = mw.x * 2;
            half winW = max(mw.y * 64, 0.5);
            half broken = mb.y;
            float2 size = float2(winW, _FloorH);
            float2 cell = floor(IN.wallA.xy / size);
            float2 f = IN.wallA.xy - cell * size;
            // The brick texture's mortar is the wall between windows (half on each side).
            float2 m = float2(mortar, mortar) * 0.5;
            float2 inside = step(m, f) * step(f, size - m);
            half isWall = 1 - inside.x * inside.y;
            // Up-facing and down-facing faces (roofs, slab edges) have no windows.
            isWall = max(isWall, step(0.5, abs(n.y)));
            half r = Hash(cell + floor(p.xz * 0.01));
            half intact = step(broken, r);
            // Behind intact glass: a dim room, some with pale blinds drawn; broken = dark hole.
            half r2 = Hash(cell * 1.7 + 3.1 + floor(p.xz * 0.01));
            half3 room = lerp(half3(0.012, 0.012, 0.011), half3(0.05, 0.045, 0.04), r2);
            room = lerp(room, half3(0.16, 0.15, 0.13), step(0.86, r2));
            half3 glass = lerp(half3(0, 0, 0), lerp(room, _Glass.rgb, 0.35), intact);
            // Recessed look: the window's edge is darker, the reveal shadowed.
            float2 e = min(f - m, size - m - f);
            half edge = saturate(min(e.x, e.y) / 0.25);
            glass *= lerp(0.35, 1, edge);

            half3 wall = ToLin(IN.color.rgb);
            half wn = Noise3D(p * 0.6 / 8, w);
            wall = lerp(wall, wall * half3(0.6, 0.6, 0.58), wn);
            half3 c = lerp(glass, wall, isWall);

            // The flooded city's weathering (same as MapSurface recipe 2).
            half amount = mb.x;
            half st = Range(Noise3(float3(p.x * 0.9, p.y * 0.06, p.z * 0.9) / 8, w), 0.45, 0.75) * 0.55;
            c = lerp(c, c * half3(0.10, 0.10, 0.085), st);
            half patch = Range(Noise3D(p * 0.18 / 8, w), 0.42, 0.56);
            half moss = patch * max(Range(n.y, 0.3, 0.8), Range(p.y, 22, 2) * 0.9) * amount * isWall;
            c = lerp(c, lerp(half3(0.05, 0.075, 0.02), half3(0.12, 0.14, 0.04), Noise3(p * 3.0 / 8, w)), moss);
            half h = p.y - _WaterLevel;
            half band = Range(h, 3.4, 3.0) * Range(h, 2.0, 2.4);
            half wet = Range(h, 1.6, 0.0) * 0.6;
            c = lerp(c, half3(0.06, 0.06, 0.05), max(band * 0.55, wet));

            o.Albedo = FromLin(c) * lerp(1, detail, isWall);
            o.Metallic = 0;
            // Dirty, slightly rough glass with the frame and reveal shading it: a soft sky sheen
            // instead of a mirror (a mirror of the sky photo makes the glass look see-through).
            o.Smoothness = lerp(lerp(0.15, 0.45, intact), 0.08, isWall);
            o.Occlusion = lerp(0.35, 1, isWall);
            o.Alpha = 1;
        }
        ENDCG
    }
    FallBack "Diffuse"
}
