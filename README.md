# AI Virtual Livestream

An operator-controlled, modular foundation for an AI virtual livestream host. This repository currently provides a real local control API, event simulator, allowlisted priority action scheduler, event logs, SQLite audience memory and an OpenAI structured-decision adapter. It includes an original static adult avatar source portrait but does not animate it or stream to OBS/platforms. It can generate and serve a local Windows Chinese SAPI WAV preview, and can synthesize configured AI decisions through that adapter.

The operator UI identifies the host as AI generated. The original fictional adult portrait is generated for this project; an offline talking-head sample made from it with a local Chinese SAPI WAV is also available. All test events are marked simulated. The service listens on localhost only by default.

## Requirements

- Windows 11 or Linux
- Python 3.12+
- Existing packages: FastAPI, Uvicorn and Pydantic (see `requirements.txt`)

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Then open [http://127.0.0.1:8765](http://127.0.0.1:8765). The dashboard's chat/follow/gift buttons send clearly labeled simulated events. Use “紧急停止” to immediately disable event processing and stop the local session state.

## Configuration

Copy `.env.example` to `.env` and set `OPENAI_API_KEY` and `OPENAI_DECISION_MODEL` to enable structured decisions for simulated chat events. The server reads `.env`; never commit it. The adapter calls the Responses API, requests strict JSON Schema, validates it again locally, and stores only token counts and request metadata. Model-selected actions still pass the local action whitelist. A missing key, failed request, refusal or invalid response produces no speech or action.

The local Windows SAPI preview works. An Ampixa talkinghead offline renderer produced a sample, but CPU rendering took 383.67 seconds for 3.88 seconds of video (3,769.9 ms/frame). It is not connected as a live renderer. The OpenAI Realtime speech adapter is wired but requires an API key and paid API access. The Responses decision adapter has only been verified with mocked API responses until credentials are supplied.

The dashboard has a read-only OBS WebSocket status check. To use it, enable the built-in OBS WebSocket server and set `OBS_WEBSOCKET_URL` plus `OBS_WEBSOCKET_PASSWORD` in the local `.env`. The dashboard reports the OBS version and whether OBS is streaming or recording; it does not start an external stream. OBS 33.0.3 authentication was verified, and an offline avatar clip with an AI disclosure overlay was successfully recorded and inspected at 1080×1920, 25 fps. This confirms OBS can record the pre-generated sample, not a live avatar renderer. OBS start/pause/stop controls are not yet connected.

## API

- `GET /api/status`
- `GET /api/actions/catalog`
- `GET /api/logs`
- `POST /api/speech/preview`, `GET /api/audio/{filename}`
- `POST /api/events`
- `POST /api/actions`
- `POST /api/control/{start|pause|resume|stop|emergency-stop}`
- `GET /api/fans/{user_id}`
- `PUT /api/fans/{user_id}/memory`
- `DELETE /api/fans/{user_id}`

The API schema is visible at [http://127.0.0.1:8765/docs](http://127.0.0.1:8765/docs).

The dashboard also saves a persona and exact gift-to-action mappings locally. The Windows SAPI provider and Microsoft Chinese voices are functional. To use OpenAI Realtime speech, select its provider, set `OPENAI_API_KEY` in the server `.env`, and optionally set `OPENAI_VOICE_MODEL` (defaults to `gpt-realtime-2.1-mini`) and a supported voice ID such as `marin` or `cedar`. Realtime audio generation uses paid API usage. The open-source model tested on this CPU was too slow for interactive use.

Event IDs are deduplicated. Automatic repeat welcomes, same-viewer gift actions, and model-selected actions have separate cooldowns; operator-triggered actions remain under the operator's control.

Audience memory retention is off by default. Set a retention period in the dashboard to enable a daily expiry purge; individual memory and associated event history can also be deleted directly.

The resource panel samples CPU and system memory from the local OS. It reports GPU/VRAM as unavailable until an avatar renderer supplies measured values; token counts are shown as usage and are not presented as currency cost. Speech preview WAV files are written under the ignored local `data/audio` directory.

## Next requirements

See `PLAN.md`, `TASKS.md`, `ARCHITECTURE.md`, `DECISIONS.md` and `TEST_REPORT.md`. The project includes an original generated static adult avatar portrait; animation acceptance still needs consistent talking/dance media and a qualified renderer. Real OpenAI decisions require an API key and billing authorization. Real-time lip sync is expected to run on a CUDA GPU stronger than the current integrated AMD graphics.
