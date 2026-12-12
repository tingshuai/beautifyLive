"""Speech synthesis adapters for the local control plane."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import uuid
import urllib.parse
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "data" / "audio"
ALLOWED_VOICES = {"Microsoft Huihui Desktop", "Microsoft Yaoyao Desktop", "Microsoft Huihui", "Microsoft Yaoyao"}
OPENAI_REALTIME_VOICES = {"alloy", "ash", "ballad", "coral", "echo", "fable", "onyx", "nova", "sage", "shimmer", "verse", "marin", "cedar"}


class SpeechUnavailable(RuntimeError):
    pass


def synthesize_windows_sapi(text: str, voice_id: str = "") -> str:
    """Synthesize Chinese speech with a locally installed Windows SAPI voice."""
    if os.name != "nt":
        raise SpeechUnavailable("Windows SAPI is only available on Windows")
    if not text.strip() or len(text) > 240:
        raise SpeechUnavailable("Speech text must contain 1 to 240 characters")
    voice = voice_id if voice_id in ALLOWED_VOICES else "Microsoft Huihui Desktop"
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.wav"
    output_path = AUDIO_DIR / filename
    text_b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
    path_b64 = base64.b64encode(str(output_path).encode("utf-8")).decode("ascii")
    script = rf'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{text_b64}'))
$path = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{path_b64}'))
$synth = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {{
  $synth.SelectVoice('{voice}')
  $synth.Rate = 0
  $synth.Volume = 100
  $synth.SetOutputToWaveFile($path)
  $prompt = [System.Speech.Synthesis.PromptBuilder]::new([Globalization.CultureInfo]::GetCultureInfo('zh-CN'))
  $prompt.AppendText($text)
  $synth.Speak($prompt)
}} finally {{ $synth.Dispose() }}
'''
    encoded_script = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded_script],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        output_path.unlink(missing_ok=True)
        raise SpeechUnavailable("Windows speech synthesis could not be started") from None
    if result.returncode != 0 or not output_path.is_file() or output_path.stat().st_size < 44:
        output_path.unlink(missing_ok=True)
        raise SpeechUnavailable("Windows speech synthesis failed for the selected voice")
    return filename


def synthesize_openai_realtime(text: str, voice_id: str = "") -> str:
    """Generate a 24 kHz PCM WAV from exact input text with Realtime audio output."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise SpeechUnavailable("OPENAI_API_KEY is required for OpenAI Realtime speech")
    if not text.strip() or len(text) > 240:
        raise SpeechUnavailable("Speech text must contain 1 to 240 characters")
    voice = voice_id.strip() or "marin"
    if voice not in OPENAI_REALTIME_VOICES:
        raise SpeechUnavailable("Choose a supported OpenAI Realtime voice ID")
    model = os.getenv("OPENAI_VOICE_MODEL", "gpt-realtime-2.1-mini").strip() or "gpt-realtime-2.1-mini"
    url = "wss://api.openai.com/v1/realtime?model=" + urllib.parse.quote(model, safe="-")
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.wav"
    output_path = AUDIO_DIR / filename
    audio = bytearray()
    completed = False
    try:
        from websockets.sync.client import connect

        with connect(
            url,
            additional_headers={"Authorization": f"Bearer {api_key}"},
            open_timeout=15,
            close_timeout=2,
            max_size=1_000_000,
        ) as websocket:
            created = json.loads(websocket.recv(timeout=15))
            if created.get("type") != "session.created":
                raise SpeechUnavailable("OpenAI Realtime speech session did not start")
            websocket.send(json.dumps({
                "type": "session.update",
                "session": {
                    "type": "realtime",
                    "model": model,
                    "output_modalities": ["audio"],
                    "instructions": "Read the provided Chinese text exactly and only. Use natural Mandarin pronunciation and a warm, gentle adult female-presenting voice. Do not add or omit words.",
                    "audio": {"output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": voice}},
                },
            }, ensure_ascii=False))
            while True:
                event = json.loads(websocket.recv(timeout=30))
                if event.get("type") == "error":
                    raise SpeechUnavailable("OpenAI Realtime speech request failed")
                if event.get("type") == "session.updated":
                    break
            websocket.send(json.dumps({
                "type": "conversation.item.create",
                "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]},
            }, ensure_ascii=False))
            websocket.send(json.dumps({"type": "response.create", "response": {"output_modalities": ["audio"]}}))
            while True:
                event = json.loads(websocket.recv(timeout=30))
                if event.get("type") == "response.output_audio.delta":
                    audio.extend(base64.b64decode(event.get("delta", ""), validate=True))
                    if len(audio) > 16_000_000:
                        raise SpeechUnavailable("OpenAI Realtime speech output exceeded the preview limit")
                elif event.get("type") == "error":
                    raise SpeechUnavailable("OpenAI Realtime speech request failed")
                elif event.get("type") == "response.done":
                    if (event.get("response") or {}).get("status") != "completed":
                        raise SpeechUnavailable("OpenAI Realtime speech response was incomplete")
                    completed = True
                    break
        if not completed or not audio or len(audio) % 2:
            raise SpeechUnavailable("OpenAI Realtime returned no valid audio")
        with wave.open(str(output_path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(24000)
            wav_file.writeframes(audio)
    except SpeechUnavailable:
        output_path.unlink(missing_ok=True)
        raise
    except Exception:
        output_path.unlink(missing_ok=True)
        raise SpeechUnavailable("OpenAI Realtime speech connection failed or timed out") from None
    return filename
