# Project instructions

- Keep every subsystem replaceable behind a small interface: event sources, decision engine, TTS, avatar renderer, and stream output.
- Run the control plane on localhost by default. Never expose arbitrary shell execution or platform credentials to browser code.
- Only accept actions from the action catalog. Validate all model output before scheduling an action.
- Label simulated events and AI generated voice/visual output clearly. Do not claim a renderer, platform connection, or model is active unless it is connected and verified.
- Store local runtime state under `data/`; do not commit secrets or generated media.
- Keep interface text at least 13px at all viewport sizes.
- Before marking a task done, run its acceptance checks and record observed results in `TEST_REPORT.md`.
