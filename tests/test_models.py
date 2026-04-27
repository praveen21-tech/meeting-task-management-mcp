"""Unit tests for data models serialization."""
from datetime import datetime, timezone
from meeting_mcp.models import MeetingRecord, MeetingSummary, Task, TaskFilter, TaskExtraction


def _now():
    return datetime.now(timezone.utc).isoformat()


class TestMeetingSummary:
    def test_round_trip(self):
        s = MeetingSummary(topics=["t1", "t2"], decisions=["d1"], task_count=3, word_count=100)
        assert MeetingSummary.from_dict(s.to_dict()) == s

    def test_to_dict_keys(self):
        s = MeetingSummary(topics=[], decisions=[], task_count=0, word_count=0)
        d = s.to_dict()
        assert set(d.keys()) == {"topics", "decisions", "task_count", "word_count"}


class TestTask:
    def _make(self, **kwargs):
        defaults = dict(
            task_id="t1", description="Do something", assignee="Alice",
            due_date="2026-04-25", status="open", source_meeting_id="m1",
            confidence_score=0.9, created_at=_now(), updated_at=_now(),
            completed_at=None, assignee_note=None,
        )
        defaults.update(kwargs)
        return Task(**defaults)

    def test_round_trip(self):
        t = self._make()
        assert Task.from_dict(t.to_dict()) == t

    def test_optional_fields_none(self):
        t = self._make(due_date=None, completed_at=None, assignee_note=None)
        d = t.to_dict()
        assert d["due_date"] is None
        assert d["completed_at"] is None

    def test_confidence_score_preserved(self):
        t = self._make(confidence_score=0.75)
        assert Task.from_dict(t.to_dict()).confidence_score == 0.75


class TestTaskFilter:
    def test_default_all_none(self):
        f = TaskFilter()
        assert f.assignee is None
        assert f.status is None
        assert f.meeting_id is None

    def test_round_trip(self):
        f = TaskFilter(assignee="Alice", status="open", meeting_id="m1")
        assert TaskFilter.from_dict(f.to_dict()) == f


class TestTaskExtraction:
    def test_round_trip(self):
        e = TaskExtraction(
            description="Send report",
            assignee="Alice",
            due_date_raw="by Friday",
            confidence_score=0.85,
        )
        assert TaskExtraction.from_dict(e.to_dict()) == e

    def test_none_fields(self):
        e = TaskExtraction(description="Do it", assignee=None, due_date_raw=None, confidence_score=0.5)
        d = e.to_dict()
        assert d["assignee"] is None
        assert d["due_date_raw"] is None
