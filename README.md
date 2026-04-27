# Context-Aware Meeting Task Management (MCP Server)

A production-ready **MCP (Model Context Protocol)** server that transforms meeting transcripts and audio recordings into structured, queryable knowledge — powered by **Groq** (Whisper + LLaMA 3) and **ChromaDB**.

---

## Key Concepts Implemented

| Concept | Implementation |
|---|---|
| **MCP** | FastMCP server exposing 8 tools over stdio transport |
| **RAG** | ChromaDB vector store for semantic search over meetings and tasks |
| **Agentic Framework** | Service layer orchestrates LLM calls, storage, and retrieval autonomously |
| **Multi-Agent** | Separate ContextEngine, Transcriber, RAGStore, and TaskStore agents coordinate via MeetingIngestionService |
| **Guardrails** | Input validation, prompt injection detection, status constraints, length limits |
| **Observability** | Structured JSON event logging, trace spans with latency, usage counters |

---

## Project Structure

```
meeting_mcp/
├── server.py                          # MCP entry point — 8 tools over stdio
├── models.py                          # Dataclasses: MeetingRecord, Task, etc.
├── exceptions.py                      # Custom error types
├── guardrails.py                      # Input validation & safety checks
├── observability.py                   # Structured logging, tracing, metrics
├── context_engine.py                  # Groq LLaMA 3 — task extraction & summarization
├── transcriber.py                     # Groq Whisper — audio → text
├── rag_store.py                       # ChromaDB semantic search (2 collections)
├── task_store.py                      # JSON persistence (atomic writes)
├── recorder.py                        # Live audio capture from mic/speakers
├── services/
│   ├── meeting_ingestion_service.py   # Orchestrates full ingestion pipeline
│   ├── query_service.py               # NL query + date/person filtering
│   ├── task_service.py                # Task CRUD + status validation
│   └── summary_service.py            # Summary retrieval
├── tests/
│   ├── test_guardrails.py             # Guardrail unit tests
│   ├── test_task_store.py             # Persistence unit tests
│   ├── test_models.py                 # Model serialization tests
│   └── test_services.py              # Service layer tests
├── data/                              # meetings.json, tasks.json (auto-created)
│   └── logs/events.jsonl              # Structured event log
├── chroma_db/                         # ChromaDB persistent store (auto-created)
├── requirements.txt
└── .env.example
```

---

## Setup

### Prerequisites
- Python 3.10+ (3.13 recommended)
- A [Groq API key](https://console.groq.com)

### Installation

```bash
# Create virtual environment
python -m venv meeting_mcp\.venv

# Activate (Windows PowerShell)
meeting_mcp\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r meeting_mcp/requirements.txt
```

### Environment

```bash
# Set your Groq API key
$env:GROQ_API_KEY="gsk_your_key_here"
```

---

## Running the Server

### With Claude Desktop (recommended)

1. Open Claude Desktop → Settings → Developer → Edit Config
2. Paste:

```json
{
  "mcpServers": {
    "meeting-task-manager": {
      "command": "C:\\path\\to\\meeting_mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\meeting_mcp\\server.py"],
      "env": {
        "GROQ_API_KEY": "gsk_your_key_here",
        "PYTHONPATH": "C:\\path\\to\\working"
      }
    }
  }
}
```

3. Restart Claude Desktop — the server appears as **running** in Developer settings.

### Standalone

```bash
$env:GROQ_API_KEY="gsk_your_key_here"
python meeting_mcp/server.py
```

---

## Available MCP Tools

| Tool | Description |
|---|---|
| `ingest_meeting` | Ingest transcript or audio file, extract tasks and summary |
| `query_meetings` | Natural language search over meetings and tasks |
| `get_tasks` | List tasks with filters (assignee, status, meeting_id) |
| `update_task_status` | Update task status (open/in_progress/completed/cancelled) |
| `get_meeting_summary` | Retrieve stored summary for a meeting |
| `get_system_metrics` | View observability metrics and usage counters |
| `start_live_recording` | Start capturing mic/speaker audio from a live meeting |
| `stop_live_recording` | Stop recording and auto-ingest transcript |

---

## Usage Examples

**Ingest a meeting transcript:**
> "Ingest this meeting: Alice will send the report by Friday. Bob needs to update the dashboard. Title: Weekly Sync, Date: 2026-04-23, Participants: Alice, Bob"

**Query past meetings:**
> "Show me all tasks assigned to Alice"
> "What meetings happened last week?"

**Update task status:**
> "Mark Alice's task as completed"

**Live recording:**
> "Start recording, session id: standup-today, title: Daily Standup, date: 2026-04-23"
> *(join your Google Meet / Zoom call)*
> "Stop recording standup-today"

---

## Architecture

```
MCP Client (Claude Desktop)
        │ stdio JSON-RPC
        ▼
   server.py (FastMCP)
   ├── guardrails.py      ← validates all inputs
   ├── observability.py   ← traces every tool call
        │
        ▼
   Service Layer
   ├── MeetingIngestionService
   ├── QueryService
   ├── TaskService
   └── SummaryService
        │
        ▼
   Infrastructure
   ├── ContextEngine  → Groq LLaMA 3 (task extraction, summarization)
   ├── Transcriber    → Groq Whisper (audio → text)
   ├── RAGStore       → ChromaDB (semantic search)
   └── TaskStore      → JSON files (persistence)
```

---

## Running Tests

```bash
cd meeting_mcp
python -m pytest tests/ -v
```

---

## Guardrails

All inputs are validated before reaching the LLM:
- Transcript length (10–100,000 words)
- Date format (YYYY-MM-DD)
- Status values (open/in_progress/completed/cancelled)
- Query length (max 1,000 chars)
- Result limit (1–50)
- Prompt injection detection

---

## Observability

Structured events are logged to `data/logs/events.jsonl`:

```json
{"timestamp": "2026-04-23T17:00:00Z", "event": "trace.end", "operation": "ingest_meeting", "duration_ms": 1823, "meeting_id": "abc-123", "task_count": 3}
```

View live metrics in Claude:
> "Show me the system metrics"
