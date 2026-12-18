# Sand AI Magi-2 Video API SDK & CLI (`magi-2-api`)

Minimal, zero-bloat **Python** and **Node.js** CLI/SDK for **Sand AI `magi-2`** (`1080P` native `1920×1080` video + synchronized **44.1 kHz stereo audio**, `4–30s` integer duration, up to **10 reference images / 5 videos / 5 audio clips**, watermark-free by default) over an OpenAI-compatible `POST /v1/videos` endpoint.

- **Playable Magi-2 Prompts & Live API Spec Hub:** https://modelpop.dev/prompts/model/magi-2
- **Live Pricing & Calculator (`GET /api/pricing`):** https://modelpop.dev/pricing/magi-2
- **30-Day Public `$0` Failure Refund Telemetry:** https://modelpop.dev/api/public/reliability

---

## Live Pricing Comparison (`2026-12-18`)

| Provider | Resolution & Audio | Per-Second Rate | 5s Clip | 10s Clip | Top-Up Fee / Sub | Failed-Job Policy |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **ModelPop AI (`magi-2`)** | `1080P` + 44.1 kHz stereo audio | **`$0.072/s`** | **`$0.36`** | **`$0.72`** | `0%` fee · `$0/mo` (`$5` min prepaid) | **Auto `$0` refund** + `Idempotency-Key` |
| Sand AI Official | `1080P` + stereo audio | `$0.080/s` | `$0.40` | `$0.80` | Direct billing | Vendor policy |
| fal.ai | `1080P` + stereo audio | `$0.100/s` | `$0.50` | `$1.00` | Pay-as-you-go | Vendor policy |

*(Full open-source daily pricing tracker: [modelpop-ai/benchmarks](https://github.com/modelpop-ai/benchmarks) · [Hugging Face Space](https://huggingface.co/spaces/modelpop-ai/multimodal-ai-api-pricing-2026))*

---

## Hard `magi-2` Parameter Rules (Built Into Both SDKs)

1. **Integer Duration Only (`4..30`):** Fractional durations and `duration=-1` are rejected pre-flight (`$0` charged).
2. **Public `https://` Reference URLs Only:** `first_frame`, `last_frame`, and `reference_image` entries must be public `https://` URLs (inline `data:` base64 URIs are rejected pre-flight at `$0` cost).
3. **`Idempotency-Key` Retry Safety:** Every request sends a deterministic `Idempotency-Key` header so client/network retries return the cached `2xx` task for 24h without double-charging.

---

## Quick Start — Python (Zero Dependencies Beyond Stdlib)

```bash
export MODELPOP_API_KEY="sk-your-key"   # Create at https://modelpop.dev ($5 min prepaid, Card / Apple Pay / Alipay)

# 1. Text-to-Video (6s 1080P + stereo audio = $0.432)
python magi2.py \
  --prompt "Handheld 35mm tracking shot of a street chef tossing wok noodles in a rain-slicked neon alley. Audio: crisp sizzling wok fire and steady rain." \
  --duration 6 \
  --ratio 16:9 \
  --out street_chef.mp4

# 2. Image-to-Video (public https:// first_frame)
python magi2.py \
  --prompt "Gentle dolly-in as steam curls past glowing amber lanterns. Audio: soft rain and distant footsteps." \
  --first-frame "https://example.com/keyframe.jpg" \
  --duration 5 \
  --out alley_i2v.mp4
```

## Quick Start — Node.js 18+ (Zero Dependencies)

```bash
export MODELPOP_API_KEY="sk-your-key"

node magi2.mjs \
  --prompt "Aerial drone push through alpine clouds at golden hour revealing a sunlit ridge. Audio: crisp mountain wind and subtle orchestral swell." \
  --duration 5 \
  --ratio 16:9 \
  --out alpine_magi2.mp4
```

## Minimal `curl` Example

```bash
curl -sS -X POST https://modelpop.dev/v1/videos \
  -H "Authorization: Bearer $MODELPOP_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: magi2-demo-$(date +%s)" \
  -d '{
    "model": "magi-2",
    "prompt": "Handheld 35mm tracking shot of a street chef tossing wok noodles in a rain-slicked neon alley. Audio: crisp sizzling wok fire and steady city rain.",
    "duration": 5,
    "ratio": "16:9",
    "generate_audio": true
  }'
```

Poll `GET https://modelpop.dev/v1/videos/<id>` every 8 seconds until `status` is `completed`, then download `video_url` (or `GET /v1/videos/<id>/content`).

---

## Ecosystem Integrations (All MIT Open-Source)

- **ComfyUI Drag-and-Drop JSON (`workflows/magi_2_1080p_stereo_audio.json`):** https://github.com/modelpop-ai/comfyui-modelpop
- **n8n Community Node (`n8n-nodes-modelpop`):** https://github.com/modelpop-ai/n8n-nodes-modelpop
- **Hosted Remote HTTP MCP (`https://modelpop.dev/mcp`) & npm Server:** https://github.com/modelpop-ai/modelpop-mcp-server
- **Agent Skills (`npx skills add modelpop-ai/skills`):** https://github.com/modelpop-ai/skills
- **Complete Magi-2 Engineering Guide:** https://modelpop.dev/blog/sand-ai-magi-2-video-api-pricing-guide-2026

## License

MIT
