from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from meeting_mcp.exceptions import InvalidStatusError, TaskNotFoundError
from meeting_mcp.models import TaskFilter
from meeting_mcp.task_store import TaskStore

VALID_STATUSES = {"open", "in_progress", "completed", "cancelled"}
TERMINAL_STATUSES = {"completed", "cancelled"}


class TaskService:
    def __init__(self, task_store: TaskStore) -> None:
        self._store = task_store

    def get_tasks(
        self,
        assignee: str | None = None,
        status: str | None = None,
        meeting_id: str | None = None,
    ) -> dict[str, Any]:
        filters = TaskFilter(assignee=assignee, status=status, meeting_id=meeting_id)
        tasks = self._store.list_tasks(filters)
        return {"tasks": [t.to_dict() for t in tasks], "total": len(tasks)}

    def update_task_status(self, task_id: str, status: str) -> dict[str, Any]:
        if status not in VALID_STATUSES:
            raise InvalidStatusError(
                f"Invalid status '{status}'. Accepted values: {', '.join(sorted(VALID_STATUSES))}"
            )

        existing = self._store.get_task(task_id)
        if existing is None:
            raise TaskNotFoundError(f"Task '{task_id}' not found.")

        now = datetime.now(timezone.utc).isoformat()
        updates: dict[str, Any] = {"status": status, "updated_at": now}

        if status in TERMINAL_STATUSES:
            updates["completed_at"] = now
        else:
            updates["completed_at"] = None

        updated = self._store.update_task(task_id, updates)
        return {"task": updated.to_dict()}
