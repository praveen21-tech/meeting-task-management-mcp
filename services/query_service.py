from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from meeting_mcp.rag_store import RAGStore
from meeting_mcp.task_store import TaskStore


_PERSON_PATTERNS = [
    re.compile(r"(?:assigned to|tasks? (?:for|by)|from)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", re.I),
]

_DATE_RANGE_PATTERNS = {
    "last week": lambda now: (now - timedelta(days=7), now),
    "this week": lambda now: (now - timedelta(days=now.weekday()), now),
    "last month": lambda now: (now.replace(day=1) - timedelta(days=1), now),
    "today": lambda now: (now.replace(hour=0, minute=0, second=0), now),
    "yesterday": lambda now: (
        (now - timedelta(days=1)).replace(hour=0, minute=0, second=0),
        (now - timedelta(days=1)).replace(hour=23, minute=59, second=59),
    ),
}


def _extract_person(query: str) -> str | None:
    for pattern in _PERSON_PATTERNS:
        m = pattern.search(query)
        if m:
            return m.group(1).strip()
    return None


def _extract_date_range(query: str) -> tuple[datetime, datetime] | None:
    q_lower = query.lower()
    now = datetime.now(timezone.utc)
    for phrase, fn in _DATE_RANGE_PATTERNS.items():
        if phrase in q_lower:
            return fn(now)
    return None


class QueryService:
    def __init__(self, rag_store: RAGStore, task_store: TaskStore) -> None:
        self._rag = rag_store
        self._store = task_store

    def query(self, query: str, limit: int = 10) -> dict[str, Any]:
        limit = max(1, min(50, limit))

        person = _extract_person(query)
        date_range = _extract_date_range(query)

        rag_filters: dict[str, Any] = {}
        if person:
            rag_filters["assignee"] = person

        results = self._rag.search(query, n_results=limit, filters=rag_filters or None)

        # Post-filter meetings by date range if detected
        if date_range:
            start, end = date_range
            filtered = []
            for r in results:
                if r.type == "task":
                    filtered.append(r)
                    continue
                meeting_date_str = r.metadata.get("date", "")
                try:
                    meeting_date = datetime.fromisoformat(meeting_date_str).replace(tzinfo=timezone.utc)
                    if start <= meeting_date <= end:
                        filtered.append(r)
                except ValueError:
                    filtered.append(r)
            results = filtered

        if not results:
            return {"results": [], "message": "No matches found for your query."}

        return {
            "results": [
                {
                    "id": r.id,
                    "type": r.type,
                    "text": r.text,
                    "metadata": r.metadata,
                    "relevance_score": round(1 - r.distance, 4),
                }
                for r in results[:limit]
            ],
            "total": len(results[:limit]),
        }
