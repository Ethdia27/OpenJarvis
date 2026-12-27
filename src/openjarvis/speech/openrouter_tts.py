"""OpenRouter TTS backend: natural voices with the key used for chat."""

from __future__ import annotations

import io
import os
import re
import wave
from typing import Any, List

import httpx

from openjarvis.core.registry import TTSRegistry
from openjarvis.speech.tts import TTSBackend, TTSResult

_SPEECH_URL = "https://openrouter.ai/api/v1/audio/speech"
_MODEL = "microsoft/mai-voice-2.1-flash"
_DEFAULT_VOICE_ID = "en-GB-Harry:MAI-Voice-2.1-Flash"


def _number(content_type: str, name: str, default: int) -> int:
    """Read a parameter from e.g. ``audio/pcm;rate=24000;channels=1``."""
    match = re.search(rf"\b{name}=(\d+)", content_type)
    return int(match.group(1)) if match else default


@TTSRegistry.register("openrouter")
class OpenRouterTTSBackend(TTSBackend):
    """Speech through OpenRouter. The text is sent to OpenRouter and billed."""

    backend_id = "openrouter"

    def __init__(self, *, api_key: str = "", model: str = _MODEL) -> None:
        self._api_key = api_key or os.environ.get("OPENROUTER_API_KEY", "")
        self._model = model

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str = _DEFAULT_VOICE_ID,
        speed: float = 1.0,
        output_format: str = "wav",
    ) -> TTSResult:
        """Return *text* as WAV audio, whatever *output_format* asks for."""
        if not self._api_key:
            raise RuntimeError("OPENROUTER_API_KEY not set")

        voice = voice_id or _DEFAULT_VOICE_ID
        # Raw samples are the one format that every model here can be asked for
        # and that needs no decoder to be turned into WAV.
        body: dict[str, Any] = {
            "model": self._model,
            "input": text,
            "voice": voice,
            "response_format": "pcm",
        }
        if speed > 0 and speed != 1.0:
            body["speed"] = speed
        response = httpx.post(
            _SPEECH_URL,
            headers={"Authorization": f"Bearer {self._api_key}"},
            json=body,
            timeout=60.0,
        )
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        if not content_type.startswith("audio/pcm") or not response.content:
            raise RuntimeError(f"OpenRouter sent no speech ({content_type or 'empty'})")

        rate = _number(content_type, "rate", 24000)
        channels = _number(content_type, "channels", 1)
        out = io.BytesIO()
        with wave.open(out, "wb") as wav:
            wav.setnchannels(channels)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(response.content)

        return TTSResult(
            audio=out.getvalue(),
            format="wav",
            voice_id=voice,
            sample_rate=rate,
            duration_seconds=len(response.content) / (2 * channels * rate),
            metadata={"backend": self.backend_id, "model": self._model},
        )

    def available_voices(self) -> List[str]:
        return [_DEFAULT_VOICE_ID]

    def health(self) -> bool:
        return bool(self._api_key)
