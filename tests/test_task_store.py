"""Unit tests for TaskStore persistence layer."""
import os
import tempfile
import pytest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from meeting_mcp.models import MeetingRecord, MeetingSummary, Task, TaskFilter
from meeting_mcp.exceptions import TaskNotFoundError


def _make_summary():
    return MeetingSummary(topics=["topic1"], decisions=["decision1"], task_count=1, word_count=50)


def _make_meeting(meeting_id="m1"):
    return MeetingRecord(
        meeting_id=meeting_id,
        title="Test Meeting",
        participants=["Alice", "Bob"],
        date="2026-04-23",
        source_format="text",
        transcript="Alice will send the report. Bob needs to update the dashboard.",
        summary=_make_summary(),
        task_ids=["t1"],
        ingested_at=datetime.now(timezone.utc).isoformat(),
    )


def _make_task(task_id="t1", assignee="Alice", status="open", meeting_id="m1"):
    now = datetime.now(timezone.utc).isoformat()
    return Task(
        task_id=task_id,
        description="Send the report",
        assignee=assignee,
        due_date="2026-04-25",
        status=status,
        source_meeting_id=meeting_id,
        confidence_score=0.9,
        created_at=now,
        updated_at=now,
        completed_at=None,
        assignee_note=None,
    )


@pytest.fixture
def store(tmp_path):
    """Create a TaskStore backed by a temp directory."""
    from meeting_mcp import task_store as ts_module
    original_data_dir = ts_module.DATA_DIR
    original_meetings = ts_module.MEETINGS_FILE
    original_tasks = ts_module.TASKS_FILE

    ts_module.DATA_DIR = tmp_path
    ts_module.MEETINGS_FILE = tmp_path / "meetings.json"
    ts_module.TASKS_FILE = tmp_path / "tasks.json"

    from meeting_mcp.task_store import TaskStore
    store = TaskStore()

    yield store

    ts_module.DATA_DIR = original_data_dir
    ts_module.MEETINGS_FILE = original_meetings
    ts_module.TASKS_FILE = original_tasks


class TestMeetingOperations:
    def test_save_and_get_meeting(self, store):
        meeting = _make_meeting()
        store.save_meeting(meeting)
        retrieved = store.get_meeting("m1")
        assert retrieved is not None
        assert retrieved.meeting_id == "m1"
        assert retrieved.title == "Test Meeting"
        assert retrieved.participants == ["Alice", "Bob"]

    def test_get_nonexistent_meeting_returns_none(self, store):
        assert store.get_meeting("nonexistent") is None

    def test_list_meetings(self, store):
        store.save_meeting(_make_meeting("m1"))
        store.save_meeting(_make_meeting("m2"))
        meetings = store.list_meetings()
        assert len(meetings) == 2

    def test_meeting_round_trip_preserves_transcript(self, store):
        meeting = _make_meeting()
        store.save_meeting(meeting)
        retrieved = store.get_meeting("m1")
        assert retrieved.transcript == meeting.transcript
        assert retrieved.date == meeting.date


class TestTaskOperations:
    def test_save_and_get_task(self, store):
        task = _make_task()
        store.save_task(task)
        retrieved = store.get_task("t1")
        assert retrieved is not None
        assert retrieved.task_id == "t1"
        assert retrieved.assignee == "Alice"

    def test_get_nonexistent_task_returns_none(self, store):
        assert store.get_task("nonexistent") is None

    def test_list_tasks_no_filter(self, store):
        store.save_task(_make_task("t1", "Alice"))
        store.save_task(_make_task("t2", "Bob"))
        tasks = store.list_tasks()
        assert len(tasks) == 2

    def test_list_tasks_filter_by_assignee(self, store):
        store.save_task(_make_task("t1", "Alice"))
        store.save_task(_make_task("t2", "Bob"))
        tasks = store.list_tasks(TaskFilter(assignee="Alice"))
        assert len(tasks) == 1
        assert tasks[0].assignee == "Alice"

    def test_list_tasks_filter_by_status(self, store):
        store.save_task(_make_task("t1", status="open"))
        store.save_task(_make_task("t2", status="completed"))
        tasks = store.list_tasks(TaskFilter(status="open"))
        assert len(tasks) == 1
        assert tasks[0].status == "open"

    def test_list_tasks_filter_by_meeting_id(self, store):
        store.save_task(_make_task("t1", meeting_id="m1"))
        store.save_task(_make_task("t2", meeting_id="m2"))
        tasks = store.list_tasks(TaskFilter(meeting_id="m1"))
        assert len(tasks) == 1

    def test_update_task(self, store):
        store.save_task(_make_task())
        updated = store.update_task("t1", {"status": "completed"})
        assert updated.status == "completed"

    def test_update_nonexistent_task_raises(self, store):
        with pytest.raises(TaskNotFoundError):
            store.update_task("nonexistent", {"status": "completed"})


class TestPersistence:
    def test_data_survives_reload(self, tmp_path):
        from meeting_mcp import task_store as ts_module
        ts_module.DATA_DIR = tmp_path
        ts_module.MEETINGS_FILE = tmp_path / "meetings.json"
        ts_module.TASKS_FILE = tmp_path / "tasks.json"

        from meeting_mcp.task_store import TaskStore
        store1 = TaskStore()
        store1.save_meeting(_make_meeting())
        store1.save_task(_make_task())

        store2 = TaskStore()
        assert store2.get_meeting("m1") is not None
        assert store2.get_task("t1") is not None

    def test_corrupted_file_starts_empty(self, tmp_path):
        from meeting_mcp import task_store as ts_module
        ts_module.DATA_DIR = tmp_path
        ts_module.MEETINGS_FILE = tmp_path / "meetings.json"
        ts_module.TASKS_FILE = tmp_path / "tasks.json"

        (tmp_path / "meetings.json").write_text("{ corrupted json !!!")

        from meeting_mcp.task_store import TaskStore
        store = TaskStore()
        assert store.list_meetings() == []
