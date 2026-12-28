texture BackBufferTex : COLOR;
sampler BackBuffer { Texture = BackBufferTex; AddressU = CLAMP; AddressV = CLAMP; };
static const float2 PX = float2(BUFFER_RCP_WIDTH, BUFFER_RCP_HEIGHT);
static const float3 LUMA = float3(0.2126, 0.7152, 0.0722);

// The slider, 0 to 1. effects.py fills in the value.
// Never remove it: an effect without any uniform crashes gamescope 3.16.30.
uniform float Strength = 1.0;

void FullScreenVS(in uint id : SV_VertexID, out float4 pos : SV_Position, out float2 uv : TEXCOORD)
{
	uv.x = (id == 2) ? 2.0 : 0.0;
	uv.y = (id == 1) ? 2.0 : 0.0;
	pos = float4(uv * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0);
}

float3 At(float2 uv, float x, float y) { return tex2Dlod(BackBuffer, float4(uv + PX * float2(x, y), 0, 0)).rgb; }

// Contrast-adaptive sharpening: strong on soft detail, weak on hard edges.
// The weight stays under 0.2: at 0.25 the division below reaches zero.
float3 Sharpen(float3 c, float3 n, float3 s, float3 w, float3 e, float amount)
{
	float3 lo = min(c, min(min(n, s), min(w, e)));
	float3 hi = max(c, max(max(n, s), max(w, e)));
	float3 k = -sqrt(saturate(min(lo, 1.0 - hi) / max(hi, 0.001))) * amount * (0.28 - 0.1 * amount);
	return saturate((c + (n + s + w + e) * k) / (1.0 + 4.0 * k));
}

// Midtones only. Pure black gets none, so OLED pixels stay off.
float3 Grain(float3 c, float2 pos, float timer, float amount)
{
	float t = floor(timer / 41.67) % 64.0;
	float noise = frac(52.9829189 * frac(dot(pos + t * 5.588238, float2(0.06711056, 0.00583715))));
	float y = dot(c, LUMA);
	return saturate(c + (noise - 0.5) * amount * 4.0 * y * (1.0 - y));
}
