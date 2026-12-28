// Clarity, sharpening and light edge smoothing. Jagged edges are smoothed and
// everything else is sharpened, so the two never fight over the same pixel.
#include "common.fxh"
#include "soft.fxh"
float4 Main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
	float4 c = tex2D(BackBuffer, uv);
	float3 n = At(uv, 0, -1), s = At(uv, 0, 1), w = At(uv, -1, 0), e = At(uv, 1, 0);
	float3 sharp = Sharpen(c.rgb, n, s, w, e, Strength);

	float yc = dot(c.rgb, LUMA), yn = dot(n, LUMA), ys = dot(s, LUMA), yw = dot(w, LUMA), ye = dot(e, LUMA);
	float top = max(yc, max(max(yn, ys), max(yw, ye)));
	float range = top - min(yc, min(min(yn, ys), min(yw, ye)));
	float edge = smoothstep(0.15, 0.35, range / max(top, 0.1));

	// Blend along the edge, never across it.
	float2 along = float2(-(yn - ys), yw - ye);
	along *= 0.75 / max(max(abs(along.x), abs(along.y)), 0.0001);
	float3 smoothed = 0.5 * (At(uv, along.x, along.y) + At(uv, -along.x, -along.y));

	c.rgb = lerp(sharp, smoothed, edge * 0.7 * saturate(Strength * 2.0));
	c.rgb = Clarity(c.rgb, uv, Strength * 1.4);
	return c;
}
technique HDLook
{
	pass { VertexShader = FullScreenVS; PixelShader = SoftDown; RenderTarget = SoftA; }
	pass { VertexShader = FullScreenVS; PixelShader = SoftX; RenderTarget = SoftB; }
	pass { VertexShader = FullScreenVS; PixelShader = SoftY; RenderTarget = SoftA; }
	pass { VertexShader = FullScreenVS; PixelShader = Main; }
}
