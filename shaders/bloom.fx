// Glow around bright areas.
#include "common.fxh"
#include "soft.fxh"
float4 Bright(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float3 c = Small(uv);
	return float4(c * smoothstep(0.55, 0.95, max(c.r, max(c.g, c.b))), 1.0);
}
float4 Main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float4 c = tex2D(BackBuffer, uv);
	c.rgb = 1.0 - (1.0 - c.rgb) * (1.0 - tex2D(SampA, uv).rgb * Strength * 0.7);
	return c;
}
technique Bloom
{
	pass { VertexShader = FullScreenVS; PixelShader = Bright; RenderTarget = SoftA; }
	pass { VertexShader = FullScreenVS; PixelShader = SoftX; RenderTarget = SoftB; }
	pass { VertexShader = FullScreenVS; PixelShader = SoftY; RenderTarget = SoftA; }
	pass { VertexShader = FullScreenVS; PixelShader = Main; }
}
