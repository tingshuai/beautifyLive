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
- Avatar source asset: an original fictional adult half-body portrait is present at `assets/avatars/original_host.png` (1086×1448 RGB PNG); its origin and static-only limitations are recorded beside the asset. The dashboard serves it as a clearly labeled static source image. HTTP checks verify its route returns the PNG. This does not claim a live animation or a real-time avatar preview.
- OpenAI Realtime protocol test: mocked `session.created`, `session.updated`, audio delta and `response.done` events were converted into a validated mono 24 kHz WAV. The adapter sends `gpt-realtime-2.1-mini` by default, passes the exact decision text, and never contacts the service in tests. A live API call remains unverified because credentials are absent.
- Open-source TTS benchmark: CosyVoice.cpp v0.2.1 with Fun-CosyVoice3-0.5B-2512 Q8_0, CPU backend on the AMD Ryzen 7 7840HS (12 threads), synthesized an 11.24-second 24 kHz mono float WAV from Chinese text in 28.04 seconds of TTS generation (29.10 seconds total including load). Effective real-time factor was about 2.50, far slower than live use; prompt frontend preparation took 2.94 seconds. CPU backend loaded correctly. This is an actual measurement, not a project-reported claim.
- The action catalog returned all 10 allowlisted action IDs.
- Start control transitioned to running.
- A simulated “舞蹈礼物” event selected `dance_a` deterministically and persisted the audience interaction in SQLite.
- Unknown action `run_shell` was rejected; an event submitted after emergency stop was rejected.
- `python -m unittest discover -s tests -v`: 13 tests passed (including real Windows SAPI Chinese WAV generation and playback-route testing: rule dispatch + deduplication + memory persistence, priority conflict handling, same-viewer cooldown, opt-in retention and expiry purge, unregistered live input/action rejection, emergency-stop behavior, editable/forgettable memory, persisted persona/gift rules, honest metrics reporting, and OpenAI schema validation with mocked responses including persona/recent-history context).
- `node --check web/app.js`: passed.
- Final HTTP smoke against the running service: health, HTML and CSS delivery passed; LLM state correctly reported `not_configured`; a dance gift mapped to `dance_a`; duplicate event ID was ignored without increasing the fan's interaction count; fan memory was retrieved and deleted; a lower-priority wave was rejected while the dance intent was active; stop control worked.
- Settings HTTP smoke: dashboard exposed the settings panel, the operator profile and exact gift/action rules persisted, the custom rule triggered the configured `nod` action, and temporary test settings were restored afterward.
- Cooldown HTTP smoke: the first simulated follow produced a welcome action, the same viewer's second follow used a distinct event ID and was suppressed by the cooldown; the test fan record was then deleted.
- Privacy HTTP smoke: retention UI/API loaded with retention disabled by default; the purge endpoint correctly reported no deletion while disabled.
- Resource panel HTTP sample on this run: CPU 0.0%, system memory 45.1% of 47.7 GiB; GPU renderer disconnected and VRAM unavailable, matching the machine/runtime state.
- App is running at `http://127.0.0.1:8765` for local review.
- TestClient emitted a Starlette deprecation warning about httpx transport, but all assertions passed.

## Acceptance gaps

- The dashboard now displays the original static avatar source image. No renderer, face animation, talking/dancing video or generated lip-sync is available yet.
- No OpenAI API key/model is configured, so live structured decisions, Realtime speech generation and automatic AI replies remain unverified. Windows SAPI voice preview and WAV serving are tested, but that voice is only a local fallback baseline. Adapter tests use mocked responses and do not incur API charges.
- The machine lacks an NVIDIA CUDA GPU; real-time photorealistic lip-sync has not been run.
- OBS is not installed/connected, and no platform event adapter is configured.

## Known unverified targets

No photorealistic renderer, natural livestream-grade TTS, full-body media, OBS output, platform connector, 1080p/25 FPS performance, 3-second event-to-speech latency, 500 ms rendered action latency or 8-hour stability has been demonstrated. The CPU CosyVoice benchmark missed real-time synthesis and is unsuitable for this host without acceleration or an external TTS service.
