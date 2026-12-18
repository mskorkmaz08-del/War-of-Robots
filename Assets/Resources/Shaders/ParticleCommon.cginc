// Shared by RobotArena/ParticleAlpha and RobotArena/ParticleAdditive: the sums of Unity's
// legacy particle shaders (2 x vertex colour x tint x texture) plus
//  - a fade near the lens, so smoke right in front of the camera stops filling the screen
//    as a flat wall (and drawing it costs no more overdraw than it shows);
//  - a fade into the ground below a height the effect gives (_GroundY, per system through a
//    MaterialPropertyBlock; Fx sets it for blasts near the ground), so puffs stop showing a
//    hard cut line where they meet the dirt. No depth texture needed;
//  - the map's haze (Atmos.cginc), per vertex.
#ifndef ROBOTARENA_PARTICLE
#define ROBOTARENA_PARTICLE

#include "UnityCG.cginc"
#include "Atmos.cginc"

sampler2D _MainTex;
float4 _MainTex_ST;
fixed4 _TintColor;
float4 _NearFade;      // x: fully faded this close to the camera (m), y: over how many metres it comes back
float _GroundY;        // world height of the ground under the effect (far below = off)
float _GroundSoft;     // metres over which a puff fades into the ground

struct appdata_p
{
    float4 vertex : POSITION;
    fixed4 color : COLOR;
    float2 texcoord : TEXCOORD0;
    UNITY_VERTEX_INPUT_INSTANCE_ID
};

struct v2f_p
{
    float4 pos : SV_POSITION;
    fixed4 color : COLOR;
    float2 uv : TEXCOORD0;
    float3 wpos : TEXCOORD1;
    half4 fog : TEXCOORD2;    // rgb: haze colour, a: haze amount
    UNITY_VERTEX_OUTPUT_STEREO
};

v2f_p vert_p(appdata_p v)
{
    v2f_p o;
    UNITY_SETUP_INSTANCE_ID(v);
    UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
    o.pos = UnityObjectToClipPos(v.vertex);
    o.color = v.color;
    o.uv = TRANSFORM_TEX(v.texcoord, _MainTex);
    o.wpos = mul(unity_ObjectToWorld, v.vertex).xyz;
    half3 fc;
    half f = AtmFog(o.wpos, fc);
    o.fog = half4(fc, f);
    return o;
}

fixed4 frag_p_base(v2f_p i)
{
    fixed4 col = 2.0 * i.color * _TintColor * tex2D(_MainTex, i.uv);
    half near = saturate((distance(i.wpos, _WorldSpaceCameraPos.xyz) - _NearFade.x) / max(_NearFade.y, 0.01));
    half ground = saturate((i.wpos.y - _GroundY) / max(_GroundSoft, 0.01));
    col.a = saturate(col.a) * near * ground;
    return col;
}

#endif
