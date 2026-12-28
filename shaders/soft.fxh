// Quarter-size blur. An effect draws into SoftA first, then runs SoftX and SoftY.
texture SoftA { Width = BUFFER_WIDTH / 4; Height = BUFFER_HEIGHT / 4; Format = RGBA8; };
texture SoftB { Width = BUFFER_WIDTH / 4; Height = BUFFER_HEIGHT / 4; Format = RGBA8; };
sampler SampA { Texture = SoftA; AddressU = CLAMP; AddressV = CLAMP; };
sampler SampB { Texture = SoftB; AddressU = CLAMP; AddressV = CLAMP; };

float3 Small(float2 uv) { return 0.25 * (At(uv, -1, -1) + At(uv, 1, -1) + At(uv, -1, 1) + At(uv, 1, 1)); }
float4 SoftBlur(sampler s, float2 uv, float2 d)
{
	return float4(tex2D(s, uv).rgb * 0.227027
	     + (tex2D(s, uv + d * 1.384615).rgb + tex2D(s, uv - d * 1.384615).rgb) * 0.316216
	     + (tex2D(s, uv + d * 3.230769).rgb + tex2D(s, uv - d * 3.230769).rgb) * 0.070270, 1.0);
}
float4 SoftX(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { return SoftBlur(SampA, uv, float2(PX.x * 6.0, 0)); }
float4 SoftY(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { return SoftBlur(SampB, uv, float2(0, PX.y * 6.0)); }
float4 SoftDown(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { return float4(Small(uv), 1.0); }

// Local contrast: compares each pixel with the brightness around it.
float3 Clarity(float3 c, float2 uv, float amount)
{
	float y = dot(c, LUMA);
	float d = y - dot(tex2D(SampA, uv).rgb, LUMA);
	d /= 1.0 + 16.0 * abs(d);                     // hard edges get less, which avoids halos
	float target = saturate(y + d * amount * 4.0 * y * (1.0 - y));
	return saturate(c * target / max(y, 0.001));  // scales, so black stays black and hue is kept
}
