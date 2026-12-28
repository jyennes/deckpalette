// Scanlines, a light colour mask and darker corners.
#include "common.fxh"
float4 Main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float4 c = tex2D(BackBuffer, uv);
	float3 t = c.rgb;
	float beam = 0.5 + 0.5 * cos(6.2831853 * pos.y / 3.0);
	t *= lerp(lerp(0.55, 1.0, beam), 1.0, dot(t, LUMA) * 0.5);
	float column = floor(pos.x) % 3.0;
	t *= float3(column < 0.5 ? 1.0 : 0.88, abs(column - 1.0) < 0.5 ? 1.0 : 0.88, column > 1.5 ? 1.0 : 0.88);
	float2 d = uv - 0.5;
	t = saturate(t * 1.2 * (1.0 - dot(d, d) * 0.5));
	c.rgb = lerp(c.rgb, t, Strength);
	return c;
}
technique CRT { pass { VertexShader = FullScreenVS; PixelShader = Main; } }
