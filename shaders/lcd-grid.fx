// An old handheld: chunky pixels with thin gaps and faint colour stripes.
#include "common.fxh"
float4 Main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float4 c = tex2D(BackBuffer, uv);
	float2 cell = floor(pos.xy / 3.0) * 3.0 + 1.5;
	float2 mid = cell * PX;
	float3 t = 0.25 * (At(mid, -0.75, -0.75) + At(mid, 0.75, -0.75) + At(mid, -0.75, 0.75) + At(mid, 0.75, 0.75));
	float2 inside = floor(pos.xy) % 3.0;
	t *= inside.x < 0.5 ? float3(1.0, 0.8, 0.8) : (inside.x < 1.5 ? float3(0.8, 1.0, 0.8) : float3(0.8, 0.8, 1.0));
	t *= inside.y > 1.5 ? 0.6 : 1.0;
	c.rgb = lerp(c.rgb, saturate(t * 1.3), Strength);
	return c;
}
technique LCDGrid { pass { VertexShader = FullScreenVS; PixelShader = Main; } }
