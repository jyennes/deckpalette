#include "common.fxh"
#include "soft.fxh"
float4 Main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float4 c = tex2D(BackBuffer, uv);
	c.rgb = Clarity(c.rgb, uv, Strength * 1.6);
	return c;
}
technique Clarity_
{
	pass { VertexShader = FullScreenVS; PixelShader = SoftDown; RenderTarget = SoftA; }
	pass { VertexShader = FullScreenVS; PixelShader = SoftX; RenderTarget = SoftB; }
	pass { VertexShader = FullScreenVS; PixelShader = SoftY; RenderTarget = SoftA; }
	pass { VertexShader = FullScreenVS; PixelShader = Main; }
}
