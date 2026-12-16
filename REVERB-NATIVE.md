# Reverb Native V03.1 — local conversation TTS

Reverb-TTS INT8, 8 sampling steps, CUDA FP16 computation with quantized weights. Worker `app/backend/reverb_worker.py` binds to loopback port 18873, loads the model once and caches the locally configured voice reference. One generation per request; no vocal gate, seed ranking, or automatic retries. Basic PCM integrity remains mandatory. The Célia adapter writes only the final WAV required by the existing playback queues.

## Local benchmark (2026-12-15)

| Metric | Result |
|---|---:|
| Technically valid responses | 100/100 |
| Generation median | 542.892 ms |
| HTTP median | 545.288 ms |
| HTTP P95 | 613.176 ms |
| Peak CUDA allocation | 1451.402 MiB |
| Model / conditioning loads | 1 / 1 |

Twenty Portuguese phrases repeated five times, sequential requests. This is not a blinded listening test or an end-to-end live comparison under equal load. The earlier local OmniVoice production logs showed a 1.421 s median and 10.765 s P95; differences in workloads limit direct comparison. Human acceptance of live playback remains pending.

## Setup and operation

Use an isolated Python environment with Reverb-TTS 1.0.1, compatible PyTorch CUDA and its dependencies. Cache the released INT8 weights and codec first; runtime is offline. Supply the authorized local `config/voz-oficial-celia.json` with reference path, SHA-256 and transcript. Do not commit private references, configuration, audio, ratings or model weights. Start the worker with that environment's Python and `app/backend/reverb_worker.py`. GET /health exposes its readiness; POST /generate with JSON text and X-Celia-Reverb: 1 returns a 24 kHz mono PCM16 WAV. The worker is intentionally local only.

The OmniVoice studio route and other profiles remain unchanged. Rollback uses the previous Célia TTS selector and official launcher. Keep local backup assets out of Git. Reverb weights are CC BY-NC 4.0; use for noncommercial evaluation unless an appropriate license is obtained. [Upstream](https://github.com/software-mansion-labs/Reverb-TTS).
