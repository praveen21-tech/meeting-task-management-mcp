"""
Live meeting recorder — captures system audio + mic in real-time,
transcribes in chunks via Groq Whisper, and auto-ingests when stopped.
"""
from __future__ import annotations

import io
import logging
import os
import threading
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

CHUNK_DURATION_SECONDS = 30   # transcribe every 30s
SAMPLE_RATE = 16000
CHANNELS = 1
RECORDINGS_DIR = Path(__file__).parent / "data" / "recordings"


class RecordingSession:
    def __init__(self, session_id: str, title: str, participants: list[str], date: str) -> None:
        self.session_id = session_id
        self.title = title
        self.participants = participants
        self.date = date
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.transcript_chunks: list[str] = []
        self.is_recording = False
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._full_transcript = ""

    @property
    def full_transcript(self) -> str:
        return "\n".join(self.transcript_chunks)


# Global session store
_active_sessions: dict[str, RecordingSession] = {}
_sessions_lock = threading.Lock()


def _record_and_transcribe(session: RecordingSession, groq_api_key: str) -> None:
    """Background thread: records audio in chunks and transcribes each chunk."""
    try:
        import sounddevice as sd
        import numpy as np
    except ImportError:
        logger.error("sounddevice not installed. Run: pip install sounddevice numpy")
        session.is_recording = False
        return

    try:
        from groq import Groq
        client = Groq(api_key=groq_api_key)
    except Exception as e:
        logger.error("Failed to init Groq client: %s", e)
        session.is_recording = False
        return

    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    chunk_samples = CHUNK_DURATION_SECONDS * SAMPLE_RATE

    logger.info("Recording started for session %s", session.session_id)

    while not session._stop_event.is_set():
        # Record one chunk
        try:
            audio_data = sd.rec(
                chunk_samples,
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
            )
            # Wait for chunk duration or stop signal
            for _ in range(CHUNK_DURATION_SECONDS * 10):
                if session._stop_event.is_set():
                    sd.stop()
                    break
                time.sleep(0.1)
            else:
                sd.wait()

            if audio_data is None or len(audio_data) == 0:
                continue

            # Convert to WAV bytes in memory
            wav_buffer = io.BytesIO()
            with wave.open(wav_buffer, "wb") as wf:
                wf.setnchannels(CHANNELS)
                wf.setsampwidth(2)  # int16 = 2 bytes
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(audio_data.tobytes())
            wav_buffer.seek(0)

            # Transcribe chunk
            try:
                response = client.audio.transcriptions.create(
                    model="whisper-large-v3",
                    file=("chunk.wav", wav_buffer, "audio/wav"),
                    response_format="text",
                )
                chunk_text = str(response).strip()
                if chunk_text:
                    session.transcript_chunks.append(chunk_text)
                    logger.info("Transcribed chunk: %s...", chunk_text[:80])
            except Exception as e:
                logger.warning("Transcription error for chunk: %s", e)

        except Exception as e:
            logger.error("Recording error: %s", e)
            break

    session.is_recording = False
    logger.info("Recording stopped for session %s", session.session_id)


def start_recording(
    session_id: str,
    title: str,
    participants: list[str],
    date: str,
    groq_api_key: str,
) -> dict[str, Any]:
    """Start a live recording session."""
    with _sessions_lock:
        if session_id in _active_sessions and _active_sessions[session_id].is_recording:
            return {"error": f"Session '{session_id}' is already recording."}

        session = RecordingSession(
            session_id=session_id,
            title=title,
            participants=participants,
            date=date,
        )
        session.is_recording = True
        _active_sessions[session_id] = session

    thread = threading.Thread(
        target=_record_and_transcribe,
        args=(session, groq_api_key),
        daemon=True,
    )
    session._thread = thread
    thread.start()

    return {
        "session_id": session_id,
        "status": "recording",
        "message": f"Recording started. Audio is being captured and transcribed every {CHUNK_DURATION_SECONDS}s.",
        "started_at": session.started_at,
    }


def stop_recording(session_id: str) -> dict[str, Any]:
    """Stop a recording session and return the full transcript."""
    with _sessions_lock:
        session = _active_sessions.get(session_id)

    if session is None:
        return {"error": f"No active session found with id '{session_id}'."}

    session._stop_event.set()
    if session._thread:
        session._thread.join(timeout=10)

    transcript = session.full_transcript
    chunks_count = len(session.transcript_chunks)

    return {
        "session_id": session_id,
        "status": "stopped",
        "transcript": transcript,
        "chunks_transcribed": chunks_count,
        "title": session.title,
        "participants": session.participants,
        "date": session.date,
        "word_count": len(transcript.split()) if transcript else 0,
    }


def get_recording_status(session_id: str) -> dict[str, Any]:
    """Get the current status of a recording session."""
    with _sessions_lock:
        session = _active_sessions.get(session_id)

    if session is None:
        return {"error": f"No session found with id '{session_id}'."}

    return {
        "session_id": session_id,
        "is_recording": session.is_recording,
        "chunks_transcribed": len(session.transcript_chunks),
        "transcript_so_far": session.full_transcript[-500:] if session.transcript_chunks else "",
        "started_at": session.started_at,
    }
