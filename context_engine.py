from __future__ import annotations

import json
import logging
import os
from typing import Any

from groq import Groq

from meeting_mcp.exceptions import GroqAPIError
from meeting_mcp.models import MeetingSummary, TaskExtraction

logger = logging.getLogger(__name__)

LLM_MODEL = "llama-3.3-70b-versatile"
CHUNK_WORD_LIMIT = 10_000


def _chat(client: Groq, messages: list[dict], json_mode: bool = True) -> str:
    """Call Groq chat completions and return the response text."""
    kwargs: dict[str, Any] = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": 0.1,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        response = client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""
    except Exception as e:
        raise GroqAPIError(f"Groq API error: {e}") from e


def _parse_json(text: str) -> Any:
    """Parse JSON from LLM response, stripping markdown fences if present."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    return json.loads(text)


class ContextEngine:
    def __init__(self, api_key: str | None = None) -> None:
        self._client = Groq(api_key=api_key or os.environ["GROQ_API_KEY"])

    # ── Participant extraction ───────────────────────────────────────────────

    def extract_participants(self, transcript: str) -> list[str]:
        """Return list of participant names found in the transcript."""
        prompt = (
            "Extract all participant/speaker names from the following meeting transcript. "
            "Return a JSON object with a single key 'participants' containing a list of name strings. "
            "If no names are found, return an empty list.\n\n"
            f"Transcript:\n{transcript}"
        )
        raw = _chat(self._client, [{"role": "user", "content": prompt}])
        try:
            data = _parse_json(raw)
            return [str(p) for p in data.get("participants", [])]
        except Exception as e:
            logger.warning("Failed to parse participants: %s", e)
            return []

    # ── Task extraction ──────────────────────────────────────────────────────

    def extract_tasks(self, transcript: str, participants: list[str]) -> list[TaskExtraction]:
        """Extract action items from the transcript and return TaskExtraction objects."""
        participants_str = ", ".join(participants) if participants else "unknown"
        prompt = (
            "You are an expert meeting analyst. Extract all action items and tasks from the transcript below.\n"
            "Look for commitment language: 'will do', 'action item', 'follow up', 'take care of', "
            "'responsible for', 'I will', \"I'll handle\", 'needs to', 'should', 'must'.\n\n"
            f"Known participants: {participants_str}\n\n"
            "Return a JSON object with key 'tasks', containing a list of objects each with:\n"
            "  - description (string): what needs to be done\n"
            "  - assignee (string or null): name of the person responsible, or null if unknown\n"
            "  - due_date_raw (string or null): due date in natural language as mentioned, or null\n"
            "  - confidence_score (float 0.0-1.0): confidence this is a genuine task\n\n"
            f"Transcript:\n{transcript}"
        )
        raw = _chat(self._client, [{"role": "user", "content": prompt}])
        try:
            data = _parse_json(raw)
            tasks = []
            for item in data.get("tasks", []):
                score = float(item.get("confidence_score", 0.5))
                score = max(0.0, min(1.0, score))
                tasks.append(TaskExtraction(
                    description=str(item.get("description", "")),
                    assignee=item.get("assignee") or None,
                    due_date_raw=item.get("due_date_raw") or None,
                    confidence_score=score,
                ))
            return tasks
        except Exception as e:
            logger.warning("Failed to parse tasks: %s", e)
            return []

    # ── Due date parsing ─────────────────────────────────────────────────────

    def parse_due_date(self, natural_language_date: str, reference_date: str) -> str | None:
        """Convert natural language date to ISO 8601 string, or None if unparseable."""
        if not natural_language_date:
            return None
        prompt = (
            f"Today's date is {reference_date}. "
            f"Convert the following natural language date expression to an ISO 8601 date string (YYYY-MM-DD). "
            f"Return a JSON object with key 'date' containing the ISO string, or null if it cannot be determined.\n\n"
            f"Expression: \"{natural_language_date}\""
        )
        raw = _chat(self._client, [{"role": "user", "content": prompt}])
        try:
            data = _parse_json(raw)
            return data.get("date") or None
        except Exception:
            return None

    # ── Summarization ────────────────────────────────────────────────────────

    def generate_summary(self, transcript: str) -> MeetingSummary:
        """Generate a structured meeting summary. Chunks long transcripts automatically."""
        word_count = len(transcript.split())

        if word_count <= CHUNK_WORD_LIMIT:
            return self._summarize_chunk(transcript, word_count)

        # Chunk and consolidate
        words = transcript.split()
        chunks = [
            " ".join(words[i: i + CHUNK_WORD_LIMIT])
            for i in range(0, len(words), CHUNK_WORD_LIMIT)
        ]
        chunk_summaries = [self._summarize_chunk(c, len(c.split())) for c in chunks]

        combined_topics = []
        combined_decisions = []
        total_tasks = 0
        for s in chunk_summaries:
            combined_topics.extend(s.topics)
            combined_decisions.extend(s.decisions)
            total_tasks += s.task_count

        # Deduplicate via LLM
        dedup_prompt = (
            "Consolidate the following lists of meeting topics and decisions into a final summary. "
            "Remove duplicates and keep the most important items. "
            "Return JSON with keys 'topics' (list of strings) and 'decisions' (list of strings).\n\n"
            f"Topics: {json.dumps(combined_topics)}\n"
            f"Decisions: {json.dumps(combined_decisions)}"
        )
        raw = _chat(self._client, [{"role": "user", "content": dedup_prompt}])
        try:
            data = _parse_json(raw)
            return MeetingSummary(
                topics=data.get("topics", combined_topics),
                decisions=data.get("decisions", combined_decisions),
                task_count=total_tasks,
                word_count=word_count,
            )
        except Exception:
            return MeetingSummary(
                topics=combined_topics,
                decisions=combined_decisions,
                task_count=total_tasks,
                word_count=word_count,
            )

    def _summarize_chunk(self, transcript: str, word_count: int) -> MeetingSummary:
        prompt = (
            "Summarize the following meeting transcript in no more than 300 words. "
            "Return a JSON object with:\n"
            "  - topics (list of strings): key discussion topics\n"
            "  - decisions (list of strings): decisions made\n"
            "  - task_count (int): number of action items/tasks identified\n\n"
            f"Transcript:\n{transcript}"
        )
        raw = _chat(self._client, [{"role": "user", "content": prompt}])
        try:
            data = _parse_json(raw)
            return MeetingSummary(
                topics=[str(t) for t in data.get("topics", [])],
                decisions=[str(d) for d in data.get("decisions", [])],
                task_count=int(data.get("task_count", 0)),
                word_count=word_count,
            )
        except Exception as e:
            logger.warning("Failed to parse summary: %s", e)
            return MeetingSummary(topics=[], decisions=[], task_count=0, word_count=word_count)
