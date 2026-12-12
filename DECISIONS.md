# Decisions

## 2026-12-12 — Initial stack and avatar pipeline

- **Control plane:** Python 3.12, FastAPI, SQLite and a dependency-light browser UI. Rationale: Python is already present and FastAPI/Pydantic/Uvicorn are installed; event handling and SQLite are easy to exercise locally.
- **Avatar candidate:** LiveTalking first, behind a replaceable renderer adapter. Its repository currently documents Wav2Lip, MuseTalk and other models, WebRTC/RTMP, action video sequencing and APIs. Its own instructions report Ubuntu 22.04/Python 3.12/PyTorch 2.9.1/CUDA 12.8 and recommend RTX 3060+ for Wav2Lip or RTX 3080 Ti+ for MuseTalk. This machine lacks NVIDIA hardware, so do not install large GPU dependencies or claim local real-time rendering.
- **Lip sync alternative:** MuseTalk MIT code and project-stated commercial-use model availability, with third-party checkpoints/data requiring separate license review. Repository lists image-detail preservation limits and single-frame jitter. It needs a real CUDA benchmark before selection.
- **Portrait motion:** LivePortrait MIT code, but its repository warns that bundled InsightFace detection models are non-commercial; replace those weights/models for commercial use. It animates a portrait but does not provide the complete live TTS/lip-sync/stream pipeline.
- **Speech:** Keep TTS pluggable. OpenAI Realtime offers low-latency audio conversation, but decoupled TTS is simpler when speech must drive a separately rendered mouth. OpenAI docs require disclosing AI-generated voices. Current TTS docs also announce shutdown of `tts-1`, `tts-1-hd`, and `gpt-4o-mini-tts` on 2027-01-06; use a currently supported workflow and recheck before integration.
- **Decision output:** Pydantic-validated JSON allowlists. Gift mappings run deterministically without a model call.
- **Platform access:** Begin with local simulator and operator controls; no platform scraping, credential bypass, or unattended access assumption.
- **Avatar assets:** Do not ship an unlicensed human likeness or third-party action footage. The user must provide an authorized adult avatar source and any licensed action media before render validation.

## Research sources

- [LiveTalking repository](https://github.com/lipku/LiveTalking)
- [LiveTalking Apache 2.0 license](https://github.com/lipku/LiveTalking/blob/main/LICENSE)
- [MuseTalk repository](https://github.com/TMElyralab/MuseTalk)
- [LivePortrait repository](https://github.com/KlingAIResearch/LivePortrait)
- [LivePortrait license and model caveat](https://github.com/KlingAIResearch/LivePortrait/blob/main/LICENSE)
- [OBS Studio](https://github.com/obsproject/obs-studio)
- [OpenAI Realtime API](https://developers.openai.com/api/docs/guides/realtime)
- [OpenAI text-to-speech](https://developers.openai.com/api/docs/guides/text-to-speech)
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
