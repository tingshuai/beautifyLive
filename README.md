# AI Virtual Livestream

An operator-controlled, modular foundation for an AI virtual livestream host. This repository currently provides a real local control API, event simulator, allowlisted priority action scheduler, event logs, SQLite audience memory and an OpenAI structured-decision adapter. It includes an original static adult avatar source portrait but does not animate it or stream to OBS/platforms. It can generate and serve a local Windows Chinese SAPI WAV preview, and can synthesize configured AI decisions through that adapter.

The operator UI identifies the host as AI generated. The original fictional adult portrait is generated for this project; an offline talking-head sample made from it with a local Chinese SAPI WAV is also available. A CC0 rigged mannequin with 12 basic full-body animation clips is included under `assets/actions/evonx`; it is a motion/renderer prototype and does not match the portrait or meet the photorealistic avatar target. All test events are marked simulated. The service listens on localhost only by default.

Open `/static/avatar-preview.html` from the local dashboard to preview the bundled skeletal clips. The preview uses a local Three.js 0.187.0 build under the MIT license and requires WebGL in the browser. Its optional “follow controller” mode maps `idle`, `wave` and `dance_a` state to their available clips; other actions have no matching motion in this prototype. It is not the photorealistic renderer or OBS avatar video feed.

## Requirements

- Windows 11 or Linux
- Python 3.12+
- Python packages: FastAPI, Uvicorn, Pydantic and `websockets` for OBS control (see `requirements.txt`)

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8765 --env-file .env
```

Then open [http://127.0.0.1:8765](http://127.0.0.1:8765). The dashboard's chat/follow/gift buttons send clearly labeled simulated events. Use “紧急停止” to immediately disable event processing and stop the local session state.

For development verification, install `requirements-dev.txt` and run `python -m unittest discover -s tests -v`. This includes the `httpx2` transport required by recent Starlette TestClient releases.

## Configuration

Copy `.env.example` to `.env` before launching with `--env-file .env`. Set `OPENAI_API_KEY` and `OPENAI_DECISION_MODEL` to enable structured decisions for simulated chat events. The local `.env` is ignored by Git; never commit it. The adapter calls the Responses API, requests strict JSON Schema, validates it again locally, and stores only token counts and request metadata. Model-selected actions still pass the local action whitelist. A missing key, failed request, refusal or invalid response produces no speech or action.

Set `DATA_DIR` in `.env` to move the SQLite database outside the project folder; it defaults to `data/`.

The local Windows SAPI preview works. Ampixa talkinghead also produced an offline sample with its ONNX graphs on the AMD Radeon 780M through DirectML: 164.9 ms/frame, plus 18.16 seconds of audio-motion processing for a 3.88-second clip. This is faster than CPU but still below live throughput and is not connected as a live renderer. The OpenAI Realtime speech adapter is wired but requires an API key and paid API access. The Responses decision adapter has only been verified with mocked API responses until credentials are supplied.

The dashboard checks OBS WebSocket status and provides local recording start/pause/resume/stop controls. To use them, enable authenticated OBS WebSocket on the local machine, set `OBS_WEBSOCKET_URL` plus `OBS_WEBSOCKET_PASSWORD` in the ignored local `.env`, and launch with `uvicorn app.main:app --host 127.0.0.1 --port 8765 --env-file .env`. Recording transitions are polled until OBS confirms the requested state. These controls affect local recordings only; they do not start or stop a public stream. A live integration smoke has authenticated against OBS Studio 31.0.1 and exercised start/pause/resume/stop with streaming off. The temporary smoke recording was removed. The renderer feed itself remains unconnected.

OBS now contains a dedicated `AI Virtual Host Audio Preview (No Video)` scene with an `AI Speech Output` browser source pointed at `http://127.0.0.1:8765/output` and audio rerouting enabled. The source plays newly generated speech from non-simulated events, plus a local voice preview only after the operator clicks “发送到 OBS”; that preview does not create a viewer event. The source starts from the current queue cursor and mutes/clears when the local session pauses or stops. This dedicated scene contains no avatar video; the live renderer feed remains unconnected.

The first official live-event adapter reads new YouTube Live Chat messages with the YouTube Data API. Configure `YOUTUBE_API_KEY` and `YOUTUBE_LIVE_CHAT_ID` in the server's local `.env`, restart the app, start a local session, then connect YouTube Live Chat from the dashboard. The first API page is used only to establish a cursor so old comments are not replayed. Message IDs are deduplicated by the event store. Public chat uses an API key; restricted chats require the OAuth scopes described in [PLATFORM_ACCESS.md](PLATFORM_ACCESS.md). Live messages reach the configured decision/TTS providers only when those providers are configured. Other platforms remain disconnected until their official app approvals and event scopes are available.

## API

- `GET /api/status`
- `GET /api/actions/catalog`
- `GET /api/logs`
- `POST /api/speech/preview`, `GET /api/audio/{filename}`
- `POST /api/events`
- `POST /api/actions`
- `POST /api/control/{start|pause|resume|stop|emergency-stop}`
- `GET /api/obs/status`, `POST /api/obs/recording` (`start|pause|resume|stop`)
- `GET /output`, `GET /api/output/cursor`, `GET /api/output/audio` (audio-only OBS Browser Source)
- `GET/PUT /api/settings/operations`, `GET /api/operations/status`
- `GET /api/platforms/youtube/status`, `POST /api/platforms/youtube/start`, `POST /api/platforms/youtube/stop`
- `GET /api/fans/{user_id}`
- `PUT /api/fans/{user_id}/memory`
- `DELETE /api/fans/{user_id}`

The API schema is visible at [http://127.0.0.1:8765/docs](http://127.0.0.1:8765/docs).

The dashboard also saves a persona and exact gift-to-action mappings locally. The Windows SAPI provider and Microsoft Chinese voices are functional. To use OpenAI Realtime speech, select its provider, set `OPENAI_API_KEY` in the server `.env`, and optionally set `OPENAI_VOICE_MODEL` (defaults to `gpt-realtime-2.1-mini`) and a supported voice ID such as `marin` or `cedar`. Realtime audio generation uses paid API usage. The open-source model tested on this CPU was too slow for interactive use.

The quiet-room operations panel supports opt-in autonomous host topics. It stays disabled by default and makes no model call until enabled. After the configured idle period, it requires both an OpenAI decision model and a speech provider that works on the current OS; topic speech is sent through the OBS audio browser source. Audience activity arriving during generation cancels that stale topic, and a cooldown limits repetition. Model tokens are counted in local metrics. No live decision has been tested without operator credentials.

Event IDs are deduplicated. Automatic repeat welcomes, same-viewer gift actions, and model-selected actions have separate cooldowns; operator-triggered actions remain under the operator's control.

Audience memory retention is off by default. Set a retention period in the dashboard to enable a daily expiry purge; individual memory and associated event history can also be deleted directly.

The resource panel samples CPU and system memory from the local OS. It reports GPU/VRAM as unavailable until an avatar renderer supplies measured values; token counts are shown as usage and are not presented as currency cost. Speech preview WAV files are written under the ignored local `data/audio` directory.

## Next requirements

See `PLAN.md`, `TASKS.md`, `ARCHITECTURE.md`, `DECISIONS.md` and `TEST_REPORT.md`. The project includes an original generated static adult avatar portrait; animation acceptance still needs consistent talking/dance media and a qualified renderer. Real OpenAI decisions require an API key and billing authorization. Real-time lip sync is expected to run on a CUDA GPU stronger than the current integrated AMD graphics.
