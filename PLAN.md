# Development plan

## Goal

Build a modular, locally controlled AI virtual livestream system. It must disclose that the host is AI generated, support operator takeover and emergency stop, validate all behavior instructions, and keep platform adapters isolated.

## Stage 0 — Research and environment

- [x] Inspect operating system, CPU, memory, GPU, Python, Node and installed runtime packages.
- [x] Detect WSL2 and verify the local control plane on Windows and Ubuntu 24.04.
- [x] Compare LiveTalking, MuseTalk, LivePortrait, OBS Studio and OpenAI audio APIs.
- [x] Reassess a newer full-stack option (Mynah); build its Windows core and run its Go test suite before selecting it as the next remote-GPU integration candidate.
- [x] Record architecture, dependencies, hardware fit and acceptance criteria.
- [x] Create project documentation and task list.

## Stage 1 — Local runnable base

- [x] Create a local control plane with health, event, action, start/pause/stop and emergency stop APIs.
- [x] Add a real SQLite fan interaction store and action/event log.
- [x] Deduplicate events when an adapter supplies a stable event ID.
- [x] Create a web control panel with explicitly simulated event controls and AI disclosure.
- [x] Verify API and dashboard delivery with HTTP smoke checks and automated backend tests.
- [x] Create an original AI-generated adult half-body avatar source portrait.
- [x] Generate and visually inspect one offline mouth-animation sample using the same portrait and a real local Chinese WAV; label it as offline, not a live preview.
- [x] Run Ampixa ONNX warp and decoder on AMD DirectML; verify GPU kernel placement and output fidelity against CPU. Offline throughput improved to 164.9 ms/frame but still misses live target.
- [ ] Create or obtain authorized talking and dance motion footage for this same character.
- [ ] Run a real lip-sync renderer on qualified hardware.
- [x] Generate and serve a local Chinese WAV with Windows SAPI.
- [ ] Verify natural, low-latency speech and synchronized rendered preview with the licensed avatar pipeline.

## Stage 2 — Decision engine

- [x] Define and validate the structured action schema and whitelist.
- [x] Add deterministic gift-to-action dispatch.
- [x] Implement server-side OpenAI Responses API calls with strict JSON Schema and local validation.
- [x] Manage and pass the operator-edited persona to the decision adapter.
- [x] Pass verified profile/memory plus up to five prior interactions into each configured chat decision.
- [x] Implement the Realtime WebSocket speech adapter and test its audio-event decoding without network use.
- [ ] Supply an API key/model and verify live decisions and paid speech quality/latency.
- [ ] Verify memory-grounded returning-fan responses.

## Stage 3 — Actions and expressions

- [x] Catalog 10 baseline action IDs and metadata.
- [x] Resolve concurrent action intents using priority, interruptibility and configured duration.
- [ ] Load licensed action media and verify smooth transitions.
- [ ] Exercise interruption and priority scheduling with rendered output.

## Stage 4 — Memory and operations

- [x] Persist minimal audience interaction fields in SQLite.
- [x] Allow an operator to update explicit interests/summary and delete a fan's memory plus associated events.
- [x] Add retention/forget controls.
- [ ] Validate memory summaries with real interaction sessions.
- [x] Persist same-viewer action cooldowns: repeat welcomes wait 180 seconds; repeated gift actions wait 5 seconds; model-selected chat actions wait 8 seconds.
- [x] Add opt-in retention settings and daily purge of expired event/fan records; keep per-fan forget available.
- [x] Implement an opt-in background quiet-room topic loop with structured decisions, voice readiness gates, topic cooldown and audience-arrival race suppression.
- [ ] Run a continuous simulation to validate memory summaries and quiet-room behavior.

## Stage 5 — Dashboard and OBS

- [x] Deliver local operator controls, event simulator, action trigger, fan lookup and logs.
- [x] Add local persona and exact gift/action mapping editor.
- [x] Display sampled CPU and system memory metrics, and report GPU/VRAM as unavailable when no renderer reports them.
- [ ] Add renderer preview, host resource metrics and cost reporting.
- [x] Verify authenticated OBS WebSocket status and record the offline avatar clip with an AI disclosure overlay.
- [x] Add dashboard start/pause/resume/stop controls for OBS local recordings; mocked API tests pass.
- [x] Add an audio-only OBS browser source for new generated live speech; unit/runtime checks confirm cursor behavior, simulated-event filtering and pause muting.
- [ ] Verify recording controls against an authenticated local OBS instance and connect a persistent live renderer feed.

## Stage 6 — Platform adapters

- [x] Research official and authorized event APIs for each requested platform; record scopes, AI disclosure and approval limits in `PLATFORM_ACCESS.md`.
- [x] Implement the official YouTube Live Chat polling adapter with a new-message cursor, event normalization, persistent deduplication and local start/stop controls.
- [ ] Configure an authorized Google API key/live chat, verify a real live event, and add OAuth for restricted chats if required.
- [ ] Implement other adapters only after their platform grants the needed app and event scope; preserve simulator/operator controls otherwise.

## Stage 7 — Stability

- [ ] Run an eight-hour soak test on qualified rendering hardware.
- [ ] Measure real latency, memory/VRAM, recovery and cost. Do not report targets as measured until observed.
