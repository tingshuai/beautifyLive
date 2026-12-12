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
- The action catalog returned all 10 allowlisted action IDs.
- Start control transitioned to running.
- A simulated “舞蹈礼物” event selected `dance_a` deterministically and persisted the audience interaction in SQLite.
- Unknown action `run_shell` was rejected; an event submitted after emergency stop was rejected.
- `python -m unittest discover -s tests -v`: 11 tests passed (rule dispatch + deduplication + memory persistence, priority conflict handling, same-viewer cooldown, opt-in retention and expiry purge, unregistered live input/action rejection, emergency-stop behavior, editable/forgettable memory, persisted persona/gift rules, honest metrics reporting, and OpenAI schema validation with mocked responses including persona/recent-history context).
- `node --check web/app.js`: passed.
- Final HTTP smoke against the running service: health, HTML and CSS delivery passed; LLM state correctly reported `not_configured`; a dance gift mapped to `dance_a`; duplicate event ID was ignored without increasing the fan's interaction count; fan memory was retrieved and deleted; a lower-priority wave was rejected while the dance intent was active; stop control worked.
- Settings HTTP smoke: dashboard exposed the settings panel, the operator profile and exact gift/action rules persisted, the custom rule triggered the configured `nod` action, and temporary test settings were restored afterward.
- Cooldown HTTP smoke: the first simulated follow produced a welcome action, the same viewer's second follow used a distinct event ID and was suppressed by the cooldown; the test fan record was then deleted.
- Privacy HTTP smoke: retention UI/API loaded with retention disabled by default; the purge endpoint correctly reported no deletion while disabled.
- Resource panel HTTP sample on this run: CPU 0.0%, system memory 45.1% of 47.7 GiB; GPU renderer disconnected and VRAM unavailable, matching the machine/runtime state.
- App is running at `http://127.0.0.1:8765` for local review.
- TestClient emitted a Starlette deprecation warning about httpx transport, but all assertions passed.

## Acceptance gaps

- This validates the local backend and dashboard delivery only. The preview intentionally shows no character because no licensed adult avatar media is supplied.
- No OpenAI API key/model is configured, so live structured decisions and generated Chinese voice remain unverified. Adapter tests use mocked responses and do not incur API charges.
- The machine lacks an NVIDIA CUDA GPU; real-time photorealistic lip-sync has not been run.
- OBS is not installed/connected, and no platform event adapter is configured.

## Known unverified targets

No photorealistic renderer, Chinese TTS, full-body media, OBS output, platform connector, 1080p/25 FPS performance, 3-second response latency, 500 ms action latency or 8-hour stability has been demonstrated.
