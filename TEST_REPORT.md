# Test report

## Environment check — 2026-12-12

- Windows 11 Pro 64-bit, build 26200.
- CPU: AMD Ryzen 7 7840HS, 8 cores / 16 logical processors.
- Memory: 48 GiB total, about 24 GiB free at inspection.
- Graphics: AMD Radeon 780M integrated graphics, adapter reports 4 GiB; spacedesk virtual display also present.
- NVIDIA CUDA: unavailable (`nvidia-smi` not found).
- Python 3.12.10, Node.js 22.18.0, Git 2.44.0.
- FastAPI, Uvicorn and Pydantic already installed. PyTorch, OpenCV, NumPy, ONNX Runtime, soundfile, Gradio and PySide6 were absent.
- Workspace repository has no tracked source files yet. `origin` exists but `origin/main` is gone/unavailable; no remote changes were fetched or integrated.

## Acceptance results

- The FastAPI service started successfully at `http://127.0.0.1:8765`; `GET /api/health` returned `ok: true`.
- The dashboard HTML was served by the running app and had the expected page title.
- Windows SAPI acceptance: the HTTP smoke selected the installed Microsoft Huihui Desktop zh-CN voice (the dashboard exposes this same setting), `POST /api/speech/preview` generated a WAV and `GET /api/audio/{filename}` returned HTTP 200. ffprobe verified PCM signed 16-bit, 22,050 Hz, mono audio; the checked sample was 3.87 seconds. The test created the clip with the local OS voice; it does not establish naturalness comparable to a human or low-latency avatar lip-sync.
- Avatar source asset: an original fictional adult half-body portrait is present at `assets/avatars/original_host.png` (1086×1448 RGB PNG); provenance and renderer limits are recorded beside it. The dashboard serves it as a clearly labeled static source image and separately shows the real offline render sample. Neither is represented as a live renderer preview.
- Offline renderer evaluation: installed the Apache-2.0 Ampixa talkinghead candidate in an isolated environment under `D:\CodexData\CodexDownloads`, with its model/cache there as well. On the Ryzen 7 7840HS CPU, `Avatar(photo).speak(chinese_sapi.wav, mp4)` produced a 3.88-second, 1086×1448, 25 fps H.264/AAC file with 97 frames. End-to-end generation took 383.67 seconds, including 365.93 seconds of rendering (3,769.9 ms/frame, 0.27 FPS). The clip was spot-checked at several timestamps and showed mouth-shape changes while keeping the portrait identity. The upstream publishes evaluation for English and Nepali; this Chinese sample has no objective alignment score and does not establish natural Chinese lip-sync. The renderer is rejected for live use on this CPU. The resulting preview is served as an offline sample, not represented as a live renderer.
- OpenAI Realtime protocol test: mocked `session.created`, `session.updated`, audio delta and `response.done` events were converted into a validated mono 24 kHz WAV. The adapter sends `gpt-realtime-2.1-mini` by default, passes the exact decision text, and never contacts the service in tests. A live API call remains unverified because credentials are absent.
- Open-source TTS benchmark: CosyVoice.cpp v0.2.1 with Fun-CosyVoice3-0.5B-2512 Q8_0, CPU backend on the AMD Ryzen 7 7840HS (12 threads), synthesized an 11.24-second 24 kHz mono float WAV from Chinese text in 28.04 seconds of TTS generation (29.10 seconds total including load). Effective real-time factor was about 2.50, far slower than live use; prompt frontend preparation took 2.94 seconds. CPU backend loaded correctly. This is an actual measurement, not a project-reported claim.
- The action catalog returned all 10 allowlisted action IDs.
- Start control transitioned to running.
- A simulated “舞蹈礼物” event selected `dance_a` deterministically and persisted the audience interaction in SQLite.
- Unknown action `run_shell` was rejected; an event submitted after emergency stop was rejected.
- `python -m unittest discover -s tests -v`: 14 tests passed (including real Windows SAPI Chinese WAV generation and playback-route testing: rule dispatch + deduplication + memory persistence, priority conflict handling, same-viewer cooldown, opt-in retention and expiry purge, unregistered live input/action rejection, emergency-stop behavior, editable/forgettable memory, persisted persona/gift rules, honest metrics reporting, static avatar delivery, and OpenAI schema validation with mocked responses including persona/recent-history context).
- `node --check web/app.js`: passed.
- Final HTTP smoke against the running service: health, HTML and CSS delivery passed; LLM state correctly reported `not_configured`; a dance gift mapped to `dance_a`; duplicate event ID was ignored without increasing the fan's interaction count; fan memory was retrieved and deleted; a lower-priority wave was rejected while the dance intent was active; stop control worked.
- Settings HTTP smoke: dashboard exposed the settings panel, the operator profile and exact gift/action rules persisted, the custom rule triggered the configured `nod` action, and temporary test settings were restored afterward.
- Cooldown HTTP smoke: the first simulated follow produced a welcome action, the same viewer's second follow used a distinct event ID and was suppressed by the cooldown; the test fan record was then deleted.
- Privacy HTTP smoke: retention UI/API loaded with retention disabled by default; the purge endpoint correctly reported no deletion while disabled.
- Resource panel HTTP sample on this run: CPU 0.0%, system memory 45.1% of 47.7 GiB; GPU renderer disconnected and VRAM unavailable, matching the machine/runtime state.
- App is running at `http://127.0.0.1:8765` for local review.
- TestClient emitted a Starlette deprecation warning about httpx transport, but all assertions passed.

## Acceptance gaps

- The dashboard displays the original static avatar and a real offline lip-sync sample. No live renderer or dance/body animation is connected, and the Chinese audio-video alignment is not objectively validated.
- OBS Studio 33.0.3 portable was unpacked under `D:\CodexData\CodexDownloads`. Its built-in WebSocket server authenticated successfully with a locally generated password; a real `/api/obs/status` request reported OBS 33.0.3, WebSocket 5.7.6, streaming false and recording false. OBS recorded the offline avatar sample with the AI disclosure overlay. The finalized MP4 was 154.6 seconds, H.264/AAC, 1080×1920, 25 fps, 3866 frames and 118,420,808 bytes. ffprobe parsed the complete file, and an extracted frame showed both the avatar and the `AI 虚拟主播 · 离线测试片` disclosure. This verifies OBS recording of the pre-generated clip only; the control panel's OBS adapter remains read-only, no live renderer is connected, and no broadcast was started. The temporary recording included OBS global audio inputs and was removed after inspection rather than retained as a project asset.
- No OpenAI API key/model is configured, so live structured decisions, Realtime speech generation and automatic AI replies remain unverified. Windows SAPI voice preview and WAV serving are tested, but that voice is only a local fallback baseline. Adapter tests use mocked responses and do not incur API charges.
- The machine lacks an NVIDIA CUDA GPU; real-time photorealistic lip-sync has not been run.
- The control panel does not yet start, pause or stop OBS recording, the OBS-tested clip is pre-rendered rather than a live renderer feed, and no platform event adapter is configured.

## Known unverified targets

No real-time photorealistic renderer, natural livestream-grade TTS, full-body motion media, OBS output, platform connector, 3-second event-to-speech latency, 500 ms rendered action latency or 8-hour stability has been demonstrated. The generated offline sample is 25 fps on playback, but took over six minutes to render and therefore does not meet the real-time target. The CPU CosyVoice benchmark also missed real-time synthesis and is unsuitable for this host without acceleration or an external TTS service.
