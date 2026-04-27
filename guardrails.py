"""
Guardrails — safety, validation, and constraint enforcement.

Every input entering the system passes through these checks before
reaching the LLM or persistence layer.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from meeting_mcp.exceptions import InvalidStatusError

VALID_STATUSES = {"open", "in_progress", "completed", "cancelled"}
MAX_TRANSCRIPT_WORDS = 100_000
MIN_TRANSCRIPT_WORDS = 10
MAX_TITLE_LENGTH = 200
MAX_PARTICIPANTS = 50
MAX_QUERY_LENGTH = 1000
VALID_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VALID_SOURCE_FORMATS = {"text", "mp3", "wav", "m4a"}

# Patterns that may indicate prompt injection attempts
_INJECTION_PATTERNS = [
    re.compile(r"ignore (previous|all|above) instructions", re.I),
    re.compile(r"you are now", re.I),
    re.compile(r"system prompt", re.I),
    re.compile(r"<\|.*?\|>"),  # special tokens
]


class GuardrailError(ValueError):
    """Raised when a guardrail check fails."""
    pass


def check_transcript(transcript: str) -> str:
    """Validate and sanitize a transcript string."""
    if not isinstance(transcript, str):
        raise GuardrailError("Transcript must be a string.")
    transcript = transcript.strip()
    if not transcript:
        raise GuardrailError("Transcript cannot be empty.")
    word_count = len(transcript.split())
    if word_count < MIN_TRANSCRIPT_WORDS:
        raise GuardrailError(
            f"Transcript too short ({word_count} words). Minimum is {MIN_TRANSCRIPT_WORDS} words."
        )
    if word_count > MAX_TRANSCRIPT_WORDS:
        raise GuardrailError(
            f"Transcript too long ({word_count} words). Maximum is {MAX_TRANSCRIPT_WORDS} words."
        )
    _check_injection(transcript, "transcript")
    return transcript


def check_title(title: str) -> str:
    """Validate meeting title."""
    if not isinstance(title, str) or not title.strip():
        raise GuardrailError("Meeting title cannot be empty.")
    if len(title) > MAX_TITLE_LENGTH:
        raise GuardrailError(f"Title too long (max {MAX_TITLE_LENGTH} characters).")
    return title.strip()


def check_date(date: str) -> str:
    """Validate ISO 8601 date string (YYYY-MM-DD)."""
    if not isinstance(date, str) or not VALID_DATE_RE.match(date):
        raise GuardrailError(f"Invalid date format '{date}'. Expected YYYY-MM-DD.")
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise GuardrailError(f"Invalid date value '{date}'.")
    return date


def check_participants(participants: list[str]) -> list[str]:
    """Validate participant list."""
    if not isinstance(participants, list):
        raise GuardrailError("Participants must be a list.")
    if len(participants) > MAX_PARTICIPANTS:
        raise GuardrailError(f"Too many participants (max {MAX_PARTICIPANTS}).")
    cleaned = []
    for p in participants:
        if not isinstance(p, str):
            continue
        p = p.strip()
        if p:
            cleaned.append(p)
    return cleaned


def check_status(status: str) -> str:
    """Validate task status value."""
    if status not in VALID_STATUSES:
        raise InvalidStatusError(
            f"Invalid status '{status}'. Accepted: {', '.join(sorted(VALID_STATUSES))}"
        )
    return status


def check_query(query: str) -> str:
    """Validate a natural language query."""
    if not isinstance(query, str) or not query.strip():
        raise GuardrailError("Query cannot be empty.")
    if len(query) > MAX_QUERY_LENGTH:
        raise GuardrailError(f"Query too long (max {MAX_QUERY_LENGTH} characters).")
    _check_injection(query, "query")
    return query.strip()


def check_limit(limit: int) -> int:
    """Validate result limit parameter."""
    if not isinstance(limit, int):
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            raise GuardrailError("Limit must be an integer.")
    if limit < 1 or limit > 50:
        raise GuardrailError("Limit must be between 1 and 50.")
    return limit


def check_confidence_score(score: float) -> float:
    """Clamp confidence score to [0.0, 1.0]."""
    try:
        score = float(score)
    except (TypeError, ValueError):
        return 0.5
    return max(0.0, min(1.0, score))


def _check_injection(text: str, field: str) -> None:
    """Detect potential prompt injection patterns."""
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            raise GuardrailError(
                f"Potentially unsafe content detected in {field}. Request rejected."
            )
