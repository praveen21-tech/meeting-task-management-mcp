from __future__ import annotations

from typing import Any

from meeting_mcp.exceptions import TaskNotFoundError
from meeting_mcp.task_store import TaskStore


class SummaryService:
    def __init__(self, task_store: TaskStore) -> None:
        self._store = task_store

    def get_summary(self, meeting_id: str) -> dict[str, Any]:
        record = self._store.get_meeting(meeting_id)
        if record is None:
            raise TaskNotFoundError(f"Meeting '{meeting_id}' not found.")
        return {
            "meeting_id": meeting_id,
            "title": record.title,
            "date": record.date,
            "participants": record.participants,
            "summary": record.summary.to_dict(),
            "task_ids": record.task_ids,
        }
