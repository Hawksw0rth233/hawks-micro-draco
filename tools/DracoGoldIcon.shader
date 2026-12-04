Shader "Hawks/Draco/ControlledGold_Icon"
{
    Properties
    {
        _MainTex ("Gold base color", 2D) = "white" {}
        [Normal] _BumpMap ("Gold normal map", 2D) = "bump" {}
        _Cube ("Gold reflection", Cube) = "" {}
        _StencilType ("Stencil type", Float) = 2
        _DrawIcon ("Draw submesh", Float) = 1
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "Queue" = "Geometry-10" }
        Pass
        {
            Name "DRACO_CONTROLLED_GOLD"
            Offset -1, -1
            Stencil
            {
                Ref [_StencilType]
                WriteMask 3
                Comp Always
                Pass Replace
            }
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"

            sampler2D _MainTex;
            sampler2D _BumpMap;
            samplerCUBE _Cube;
            float4 _MainTex_ST;
            float _DrawIcon;

            struct VertexOutput
            {
                float4 position : SV_POSITION;
                float2 uv : TEXCOORD0;
                half3 normal : TEXCOORD1;
                half3 tangent : TEXCOORD2;
                half3 bitangent : TEXCOORD3;
            };

            VertexOutput vert(appdata_tan input)
            {
                VertexOutput output;
                // ItemIconCreator parks its orthographic render camera at this position.
                float3 offset = _WorldSpaceCameraPos - float3(0, -10, -1);
                bool inventoryCamera = unity_OrthoParams.w > .5 && dot(offset, offset) < .0001;
                output.position = inventoryCamera && _DrawIcon > .5
                    ? UnityObjectToClipPos(input.vertex) : float4(2, 2, 2, 1);
                output.uv = TRANSFORM_TEX(input.texcoord, _MainTex);
                output.normal = UnityObjectToWorldNormal(input.normal);
                output.tangent = UnityObjectToWorldDir(input.tangent.xyz);
                output.bitangent = cross(output.normal, output.tangent) * (input.tangent.w * unity_WorldTransformParams.w);
                return output;
            }

            fixed4 frag(VertexOutput input) : SV_Target
            {
                half3 mapNormal = UnpackNormal(tex2D(_BumpMap, input.uv));
                mapNormal.xy *= .35;
                half3 normal = normalize(input.tangent * mapNormal.x + input.bitangent * mapNormal.y
                    + input.normal * mapNormal.z);
                half3 viewNormal = normalize(mul((float3x3)UNITY_MATRIX_V, normal));
                half3 reflection = normalize(reflect(half3(0, 0, -1), viewNormal) + half3(0, .15, 0));
                half3 environment = texCUBElod(_Cube, float4(reflection, .9)).rgb;
                half key = saturate(dot(viewNormal, half3(.27, .57, .776)));
                half grazing = pow(1 - saturate(viewNormal.z), 3);
                half3 baseColor = tex2D(_MainTex, input.uv).rgb;
                half3 tint = half3(1, .76, .39);
                half3 shine = min(environment, 1) * tint * (.43 + .07 * grazing);
                half3 highlight = tint * pow(key, 18) * .09;
                half baseWeight = .43 + .33 * key;
                half3 gold = baseColor * baseWeight + shine + highlight;
                // Keep detail and the gold hue when a bright reflection crosses the surface.
                half peak = max(gold.r, max(gold.g, gold.b));
                half rolledPeak = peak <= .68 ? peak : .68 + .22 * (1 - exp(-3.5 * (peak - .68)));
                return fixed4(gold * (rolledPeak / max(peak, .0001)), 1);
            }
            ENDCG
        }
    }
}
