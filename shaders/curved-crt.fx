// An old curved TV: bulging glass, thick scanlines, soft picture, dark corners.
#include "common.fxh"
float4 Main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float2 p = uv * 2.0 - 1.0;
	p *= 1.0 + p.yx * p.yx * float2(0.035, 0.055) * Strength;
	float2 at = p * 0.5 + 0.5;
	float3 t = At(at, 0, 0) * 0.5 + (At(at, -0.8, 0) + At(at, 0.8, 0)) * 0.25;
	float beam = 0.5 + 0.5 * cos(6.2831853 * at.y * BUFFER_HEIGHT / 4.0);
	t *= lerp(1.0, lerp(lerp(0.45, 1.0, beam), 1.0, dot(t, LUMA) * 0.5), Strength);
	float2 rim = saturate((1.0 - abs(p)) * float2(BUFFER_WIDTH, BUFFER_HEIGHT) / 6.0);  // soft glass edge
	float2 q = p * p;
	t *= lerp(1.0, 1.3 * (1.0 - 0.18 * (q.x + q.y)), Strength) * rim.x * rim.y;
	return float4(saturate(t), 1.0);
}
technique CurvedCRT { pass { VertexShader = FullScreenVS; PixelShader = Main; } }
