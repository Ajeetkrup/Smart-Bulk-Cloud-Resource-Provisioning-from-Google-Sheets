# Google Sheets Bulk Cloud Resource Provisioning

An AI-powered web application that lets you bulk-provision cloud resources by uploading a Google Sheets URL. It uses an LLM-driven pipeline to intelligently map arbitrary column headers to a canonical schema, detect and resolve data ambiguities interactively, validate all rows, and produce a structured provisioning output — all through a guided multi-step UI.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Setup & Running](#setup--running)
  - [Option 1: Docker Compose (Recommended)](#option-1-docker-compose-recommended)
  - [Option 2: Local Development](#option-2-local-development)
- [Environment Variables](#environment-variables)
- [How It Works](#how-it-works)
  - [Step-by-Step Workflow](#step-by-step-workflow)
  - [LangGraph Pipeline](#langgraph-pipeline)
- [API Reference](#api-reference)
- [Google Sheet Format](#google-sheet-format)
- [Configuration](#configuration)

---

## Overview

This tool solves a common DevOps / cloud engineering problem: operations teams maintain resource provisioning data in Google Sheets with non-standard, inconsistent column names. Instead of requiring a rigid schema, this app:

1. **Fetches** any publicly accessible Google Sheet.
2. **Pre-checks** the data for missing values and duplicate rows before processing.
3. **Maps** raw column headers to canonical fields using a combination of a fast alias lookup and an LLM (Groq) fallback.
4. **Detects ambiguities** — low-confidence header mappings, non-native tag columns — and asks the user to resolve them via an interactive UI.
5. **Validates** all rows against required fields and business rules.
6. **Previews** the final provisioning plan, separating valid resources from error rows.
7. **Confirms** and **outputs** a structured JSON provisioning result.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                       Browser (React)                    │
│  SheetInput → HeaderMapping → Clarifications →           │
│  Preview → ConfirmResult                                 │
└────────────────────────┬────────────────────────────────┘
                         │ HTTP (Axios)
                         ▼
┌─────────────────────────────────────────────────────────┐
│                  FastAPI Backend (Python)                │
│                                                         │
│  /precheck ──► Lightweight data quality check           │
│  /sessions ──► LangGraph agentic pipeline               │
│  /clarify  ──► Resume graph with user resolutions       │
│  /preview  ──► Return validated resource preview        │
│  /confirm  ──► Finalize and output provisioning JSON    │
│                                                         │
│  LangGraph Workflow:                                    │
│  fetch_sheet → map_headers → validate_and_detect        │
│      ↓ (ambiguities?)                                   │
│  await_clarification → apply_resolutions                │
│      ↓ (loop until clean)                               │
│  build_preview → await_confirm → finalize_output        │
└────────────────────────┬────────────────────────────────┘
                         │ Checkpoint persistence
                         ▼
┌─────────────────────────────────────────────────────────┐
│              Redis Stack (LangGraph checkpointer)        │
└─────────────────────────────────────────────────────────┘
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 18, Vite, Vanilla CSS, Axios |
| **Backend** | FastAPI, Python 3.12, Uvicorn |
| **AI / Orchestration** | LangGraph, LangChain-Groq |
| **LLM** | Groq API (`qwen/qwen3-32b` by default) |
| **State Persistence** | Redis Stack (`langgraph-checkpoint-redis`) |
| **Containerization** | Docker, Docker Compose |

---

## Project Structure

```
.
├── docker-compose.yml          # Orchestrates frontend, backend, and Redis
├── .env                        # Your local environment variables (git-ignored)
├── .env.example                # Template for environment variables
│
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py             # FastAPI app entry point, lifespan, middleware
│       ├── config.py           # Pydantic settings (loaded from .env)
│       ├── models/
│       │   ├── resource.py     # Canonical schema, REQUIRED_FIELDS, HEADER_ALIASES
│       │   └── api.py          # Request/Response Pydantic models
│       ├── graph/
│       │   ├── state.py        # LangGraph ProvisioningState TypedDict
│       │   ├── nodes.py        # All LangGraph node functions
│       │   └── builder.py      # Graph construction and compilation
│       ├── routers/
│       │   ├── sessions.py     # POST/GET /sessions — start and poll pipeline
│       │   ├── precheck.py     # POST /precheck — data quality pre-scan
│       │   ├── clarify.py      # POST /sessions/{id}/clarify — submit resolutions
│       │   ├── preview.py      # GET /sessions/{id}/preview — get preview data
│       │   └── confirm.py      # POST /sessions/{id}/confirm — finalize output
│       ├── services/
│       │   ├── sheets.py       # Google Sheets CSV fetch logic
│       │   └── validator.py    # Row coercion and field validation
│       └── utils/
│           └── exceptions.py   # Custom exception handlers
│
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── main.jsx
        ├── App.jsx             # Root component, step state machine, polling
        ├── index.css           # Global styles
        ├── api/
        │   └── client.js       # Axios instance (base URL config)
        └── components/
            ├── SheetInput.jsx      # Step 0: URL input + precheck display
            ├── HeaderMapping.jsx   # Step 1: Show LLM-mapped headers
            ├── Clarifications.jsx  # Step 2: Interactive ambiguity resolution
            ├── Preview.jsx         # Step 3: Resource preview table
            ├── ConfirmResult.jsx   # Step 4: Final output + download
            └── StepIndicator.jsx   # Progress bar component
```

---

## Prerequisites

- **Docker Desktop** (for the Docker Compose path) — [Install Docker](https://www.docker.com/products/docker-desktop/)
- **OR**, for local development:
  - Python 3.12+
  - Node.js 18+ and npm
  - A running Redis Stack instance (e.g., via Docker)
- A **Groq API key** — [Get one free at console.groq.com](https://console.groq.com)

---

## Setup & Running

### Option 1: Docker Compose (Recommended)

This is the easiest way to run the full stack — frontend, backend, and Redis — with a single command.

**1. Clone the repository**

```bash
git clone <repo-url>
cd "Google Sheets Resource Handling"
```

**2. Create your `.env` file**

```bash
cp .env.example .env
```

Open `.env` and fill in your Groq API key:

```env
GROQ_API_KEY=your_groq_api_key_here
```

The other variables (`REDIS_URL`, `CORS_ORIGINS`) are automatically injected by Docker Compose — you do **not** need to set them manually.

**3. Start the stack**

```bash
docker compose up --build
```

**4. Open the app**

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| Health Check | http://localhost:8000/health |

To stop all services:
```bash
docker compose down
```

To also remove persisted Redis data:
```bash
docker compose down -v
```

---

### Option 2: Local Development

Use this if you want hot-reload for both the frontend and backend.

#### Backend

**1. Start Redis Stack**

If you don't have Redis Stack running locally, spin it up with Docker:

```bash
docker run -d --name redis-stack -p 6379:6379 redis/redis-stack-server:latest
```

**2. Set up a Python virtual environment**

```bash
cd backend
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\Activate.ps1

# macOS / Linux
source venv/bin/activate
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Create the backend `.env` file**

```bash
cp .env.example .env
```

Edit `backend/.env`:

```env
GROQ_API_KEY=your_groq_api_key_here
REDIS_URL=redis://localhost:6379/0
CORS_ORIGINS=http://localhost:5173
```

> **Note:** Vite's default dev port is `5173`, not `3000`. Make sure `CORS_ORIGINS` matches.

**5. Run the backend**

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### Frontend

**1. Install dependencies**

```bash
cd frontend
npm install
```

**2. Run the dev server**

```bash
npm run dev
```

The frontend will be available at **http://localhost:5173**.

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `GROQ_API_KEY` | ✅ Yes | — | Your Groq API key for LLM inference |
| `REDIS_URL` | ✅ Yes | `redis://localhost:6379/0` | Redis connection URL (auto-set by Docker Compose) |
| `CORS_ORIGINS` | No | `http://localhost:3000` | Comma-separated list of allowed CORS origins |
| `LLM_MODEL` | No | `qwen/qwen3-32b` | Groq model name to use |
| `LLM_CONFIDENCE_THRESHOLD` | No | `0.75` | Minimum confidence score before flagging a header mapping as ambiguous |
| `SESSION_TTL_SECONDS` | No | `7200` (2 hours) | How long session state is retained in Redis |
| `LOG_LEVEL` | No | `INFO` | Python logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

---

## How It Works

### Step-by-Step Workflow

| Step | UI Component | What Happens |
|---|---|---|
| **0 — Ingest** | `SheetInput` | User pastes a Google Sheet URL. A precheck runs immediately to surface missing values and duplicate rows before the AI pipeline starts. |
| **1 — Header Mapping** | `HeaderMapping` | The backend fetches the sheet, maps each column header to a canonical field (using alias lookup first, then Groq LLM), and returns a confidence-annotated mapping. |
| **2 — Clarifications** | `Clarifications` | Any low-confidence mappings or custom tag columns are presented as interactive questions. The user resolves them; the graph loops and re-validates until there are no more ambiguities. |
| **3 — Preview** | `Preview` | A table of valid resources and error rows is shown. Errors display the specific validation failures per row. |
| **4 — Confirm** | `ConfirmResult` | User confirms the provisioning plan. The final JSON output is produced and can be downloaded. |

### LangGraph Pipeline

The backend uses a **LangGraph stateful graph** compiled with a **Redis checkpointer**, enabling persistent, resumable sessions across HTTP requests:

```
START
  │
  ▼
fetch_sheet          ← Fetches Google Sheets CSV via the export URL
  │
  ▼
map_headers          ← Alias lookup → LLM fallback for unresolved headers
  │
  ▼
validate_and_detect  ← Coerce + validate rows; detect header ambiguities
  │
  ├── (has ambiguities?) ──► await_clarification  ← INTERRUPT: waits for user
  │                                │
  │                                ▼
  │                          apply_resolutions ─────────────────┐
  │                                                              │
  │◄─────────────────────────────────────────────────────────────┘
  │                                                 (re-validate loop)
  ▼
build_preview        ← Splits rows into valid resources and error rows
  │
  ▼
await_confirm        ← INTERRUPT: waits for user to confirm
  │
  ▼
finalize_output      ← Produces the final provisioning JSON
  │
  ▼
END
```

The `INTERRUPT` mechanism from LangGraph pauses the graph mid-execution and saves the full state to Redis. When the user submits their response (clarifications or confirmation), the graph resumes from exactly where it left off.

---

## API Reference

### Health

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Returns API and Redis connectivity status |

### Precheck

| Method | Path | Description |
|---|---|---|
| `POST` | `/precheck` | Fetches a sheet and returns per-column missing value counts and duplicate row groups. No LLM involved. |

**Request body:**
```json
{ "sheet_url": "https://docs.google.com/spreadsheets/d/..." }
```

### Sessions

| Method | Path | Description |
|---|---|---|
| `POST` | `/sessions` | Creates a new session and starts the LangGraph pipeline |
| `GET` | `/sessions/{session_id}` | Polls current session status, header mapping, and ambiguities |
| `DELETE` | `/sessions/{session_id}` | Invalidates a session |

**Session statuses:**

| Status | Meaning |
|---|---|
| `processing` | Graph is still running |
| `needs_clarification` | Graph is interrupted; ambiguities require user input |
| `awaiting_confirm` | Graph is interrupted; preview is ready for user confirmation |
| `complete` | Pipeline finished; final output is available |

### Clarifications

| Method | Path | Description |
|---|---|---|
| `POST` | `/sessions/{session_id}/clarify` | Submits user resolutions to resume the graph |

**Request body:**
```json
{
  "resolutions": {
    "<ambiguity_id>": "<selected_option>"
  }
}
```

### Preview

| Method | Path | Description |
|---|---|---|
| `GET` | `/sessions/{session_id}/preview` | Returns the validated resource preview |

### Confirm

| Method | Path | Description |
|---|---|---|
| `POST` | `/sessions/{session_id}/confirm` | Finalizes the provisioning and returns the output JSON |

---

## Google Sheet Format

The sheet must be **publicly accessible** (anyone with the link can view). Both `https://docs.google.com/spreadsheets/d/.../edit` and `https://docs.google.com/spreadsheets/d/.../export?format=csv` URLs are supported — the backend normalises the URL to CSV export automatically.

**Canonical fields** (the schema this app maps to):

| Field | Required | Description |
|---|---|---|
| `resource_name` | ✅ | Name / identifier of the resource |
| `resource_type` | ✅ | Kind of resource (VM, bucket, database, etc.) |
| `region` | ✅ | Geographic region (e.g. `us-east-1`, `us-central1`) |
| `instance_type` | ✅ | Size / tier / SKU (e.g. `t3.medium`, `n1-standard-2`) |
| `count` | ✅ | Number of instances to provision (must be a positive integer) |
| `environment` | ✅ | Deployment environment (e.g. `dev`, `staging`, `prod`) |
| `availability_zone` | ❌ | Sub-region zone (optional) |
| `tags` | ❌ | Key-value metadata labels. Can be a native `key=value,key=value` string, or any column mapped to tags will use the column name as the key. |

The LLM understands many common aliases for each field — see [`resource.py`](./backend/app/models/resource.py) for the full alias table.

---

## Configuration

### Changing the LLM Model

Set `LLM_MODEL` in your `.env` to any model available on Groq:

```env
LLM_MODEL=llama-3.3-70b-versatile
```

### Adjusting Confidence Threshold

Headers with a mapping confidence below `LLM_CONFIDENCE_THRESHOLD` are flagged as ambiguous and presented to the user. Lower the value to be more permissive; raise it to flag more headers for review:

```env
LLM_CONFIDENCE_THRESHOLD=0.85
```

### Session Expiry

Sessions are persisted in Redis. The TTL controls how long an idle session is kept before Redis evicts it:

```env
SESSION_TTL_SECONDS=3600   # 1 hour
```
