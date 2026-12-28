#include "common.fxh"
float4 Main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float4 c = tex2D(BackBuffer, uv);
	c.rgb = Sharpen(c.rgb, At(uv, 0, -1), At(uv, 0, 1), At(uv, -1, 0), At(uv, 1, 0), Strength);
	return c;
}
technique Sharpen_ { pass { VertexShader = FullScreenVS; PixelShader = Main; } }
