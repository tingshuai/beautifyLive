# Architecture

## Current runtime

```text
Local operator dashboard
          |
       FastAPI API ---- SQLite (fans, events, behavior logs)
          |
   allowlisted priority action scheduler
      /           \
   deterministic    OpenAI Responses API adapter
   gift rules        (strict JSON Schema + local Pydantic validation)
      \           /
     Windows SAPI preview adapter / avatar / stream interfaces
```

The control panel currently drives a real local backend but its event buttons are explicitly a simulator. Actions are allowlisted, priority-scheduled, timed and logged; no live animation executor or renderer is connected. It shows the original generated adult character portrait as a static source image and includes a separately labeled offline mouth-animation sample. Ampixa talkinghead generated that 3.88-second clip from the portrait and a real Windows SAPI Chinese WAV through ONNX Runtime DirectML on the AMD Radeon 780M at 164.9 ms/frame; this remains below real-time throughput. It does not animate the body or implement the ten action IDs. It does not send a stream. Local Windows SAPI and the credential-gated OpenAI Realtime adapter generate Mandarin WAV audio. The service binds to `127.0.0.1` by default.

## Boundaries

- **EventSource**: platform-specific adapters emit normalized chat/follow/gift events. The official YouTube Live Chat adapter polls only new events after establishing an initial cursor; public clients cannot submit live events to the server event endpoint.
- **DecisionEngine**: returns the `BehaviorDecision` schema. The validator enforces enum values, speech size, priority, and safe fallbacks.
- **ActionScheduler**: resolves catalog priority/interruption rules and action duration in local session state. It records intent but does not execute animation assets. Gift mappings are deterministic.
- **OperationsEngine**: an opt-in background quiet-room loop checks session state, interaction silence, API/voice readiness and a persistent topic cooldown. It asks the structured decision adapter for an original host topic, constrains topic actions locally, generates speech, records usage, and discards the result if audience activity arrives while generation is underway. It never manufactures an audience identity or event.
- **MemoryStore**: SQLite persists only platform-local user ID, nickname, timestamps, counts, opted-in interests and short summaries.
- **SpeechProvider**: interchangeable TTS boundary. Windows SAPI generates local preview WAVs. A server-side OpenAI Realtime WebSocket adapter can convert validated decision text into 24 kHz PCM WAV audio. Both are verified locally or with mocked protocol events; Realtime has not been live-tested without credentials. CosyVoice.cpp is documented as a candidate but measured too slow on this CPU.
- **AvatarRenderer**: consumes the original static character source, speech audio and action state. Mynah is the leading separate-service GPU integration candidate; an isolated Ampixa renderer has produced a measured offline sample but no live renderer is installed or connected.
- **StreamOutput**: `/output` is a local OBS browser source for newly generated non-simulated WAV speech. It starts from the current event cursor, does not replay history, drains speech in order and stops playback while the operator session is paused/stopped. It is audio-only; no live avatar video renderer or public stream is connected.
- **OBS adapter**: an optional WebSocket v5 adapter reports connection, version, current scene and stream/record state, and supports local recording start/pause/resume/stop. It never starts or stops an external broadcast.
- **Operator controls**: pause, resume, stop, emergency stop remain available regardless of AI state.

OBS 33.0.3 recorded the pre-generated offline avatar clip at 1080×1920 and 25 fps with an AI disclosure overlay. The API and dashboard local-recording controls pass mocked tests; they are not yet verified against a connected OBS instance. No live renderer feed or public broadcast is connected.

Model output is data, never executable instructions. The browser cannot submit arbitrary commands. A failed, incomplete, refused or invalid response fails closed without speech or action. Gift mappings run without a model call. API token counts and request IDs are stored locally; money cost is not estimated because model prices can change.

## Stage 0 decision

Use Python 3.12 + FastAPI + SQLite for the existing local event, memory and operator-control baseline; plain HTML/CSS/JS keeps its setup small. After testing the Windows build and Go suite, Mynah is now the leading full-stack avatar integration candidate: its Go WebRTC core and Python GPU workers are separated by contracts, and its preset half-body avatar pipeline avoids requiring a user talking-video asset for an initial test. Its documented workers still need a supported NVIDIA GPU host, and its bundled action gestures do not yet satisfy the requested ten-action dance library. Keep it as a separate service behind the renderer/stream boundary. LiveTalking remains an alternative; MuseTalk is a face-region renderer; LivePortrait is useful for portrait motion but not a speaking renderer by itself.

The current host is Windows 11, Ryzen 7 7840HS, 48 GiB RAM and integrated Radeon 780M (reported 4 GiB adapter memory); no NVIDIA CUDA device or `nvidia-smi` is present. Mynah's quality workers document approximately 12 GB VRAM and its lighter worker approximately 6 GB, so this host is not qualified. Ampixa talkinghead ran on CPU at 3,769.9 ms/frame (0.27 FPS), then its ONNX graphs were explicitly exercised through ONNX Runtime DirectML on the Radeon 780M: 164.9 ms/frame, about 6.1 FPS, with 18.16 seconds of audio-motion work for a 3.88-second clip. This is a substantial offline improvement but still misses the 25 FPS live target; the sample does not establish streaming latency or long-run stability. WSL2 Ubuntu 24.04 is installed; the FastAPI control plane, tests and localhost HTTP smoke passed there, but that distro has no NVIDIA runtime, Docker integration or Go toolchain. A faster qualified renderer/worker is still needed before live-render performance acceptance.

## Interfaces

- `POST /api/events`: normalized event ingestion; simulation flag is mandatory for the local simulator.
- `POST /api/actions`: allowlisted operator-triggered action.
- `POST /api/control/{start,pause,resume,stop,emergency-stop}`: operator lifecycle controls.
- `GET /api/status`, `GET /api/logs`, `GET /api/fans/{user_id}`: local status and observability.
- `GET /api/actions/catalog`: action catalog and transition/gift metadata.
- `GET/PUT /api/settings/operations`, `GET /api/operations/status`: opt-in quiet-room topic timing and readiness.
- `POST /api/speech/preview` and `GET /api/audio/{filename}`: local Chinese WAV generation and safe playback.
- `GET /output`, `GET /api/output/cursor`, `GET /api/output/audio`: audio-only OBS browser source and event-ID cursor queue; generated WAV URLs are returned only when the file exists.
- `GET /api/platforms/youtube/status`, `POST /api/platforms/youtube/start`, `POST /api/platforms/youtube/stop`: official Live Chat polling; disconnects when the local session is paused, stopped or emergency-stopped.
