// Same as RobotArena/Triplanar, but the paint settings (colour, metallic, smoothness,
// tiling, normal strength) come from the mesh (TEXCOORD1/2, written by RobotPaint) instead
// of the material, so one material can draw every painted surface of a robot part at once.
// Physically based material for procedural geometry that has no useful UVs.
// Textures are projected from three sides (triplanar) in the object's own space,
// scaled by the object's size, so they stick to moving robots and never stretch.
//   _MainTex : albedo (multiplied by _Color where painted, by _BareColor where chipped)
//   _MaskTex : R = roughness, G = ambient occlusion, B = paint mask (1 painted, 0 bare metal)
//   _BumpMap : OpenGL-style normal map
Shader "RobotArena/TriplanarVP"
{
    Properties
    {
        _Color ("Paint colour", Color) = (1,1,1,1)
        _BareColor ("Bare metal colour", Color) = (0.55,0.56,0.58,1)
        _MainTex ("Albedo", 2D) = "white" {}
        _MaskTex ("Rough (R) AO (G) Paint (B)", 2D) = "white" {}
        _BumpMap ("Normal", 2D) = "bump" {}
        _BumpScale ("Normal strength", Float) = 1
        _Tiling ("Metres per texture tile", Float) = 4
        _Metallic ("Paint metallic", Range(0,1)) = 0.2
        _Glossiness ("Smoothness scale", Range(0,1.5)) = 1
        _AOStrength ("AO strength", Range(0,1)) = 0.7
        _EmissionColor ("Emission", Color) = (0,0,0,0)
        _Grime ("Grime and rain streaks", Range(0,1)) = 0.75
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        LOD 300

        CGPROGRAM
        // Robot lighting = Standard + specular occlusion (RobotLook.cginc); height fog (Atmos.cginc).
        // No fullforwardshadows: no point or spot light casts shadows in this game.
        #pragma surface surf Robot vertex:vert addshadow finalcolor:AtmFinal nofog nometa
        #pragma target 3.5   // one more interpolator than the original (WebGL 2 has room)

        sampler2D _MainTex, _MaskTex, _BumpMap;
        fixed4 _Color, _BareColor, _EmissionColor;
        half _BumpScale, _Tiling, _Metallic, _Glossiness, _AOStrength, _Grime;
        #include "RobotLook.cginc"
        #include "Atmos.cginc"
        // Global, set by Frost.Apply: 1 on the snow maps, where every machine wears hoarfrost.
        half _RobotFrost;

        struct Input
        {
            float4 objPos;      // xyz: position in tiles, w: normal strength
            float4 objNormal;   // xyz: normal, w: smoothness scale
            float4 paintCol;    // rgb: paint colour (linear), a: paint metallic
            float3 worldNormal;
            float3 worldPos;    // packed with the tangent frame (INTERNAL_DATA): no extra interpolator
            INTERNAL_DATA
        };

        ATM_FINAL(SurfaceOutputRobot, worldPos)

        void vert(inout appdata_full v, out Input o)
        {
            UNITY_INITIALIZE_OUTPUT(Input, o);
            // Object scale, so a 10 m wall gets ten times the texture of a 1 m cube.
            float3 scale = float3(length(unity_ObjectToWorld._m00_m10_m20),
                                  length(unity_ObjectToWorld._m01_m11_m21),
                                  length(unity_ObjectToWorld._m02_m12_m22));
            o.objPos = float4(v.vertex.xyz * scale / max(v.texcoord2.y, 0.01), v.texcoord2.z);
            o.objNormal = float4(v.normal, v.texcoord2.x);
            o.paintCol = v.texcoord1;
            // Meshes built in code may lack tangents: make a valid one from the normal.
            float3 up = abs(v.normal.y) < 0.99 ? float3(0,1,0) : float3(1,0,0);
            v.tangent = float4(normalize(cross(up, v.normal)), 1);
        }

        half3 WorldToTangentNormal(Input IN, half3 n)
        {
            half3 t2w0 = WorldNormalVector(IN, half3(1,0,0));
            half3 t2w1 = WorldNormalVector(IN, half3(0,1,0));
            half3 t2w2 = WorldNormalVector(IN, half3(0,0,1));
            half3x3 t2w = half3x3(t2w0, t2w1, t2w2);
            return normalize(mul(t2w, n));
        }

        half3 UnpackGL(half4 c, half bumpScale)
        {
            half3 n;
            n.xy = (c.xy * 2 - 1) * bumpScale;
            n.z = sqrt(saturate(1 - dot(n.xy, n.xy)));
            return n;
        }

        void surf(Input IN, inout SurfaceOutputRobot o)
        {
            float3 p = IN.objPos.xyz;
            float3 n = normalize(IN.objNormal.xyz);
            half bumpScale = IN.objPos.w;
            half glossiness = IN.objNormal.w;
            half3 paintColor = IN.paintCol.rgb;
            half paintMetallic = IN.paintCol.a;
            half3 w = pow(abs(n), 4);
            w /= (w.x + w.y + w.z);

            float2 uvX = p.zy, uvY = p.xz, uvZ = p.xy;

            half4 albedo = tex2D(_MainTex, uvX) * w.x + tex2D(_MainTex, uvY) * w.y + tex2D(_MainTex, uvZ) * w.z;
            half4 mask = tex2D(_MaskTex, uvX) * w.x + tex2D(_MaskTex, uvY) * w.y + tex2D(_MaskTex, uvZ) * w.z;

            // Whiteout-blended triplanar normals, in object space.
            half3 tX = UnpackGL(tex2D(_BumpMap, uvX), bumpScale);
            half3 tY = UnpackGL(tex2D(_BumpMap, uvY), bumpScale);
            half3 tZ = UnpackGL(tex2D(_BumpMap, uvZ), bumpScale);
            tX = half3(tX.xy + n.zy, abs(tX.z) * n.x);
            tY = half3(tY.xy + n.xz, abs(tY.z) * n.y);
            tZ = half3(tZ.xy + n.xy, abs(tZ.z) * n.z);
            half3 objN = normalize(tX.zyx * w.x + tY.xzy * w.y + tZ.xyz * w.z);
            half3 worldN = normalize(UnityObjectToWorldNormal(objN));
            half3 geoN = normalize(UnityObjectToWorldNormal(n));
            float3 wpos = IN.worldPos;
            half3 viewDir = normalize(_WorldSpaceCameraPos.xyz - wpos);

            // Paint chips in clusters, on rims and undersides, gone with distance (RobotLook.cginc).
            float2 uvD = w.x > w.y ? (w.x > w.z ? uvX : uvZ) : (w.y > w.z ? uvY : uvZ);
            half soot;
            half paint = RobotPaint(mask.b, uvD, p, geoN, worldN, wpos, soot);
            // Weathering: vertical rain/oil streaks from a stretched sample of the
            // AO map, and dirt collecting on surfaces that face down. Big machines
            // look used and heavy; clean even paint reads as a plastic toy.
            half streak = tex2D(_MaskTex, float2((p.x + p.z) * 0.9, p.y * 0.12)).g;
            half grime = lerp(1, 0.5 + 0.5 * streak, _Grime);
            grime *= 1 - 0.35 * _Grime * saturate(-worldN.y);
            o.Albedo = albedo.rgb * lerp(_BareColor.rgb, paintColor, paint) * grime;
            // Worn steel, not chrome: bare metal at 0.6 metalness and gloss capped at 0.55, so the
            // armour no longer flashes white patches of sky.
            o.Metallic = lerp(0.6, paintMetallic, paint);
            o.Smoothness = min(saturate((1 - mask.r) * glossiness), 0.55) * lerp(1, 0.75, _Grime * (1 - streak));

            // Hoarfrost (snow valley, same recipe as the approved renders): a thin patchy frost
            // film everywhere, snow dusted on the top faces, a clear ice glaze over the paint.
            // Cold but working: lamps and hot parts (emissive) stay clean.
            half frost = _RobotFrost * (1 - saturate(dot(_EmissionColor.rgb, half3(4, 4, 4))));
            if (frost > 0.01)
            {
                half fine = tex2D(_MaskTex, p.xz * 2.3 + p.y * 0.7).g;
                half mid = tex2D(_MaskTex, float2(p.x + p.y, p.z - p.y) * 0.45).g;
                half big = tex2D(_MaskTex, float2(p.x - p.z, p.y) * 0.09).g;
                half up = saturate((worldN.y - 0.45) / 0.45);
                half top = up * lerp(0.2, 1, saturate((fine - 0.3) / 0.25)) * 0.75;
                half patch = lerp(0.35, 1, saturate((big - 0.35) / 0.3));
                half film = lerp(0.04, 0.22, saturate((mid - 0.45) / 0.25)) * patch;
                // Rime collects on the sharp rims of plates (the normal turns fast there).
                half rim = saturate(length(fwidth(worldN)) * 1.5) * 0.8 * lerp(0.3, 1, saturate((fine - 0.35) / 0.25));
                half fac = max(max(top, film), rim) * frost;
                half3 crystal = lerp(half3(0.88, 0.92, 0.95), half3(0.98, 0.99, 1.0), fine);
                o.Albedo = lerp(o.Albedo, crystal, fac);
                o.Metallic = lerp(o.Metallic, 0, fac);
                o.Smoothness = lerp(max(o.Smoothness, 0.45 * frost), 0.3, fac);
            }
            o.Albedo *= 1 - soot;
            o.Occlusion = lerp(1, mask.g, _AOStrength);
            o.Normal = WorldToTangentNormal(IN, worldN);
            o.SpecOcc = RobotSpecOcc(worldN, geoN, viewDir, o.Occlusion);
            o.Emission = _EmissionColor.rgb + RobotRim(worldN, viewDir, o.Occlusion);
            o.Alpha = 1;
        }
        ENDCG
    }
    FallBack Off
}
