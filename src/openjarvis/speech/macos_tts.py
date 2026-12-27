"""macOS TTS backend: the voices built into every Mac, through ``say``.

Runs locally, needs no download and no API key.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import List

from openjarvis.core.registry import TTSRegistry
from openjarvis.speech.tts import TTSBackend, TTSResult

_SAY = Path("/usr/bin/say")
_SAMPLE_RATE = 22050
_WORDS_PER_MINUTE = 180
# One line of ``say -v ?``: "Daniel (Enhanced)   en_GB    # Hello! ..."
_VOICE_LINE = re.compile(r"^(.+?)\s+[a-z]{2,3}[_-]\S+\s+#")


@TTSRegistry.register("macos_say")
class MacOSTTSBackend(TTSBackend):
    """Speech from the Mac's own voices."""

    backend_id = "macos_say"

    def __init__(self) -> None:
        self._voices: List[str] | None = None

    def _pick_voice(self, name: str) -> str:
        """Return the best installed version of *name*, or "" for the default.

        ``say`` fails outright on a voice that is not installed, and the user
        may have downloaded a better-sounding version of the same voice. Jamie
        is the most natural British voice, but only as a download, so Daniel,
        which most Macs have, stands in.
        """
        if not name:
            return ""
        installed = self.available_voices()
        for voice in (name, "Daniel") if name == "Jamie" else (name,):
            for candidate in (f"{voice} (Premium)", f"{voice} (Enhanced)", voice):
                if candidate in installed:
                    return candidate
        return ""

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str = "",
        speed: float = 1.0,
        output_format: str = "wav",
    ) -> TTSResult:
        """Return *text* as WAV audio, whatever *output_format* asks for."""
        voice = self._pick_voice(voice_id)
        with tempfile.TemporaryDirectory(prefix="jarvis-say-") as folder:
            path = Path(folder) / "speech.wav"
            command = [
                str(_SAY),
                "--file-format=WAVE",
                f"--data-format=LEI16@{_SAMPLE_RATE}",
                "-o",
                str(path),
                "-f",
                "-",
            ]
            if voice:
                command += ["-v", voice]
            if speed > 0 and speed != 1.0:
                command += ["-r", str(round(_WORDS_PER_MINUTE * speed))]
            # ``[[...]]`` holds commands for the synthesizer, not words.
            spoken = text.replace("[[", " ").replace("]]", " ")
            done = subprocess.run(
                command, input=spoken.encode(), capture_output=True, timeout=120
            )
            if done.returncode != 0 or not path.exists():
                reason = done.stderr.decode(errors="replace").strip()
                raise RuntimeError(f"macOS 'say' failed: {reason or 'no audio'}")
            audio = path.read_bytes()
            with wave.open(str(path)) as wav:
                duration = wav.getnframes() / wav.getframerate()

        return TTSResult(
            audio=audio,
            format="wav",
            voice_id=voice,
            sample_rate=_SAMPLE_RATE,
            duration_seconds=duration,
            metadata={"backend": self.backend_id},
        )

    def available_voices(self) -> List[str]:
        if self._voices is None:
            listing = subprocess.run(
                [str(_SAY), "-v", "?"], capture_output=True, timeout=30
            ).stdout.decode(errors="replace")
            matches = map(_VOICE_LINE.match, listing.splitlines())
            self._voices = [m.group(1) for m in matches if m]
        return self._voices

    def health(self) -> bool:
        return sys.platform == "darwin" and _SAY.exists()
