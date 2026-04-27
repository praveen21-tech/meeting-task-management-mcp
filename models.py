from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MeetingSummary:
    topics: list[str]
    decisions: list[str]
    task_count: int
    word_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "topics": self.topics,
            "decisions": self.decisions,
            "task_count": self.task_count,
            "word_count": self.word_count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MeetingSummary:
        return cls(
            topics=data["topics"],
            decisions=data["decisions"],
            task_count=data["task_count"],
            word_count=data["word_count"],
        )


@dataclass
class MeetingRecord:
    meeting_id: str          # UUID v4
    title: str
    participants: list[str]
    date: str                # ISO 8601 date (YYYY-MM-DD)
    source_format: str       # "text" | "mp3" | "wav" | "m4a"
    transcript: str
    summary: MeetingSummary
    task_ids: list[str]
    ingested_at: str         # ISO 8601 datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "meeting_id": self.meeting_id,
            "title": self.title,
            "participants": self.participants,
            "date": self.date,
            "source_format": self.source_format,
            "transcript": self.transcript,
            "summary": self.summary.to_dict(),
            "task_ids": self.task_ids,
            "ingested_at": self.ingested_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MeetingRecord:
        return cls(
            meeting_id=data["meeting_id"],
            title=data["title"],
            participants=data["participants"],
            date=data["date"],
            source_format=data["source_format"],
            transcript=data["transcript"],
            summary=MeetingSummary.from_dict(data["summary"]),
            task_ids=data["task_ids"],
            ingested_at=data["ingested_at"],
        )


@dataclass
class Task:
    task_id: str             # UUID v4
    description: str
    assignee: str            # Participant name or "unassigned"
    due_date: str | None     # ISO 8601 date or null
    status: str              # "open" | "in_progress" | "completed" | "cancelled"
    source_meeting_id: str
    confidence_score: float  # 0.0–1.0
    created_at: str          # ISO 8601 datetime
    updated_at: str          # ISO 8601 datetime
    completed_at: str | None
    assignee_note: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "description": self.description,
            "assignee": self.assignee,
            "due_date": self.due_date,
            "status": self.status,
            "source_meeting_id": self.source_meeting_id,
            "confidence_score": self.confidence_score,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "assignee_note": self.assignee_note,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        return cls(
            task_id=data["task_id"],
            description=data["description"],
            assignee=data["assignee"],
            due_date=data.get("due_date"),
            status=data["status"],
            source_meeting_id=data["source_meeting_id"],
            confidence_score=data["confidence_score"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            completed_at=data.get("completed_at"),
            assignee_note=data.get("assignee_note"),
        )


@dataclass
class TaskFilter:
    assignee: str | None = None
    status: str | None = None
    meeting_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "assignee": self.assignee,
            "status": self.status,
            "meeting_id": self.meeting_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskFilter:
        return cls(
            assignee=data.get("assignee"),
            status=data.get("status"),
            meeting_id=data.get("meeting_id"),
        )


@dataclass
class TaskExtraction:
    description: str
    assignee: str | None
    due_date_raw: str | None   # Natural language, e.g. "by Friday"
    confidence_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "assignee": self.assignee,
            "due_date_raw": self.due_date_raw,
            "confidence_score": self.confidence_score,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskExtraction:
        return cls(
            description=data["description"],
            assignee=data.get("assignee"),
            due_date_raw=data.get("due_date_raw"),
            confidence_score=data["confidence_score"],
        )
