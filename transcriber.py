from __future__ import annotations

import os
from pathlib import Path

from groq import Groq

from meeting_mcp.exceptions import TranscriptionError

SUPPORTED_FORMATS = {".mp3", ".wav", ".m4a"}
WHISPER_MODEL = "whisper-large-v3"


class Transcriber:
    def __init__(self, api_key: str | None = None) -> None:
        self._client = Groq(api_key=api_key or os.environ["GROQ_API_KEY"])

    def transcribe(self, audio_path: str) -> str:
        """Convert an audio file to text. Raises TranscriptionError on failure."""
        path = Path(audio_path)
        suffix = path.suffix.lower()

        if suffix not in SUPPORTED_FORMATS:
            raise TranscriptionError(
                f"Unsupported audio format '{suffix}'. "
                f"Supported formats: {', '.join(sorted(SUPPORTED_FORMATS))}"
            )

        if not path.exists():
            raise TranscriptionError(f"Audio file not found: {audio_path}")

        try:
            with open(path, "rb") as audio_file:
                response = self._client.audio.transcriptions.create(
                    model=WHISPER_MODEL,
                    file=audio_file,
                    response_format="text",
                )
            return str(response).strip()
        except TranscriptionError:
            raise
        except Exception as e:
            raise TranscriptionError(f"Transcription failed: {e}") from e
