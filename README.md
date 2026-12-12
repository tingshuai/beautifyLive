# AI Virtual Livestream

An operator-controlled, modular foundation for an AI virtual livestream host. This repository currently provides a real local control API, event simulator, allowlisted action controls, event logs and SQLite audience memory. It explicitly does **not** yet render a humanlike avatar, produce speech or stream to OBS/platforms.

The operator UI identifies the host as AI generated. All test events are marked simulated. The service listens on localhost only by default.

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

Copy `.env.example` to `.env` if configuring future adapters. Never commit `.env`. No API key is required for the current local simulator. Live OpenAI calls are not enabled until a server-side adapter is implemented and authorized credentials are provided.

## API

- `GET /api/status`
- `GET /api/actions/catalog`
- `GET /api/logs`
- `POST /api/events`
- `POST /api/actions`
- `POST /api/control/{start|pause|resume|stop|emergency-stop}`
- `GET /api/fans/{user_id}`

The API schema is visible at [http://127.0.0.1:8765/docs](http://127.0.0.1:8765/docs).

## Next requirements

See `PLAN.md`, `TASKS.md`, `ARCHITECTURE.md`, `DECISIONS.md` and `TEST_REPORT.md`. Real avatar acceptance needs an authorized adult avatar/source video and licensed action media. Real OpenAI decisions require an API key and billing authorization. Real-time lip sync is expected to run on a CUDA GPU stronger than the current integrated AMD graphics.
