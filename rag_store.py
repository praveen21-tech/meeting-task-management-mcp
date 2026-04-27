from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings

CHROMA_DIR = str(Path(__file__).parent / "chroma_db")


@dataclass
class SearchResult:
    id: str
    type: str          # "meeting" or "task"
    text: str
    metadata: dict[str, Any]
    distance: float


class RAGStore:
    def __init__(self, persist_directory: str = CHROMA_DIR) -> None:
        self._client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(anonymized_telemetry=False),
        )
        self._meetings_col = self._client.get_or_create_collection(
            name="meeting_summaries",
            metadata={"hnsw:space": "cosine"},
        )
        self._tasks_col = self._client.get_or_create_collection(
            name="task_descriptions",
            metadata={"hnsw:space": "cosine"},
        )

    # ── Ingestion ────────────────────────────────────────────────────────────

    def add_meeting(self, meeting_id: str, summary_text: str, metadata: dict[str, Any]) -> None:
        """Upsert a meeting summary embedding."""
        self._meetings_col.upsert(
            ids=[meeting_id],
            documents=[summary_text],
            metadatas=[{**metadata, "type": "meeting"}],
        )

    def add_tasks(self, tasks: list[dict[str, Any]]) -> None:
        """Upsert task description embeddings. Each dict must have task_id and description."""
        if not tasks:
            return
        ids = [t["task_id"] for t in tasks]
        documents = [t["description"] for t in tasks]
        metadatas = [{**{k: v for k, v in t.items() if k != "description"}, "type": "task"} for t in tasks]
        self._tasks_col.upsert(ids=ids, documents=documents, metadatas=metadatas)

    # ── Search ───────────────────────────────────────────────────────────────

    def search(
        self,
        query: str,
        n_results: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Semantic search across both meetings and tasks, returning up to n_results."""
        results: list[SearchResult] = []

        half = max(1, n_results // 2)

        # Search meetings
        where = {k: v for k, v in (filters or {}).items()} if filters else None
        try:
            m_res = self._meetings_col.query(
                query_texts=[query],
                n_results=min(half, self._meetings_col.count() or 1),
                where=where if where else None,
                include=["documents", "metadatas", "distances"],
            )
            for doc, meta, dist in zip(
                m_res["documents"][0],
                m_res["metadatas"][0],
                m_res["distances"][0],
            ):
                results.append(SearchResult(
                    id=meta.get("meeting_id", ""),
                    type="meeting",
                    text=doc,
                    metadata=meta,
                    distance=dist,
                ))
        except Exception:
            pass

        # Search tasks
        task_where = {k: v for k, v in (filters or {}).items() if k == "assignee"} if filters else None
        try:
            t_res = self._tasks_col.query(
                query_texts=[query],
                n_results=min(half, self._tasks_col.count() or 1),
                where=task_where if task_where else None,
                include=["documents", "metadatas", "distances"],
            )
            for doc, meta, dist in zip(
                t_res["documents"][0],
                t_res["metadatas"][0],
                t_res["distances"][0],
            ):
                results.append(SearchResult(
                    id=meta.get("task_id", ""),
                    type="task",
                    text=doc,
                    metadata=meta,
                    distance=dist,
                ))
        except Exception:
            pass

        # Sort by distance (lower = more similar) and cap at n_results
        results.sort(key=lambda r: r.distance)
        return results[:n_results]
