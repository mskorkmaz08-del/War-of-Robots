// Ground of the new maps, painted the way the approved Blender renders paint it.
// Vertex colour = tint (sRGB, the mine's rock strata and dust; 0.5 grey elsewhere);
// texcoord0 = (rock, road), texcoord1 = (damp / silt / churned mud, ice).
// _GroundMode picks the recipe: 1 mine, 2 flooded city, 3 snow valley.
Shader "RobotArena/MapGround"
{
    Properties
    {
        _BaseTex ("Base", 2D) = "white" {}
        _BaseN ("Base normal", 2D) = "bump" {}
        _BaseTiling ("Base metres", Float) = 6
        _PatchTex ("Patch (mixed into the base by noise)", 2D) = "white" {}
        _PatchTiling ("Patch metres", Float) = 6
        _RockTex ("Rock (triplanar)", 2D) = "white" {}
        _RockTiling ("Rock metres", Float) = 9
        _Rock2Tex ("Rock detail", 2D) = "white" {}
        _Rock2Tiling ("Rock detail metres", Float) = 3
        _RoadTex ("Road", 2D) = "white" {}
        _RoadTiling ("Road metres", Float) = 2
        _ChurnTex ("Mud / silt", 2D) = "white" {}
        _ChurnTiling ("Mud metres", Float) = 6
        _IceTex ("Ice", 2D) = "white" {}
        _IceTiling ("Ice metres", Float) = 8
        _GroundMode ("Recipe", Float) = 1
        _BumpScale ("Normal strength", Float) = 0.8
        _Grade ("Colour grade: saturation, brightness", Vector) = (1, 1, 0, 0)
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        LOD 300

        CGPROGRAM
        // No fullforwardshadows: no point or spot light ever casts shadows here (fewer variants).
        #pragma surface surf Standard vertex:vert finalcolor:AtmFinal nofog
        #pragma target 3.0
        // PAINT_TEX: the battlefield ground reads its paint from two textures laid over the
        // 2 m height grid (texel = grid point, bilinear = the old per-vertex blend), so its
        // far chunks can drop vertices without losing paint. The far land keeps vertex paint.
        #pragma multi_compile_local __ PAINT_TEX
        #include "MapCommon.cginc"
        #include "Atmos.cginc"

        sampler2D _BaseTex, _BaseN, _PatchTex, _RockTex, _Rock2Tex, _RoadTex, _ChurnTex, _IceTex;
        sampler2D _PaintCol, _PaintMask;
        float4 _PaintRect;   // x0, z0, 1 / (step * n), 0.5 / n
        half4 _Grade;
        half3 GradeCol(half3 c) { half l = dot(c, half3(0.2126, 0.7152, 0.0722)); return lerp(half3(l, l, l), c, _Grade.x) * _Grade.y; }
        half _BaseTiling, _PatchTiling, _RockTiling, _Rock2Tiling, _RoadTiling, _ChurnTiling, _IceTiling, _GroundMode, _BumpScale;

        struct Input
        {
            float3 worldPos;
            float3 worldNormal;
            float4 color : COLOR;
            float4 m;
            INTERNAL_DATA
        };

        void vert(inout appdata_full v, out Input o)
        {
            UNITY_INITIALIZE_OUTPUT(Input, o);
            float3 up = abs(v.normal.y) < 0.99 ? float3(0,1,0) : float3(1,0,0);
            v.tangent = float4(normalize(cross(up, v.normal)), 1);
            o.m = float4(v.texcoord.xy, v.texcoord1.xy);
        }

        half3 UnpackRock(half4 c, half s)
        {
            half3 t;
            t.xy = (c.xy * 2 - 1) * s;
            t.z = sqrt(saturate(1 - dot(t.xy, t.xy)));
            return t;
        }

        // A photo texture as detail around its own mean (Blender: texture * 0.5 / mean).
        half3 Norm(sampler2D t, float2 uv)
        {
            half3 c = TexLin(tex2D(t, uv).rgb);
            half3 avg = TexLin(tex2Dlod(t, float4(0.5, 0.5, 0, 12)).rgb);
            return c * (0.5 / max(dot(avg, half3(0.3333, 0.3333, 0.3333)), 0.04));
        }
        ATM_FINAL(SurfaceOutputStandard, worldPos)

        half3 Lin(sampler2D t, float2 uv) { return TexLin(tex2D(t, uv).rgb); }
        half3 Tri(sampler2D t, float3 q, half3 w, bool norm)
        {
            if (norm) return Norm(t, q.zy) * w.x + Norm(t, q.xz) * w.y + Norm(t, q.xy) * w.z;
            return Lin(t, q.zy) * w.x + Lin(t, q.xz) * w.y + Lin(t, q.xy) * w.z;
        }

        void surf(Input IN, inout SurfaceOutputStandard o)
        {
            half3 n = normalize(WorldNormalVector(IN, half3(0,0,1)));
            float3 p = IN.worldPos;
            // Paint: tint (vertex colour) and masks M = (rock, road, damp, ice).
#ifdef PAINT_TEX
            float2 puv = (p.xz - _PaintRect.xy) * _PaintRect.z + _PaintRect.w;
            half4 tint = tex2D(_PaintCol, puv);
            half4 M = tex2D(_PaintMask, puv);
#else
            half4 tint = IN.color;
            half4 M = IN.m;
#endif
            half3 w = pow(abs(n), 4);
            w /= (w.x + w.y + w.z);
            half rock = M.x, road = M.y, damp = M.z, ice = M.w;
            half big = Noise3(p * 0.05 / 8, w);
            half fine = Noise3(p * 0.6 / 8, w);
            half3 c;
            half smooth = 0.08;

            if (_GroundMode < 1.5)
            {
                // Open-pit mine: dusty gravel and dirt, banded rock faces, gravel haul roads.
                half3 flat = lerp(Norm(_BaseTex, p.xz / _BaseTiling), Norm(_PatchTex, p.xz / _PatchTiling), big);
                half3 rk = lerp(Tri(_RockTex, p / _RockTiling, w, true), Tri(_Rock2Tex, p / _Rock2Tiling, w, true), big);
                half3 b = lerp(flat, rk, rock);
                b = lerp(b, Norm(_RoadTex, p.xz / _RoadTiling), road);
                c = ToLin(tint.rgb) * b * 2;
                smooth = lerp(0.06, 0.28, damp);
            }
            else if (_GroundMode < 2.5)
            {
                // Flooded city: old asphalt with moss in patches and dark puddles, concrete quay walls, silt.
                half3 a = Lin(_BaseTex, p.xz / _BaseTiling);
                half puddle = Range(Noise3(p * 0.025 / 8, w), 0.42, 0.38);
                a = lerp(a, half3(0.02, 0.02, 0.02), puddle * 0.6);
                half patch = Range(Noise3D(p * 0.18 / 8, w), 0.42, 0.56);
                half moss = patch * Range(n.y, 0.3, 0.8);
                a = lerp(a, lerp(half3(0.05, 0.075, 0.02), half3(0.12, 0.14, 0.04), Noise3(p * 3.0 / 8, w)), moss);
                half3 rk = Tri(_RockTex, p / _RockTiling, w, false) * 0.8;
                c = lerp(a, rk, rock);
                c = lerp(c, Lin(_ChurnTex, p.xz / _ChurnTiling) * half3(0.5, 0.45, 0.38), damp);
                // Matt silt and asphalt; only the puddles keep a soft sheen (a mirror sheen read as plastic).
                smooth = lerp(lerp(0.12, 0.55, puddle), 0.06, max(moss, rock));
            }
            else
            {
                // Snow valley: snow (bluish in hollows), rock dusted with snow, churned mud, ploughed road, ice.
                half3 s = lerp(Lin(_BaseTex, p.xz / _BaseTiling), half3(0.86, 0.89, 0.94), 0.55);
                s = lerp(s, half3(0.70, 0.76, 0.86), Range(big, 0.35, 0.6) * 0.35);
                half3 rk = lerp(Tri(_RockTex, p / _RockTiling, w, false), half3(0.3, 0.3, 0.32), 0.3);
                rk = lerp(rk, half3(0.82, 0.85, 0.9), Range(fine, 0.45, 0.6) * 0.45);
                c = lerp(s, rk, Range(rock + (big - 0.5) * 0.5, 0.35, 0.7));
                half3 mud = lerp(Lin(_ChurnTex, p.xz / _ChurnTiling), half3(0.18, 0.13, 0.09), 0.4);
                c = lerp(c, mud, damp * Range(fine, 0.42, 0.58) * 0.85);
                half rut = Noise3(p * 0.4 / 8, w);
                half3 rd = lerp(Lin(_RoadTex, p.xz / _RoadTiling), half3(0.58, 0.58, 0.6), lerp(0.65, 0.25, Range(rut, 0.4, 0.65)));
                c = lerp(c, rd, Range(road, 0.45, 0.8));
                // Ice on the river and the lake: clear black ice in patches, wind-blown snow on top.
                half3 ic = lerp(Lin(_IceTex, p.xz / _IceTiling), half3(0.55, 0.68, 0.76), 0.6);
                ic = lerp(ic, half3(0.12, 0.2, 0.25), Range(big, 0.45, 0.35) * 0.6);
                half drift = Range(Noise3(p * 0.04 / 8 + 3.1, w), 0.55, 0.68);
                ic = lerp(ic, half3(0.82, 0.85, 0.9), drift);
                c = lerp(c, ic, ice);
                // Snow is matt; black ice keeps a dull sheen.
                smooth = lerp(0.12, lerp(0.5, 0.15, drift), ice);
            }

            half4 nt = tex2D(_BaseN, p.xz / _BaseTiling);
            half3 tn;
            tn.xy = (nt.xy * 2 - 1) * _BumpScale * (1 - rock * 0.6);
            tn.z = sqrt(saturate(1 - dot(tn.xy, tn.xy)));
            // Rock faces: the top-down projection smears down cliffs, so where rock shows the
            // normal map is projected from three sides at the rock's scale instead
            // (whiteout blend in world space, then into the surface's tangent space).
            // A real dynamic branch: only rock pixels pay the three extra samples. The texture
            // gradients are taken outside it (explicit-gradient samples inside), otherwise the
            // compiler flattens the branch and every ground pixel pays.
            half rk = Range(rock, 0.3, 0.6);
            float3 q = p / _RockTiling;
            float2 gxZY = ddx(q.zy), gyZY = ddy(q.zy);
            float2 gxXZ = ddx(q.xz), gyXZ = ddy(q.xz);
            float2 gxXY = ddx(q.xy), gyXY = ddy(q.xy);
            UNITY_BRANCH
            if (rk > 0.001)
            {
                half bs = _BumpScale * 0.8;
                half3 tX = UnpackRock(tex2Dgrad(_BaseN, q.zy, gxZY, gyZY), bs);
                half3 tY = UnpackRock(tex2Dgrad(_BaseN, q.xz, gxXZ, gyXZ), bs);
                half3 tZ = UnpackRock(tex2Dgrad(_BaseN, q.xy, gxXY, gyXY), bs);
                tX = half3(tX.xy + n.zy, abs(tX.z) * n.x);
                tY = half3(tY.xy + n.xz, abs(tY.z) * n.y);
                tZ = half3(tZ.xy + n.xy, abs(tZ.z) * n.z);
                half3 wn = normalize(tX.zyx * w.x + tY.xzy * w.y + tZ.xyz * w.z);
                half3 t0 = WorldNormalVector(IN, half3(1,0,0));
                half3 t1 = WorldNormalVector(IN, half3(0,1,0));
                half3 rt = normalize(half3(dot(t0, wn), dot(t1, wn), dot(n, wn)));
                tn = normalize(lerp(tn, rt, rk));
            }
            o.Normal = tn;
            o.Albedo = FromLin(GradeCol(c));
            o.Metallic = 0;
            o.Smoothness = smooth;
            o.Alpha = 1;
        }
        ENDCG
    }
    FallBack "Diffuse"
}
