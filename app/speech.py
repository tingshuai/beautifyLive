"""Speech synthesis adapters for the local control plane."""

from __future__ import annotations

import base64
import os
import subprocess
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "data" / "audio"
ALLOWED_VOICES = {"Microsoft Huihui Desktop", "Microsoft Yaoyao Desktop", "Microsoft Huihui", "Microsoft Yaoyao"}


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
