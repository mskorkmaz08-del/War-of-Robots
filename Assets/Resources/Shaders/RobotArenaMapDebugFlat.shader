// Test only: draws a mesh in its vertex colour, unlit, with nothing but position and colour.
Shader "RobotArena/MapDebugFlat"
{
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            struct appdata { float4 vertex : POSITION; float4 color : COLOR; };
            struct v2f { float4 pos : SV_POSITION; half4 color : COLOR; };
            v2f vert(appdata v) { v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.color = v.color; return o; }
            half4 frag(v2f i) : SV_Target { return half4(i.color.rgb * half3(1.0, 0.6, 0.6), 1); }
            ENDCG
        }
    }
}
