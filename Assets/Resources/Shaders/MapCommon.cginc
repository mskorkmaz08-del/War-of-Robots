// Shared helpers of the map shaders (MapGround, MapSurface, MapFacade, MapWater).
// Colours are worked in linear space, like the Blender scenes they come from, then
// handed to Unity in whichever colour space the project renders in.
#ifndef ROBOTARENA_MAPCOMMON
#define ROBOTARENA_MAPCOMMON

sampler2D _MapNoise;          // tiling value noise, set globally by MapData (R, G, B = three octaves)

half3 ToLin(half3 c) { return c * (c * (c * 0.305306011h + 0.682171111h) + 0.012522878h); }
// A texture sample to linear (sRGB textures arrive linear already in linear colour space).
half3 TexLin(half3 c)
{
#ifdef UNITY_COLORSPACE_GAMMA
    return ToLin(c);
#else
    return c;
#endif
}
half3 FromLin(half3 c)
{
#ifdef UNITY_COLORSPACE_GAMMA
    return max(1.055h * pow(max(c, 0.0h), 0.416666667h) - 0.055h, 0.0h);
#else
    return c;
#endif
}

// Smooth noise in [0, 1] from three world-space projections (no visible seams on walls).
half Noise3(float3 p, half3 w)
{
    half a = tex2D(_MapNoise, p.zy).r, b = tex2D(_MapNoise, p.xz).r, c = tex2D(_MapNoise, p.xy).r;
    return a * w.x + b * w.y + c * w.z;
}

// Noise with more detail (two octaves).
half Noise3D(float3 p, half3 w)
{
    return Noise3(p, w) * 0.66 + Noise3(p * 2.13 + 7.3, w) * 0.34;
}

half Range(half v, half a, half b) { return saturate((v - a) / (b - a)); }

#endif
