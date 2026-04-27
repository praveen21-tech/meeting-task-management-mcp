"""Integration-style tests for service layer using mocks."""
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

from meeting_mcp.models import MeetingSummary, TaskExtraction
from meeting_mcp.exceptions import TaskNotFoundError, InvalidStatusError
from meeting_mcp.services.task_service import TaskService, VALID_STATUSES
from meeting_mcp.services.summary_service import SummaryService


class TestTaskService:
    def _make_store(self):
        store = MagicMock()
        return store

    def test_get_tasks_returns_list(self):
        store = self._make_store()
        store.list_tasks.return_value = []
        svc = TaskService(store)
        result = svc.get_tasks()
        assert result["tasks"] == []
        assert result["total"] == 0

    def test_update_valid_status(self):
        store = self._make_store()
        now = datetime.now(timezone.utc).isoformat()
        mock_task = MagicMock()
        mock_task.to_dict.return_value = {"task_id": "t1", "status": "completed"}
        store.get_task.return_value = MagicMock(status="open", updated_at=now)
        store.update_task.return_value = mock_task

        svc = TaskService(store)
        result = svc.update_task_status("t1", "completed")
        assert result["task"]["status"] == "completed"

    def test_update_invalid_status_raises(self):
        store = self._make_store()
        svc = TaskService(store)
        with pytest.raises(InvalidStatusError):
            svc.update_task_status("t1", "invalid_status")

    def test_update_nonexistent_task_raises(self):
        store = self._make_store()
        store.get_task.return_value = None
        svc = TaskService(store)
        with pytest.raises(TaskNotFoundError):
            svc.update_task_status("nonexistent", "completed")

    def test_completed_sets_completed_at(self):
        store = self._make_store()
        now = datetime.now(timezone.utc).isoformat()
        store.get_task.return_value = MagicMock(status="open", updated_at=now)
        mock_task = MagicMock()
        mock_task.to_dict.return_value = {"status": "completed", "completed_at": now}
        store.update_task.return_value = mock_task

        svc = TaskService(store)
        svc.update_task_status("t1", "completed")

        call_args = store.update_task.call_args[0][1]
        assert call_args["completed_at"] is not None

    def test_open_status_clears_completed_at(self):
        store = self._make_store()
        now = datetime.now(timezone.utc).isoformat()
        store.get_task.return_value = MagicMock(status="completed", updated_at=now)
        mock_task = MagicMock()
        mock_task.to_dict.return_value = {"status": "open", "completed_at": None}
        store.update_task.return_value = mock_task

        svc = TaskService(store)
        svc.update_task_status("t1", "open")

        call_args = store.update_task.call_args[0][1]
        assert call_args["completed_at"] is None

    def test_all_valid_statuses_accepted(self):
        for status in VALID_STATUSES:
            store = self._make_store()
            now = datetime.now(timezone.utc).isoformat()
            store.get_task.return_value = MagicMock(status="open", updated_at=now)
            mock_task = MagicMock()
            mock_task.to_dict.return_value = {"status": status}
            store.update_task.return_value = mock_task
            svc = TaskService(store)
            result = svc.update_task_status("t1", status)
            assert "task" in result


class TestSummaryService:
    def test_get_existing_summary(self):
        store = MagicMock()
        summary = MeetingSummary(topics=["t1"], decisions=["d1"], task_count=2, word_count=100)
        meeting = MagicMock()
        meeting.meeting_id = "m1"
        meeting.title = "Test"
        meeting.date = "2026-04-23"
        meeting.participants = ["Alice"]
        meeting.summary = summary
        meeting.task_ids = ["t1", "t2"]
        store.get_meeting.return_value = meeting

        svc = SummaryService(store)
        result = svc.get_summary("m1")
        assert result["meeting_id"] == "m1"
        assert result["summary"]["task_count"] == 2

    def test_get_nonexistent_raises(self):
        store = MagicMock()
        store.get_meeting.return_value = None
        svc = SummaryService(store)
        with pytest.raises(TaskNotFoundError):
            svc.get_summary("nonexistent")
