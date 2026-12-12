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

The control panel currently drives a real local backend but its event buttons are explicitly a simulator. Actions are allowlisted, priority-scheduled, timed and logged; no live animation executor or renderer is connected. It shows the original generated adult character portrait as a static source image and includes a separately labeled offline mouth-animation sample. Ampixa talkinghead generated that 3.88-second clip from the portrait and a real Windows SAPI Chinese WAV, but needed 383.67 seconds on CPU and is not suitable for live preview on this host. It does not animate the body or implement the ten action IDs. It does not send a stream. Local Windows SAPI and the credential-gated OpenAI Realtime adapter generate Mandarin WAV audio. The service binds to `127.0.0.1` by default.

## Boundaries

- **EventSource**: platform-specific adapters emit normalized chat/follow/gift events.
- **DecisionEngine**: returns the `BehaviorDecision` schema. The validator enforces enum values, speech size, priority, and safe fallbacks.
- **ActionScheduler**: resolves catalog priority/interruption rules and action duration in local session state. It records intent but does not execute animation assets. Gift mappings are deterministic.
- **MemoryStore**: SQLite persists only platform-local user ID, nickname, timestamps, counts, opted-in interests and short summaries.
- **SpeechProvider**: interchangeable TTS boundary. Windows SAPI generates local preview WAVs. A server-side OpenAI Realtime WebSocket adapter can convert validated decision text into 24 kHz PCM WAV audio. Both are verified locally or with mocked protocol events; Realtime has not been live-tested without credentials. CosyVoice.cpp is documented as a candidate but measured too slow on this CPU.
- **AvatarRenderer**: consumes the original static character source, speech audio and action state; LiveTalking is the first integration candidate. No renderer is installed or connected yet.
- **StreamOutput**: browser preview/WebRTC or OBS-compatible output, independently replaceable.
- **OBS status**: an optional read-only OBS WebSocket v5 adapter reports connection, version, current scene and stream/record state. It does not start an external stream or claim that the avatar feed is connected.
- **Operator controls**: pause, resume, stop, emergency stop remain available regardless of AI state.

OBS 33.0.3 recorded the pre-generated offline avatar clip at 1080×1920 and 25 fps with an AI disclosure overlay. That validates a manually configured OBS scene and local recording path only. The dashboard does not yet control OBS recording, and no live renderer feed or broadcast is connected.

Model output is data, never executable instructions. The browser cannot submit arbitrary commands. A failed, incomplete, refused or invalid response fails closed without speech or action. Gift mappings run without a model call. API token counts and request IDs are stored locally; money cost is not estimated because model prices can change.

## Stage 0 decision

Use Python 3.12 + FastAPI + SQLite for the local control plane; plain HTML/CSS/JS keeps setup small. Keep LiveTalking as the leading integrated avatar candidate because its current repository documents API-driven text/audio, action video orchestration and WebRTC/RTMP output. Start in its documented Linux/CUDA environment, not native Windows on this machine. For a custom lip-sync path, evaluate MuseTalk. LivePortrait is useful for portrait motion but is not a speaking renderer by itself.

The current host is Windows 11, Ryzen 7 7840HS, 48 GiB RAM and integrated Radeon 780M (reported 4 GiB adapter memory); no NVIDIA CUDA device or `nvidia-smi` is present. The host can run control-plane work, but does not meet LiveTalking's published RTX 3060 Wav2Lip / RTX 3080 Ti MuseTalk recommendations. Ampixa talkinghead ran on CPU but measured 3,769.9 ms/frame (0.27 FPS); its Windows DirectML result was on an RTX 3050 Ti and AMD 780M remains unqualified. The 25 FPS goal is unmet. WSL2 has not been detected or evaluated. A qualified accelerated renderer or licensed external render service is needed before live-render performance acceptance.

## Interfaces

- `POST /api/events`: normalized event ingestion; simulation flag is mandatory for the local simulator.
- `POST /api/actions`: allowlisted operator-triggered action.
- `POST /api/control/{start,pause,resume,stop,emergency-stop}`: operator lifecycle controls.
- `GET /api/status`, `GET /api/logs`, `GET /api/fans/{user_id}`: local status and observability.
- `GET /api/actions/catalog`: action catalog and transition/gift metadata.
- `POST /api/speech/preview` and `GET /api/audio/{filename}`: local Chinese WAV generation and safe playback.
