// Screen effects for the built-in pipeline: soft bloom on bright things
// (explosions, glowing parts, lasers), and one final pass that upscales the scene
// texture, smooths edges (FXAA-style, 2 extra taps on edges only), sharpens, maps
// high-dynamic-range light through Blender's AgX curve (a baked 32^3 table), grades,
// vignettes and dithers. With _Tone.x = 0 and _Filter = 0 the final pass is exactly
// the old grade (contrast, saturation, tint, vignette).
Shader "Hidden/RobotArena/Post"
{
    Properties
    {
        _MainTex ("Source", 2D) = "white" {}
    }

    CGINCLUDE
    #include "UnityCG.cginc"

    sampler2D _MainTex;
    float4 _MainTex_TexelSize;
    sampler2D _BloomTex;
    sampler2D _LutTex;
    float _Threshold;
    float _Knee;
    float _Intensity;
    float _Contrast;
    float _Saturation;
    float _Vignette;
    float4 _Tint;
    float4 _LutParams; // 1/width, 1/height, size-1
    float4 _Tone;      // on, shaper scale, shaper offset, dither
    float4 _Filter;    // sharpen, edge AA on, AA contrast threshold
    float4 _Out;       // output size in pixels
    float4 _SrcRect;   // the rendered part of _MainTex (dynamic resolution): uv scale xy, last texel centre zw

    // Full-precision texture coordinates for the final pass (v2f_img's are half: on phones
    // that is about half a texel of error at screen width, which would smear the 1-texel taps).
    struct v2f_post
    {
        float4 pos : SV_POSITION;
        float2 uv : TEXCOORD0;
    };

    v2f_post vert_post(appdata_img v)
    {
        v2f_post o;
        o.pos = UnityObjectToClipPos(v.vertex);
        o.uv = v.texcoord;
        return o;
    }

    half3 Box4(float2 uv, float d)
    {
        float4 o = _MainTex_TexelSize.xyxy * float4(-d, -d, d, d);
        half3 c = tex2D(_MainTex, uv + o.xy).rgb;
        c += tex2D(_MainTex, uv + o.zy).rgb;
        c += tex2D(_MainTex, uv + o.xw).rgb;
        c += tex2D(_MainTex, uv + o.zw).rgb;
        return c * 0.25;
    }

    // Like Box4, on the rendered part of the scene texture only.
    half3 Box4Src(float2 uv)
    {
        float4 o = _MainTex_TexelSize.xyxy * float4(-1.0, -1.0, 1.0, 1.0);
        half3 c = tex2D(_MainTex, min(uv + o.xy, _SrcRect.zw)).rgb;
        c += tex2D(_MainTex, min(uv + o.zy, _SrcRect.zw)).rgb;
        c += tex2D(_MainTex, min(uv + o.xw, _SrcRect.zw)).rgb;
        c += tex2D(_MainTex, min(uv + o.zw, _SrcRect.zw)).rgb;
        return c * 0.25;
    }

    half4 FragPrefilter(v2f_img i) : SV_Target
    {
        half3 c = min(Box4Src((float2)i.uv * _SrcRect.xy), 16.0);
        half brightness = max(c.r, max(c.g, c.b));
        half soft = saturate((brightness - _Threshold) / max(0.0001, _Knee));
        return half4(c * soft * soft, 1.0);
    }

    half4 FragDown(v2f_img i) : SV_Target
    {
        return half4(Box4(i.uv, 1.0), 1.0);
    }

    half4 FragUp(v2f_img i) : SV_Target
    {
        return half4(Box4(i.uv, 0.5), 1.0);
    }

    half3 Fetch(float2 uv)
    {
        return tex2Dlod(_MainTex, float4(min(uv, _SrcRect.zw), 0.0, 0.0)).rgb;
    }

    // Luma squashed into 0..1, so edges in bright HDR areas are judged like dark ones.
    half Luma(half3 c)
    {
        half l = dot(c, half3(0.299, 0.587, 0.114));
        return l / (1.0 + l);
    }

    // Upscale (bilinear) + edge smoothing + sharpening, from 5 taps (+2 on edges).
    half3 Resolve(float2 uv)
    {
        half3 cM = Fetch(uv);
        if (_Filter.x <= 0.0 && _Filter.y <= 0.0) return cM;

        float2 t = _MainTex_TexelSize.xy;
        half3 cN = Fetch(uv + float2(0.0, t.y));
        half3 cS = Fetch(uv - float2(0.0, t.y));
        half3 cE = Fetch(uv + float2(t.x, 0.0));
        half3 cW = Fetch(uv - float2(t.x, 0.0));
        half3 cMin = min(cM, min(min(cN, cS), min(cE, cW)));
        half3 cMax = max(cM, max(max(cN, cS), max(cE, cW)));

        half lN = Luma(cN), lS = Luma(cS), lE = Luma(cE), lW = Luma(cW), lM = Luma(cM);
        half lMin = min(lM, min(min(lN, lS), min(lE, lW)));
        half lMax = max(lM, max(max(lN, lS), max(lE, lW)));
        half range = lMax - lMin;

        half3 o;
        if (_Filter.y > 0.5 && range > max(_Filter.z, lMax * 0.125))
        {
            // Blur along the edge (perpendicular to the luma gradient), like FXAA.
            float2 dir = float2(lS - lN, lE - lW);
            float reduce = max((lN + lS + lE + lW) * (0.25 / 8.0), 1.0 / 128.0);
            float rcpMin = 1.0 / (min(abs(dir.x), abs(dir.y)) + reduce);
            dir = clamp(dir * rcpMin, -4.0, 4.0) * t;
            o = 0.5 * (Fetch(uv - dir * (1.0 / 6.0)) + Fetch(uv + dir * (1.0 / 6.0)));
        }
        else
        {
            // Sharpen, never past the neighbours' own range (no halos).
            o = cM + (cM * 4.0 - (cN + cS + cE + cW)) * _Filter.x;
        }
        return clamp(o, cMin, cMax);
    }

    // Blender's AgX view transform from the baked 32^3 strip (1024x32).
    // Input c is the gamma-space scene value: scene linear = c^2.2 * 2^exposure, which the
    // shaper folds into one log2 per channel: u = log2(c) * _Tone.y + _Tone.z.
    half3 ApplyLut(half3 c)
    {
        float3 u = saturate(log2(max((float3)c, 1e-5)) * _Tone.y + _Tone.z);
        u.z *= _LutParams.z;
        float shift = floor(u.z);
        float2 uv = u.xy * _LutParams.z * _LutParams.xy + _LutParams.xy * 0.5;
        uv.x += shift * _LutParams.y;
        half3 a = tex2Dlod(_LutTex, float4(uv, 0.0, 0.0)).rgb;
        half3 b = tex2Dlod(_LutTex, float4(uv + float2(_LutParams.y, 0.0), 0.0, 0.0)).rgb;
        return lerp(a, b, (half)(u.z - shift));
    }

    half3 Grade(half3 c, float2 uv)
    {
        c = (c - 0.5) * _Contrast + 0.5;
        half lum = dot(c, half3(0.2126, 0.7152, 0.0722));
        c = lerp(half3(lum, lum, lum), c, _Saturation);
        c *= _Tint.rgb;
        float2 d = uv - 0.5;
        c *= saturate(1.0 - dot(d, d) * _Vignette);
        return saturate(c);
    }

    half3 Finish(half3 c, float2 uv)
    {
        if (_Tone.x > 0.5)
        {
            c = clamp(c, 0.0, 64.0);
            c = ApplyLut(c);
        }
        c = Grade(c, uv);
        // Half a step of noise against banding in skies and haze (8-bit screen).
        float2 p = floor(uv * _Out.xy);
        half n = frac(52.9829189 * frac(dot(p, float2(0.06711056, 0.00583715)))) - 0.5;
        return c + n * _Tone.w;
    }

    half4 FragComposite(v2f_post i) : SV_Target
    {
        half3 c = Resolve(i.uv * _SrcRect.xy);
        half3 b = tex2D(_BloomTex, i.uv).rgb;
        c = c + b * _Intensity;
        return half4(Finish(c, i.uv), 1.0);
    }

    half4 FragGrade(v2f_post i) : SV_Target
    {
        return half4(Finish(Resolve(i.uv * _SrcRect.xy), i.uv), 1.0);
    }
    ENDCG

    SubShader
    {
        Cull Off ZWrite Off ZTest Always

        Pass // 0 prefilter
        {
            CGPROGRAM
            #pragma vertex vert_img
            #pragma fragment FragPrefilter
            ENDCG
        }

        Pass // 1 downsample
        {
            CGPROGRAM
            #pragma vertex vert_img
            #pragma fragment FragDown
            ENDCG
        }

        Pass // 2 upsample (added on top)
        {
            Blend One One
            CGPROGRAM
            #pragma vertex vert_img
            #pragma fragment FragUp
            ENDCG
        }

        Pass // 3 final with bloom (high quality)
        {
            CGPROGRAM
            #pragma vertex vert_post
            #pragma fragment FragComposite
            #pragma target 3.0
            ENDCG
        }

        Pass // 4 final without bloom (medium quality)
        {
            CGPROGRAM
            #pragma vertex vert_post
            #pragma fragment FragGrade
            #pragma target 3.0
            ENDCG
        }
    }
    Fallback Off
}
