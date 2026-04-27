"""
Context-Aware Meeting Task Management — MCP Server
Run with: python -m meeting_mcp.server
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

# Ensure the workspace root is on sys.path when run directly
_ROOT = str(Path(__file__).parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from typing import Annotated

from mcp.server.fastmcp import FastMCP

from meeting_mcp.context_engine import ContextEngine
from meeting_mcp.exceptions import GroqAPIError, InvalidStatusError, TaskNotFoundError, TranscriptionError
from meeting_mcp.guardrails import GuardrailError, check_transcript, check_title, check_date, check_participants, check_query, check_limit, check_status
from meeting_mcp.observability import trace, increment, get_metrics
from meeting_mcp.rag_store import RAGStore
from meeting_mcp.recorder import start_recording, stop_recording, get_recording_status
from meeting_mcp.services.meeting_ingestion_service import MeetingIngestionService
from meeting_mcp.services.query_service import QueryService
from meeting_mcp.services.summary_service import SummaryService
from meeting_mcp.services.task_service import TaskService, VALID_STATUSES
from meeting_mcp.task_store import TaskStore
from meeting_mcp.transcriber import Transcriber

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger(__name__)

# ── Startup validation ────────────────────────────────────────────────────────

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
if not GROQ_API_KEY:
    logger.error("GROQ_API_KEY environment variable is not set. Exiting.")
    sys.exit(1)

# ── Dependency wiring ─────────────────────────────────────────────────────────

_task_store = TaskStore()
_rag_store = RAGStore()
_context_engine = ContextEngine(api_key=GROQ_API_KEY)
_transcriber = Transcriber(api_key=GROQ_API_KEY)

_ingestion_svc = MeetingIngestionService(_task_store, _rag_store, _context_engine, _transcriber)
_query_svc = QueryService(_rag_store, _task_store)
_task_svc = TaskService(_task_store)
_summary_svc = SummaryService(_task_store)

# ── MCP Server ────────────────────────────────────────────────────────────────

mcp = FastMCP("meeting-task-manager")


@mcp.tool()
def ingest_meeting(
    title: str,
    date: str,
    transcript: str | None = None,
    audio_path: str | None = None,
    participants: list[str] | None = None,
) -> dict:
    """
    Ingest a meeting from a text transcript or audio file.
    Extracts tasks, assigns them to participants, and generates a summary.

    Args:
        title: Meeting title.
        date: Meeting date in YYYY-MM-DD format.
        transcript: Raw meeting transcript text (provide this OR audio_path).
        audio_path: Path to an audio file (.mp3, .wav, .m4a) to transcribe.
        participants: Optional list of participant names.
    """
    if not transcript and not audio_path:
        return {"error": "Provide either 'transcript' or 'audio_path'."}
    try:
        with trace("ingest_meeting", {"title": title, "date": date}) as span:
            if transcript:
                transcript = check_transcript(transcript)
            title = check_title(title)
            date = check_date(date)
            participants = check_participants(participants or [])
            result = _ingestion_svc.ingest(
                transcript=transcript,
                audio_path=audio_path,
                title=title,
                participants=participants,
                date=date,
            )
            span["meeting_id"] = result.get("meeting_id")
            span["task_count"] = result.get("task_count")
            increment("meetings.ingested")
            return result
    except GuardrailError as e:
        return {"error": f"Validation error: {e}"}
    except (ValueError, TranscriptionError) as e:
        return {"error": str(e)}
    except GroqAPIError as e:
        return {"error": f"LLM error: {e}"}
    except Exception as e:
        logger.exception("Unexpected error in ingest_meeting")
        return {"error": f"Internal error: {e}"}


@mcp.tool()
def query_meetings(
    query: str,
    limit: int = 10,
) -> dict:
    """
    Search past meetings and tasks using a natural language query.

    Args:
        query: Natural language question, e.g. "tasks assigned to Alice" or "meetings from last week".
        limit: Max number of results to return (1–50, default 10).
    """
    try:
        query = check_query(query)
        limit = check_limit(limit)
        with trace("query_meetings", {"query": query[:80], "limit": limit}):
            increment("queries.executed")
            return _query_svc.query(query, limit=limit)
    except GuardrailError as e:
        return {"error": f"Validation error: {e}"}
    except Exception as e:
        logger.exception("Unexpected error in query_meetings")
        return {"error": f"Internal error: {e}"}


@mcp.tool()
def get_tasks(
    assignee: str | None = None,
    status: str | None = None,
    meeting_id: str | None = None,
) -> dict:
    """
    Retrieve tasks with optional filters.

    Args:
        assignee: Filter by assignee name.
        status: Filter by status (open, in_progress, completed, cancelled).
        meeting_id: Filter by source meeting ID.
    """
    try:
        return _task_svc.get_tasks(assignee=assignee, status=status, meeting_id=meeting_id)
    except Exception as e:
        logger.exception("Unexpected error in get_tasks")
        return {"error": f"Internal error: {e}"}


@mcp.tool()
def update_task_status(
    task_id: str,
    status: str,
) -> dict:
    """
    Update the status of a task.

    Args:
        task_id: The UUID of the task to update.
        status: New status — one of: open, in_progress, completed, cancelled.
    """
    try:
        return _task_svc.update_task_status(task_id, status)
    except InvalidStatusError as e:
        return {"error": str(e), "accepted_values": sorted(VALID_STATUSES)}
    except TaskNotFoundError as e:
        return {"error": str(e)}
    except Exception as e:
        logger.exception("Unexpected error in update_task_status")
        return {"error": f"Internal error: {e}"}


@mcp.tool()
def get_meeting_summary(meeting_id: str) -> dict:
    """
    Retrieve the stored summary for a meeting.

    Args:
        meeting_id: The UUID of the meeting.
    """
    try:
        return _summary_svc.get_summary(meeting_id)
    except TaskNotFoundError as e:
        return {"error": str(e)}
    except Exception as e:
        logger.exception("Unexpected error in get_meeting_summary")
        return {"error": f"Internal error: {e}"}


@mcp.tool()
def get_system_metrics() -> dict:
    """
    Return observability metrics — tool call counts, error rates, and usage stats.
    Useful for monitoring system health.
    """
    return {"metrics": get_metrics()}


# ── Live recording tools ──────────────────────────────────────────────────────
    session_id: str,
    title: str,
    date: str,
    participants: list[str] | None = None,
) -> dict:
    """
    Start recording system audio (mic + speakers) from a live meeting.
    Audio is transcribed automatically every 30 seconds via Groq Whisper.

    Args:
        session_id: A unique name for this recording session (e.g. "standup-apr23").
        title: Meeting title.
        date: Meeting date in YYYY-MM-DD format.
        participants: Optional list of participant names.
    """
    try:
        return start_recording(
            session_id=session_id,
            title=title,
            participants=participants or [],
            date=date,
            groq_api_key=GROQ_API_KEY,
        )
    except Exception as e:
        logger.exception("Error starting recording")
        return {"error": f"Failed to start recording: {e}"}


@mcp.tool()
def stop_live_recording(
    session_id: str,
    auto_ingest: bool = True,
) -> dict:
    """
    Stop a live recording session and optionally auto-ingest the transcript.

    Args:
        session_id: The session ID used when starting the recording.
        auto_ingest: If True, automatically extract tasks and summary from the transcript.
    """
    try:
        result = stop_recording(session_id)
        if "error" in result:
            return result

        transcript = result.get("transcript", "")
        if auto_ingest and transcript and len(transcript.split()) >= 10:
            ingest_result = _ingestion_svc.ingest(
                transcript=transcript,
                audio_path=None,
                title=result["title"],
                participants=result["participants"],
                date=result["date"],
            )
            return {
                "recording": result,
                "ingestion": ingest_result,
                "message": "Recording stopped and meeting ingested successfully.",
            }

        return {
            "recording": result,
            "message": "Recording stopped. Transcript too short to ingest." if transcript else "Recording stopped. No audio captured.",
        }
    except Exception as e:
        logger.exception("Error stopping recording")
        return {"error": f"Failed to stop recording: {e}"}


@mcp.tool()
def get_live_recording_status(session_id: str) -> dict:
    """
    Check the status of an active recording session and see the transcript so far.

    Args:
        session_id: The session ID used when starting the recording.
    """
    try:
        return get_recording_status(session_id)
    except Exception as e:
        return {"error": f"Failed to get status: {e}"}


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run(transport="stdio")
