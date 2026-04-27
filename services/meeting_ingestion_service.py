from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from meeting_mcp.context_engine import ContextEngine
from meeting_mcp.models import MeetingRecord, Task
from meeting_mcp.rag_store import RAGStore
from meeting_mcp.task_store import TaskStore
from meeting_mcp.transcriber import Transcriber


class MeetingIngestionService:
    def __init__(
        self,
        task_store: TaskStore,
        rag_store: RAGStore,
        context_engine: ContextEngine,
        transcriber: Transcriber,
    ) -> None:
        self._store = task_store
        self._rag = rag_store
        self._engine = context_engine
        self._transcriber = transcriber

    def ingest(
        self,
        transcript: str | None,
        audio_path: str | None,
        title: str,
        participants: list[str],
        date: str,
    ) -> dict[str, Any]:
        # 1. Resolve transcript
        if audio_path:
            transcript = self._transcriber.transcribe(audio_path)
            source_format = audio_path.rsplit(".", 1)[-1].lower()
        else:
            source_format = "text"

        if not transcript or not transcript.strip():
            raise ValueError("Transcript is empty.")
        if len(transcript.split()) < 10:
            raise ValueError("Transcript is too short to process (minimum 10 words).")

        now = datetime.now(timezone.utc).isoformat()
        meeting_id = str(uuid.uuid4())

        # 2. Extract participants if not provided
        if not participants:
            participants = self._engine.extract_participants(transcript)

        # 3. Extract tasks
        extractions = self._engine.extract_tasks(transcript, participants)

        # 4. Parse due dates and build Task objects
        tasks: list[Task] = []
        for ext in extractions:
            due_date = None
            if ext.due_date_raw:
                due_date = self._engine.parse_due_date(ext.due_date_raw, date)

            assignee = ext.assignee or "unassigned"
            assignee_note = None if ext.assignee else "Could not determine assignee from context."

            task = Task(
                task_id=str(uuid.uuid4()),
                description=ext.description,
                assignee=assignee,
                due_date=due_date,
                status="open",
                source_meeting_id=meeting_id,
                confidence_score=ext.confidence_score,
                created_at=now,
                updated_at=now,
                completed_at=None,
                assignee_note=assignee_note,
            )
            tasks.append(task)

        # 5. Generate summary
        summary = self._engine.generate_summary(transcript)
        summary.task_count = len(tasks)

        # 6. Persist meeting record
        record = MeetingRecord(
            meeting_id=meeting_id,
            title=title,
            participants=participants,
            date=date,
            source_format=source_format,
            transcript=transcript,
            summary=summary,
            task_ids=[t.task_id for t in tasks],
            ingested_at=now,
        )
        self._store.save_meeting(record)

        # 7. Persist tasks
        for task in tasks:
            self._store.save_task(task)

        # 8. Index in RAG
        summary_text = (
            f"Meeting: {title}\n"
            f"Topics: {', '.join(summary.topics)}\n"
            f"Decisions: {', '.join(summary.decisions)}"
        )
        self._rag.add_meeting(
            meeting_id=meeting_id,
            summary_text=summary_text,
            metadata={"meeting_id": meeting_id, "title": title, "date": date},
        )
        if tasks:
            self._rag.add_tasks([
                {
                    "task_id": t.task_id,
                    "description": t.description,
                    "assignee": t.assignee,
                    "meeting_id": meeting_id,
                }
                for t in tasks
            ])

        return {
            "meeting_id": meeting_id,
            "task_count": len(tasks),
            "summary": summary.to_dict(),
            "tasks": [t.to_dict() for t in tasks],
        }
