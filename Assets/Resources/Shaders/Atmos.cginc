// Atmosphere shared by every map, robot, particle and sky shader: height fog with
// sun inscatter (aerial perspective), set per map by Frontier.Haze through Atmos.cs.
//   density(y) = _AtmParams.x * exp(-_AtmParams.y * (y - _AtmParams.z))
// integrated in closed form along the ray from the camera, so mist lies in the pit,
// the valley and the streets while the far mountain tops stay clear. The fog colour
// turns towards _AtmSun when looking into the sun (warm dusty glow).
// _AtmOn = 0 (the menu, ?atm=0, Low quality) gives Unity's own linear fog instead, so the
// shaders look exactly as before. Works in whatever colour space the frame is in (gamma
// here), like Unity's fog. No depth texture, no extra pass: about 25 ALU per pixel.
#ifndef ROBOTARENA_ATMOS
#define ROBOTARENA_ATMOS

#include "UnityCG.cginc"

float _AtmOn;            // 1: height fog below; 0: Unity's linear fog
half4 _AtmFog;           // rgb: haze colour away from the sun
half4 _AtmSun;           // rgb: haze colour looking into the sun
float4 _AtmParams;       // density at base height (1/m), falloff (1/m), base height (m), clear distance (m)
float4 _AtmSunDir;       // xyz: direction towards the sun, w: glow exponent
float4 _AtmExtra;        // x: most fog anything gets, y: sky horizon band (sin of elevation), z: haze veil over the whole sky

// Haze colour seen along a direction (unit vector from the camera).
half3 AtmColor(float3 dir)
{
    half s = pow(saturate(dot(dir, _AtmSunDir.xyz)), _AtmSunDir.w);
    return lerp(_AtmFog.rgb, _AtmSun.rgb, s);
}

// How much haze lies between the camera and a world position (0 none, 1 all), and its colour.
half AtmFog(float3 wpos, out half3 col)
{
    float3 v = wpos - _WorldSpaceCameraPos.xyz;
    float d = max(length(v), 1e-3);
    if (_AtmOn > 0.5)
    {
        float k = _AtmParams.y;
        float x = clamp(k * v.y, -40.0, 40.0);
        // (1 - e^-x) / x, the mean density along the ray relative to the camera's height
        float g = abs(x) > 1e-3 ? (1.0 - exp(-x)) / x : 1.0 - 0.5 * x;
        float cam = exp(clamp(-k * (_WorldSpaceCameraPos.y - _AtmParams.z), -40.0, 4.0));
        float od = _AtmParams.x * cam * g * max(d - _AtmParams.w, 0.0);
        col = AtmColor(v / d);
        return min(1.0 - exp(-od), _AtmExtra.x);
    }
    // Unity's linear fog (unity_FogParams: z = -1 / (end - start), w = end / (end - start)).
    col = unity_FogColor.rgb;
    if (abs(unity_FogParams.z) + abs(unity_FogParams.w) < 1e-6) return 0;
    float z = -mul(UNITY_MATRIX_V, float4(wpos, 1.0)).z;
    return 1.0 - saturate(z * unity_FogParams.z + unity_FogParams.w);
}

float _SceneDither;       // 1 while the scene renders into PostFx's R11G11B10 buffer (0: off, ?dith=0)

// Relative dither against banding in the R11G11B10 scene buffer. Float formats quantise
// relative to the value (6 mantissa bits red/green, 5 blue), so the noise is relative too:
// about half a step at the bottom of each octave. px: pixel position on the target.
half3 AtmDither(half3 c, float2 px)
{
    float n = frac(52.9829189 * frac(dot(floor(px), float2(0.06711056, 0.00583715)))) - 0.5;
    return c * (1.0 + (half)(n * _SceneDither) * half3(1.0 / 64.0, 1.0 / 64.0, 1.0 / 32.0));
}

// Puts the haze over a shaded colour (the additive light pass only fades out).
half3 AtmApply(half3 c, float3 wpos)
{
    half3 fc;
    half f = AtmFog(wpos, fc);
#ifdef UNITY_PASS_FORWARDADD
    return c * (1.0 - f);
#else
    c = lerp(c, fc, f);
    UNITY_BRANCH
    if (_SceneDither > 0.5)
    {
        // The pixel this world position lands on (wpos is per pixel, so this is exact).
        float4 cp = mul(UNITY_MATRIX_VP, float4(wpos, 1.0));
        c = AtmDither(c, (cp.xy / cp.w * 0.5 + 0.5) * _ScreenParams.xy);
    }
    return c;
#endif
}

// finalcolor function for surface shaders whose Input has worldPos:
//   #pragma surface surf Standard ... finalcolor:AtmFinal nofog
//   ATM_FINAL(SurfaceOutputStandard, worldPos)
#define ATM_FINAL(OUT, POS) void AtmFinal(Input IN, OUT o, inout fixed4 color) { color.rgb = AtmApply(color.rgb, IN.POS); }

#endif
