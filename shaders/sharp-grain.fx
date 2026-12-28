#include "common.fxh"
uniform float Timer < source = "timer"; >;
float4 Main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float4 c = tex2D(BackBuffer, uv);
	c.rgb = Sharpen(c.rgb, At(uv, 0, -1), At(uv, 0, 1), At(uv, -1, 0), At(uv, 1, 0), Strength);
	c.rgb = Grain(c.rgb, pos.xy, Timer, Strength * 0.14);
	return c;
}
technique SharpGrain { pass { VertexShader = FullScreenVS; PixelShader = Main; } }
