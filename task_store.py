from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from meeting_mcp.exceptions import TaskNotFoundError
from meeting_mcp.models import MeetingRecord, Task, TaskFilter

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent / "data"
MEETINGS_FILE = DATA_DIR / "meetings.json"
TASKS_FILE = DATA_DIR / "tasks.json"


def _load_json(path: Path, key: str) -> dict[str, Any]:
    """Load JSON file, returning empty dict on missing or corrupted file."""
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get(key, {})
    except (json.JSONDecodeError, OSError, KeyError) as e:
        logger.warning("Could not load %s (%s). Starting with empty store.", path, e)
        return {}


def _save_json(path: Path, key: str, data: dict[str, Any]) -> None:
    """Atomically write data to JSON file using write-then-rename."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({key: data}, indent=2, ensure_ascii=False)
    fd, tmp_path = tempfile.mkstemp(dir=DATA_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


class TaskStore:
    def __init__(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._meetings: dict[str, dict] = _load_json(MEETINGS_FILE, "meetings")
        self._tasks: dict[str, dict] = _load_json(TASKS_FILE, "tasks")

    # ── Meeting operations ──────────────────────────────────────────────────

    def save_meeting(self, record: MeetingRecord) -> None:
        self._meetings[record.meeting_id] = record.to_dict()
        _save_json(MEETINGS_FILE, "meetings", self._meetings)

    def get_meeting(self, meeting_id: str) -> MeetingRecord | None:
        data = self._meetings.get(meeting_id)
        return MeetingRecord.from_dict(data) if data else None

    def list_meetings(self) -> list[MeetingRecord]:
        return [MeetingRecord.from_dict(d) for d in self._meetings.values()]

    # ── Task operations ─────────────────────────────────────────────────────

    def save_task(self, task: Task) -> None:
        self._tasks[task.task_id] = task.to_dict()
        _save_json(TASKS_FILE, "tasks", self._tasks)

    def get_task(self, task_id: str) -> Task | None:
        data = self._tasks.get(task_id)
        return Task.from_dict(data) if data else None

    def list_tasks(self, filters: TaskFilter | None = None) -> list[Task]:
        tasks = [Task.from_dict(d) for d in self._tasks.values()]
        if filters is None:
            return tasks
        if filters.assignee is not None:
            tasks = [t for t in tasks if t.assignee == filters.assignee]
        if filters.status is not None:
            tasks = [t for t in tasks if t.status == filters.status]
        if filters.meeting_id is not None:
            tasks = [t for t in tasks if t.source_meeting_id == filters.meeting_id]
        return tasks

    def update_task(self, task_id: str, updates: dict[str, Any]) -> Task:
        data = self._tasks.get(task_id)
        if data is None:
            raise TaskNotFoundError(f"Task '{task_id}' not found.")
        data.update(updates)
        self._tasks[task_id] = data
        _save_json(TASKS_FILE, "tasks", self._tasks)
        return Task.from_dict(data)
