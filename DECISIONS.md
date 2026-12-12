# Decisions

## 2026-12-12 — Initial stack and avatar pipeline

- **Control plane:** Python 3.12, FastAPI, SQLite and a dependency-light browser UI. Rationale: Python is already present and FastAPI/Pydantic/Uvicorn are installed; event handling and SQLite are easy to exercise locally.
- **Avatar candidate:** LiveTalking first, behind a replaceable renderer adapter. Its repository currently documents Wav2Lip, MuseTalk and other models, WebRTC/RTMP, action video sequencing and APIs. Its own instructions report Ubuntu 22.04/Python 3.12/PyTorch 2.9.1/CUDA 12.8 and recommend RTX 3060+ for Wav2Lip or RTX 3080 Ti+ for MuseTalk. This machine lacks NVIDIA hardware, so do not install large GPU dependencies or claim local real-time rendering.
- **Lip sync alternative:** MuseTalk MIT code and project-stated commercial-use model availability, with third-party checkpoints/data requiring separate license review. Repository lists image-detail preservation limits and single-frame jitter. It needs a real CUDA benchmark before selection.
- **Portrait motion:** LivePortrait MIT code, but its repository warns that bundled InsightFace detection models are non-commercial; replace those weights/models for commercial use. It animates a portrait but does not provide the complete live TTS/lip-sync/stream pipeline.
- **Speech:** Keep TTS pluggable. OpenAI Realtime offers low-latency audio conversation, but decoupled TTS is simpler when speech must drive a separately rendered mouth. OpenAI docs require disclosing AI-generated voices. Current TTS docs also announce shutdown of `tts-1`, `tts-1-hd`, and `gpt-4o-mini-tts` on 2027-01-06; use a currently supported workflow and recheck before integration.
- **Decision output:** Pydantic-validated JSON allowlists. Gift mappings run deterministically without a model call.
- **OpenAI decisions:** Implement the server-side Responses API adapter with strict JSON Schema plus independent Pydantic validation. Credentials and model name are loaded from process environment or ignored local `.env`. Calls request `store:false`, and usage token counts/request IDs are retained without conversation payloads. No live API call has been verified yet.
- **Platform access:** Begin with local simulator and operator controls; no platform scraping, credential bypass, or unattended access assumption.
- **Avatar assets:** Use an original generated fictional adult portrait as the source image; do not ship an unlicensed human likeness or third-party action footage. The talking/dance clips still require generation with a compatible animation service or appropriately licensed media before render validation.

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

## Compatibility and fit matrix

| Option | License / commercial notes | Runtime and API | Visual/audio fit | Decision |
| --- | --- | --- | --- | --- |
| LiveTalking | Apache-2.0 code. Its README asks for a LiveTalking watermark/logo on published platform videos. Check each model, TTS, weights and avatar asset license separately. | Current instructions test Ubuntu 22.04, Python 3.12, PyTorch 2.9.1 and CUDA 12.8. The README links a Windows bundle, but that is not the same as a reproducible native Windows source setup. Provides `/human`, `/humanaudio`, registry-based TTS/Avatar/Output modules, WebRTC/RTMP and action video orchestration. WSL2 is not explicitly documented in the checked install path. | Recommends RTX 3060+ for its Wav2Lip path and RTX 3080 Ti+ for MuseTalk; publishes higher benchmark results on stronger cards. It supports playing custom videos between speech turns, which can host full-body dance footage, but the face renderer remains separate. Chinese voice depends on TTS provider. | First integration candidate, deployed in a separate Linux/CUDA service after GPU/asset readiness. Do not mix its dependencies into the control plane. |
| MuseTalk | MIT code; repository says its weights are available for any purpose, but identifies HDTF/private training data and says to contact HDTF owners about commercialization. Check every third-party model and data license. | Instructions recommend Python 3.10 and CUDA 11.7/11.8, unlike LiveTalking's current documented stack. A face-region model; not a streaming/chat controller. No official Windows or WSL2 support promise in inspected setup instructions. | Project claims Chinese/English/Japanese audio input and 30+ FPS on Tesla V100. It generates a 256×256 face region; the repository calls out single-frame jitter and identity-detail limits. It needs a separate TTS and body-video compositor. | Keep as a benchmarked alternative if its output and exact checkpoints clear license and identity tests. Not selected as full runtime. |
| LivePortrait | MIT code; bundled InsightFace detector models are non-commercial. Remove/replace them for commercial use. | Windows installer exists, and the repository also lists macOS support. Portrait animation/retargeting APIs do not provide a live TTS + lip-sync + event + OBS system. | Good for still-image/video-driven head and expression motion. It is portrait-focused, not a full-body renderer or Chinese TTS engine. | Optional portrait-motion experiment only. |
| OBS Studio | GPL-2.0. | Mature Windows/macOS/Linux application and standard streaming output/scene control. Integrate through its supported WebSocket interface or browser/media sources after renderer output is ready. | Does not generate an avatar, voice or interactions. | Use OBS as the operator-facing stream compositor; keep the renderer output as an independent source. |
| OpenAI Realtime / Responses + TTS | Hosted API, usage-priced; see current terms and policies. AI voice disclosure is required. API models and prices change. | Realtime offers low-latency speech and interruption control. Responses structured outputs can constrain decisions; application must still handle refusals, incomplete results, API errors and business rules. | Natural speech/audio pipeline; Chinese quality, voice style, latency and costs must be measured using the actual chosen model. Current TTS docs announce shutdown of `tts-1`, `tts-1-hd`, and `gpt-4o-mini-tts` on 2027-01-06. | Use Responses for decision JSON and the Realtime WebSocket workflow for speech once credentials are supplied; keep Windows SAPI as a local preview fallback and benchmark other local TTS models on qualified hardware. |

### Interoperability conclusion

These projects are not drop-in compatible at the Python environment level: their documented Python, PyTorch and CUDA versions differ, and model weights/licenses are separate. Integrate them over versioned HTTP/WebRTC media contracts instead of importing them into the same process. No VRAM claim can be made for this machine because it has no CUDA device and these GPU engines were not installed or run here. The host's integrated 4 GiB Radeon shared-memory report is not equivalent to supported NVIDIA VRAM.

### Stage 0 acceptance thresholds

- **Control plane:** starts on localhost, health check succeeds, invalid action is rejected, duplicate event IDs do not repeat effects, memory is persistent/deletable, emergency stop rejects new events.
- **Avatar/voice:** approved adult asset and action-media rights documented; Chinese speech audibly plays; generated mouth is synchronized against the same audio; switch between idle/talk/dance inspected for identity discontinuity.
- **Performance:** collect actual output resolution/FPS, audio-to-first-frame latency, event-to-audio latency, action latency, CPU/RAM/GPU/VRAM and temperature on the chosen machine. Targets remain 1080p/25 FPS, 3 seconds and 500 ms; none are yet measured.
- **Streaming/stability:** capture through OBS, verify AI disclosure, operate for 8 hours and inspect memory/VRAM drift and recovery logs.


## 2026-12-12 — Local Chinese speech evaluation

- Added a `windows_sapi` speech adapter for an actual local WAV preview and for synthesizing validated OpenAI decision text when that provider is selected. It uses installed Microsoft Mandarin voices, accepts only known voice names, and never interprets user text as PowerShell code. Audio files are generated in ignored `data/audio` storage and served only by UUID filename. This is a development fallback, not a claim of natural livestream-quality speech.
- Evaluated the community [CosyVoice.cpp](https://github.com/Lourdle/cosyvoice.cpp) C++ runtime on this host instead of relying on published latency claims. The runtime code is MIT, the CosyVoice model pack declares Apache-2.0, and Windows CPU backend loaded on Ryzen 7 7840HS. With Fun-CosyVoice3-0.5B Q8_0, 12 CPU threads generated an 11.24-second 24 kHz Chinese WAV in 28.04 seconds of synthesis (29.10 seconds total). Real-time factor was approximately 2.50, so it misses live response requirements on this machine. The local tokenizer frontend took 2.94 seconds on an 8.89-second reference clip.
- The downloaded CosyVoice runtime, GGML libraries, ONNX frontend models, model weights and test files are stored under `D:\CodexData\CodexDownloads\beautifyLive-tts`; they are not checked into the project. The machine's AMD Radeon 780M was not used because the runtime's tested Vulkan device list does not include AMD; the CPU measurement is the accepted result. The available system SAPI voice is acceptable for functional playback validation only.
- Retain a pluggable renderer/TTS architecture. Use an authorized external TTS voice or a qualified accelerated runtime after the user provides any needed API credentials/billing authorization or a licensed reference voice. A photorealistic avatar and its talking/dancing source media remain necessary to validate lip-sync and continuity.

References:
- [CosyVoice.cpp runtime, usage, backend notes and license](https://github.com/Lourdle/cosyvoice.cpp)
- [CosyVoice.cpp releases](https://github.com/Lourdle/cosyvoice.cpp/releases)
- [CosyVoice3 GGUF model card and license](https://huggingface.co/Lourdle/Fun-CosyVoice3-0.5B-2512-GGUF)
- [Official CosyVoice models and upstream code](https://github.com/QwenLM/CosyVoice)


## 2026-12-12 — Current Realtime speech route

- Added a server-side Realtime WebSocket speech adapter for exact Chinese text-to-audio generation. It requests the currently documented `gpt-realtime-2.1-mini` model by default, accepts only published Realtime voice IDs, receives PCM chunks over the server-owned WebSocket, writes a 24 kHz mono WAV and never exposes the API key to the browser. The adapter runs only when the operator selects OpenAI Realtime and supplies `OPENAI_API_KEY`; both manual preview and validated AI decisions can use it.
- The current Audio API `/v1/audio/speech` model lineup is scheduled to shut down on 2027-01-06. New integrations are directed to Realtime, so the system uses the WebSocket workflow instead of adding a dependency on the soon-to-be-retired Speech endpoint. Live latency, Chinese voice quality, billing and interruption behavior remain unverified without authorized credentials.
- Official Realtime conversation docs show the `conversation.item.create` input text event, `response.create` audio output request and `response.output_audio.delta` event handling used by this adapter: [Realtime conversations](https://developers.openai.com/api/docs/guides/realtime-conversations). Model and current migration guidance: [GPT-Realtime-2.1 mini](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini), [Text to speech](https://developers.openai.com/api/docs/guides/text-to-speech).


## 2026-12-12 — Original avatar source image

- Created and added `assets/avatars/original_host.png`, an original fictional adult character portrait generated with ImageGen. No real person or reference photograph was used.
- Installed and evaluated the Apache-2.0 [Ampixa talkinghead code and model](https://github.com/Ampixa/talkinghead) in an isolated environment under `D:\CodexData\CodexDownloads\beautifyLive-avatar-eval`. Its project reports English and Nepali evaluation, 25 FPS on Apple Silicon and a 4 GB RTX 3050 Ti via TensorRT, and 113–123 ms/frame on DirectML on that RTX card. The AMD 780M is unqualified by its published checks. On this host, a real Chinese SAPI WAV and the original portrait produced a 1086×1448, 25 FPS, 3.88-second offline MP4 in 383.67 seconds on CPU (365.93 sec render loop, 3,769.9 ms/frame). Visual spot checks showed mouth-shape variation and identity continuity, but no Chinese lip-sync score has been run. It is not selected for live rendering; it also does not generate body actions. The actual output is retained as `assets/avatars/offline_lipsync_sample.mp4` and clearly labeled as offline in the dashboard.
- Provenance, measurements and limits are documented in `assets/avatars/README.md` and `TEST_REPORT.md`. Keep this candidate available for offline render experiments; live acceptance still requires Chinese synchronization validation, qualified acceleration and compatible body/dance footage.

## 2026-12-12 — OBS connection monitoring

- Use OBS Studio's built-in WebSocket v5 interface for local integration; the official guide says it ships with OBS 28 and later and recommends password protection. The controller reads connection/version/current scene and recording/stream state only. It does not start a public stream.
- A local portable OBS 33.0.3 / WebSocket 5.7.6 instance authenticated successfully, and the application status endpoint returned the real OBS version and inactive output states. The offline avatar clip and a visible AI disclosure were added to a local OBS scene. OBS `StartRecord` returned a success response, but the authoritative `GetRecordStatus` stayed inactive, so output capture failed acceptance. Keep the OBS scene/output milestone open until an actual recording works.
- Store the WebSocket URL/password in ignored local `.env`; never place the password in browser code or logs.

References:
- [OBS Remote Control Guide](https://obsproject.com/kb/remote-control-guide)
- [OBS Studio downloads](https://obsproject.com/download/)
