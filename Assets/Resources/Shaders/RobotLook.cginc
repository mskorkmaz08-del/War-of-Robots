// Shared by RobotArena/Triplanar and RobotArena/TriplanarVP (the robots): paint wear that
// reads as wear, specular occlusion and a faint horizon rim. Needs _MaskTex declared first.
#ifndef ROBOTARENA_ROBOTLOOK
#define ROBOTARENA_ROBOTLOOK

#include "UnityPBSLighting.cginc"

half _Wear;             // per robot through a MaterialPropertyBlock (RobotWear.cs): 0 fresh .. 1 near death
float _RobotWearOff;    // global, 1 with ?wear=0: the old even paint-chip speckle everywhere
float _RobotRimOff;     // global, 1 with ?wear=0 too: no specular occlusion or rim (the old look)

// How much paint is left (1 painted, 0 bare steel) from the chip mask (mask.b), and how much
// soot darkens the plate. The mask's chips used to show everywhere at an even density, which
// at gameplay distance read as black-and-white noise on dark paint. Now:
//  - chips survive only where the mask has a big chipped patch nearby (its own blurred copy)
//    and inside metre-sized worn regions, so they gather in clusters instead of an even
//    speckle repeating every tile; isolated scratches go;
//  - sharp rounded rims and the undersides get chipped too (where boots and rocks hit);
//  - they fade out beyond 25-65 m, where they were finer than a pixel and only shimmered;
//  - _Wear (damage taken) widens the chipped patches and adds soot.
// p: triplanar coordinates (tiles), uv: the projection that faces the surface most,
// geoN: the smooth world normal of the mesh (no normal map), worldN: with the normal map.
half RobotPaint(half maskB, float2 uv, float3 p, half3 geoN, half3 worldN, float3 wpos, out half soot)
{
    soot = 0;
    if (_RobotWearOff > 0.5) return maskB;
    half wear = saturate(_Wear);
    half chip = 1 - maskB;
    // Near a big chipped patch of the mask itself (its blurred copy)...
    half blurB = tex2Dlod(_MaskTex, float4(uv, 0, 4.5)).b;
    half cluster = saturate((0.97 + 0.02 * wear - blurB) / (0.25 - 0.12 * wear));
    // ...and inside a worn region: the mask blurred again at another scale and offset gives
    // metre-sized patches with and without chips, so the tile's pattern no longer repeats evenly
    // (about half the surface; more as damage grows).
    half region = saturate((0.975 + 0.02 * wear - tex2Dlod(_MaskTex, float4(uv * 0.31 + 0.37, 0, 6)).b) / 0.06);
    // Curvature in 1/m: how fast the smooth normal turns per metre on screen.
    half curv = length(fwidth(geoN)) / max(length(fwidth(wpos)), 1e-4);
    half zone = max(cluster * region, saturate((curv - 2.0) / 6.0) * 0.9);
    zone = max(zone, saturate(-worldN.y) * 0.5);
    half fade = saturate(1.0 - (distance(_WorldSpaceCameraPos.xyz, wpos) - 25.0) / 40.0);
    // Crisp chip edges (a partly kept chip would read as faded paint), then the distance fade.
    chip = smoothstep(0.3, 0.6, chip * zone) * fade;
    if (wear > 0.01)
    {
        half r = tex2Dlod(_MaskTex, float4(p.zx * 0.37 + p.y * 0.21, 0, 5)).r;
        soot = wear * saturate((r - 0.13) / 0.08) * 0.55;
    }
    return 1 - chip;
}

// Standard lighting plus one number: how much of the reflected sky the surface may show.
struct SurfaceOutputRobot
{
    fixed3 Albedo;
    float3 Normal;
    half3 Emission;
    half Metallic;
    half Smoothness;
    half Occlusion;
    fixed Alpha;
    half SpecOcc;
};

inline SurfaceOutputStandard RobotStd(SurfaceOutputRobot s)
{
    SurfaceOutputStandard o;
    o.Albedo = s.Albedo;
    o.Normal = s.Normal;
    o.Emission = s.Emission;
    o.Metallic = s.Metallic;
    o.Smoothness = s.Smoothness;
    o.Occlusion = s.Occlusion;
    o.Alpha = s.Alpha;
    return o;
}

inline half4 LightingRobot(SurfaceOutputRobot s, float3 viewDir, UnityGI gi)
{
    return LightingStandard(RobotStd(s), viewDir, gi);
}

inline void LightingRobot_GI(SurfaceOutputRobot s, UnityGIInput data, inout UnityGI gi)
{
    LightingStandard_GI(RobotStd(s), data, gi);
    gi.indirect.specular *= s.SpecOcc;
}

// Specular occlusion: a reflection that points below the plate's own horizon (the normal
// map bent it there) cannot see the sky, and cavities reflect less than they are lit
// (Standard only applies the occlusion once). Returns the factor for the reflected sky.
half RobotSpecOcc(half3 worldN, half3 geoN, half3 viewDir, half occlusion)
{
    if (_RobotRimOff > 0.5) return 1;
    half3 r = reflect(-viewDir, worldN);
    half h = saturate(1.0 + 1.3 * dot(r, geoN));
    return h * h * lerp(1.0, occlusion, 0.6);
}

// A faint rim of horizon light on edges turned away from the camera, so dark machines
// stand out from dark ground. Weak on purpose: matt, not a glossy outline.
half3 RobotRim(half3 worldN, half3 viewDir, half occlusion)
{
    if (_RobotRimOff > 0.5) return 0;
    half f = 1.0 - saturate(dot(worldN, viewDir));
    f *= f;
    return (f * f * 0.12 * occlusion) * unity_AmbientEquator.rgb;
}

#endif
