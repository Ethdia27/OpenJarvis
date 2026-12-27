"""Auto-discover available text-to-speech backends.

Mirrors ``speech/_discovery.py``, which does the same for speech-to-text. The
selection rules used to live in ``cli/_voice_chat.py``; they moved here so the
API server can reuse them instead of importing from the CLI package.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Optional

from openjarvis.speech.elevenlabs_tts import _DEFAULT_VOICE_ID as _ELEVENLABS_VOICE_ID
from openjarvis.speech.openrouter_tts import _DEFAULT_VOICE_ID as _OPENROUTER_VOICE_ID

if TYPE_CHECKING:
    from openjarvis.core.config import JarvisConfig

logger = logging.getLogger(__name__)

# Priority order: local first, then cloud. ``openrouter`` is left out: its key is
# usually there for chat, which is no consent to paid speech as well. It is used
# when ``speech.tts_backend`` names it.
TTS_BACKEND_ORDER = ("kokoro", "macos_say", "openai_tts", "cartesia", "elevenlabs")

# Backends that send nothing anywhere and cost nothing.
LOCAL_TTS_BACKENDS = ("kokoro", "macos_say")

# Voice IDs are backend-specific and NOT portable. ``speech.voice_id`` applies
# only to ``speech.tts_backend``; if synthesis falls back to another backend we
# use that backend's own default rather than passing an unrecognized ID through.
BACKEND_DEFAULT_VOICE = {
    "kokoro": "bm_george",  # British male
    "macos_say": "Daniel",  # British male; the system voice if not installed
    "openai_tts": "onyx",  # deepest OpenAI preset
    "cartesia": "",  # no safe static default; let Cartesia choose
    "elevenlabs": _ELEVENLABS_VOICE_ID,
    "openrouter": _OPENROUTER_VOICE_ID,  # British male
}


def default_voice_for(backend_id: str) -> str:
    """Return the fallback voice ID for *backend_id*, or an empty string."""
    return BACKEND_DEFAULT_VOICE.get(backend_id, "")


def get_tts_backend(
    preferred: str = "",
    *,
    attempted: Optional[set[str]] = None,
    only: bool = False,
) -> Optional[Any]:
    """Return the first healthy TTS backend, preferring *preferred*.

    ``attempted`` lets a caller carry state across calls so a backend that
    already failed is not retried; it is mutated in place. With ``only``, no
    other backend than *preferred* is considered.
    """
    # Import triggers built-in backend registration only when voice output is
    # actually requested.
    import openjarvis.speech  # noqa: F401
    from openjarvis.core.registry import TTSRegistry

    seen = attempted if attempted is not None else set()

    for key in dict.fromkeys((preferred, *(() if only else TTS_BACKEND_ORDER))):
        if not key or key in seen:
            continue
        seen.add(key)
        if not TTSRegistry.contains(key):
            continue
        try:
            candidate = TTSRegistry.get(key)()
            if candidate.health():
                return candidate
        except Exception:
            logger.debug("TTS backend %s unavailable", key, exc_info=True)
            continue
    return None


def voice_preferences(config: "JarvisConfig") -> tuple[str, str, float]:
    """Resolve ``(tts_backend, voice_id, speed)`` from *config*."""
    speech = getattr(config, "speech", None)
    backend = getattr(speech, "tts_backend", "kokoro") or "kokoro"
    voice_id = getattr(speech, "voice_id", "") or ""
    # The config default is a Kokoro voice, so changing only the backend would
    # ask the new one for a voice it does not have.
    if backend != "kokoro" and voice_id == BACKEND_DEFAULT_VOICE["kokoro"]:
        voice_id = default_voice_for(backend)
    return (
        backend,
        voice_id,
        float(getattr(speech, "voice_speed", 1.0)),
    )


__all__ = [
    "BACKEND_DEFAULT_VOICE",
    "LOCAL_TTS_BACKENDS",
    "TTS_BACKEND_ORDER",
    "default_voice_for",
    "get_tts_backend",
    "voice_preferences",
]
