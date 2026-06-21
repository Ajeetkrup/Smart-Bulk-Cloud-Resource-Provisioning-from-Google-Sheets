# API Documentation — Cloud Resource Provisioning

**Base URL:** `http://localhost:8000`  
**Interactive Docs (Swagger UI):** `http://localhost:8000/docs`  
**OpenAPI Schema:** `http://localhost:8000/openapi.json`

---

## Table of Contents

1. [Design & Architecture](#1-design--architecture)
   - [High-Level Overview](#high-level-overview)
   - [LangGraph Stateful Pipeline](#langgraph-stateful-pipeline)
   - [Session State Machine](#session-state-machine)
   - [Header Mapping Strategy](#header-mapping-strategy)
   - [Data Flow Sequence](#data-flow-sequence)
2. [Common Conventions](#2-common-conventions)
   - [Request & Response Format](#request--response-format)
   - [Error Format](#error-format)
   - [HTTP Status Codes](#http-status-codes)
3. [Endpoints](#3-endpoints)
   - [Health Check](#31-health-check)
   - [Precheck](#32-precheck)
   - [Sessions — Create](#33-sessions--create)
   - [Sessions — Get Status](#34-sessions--get-status)
   - [Sessions — Delete](#35-sessions--delete)
   - [Clarifications — Get](#36-clarifications--get)
   - [Clarifications — Submit](#37-clarifications--submit)
   - [Preview](#38-preview)
   - [Confirm](#39-confirm)
4. [Data Schemas](#4-data-schemas)
5. [End-to-End Example Walkthrough](#5-end-to-end-example-walkthrough)

---

## 1. Design & Architecture

### High-Level Overview

The backend is a **FastAPI** application that drives a **LangGraph** agentic pipeline. Each provisioning workflow is modeled as a stateful graph that is persisted in **Redis**, enabling the HTTP server to be completely stateless — any request to resume a session simply reloads the graph state from Redis by `session_id`.

```
┌─────────────────────────────────────────────────────────────────┐
│  React Frontend                                                  │
│  (Vite + Axios)                                                  │
│                                                                  │
│  [SheetInput] → [HeaderMapping] → [Clarifications]              │
│              → [Preview] → [ConfirmResult]                      │
└─────────────────────────┬───────────────────────────────────────┘
                          │  REST (JSON over HTTP)
          ┌───────────────▼───────────────┐
          │       FastAPI  (port 8000)     │
          │                               │
          │  POST /precheck               │  ← stateless, no LLM
          │  POST /sessions               │  ← starts pipeline
          │  GET  /sessions/:id           │  ← polls status
          │  GET  /sessions/:id/clarifications  ← fetch open questions
          │  POST /sessions/:id/clarifications  ← submit answers
          │  GET  /sessions/:id/preview   │  ← get validated rows
          │  POST /sessions/:id/confirm   │  ← finalize output
          └───────────────┬───────────────┘
                          │  LangGraph checkpointer
          ┌───────────────▼───────────────┐
          │     Redis Stack (port 6379)    │
          │  (stores full graph state per  │
          │   session_id / thread_id)      │
          └───────────────────────────────┘
                          │
          ┌───────────────▼───────────────┐
          │  Groq API (external)          │
          │  Model: qwen/qwen3-32b        │
          │  - Header mapping             │
          │  - Ambiguity question gen     │
          └───────────────────────────────┘
```

---

### LangGraph Stateful Pipeline

The provisioning workflow is compiled as a **LangGraph `StateGraph`** with Redis-backed checkpointing. Each node is an async Python function that reads from and writes to a shared `ProvisioningState` TypedDict.

```
START
  │
  ▼
┌─────────────────────┐
│    fetch_sheet      │  Fetches the Google Sheet as CSV over HTTPS.
│                     │  Strips whitespace, returns list[dict[str,str]].
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│    map_headers      │  Phase 1: alias lookup (instant, deterministic).
│                     │  Phase 2: Groq LLM for unresolved columns
│                     │  (JSON mode, 0-temp, returns confidence scores).
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ validate_and_detect │  Remaps all rows via header_mapping.
│                     │  Coerces types (count→int, tags→dict).
│                     │  Detects:
│                     │   • Low-confidence header mappings
│                     │   • Non-native columns mapped to 'tags'
│                     │   • Hard validation errors per row
│                     │   • Duplicate resource names
└──────────┬──────────┘
           │
           ├─── (ambiguities found?) ─── YES ──►
           │                                    │
           ▼                         ┌──────────▼──────────┐
  (no ambiguities)                   │ await_clarification  │  ◄── INTERRUPT
           │                         │  (LangGraph pause)   │
           │                         └──────────┬──────────┘
           │                                    │ (user submits resolutions)
           │                         ┌──────────▼──────────┐
           │                         │  apply_resolutions  │  Updates header_mapping
           │                         │                     │  and re-remaps all rows.
           │                         └──────────┬──────────┘
           │                                    │
           │◄───────────────────────────────────┘
           │            (loops back to validate_and_detect)
           ▼
┌─────────────────────┐
│    build_preview    │  Splits validated_rows into:
│                     │   • resources[] (valid, no errors)
│                     │   • errors[]    (rows with field errors)
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│    await_confirm    │  ◄── INTERRUPT (waits for user to confirm preview)
└──────────┬──────────┘
           │ (user confirms)
           ▼
┌─────────────────────┐
│   finalize_output   │  Adds confirmed_at timestamp.
│                     │  Assembles final provisioning JSON.
└──────────┬──────────┘
           │
          END
```

**Key design points:**

- **`INTERRUPT`** nodes pause the graph mid-execution. The full state (all 15+ fields) is serialised into Redis. The HTTP response is returned immediately with the current status.
- When the user submits resolutions or a confirmation, the backend calls `graph.ainvoke(Command(resume=...))`, which reloads state from Redis and continues from the exact interrupt point.
- The `validate_and_detect → apply_resolutions → validate_and_detect` loop continues until all ambiguities are resolved (i.e., `ambiguities` is empty), at which point the graph proceeds to `build_preview`.

---

### Session State Machine

A session transitions through exactly these statuses in order:

```
  [POST /sessions]
        │
        ▼
  ┌───────────┐
  │ processing │   (graph running synchronously in the session create call)
  └─────┬─────┘
        │
        ├──── (ambiguities exist?) ─────► needs_clarification ◄──┐
        │                                        │                │
        │                              [POST .../clarifications]  │
        │                                        │                │
        │                               (still ambiguous?) ───────┘
        │
        ▼
  awaiting_confirm
        │
  [POST .../confirm]
        │
        ▼
   complete
```

| Status | HTTP trigger that produces it | Next action |
|---|---|---|
| `processing` | `POST /sessions` — graph still running | Poll `GET /sessions/{id}` |
| `needs_clarification` | `POST /sessions` or `POST .../clarifications` | `GET .../clarifications` then `POST .../clarifications` |
| `awaiting_confirm` | `POST .../clarifications` resolves all ambiguities | `GET .../preview` then `POST .../confirm` |
| `complete` | `POST .../confirm` | Download output JSON |

---

### Header Mapping Strategy

Column headers are resolved in two phases to minimise LLM calls and maximise accuracy:

**Phase 1 — Alias Lookup (O(1), no LLM)**

The backend maintains a static `HEADER_ALIASES` dictionary (50+ entries) that maps common synonyms directly to canonical fields. Examples:

| Raw Header | Canonical Field |
|---|---|
| `name`, `vm name`, `hostname` | `resource_name` |
| `type`, `service`, `kind` | `resource_type` |
| `location`, `geo`, `aws region` | `region` |
| `size`, `tier`, `sku`, `flavor` | `instance_type` |
| `quantity`, `qty`, `replicas` | `count` |
| `env`, `stage`, `deployment` | `environment` |
| `az`, `zone` | `availability_zone` |
| `labels`, `metadata`, `annotations` | `tags` |

**Phase 2 — LLM Inference (Groq, only for unresolved headers)**

For columns not in the alias table, a prompt is sent to the LLM including:
- The list of unresolved column names
- The first 5 rows of data as sample context
- The complete list of canonical fields with descriptions

The LLM responds with a confidence score (0.0–1.0) per column. Any column with confidence below `LLM_CONFIDENCE_THRESHOLD` (default `0.75`) is flagged as an **ambiguity** and the user is asked to confirm the mapping interactively.

**Special handling for `tags`:**

Any column mapped to `tags` that is **not** a native tag column (`tags`, `labels`, `metadata`, `annotations`) always requires user confirmation — even if the LLM is confident — because it changes the data shape. The user can confirm ("Yes") to include it as `{column_name: value}` in the tags dict, or reject ("No") to drop it.

---

### Data Flow Sequence

```
Client                            FastAPI                         Groq API      Redis
  │                                  │                               │             │
  │── POST /precheck ───────────────►│                               │             │
  │   (sheet_url)                    │── fetch CSV ─────────────────►│             │
  │                                  │◄─ rows ──────────────────────│             │
  │◄─ column_issues, duplicates ────│                               │             │
  │                                  │                               │             │
  │── POST /sessions ───────────────►│                               │             │
  │   (sheet_url)                    │── fetch CSV ─────────────────►│             │
  │                                  │◄─ rows ──────────────────────│             │
  │                                  │── map headers (alias) ────────│             │
  │                                  │── map headers (LLM) ─────────►│             │
  │                                  │◄─ mappings + confidence ─────│             │
  │                                  │── validate + detect ambiguities             │
  │                                  │── INTERRUPT ─────────────────────────────►│
  │                                  │   (state saved to Redis)      │             │
  │◄─ SessionResponse ──────────────│                               │             │
  │   (status: needs_clarification)  │                               │             │
  │                                  │                               │             │
  │── POST .../clarifications ──────►│                               │             │
  │   (resolutions: {...})           │◄─── load state ──────────────────────────│
  │                                  │── apply_resolutions           │             │
  │                                  │── re-validate                 │             │
  │                                  │── INTERRUPT ─────────────────────────────►│
  │◄─ status: awaiting_confirm ─────│                               │             │
  │                                  │                               │             │
  │── GET .../preview ──────────────►│◄─── load state ──────────────────────────│
  │◄─ PreviewResponse ──────────────│                               │             │
  │                                  │                               │             │
  │── POST .../confirm ─────────────►│◄─── load state ──────────────────────────│
  │                                  │── finalize_output             │             │
  │◄─ ConfirmResponse ──────────────│   (state saved: complete)     │            │
```

---

## 2. Common Conventions

### Request & Response Format

- All request and response bodies use **`application/json`**.
- All timestamps are **ISO 8601 UTC** (e.g. `2025-06-21T10:30:00.123456+00:00`).
- Row indices in `row_indices` are **0-based** (the first data row is index `0`). The precheck endpoint uses **1-based** row numbers for display.

### Error Format

All errors return a JSON body with a `detail` field:

```json
{
  "detail": "Human-readable error message."
}
```

For unhandled server errors, an additional `error` field with the raw exception message is included:

```json
{
  "detail": "An unexpected error occurred.",
  "error": "NoneType object has no attribute 'values'"
}
```

### HTTP Status Codes

| Code | Meaning | When returned |
|---|---|---|
| `200 OK` | Success | GET requests, POST requests that return data |
| `201 Created` | Resource created | `POST /sessions` |
| `204 No Content` | Success, no body | `DELETE /sessions/{id}` |
| `400 Bad Request` | Invalid input | Invalid Sheet URL, sheet not public |
| `404 Not Found` | Resource missing | Session ID not found or expired |
| `409 Conflict` | Wrong session state | Calling `/confirm` before preview is ready, etc. |
| `422 Unprocessable Entity` | Validation error | Empty sheet, malformed request body |
| `500 Internal Server Error` | Unexpected error | Unhandled exceptions |

---

## 3. Endpoints

---

### 3.1 Health Check

Check that the API and Redis are reachable.

```
GET /health
```

**No request body.**

#### Response `200 OK`

```json
{
  "status": "ok",
  "redis": "ok"
}
```

| Field | Type | Description |
|---|---|---|
| `status` | `string` | Always `"ok"` if the API is alive |
| `redis` | `string` | `"ok"` if Redis is reachable, `"unreachable"` otherwise |

#### Example — Redis unreachable

```json
{
  "status": "ok",
  "redis": "unreachable"
}
```

---

### 3.2 Precheck

Lightweight data quality scan. Fetches the sheet and returns missing value counts and duplicate row groups **without** starting the AI pipeline. Run this before `POST /sessions` so the user can review data quality issues upfront.

```
POST /precheck
Content-Type: application/json
```

#### Request Body

| Field | Type | Required | Description |
|---|---|---|---|
| `sheet_url` | `string` | ✅ | Any Google Sheets URL (edit, view, or export URL) |

```json
{
  "sheet_url": "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit"
}
```

#### Response `200 OK`

| Field | Type | Description |
|---|---|---|
| `total_rows` | `integer` | Total number of data rows (excluding header) |
| `columns` | `string[]` | Raw column headers as they appear in the sheet |
| `column_issues` | `object[]` | Columns that have at least one empty/missing cell |
| `column_issues[].column` | `string` | Raw column name |
| `column_issues[].missing_count` | `integer` | Number of rows with this column empty |
| `column_issues[].missing_rows` | `integer[]` | 1-based row numbers with missing values |
| `duplicate_groups` | `object[]` | Groups of rows that are exact duplicates of each other |
| `duplicate_groups[].row_indices` | `integer[]` | 1-based row numbers in each duplicate group |

```json
{
  "total_rows": 8,
  "columns": [
    "Resource Name",
    "Type",
    "Cloud Region",
    "VM Size",
    "Quantity",
    "env",
    "AZ",
    "project"
  ],
  "column_issues": [
    {
      "column": "AZ",
      "missing_count": 3,
      "missing_rows": [2, 5, 7]
    },
    {
      "column": "project",
      "missing_count": 1,
      "missing_rows": [6]
    }
  ],
  "duplicate_groups": [
    {
      "row_indices": [3, 8]
    }
  ]
}
```

#### Error Responses

| Status | Condition | `detail` |
|---|---|---|
| `400` | Invalid URL / sheet ID not parseable | `"Invalid Google Sheets URL — could not extract sheet ID."` |
| `400` | Sheet is private | `"Sheet is not publicly accessible. Set sharing to 'Anyone with the link can view'."` |
| `400` | HTTP error fetching sheet | `"Failed to fetch sheet (HTTP 403)."` |
| `422` | Sheet has no data rows | `"The sheet is empty — no data rows found."` |

---

### 3.3 Sessions — Create

Create a new provisioning session and start the LangGraph pipeline. This call **blocks until the graph reaches an interrupt point** (needs clarification or awaiting confirm) or completes.

```
POST /sessions
Content-Type: application/json
```

#### Request Body

| Field | Type | Required | Description |
|---|---|---|---|
| `sheet_url` | `string` | ✅ | Any Google Sheets URL |

```json
{
  "sheet_url": "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit"
}
```

#### Response `201 Created`

| Field | Type | Description |
|---|---|---|
| `session_id` | `string` | UUID v4. Use this in all subsequent calls. |
| `status` | `string` | One of `processing`, `needs_clarification`, `awaiting_confirm`, `complete` |
| `header_mapping` | `object \| null` | Maps each raw column header to a canonical field name (or `null` if unmapped) |
| `header_confidence` | `object \| null` | Maps each raw column header to a confidence score (0.0–1.0) |
| `ambiguities` | `Ambiguity[] \| null` | List of unresolved header or value ambiguities (see [Ambiguity Object](#ambiguity-object)) |

**Example — sheet with ambiguous columns (most common path):**

```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "status": "needs_clarification",
  "header_mapping": {
    "Resource Name": "resource_name",
    "Type": "resource_type",
    "Cloud Region": "region",
    "VM Size": "instance_type",
    "Quantity": "count",
    "env": "environment",
    "AZ": "availability_zone",
    "project": "tags"
  },
  "header_confidence": {
    "Resource Name": 1.0,
    "Type": 1.0,
    "Cloud Region": 1.0,
    "VM Size": 1.0,
    "Quantity": 1.0,
    "env": 1.0,
    "AZ": 1.0,
    "project": 0.0
  },
  "ambiguities": [
    {
      "ambiguity_id": "b7e2a1f3-9c4d-4e5b-8a6f-1234567890ab",
      "type": "header",
      "field": "tags",
      "row_indices": [-1],
      "current_value": "project",
      "question": "Should we include the column 'project' as a tag?",
      "options": ["Yes", "No"]
    }
  ]
}
```

**Example — sheet with clear, unambiguous headers (rare, clean data):**

```json
{
  "session_id": "d9e8f7a6-b5c4-4321-a0b9-fedcba987654",
  "status": "awaiting_confirm",
  "header_mapping": {
    "resource_name": "resource_name",
    "resource_type": "resource_type",
    "region": "region",
    "instance_type": "instance_type",
    "count": "count",
    "environment": "environment",
    "tags": "tags"
  },
  "header_confidence": {
    "resource_name": 1.0,
    "resource_type": 1.0,
    "region": 1.0,
    "instance_type": 1.0,
    "count": 1.0,
    "environment": 1.0,
    "tags": 1.0
  },
  "ambiguities": []
}
```

#### Error Responses

| Status | Condition |
|---|---|
| `400` | Invalid or inaccessible Google Sheet URL |
| `422` | Sheet is empty |
| `500` | LLM call failed or unexpected error |

---

### 3.4 Sessions — Get Status

Poll the current state of a session. Use this to check whether the graph has advanced since the session was created (e.g. after starting the pipeline in the background).

```
GET /sessions/{session_id}
```

#### Path Parameters

| Parameter | Type | Description |
|---|---|---|
| `session_id` | `string` | The UUID returned by `POST /sessions` |

#### Response `200 OK`

Same schema as `POST /sessions` response. See [3.3](#33-sessions--create).

#### Error Responses

| Status | Condition | `detail` |
|---|---|---|
| `404` | Session not found or expired | `"Session 'a3f1...' not found or expired."` |

---

### 3.5 Sessions — Delete

Invalidate a session. This overwrites the state in Redis, effectively making the session_id unusable. The Redis key will be garbage-collected at TTL expiry.

```
DELETE /sessions/{session_id}
```

#### Response `204 No Content`

No response body.

---

### 3.6 Clarifications — Get

Retrieve the current list of unresolved ambiguities for a session. Equivalent to reading `ambiguities` from `GET /sessions/{id}` but returns them directly.

```
GET /sessions/{session_id}/clarifications
```

#### Response `200 OK`

| Field | Type | Description |
|---|---|---|
| `session_id` | `string` | The session UUID |
| `ambiguities` | `Ambiguity[]` | Current list of unresolved ambiguities |

```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "ambiguities": [
    {
      "ambiguity_id": "b7e2a1f3-9c4d-4e5b-8a6f-1234567890ab",
      "type": "header",
      "field": "tags",
      "row_indices": [-1],
      "current_value": "project",
      "question": "Should we include the column 'project' as a tag?",
      "options": ["Yes", "No"]
    },
    {
      "ambiguity_id": "c8d3b2e4-1a2b-4c3d-9e8f-abcdef012345",
      "type": "header",
      "field": "environment",
      "row_indices": [-1],
      "current_value": "deployment_stage",
      "question": "The column 'deployment_stage' looks like it might represent the deployment environment. Should it be mapped to 'environment'?",
      "options": ["environment", "ignore"]
    }
  ]
}
```

---

### 3.7 Clarifications — Submit

Submit the user's answers to all outstanding ambiguities. This resumes the LangGraph pipeline. If new ambiguities are found after re-validation, the response will have `status: needs_clarification` again with a fresh ambiguities list.

```
POST /sessions/{session_id}/clarifications
Content-Type: application/json
```

#### Request Body

| Field | Type | Required | Description |
|---|---|---|---|
| `resolutions` | `object` | ✅ | Maps each `ambiguity_id` to the user's chosen `option` string |

```json
{
  "resolutions": {
    "b7e2a1f3-9c4d-4e5b-8a6f-1234567890ab": "Yes",
    "c8d3b2e4-1a2b-4c3d-9e8f-abcdef012345": "environment"
  }
}
```

**Resolution values for `type: "header"` ambiguities:**

| `current_value` (raw column) mapped to `tags` | Use `"Yes"` to include as tag, `"No"` to drop the column |
| Low-confidence mapping | Use one of the `options[]` strings. Use `"ignore"` to drop the column |

#### Response `200 OK`

| Field | Type | Description |
|---|---|---|
| `session_id` | `string` | The session UUID |
| `status` | `string` | `needs_clarification`, `awaiting_confirm`, or `complete` |
| `ambiguities` | `Ambiguity[]` | Remaining ambiguities (empty if `status` is not `needs_clarification`) |

**Example — all resolved, moving to preview:**

```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "status": "awaiting_confirm",
  "ambiguities": []
}
```

**Example — more ambiguities after re-validation:**

```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "status": "needs_clarification",
  "ambiguities": [
    {
      "ambiguity_id": "d9e4c3b2-5f6a-7b8c-9d0e-111213141516",
      "type": "header",
      "field": "unknown",
      "row_indices": [-1],
      "current_value": "cost_center",
      "question": "What should the column 'cost_center' be mapped to?",
      "options": ["tags", "ignore"]
    }
  ]
}
```

#### Error Responses

| Status | Condition | `detail` |
|---|---|---|
| `404` | Session not found | `"Session '...' not found or expired."` |
| `409` | Session is not in `needs_clarification` state | `"Session is not awaiting clarifications."` |

---

### 3.8 Preview

Retrieve the validated resource preview. Available only when `status == "awaiting_confirm"`. Shows which rows are valid (ready to provision) and which rows have errors.

```
GET /sessions/{session_id}/preview
```

#### Response `200 OK`

| Field | Type | Description |
|---|---|---|
| `session_id` | `string` | The session UUID |
| `total_rows` | `integer` | Total data rows processed |
| `valid_rows` | `integer` | Rows that passed all validation |
| `invalid_rows` | `integer` | Rows that failed validation |
| `resources` | `Resource[]` | Valid, fully mapped resources ready for provisioning |
| `errors` | `ErrorRow[]` | Rows with validation errors |

**`Resource` object:**

| Field | Type | Description |
|---|---|---|
| `id` | `string` | UUID v4 auto-assigned to this resource |
| `resource_name` | `string` | Resource identifier |
| `resource_type` | `string` | Kind of resource |
| `region` | `string` | Geographic region |
| `instance_type` | `string` | Size / tier / SKU |
| `count` | `integer` | Number of instances |
| `environment` | `string` | Deployment environment |
| `availability_zone` | `string \| null` | Sub-region zone (optional) |
| `tags` | `object` | Key-value metadata dict (may be `{}`) |

**`ErrorRow` object:**

| Field | Type | Description |
|---|---|---|
| `row_index` | `integer` | 0-based index of the failing row |
| `data` | `object` | The (partially mapped) row data |
| `errors` | `FieldError[]` | List of field-level errors |

**`FieldError` object:**

| Field | Type | Description |
|---|---|---|
| `field` | `string` | Canonical field name that failed |
| `message` | `string` | Human-readable error description |

```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "total_rows": 8,
  "valid_rows": 6,
  "invalid_rows": 2,
  "resources": [
    {
      "id": "f1e2d3c4-b5a6-7890-abcd-ef1234567890",
      "resource_name": "web-server-prod-01",
      "resource_type": "VM",
      "region": "us-east-1",
      "instance_type": "t3.medium",
      "count": 3,
      "environment": "prod",
      "availability_zone": "us-east-1a",
      "tags": {
        "project": "payments",
        "team": "backend"
      }
    },
    {
      "id": "a9b8c7d6-e5f4-3210-fedc-ba9876543210",
      "resource_name": "db-replica-staging",
      "resource_type": "RDS",
      "region": "eu-west-1",
      "instance_type": "db.t3.small",
      "count": 1,
      "environment": "staging",
      "availability_zone": null,
      "tags": {
        "project": "analytics"
      }
    }
  ],
  "errors": [
    {
      "row_index": 4,
      "data": {
        "resource_name": "bad@name!",
        "resource_type": "VM",
        "region": "us-west-2",
        "instance_type": "t2.micro",
        "count": -1,
        "environment": "dev"
      },
      "errors": [
        {
          "field": "resource_name",
          "message": "Must be alphanumeric with hyphens, underscores, or dots. Max 128 chars."
        },
        {
          "field": "count",
          "message": "Must be a positive integer, got '-1'."
        }
      ]
    },
    {
      "row_index": 7,
      "data": {
        "resource_name": "orphan-vm",
        "resource_type": "VM",
        "region": "",
        "instance_type": "",
        "count": 1,
        "environment": "prod"
      },
      "errors": [
        {
          "field": "region",
          "message": "This required field is missing."
        },
        {
          "field": "instance_type",
          "message": "This required field is missing."
        }
      ]
    }
  ]
}
```

#### Error Responses

| Status | Condition | `detail` |
|---|---|---|
| `404` | Session not found | `"Session '...' not found or expired."` |
| `409` | Clarifications not yet resolved | `"Preview is not available yet. Resolve all clarifications first."` |

---

### 3.9 Confirm

Finalise the provisioning session. Resumes the LangGraph graph from the `await_confirm` interrupt, runs `finalize_output`, and returns the complete provisioning manifest. Only valid resources (no errors) are included in the output.

```
POST /sessions/{session_id}/confirm
```

**No request body.**

#### Response `200 OK`

| Field | Type | Description |
|---|---|---|
| `session_id` | `string` | The session UUID |
| `confirmed_at` | `string` | ISO 8601 UTC timestamp of confirmation |
| `total` | `integer` | Total rows processed |
| `provisioned` | `integer` | Number of valid resources in the output |
| `skipped` | `integer` | Number of rows skipped due to validation errors |
| `resources` | `Resource[]` | Final list of resources to provision |
| `errors` | `ErrorRow[]` | Rows that were skipped, with their errors |

```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "confirmed_at": "2025-06-21T10:30:00.123456+00:00",
  "total": 8,
  "provisioned": 6,
  "skipped": 2,
  "resources": [
    {
      "id": "f1e2d3c4-b5a6-7890-abcd-ef1234567890",
      "resource_name": "web-server-prod-01",
      "resource_type": "VM",
      "region": "us-east-1",
      "instance_type": "t3.medium",
      "count": 3,
      "environment": "prod",
      "availability_zone": "us-east-1a",
      "tags": {
        "project": "payments",
        "team": "backend"
      }
    },
    {
      "id": "a9b8c7d6-e5f4-3210-fedc-ba9876543210",
      "resource_name": "db-replica-staging",
      "resource_type": "RDS",
      "region": "eu-west-1",
      "instance_type": "db.t3.small",
      "count": 1,
      "environment": "staging",
      "availability_zone": null,
      "tags": {
        "project": "analytics"
      }
    },
    {
      "id": "12345678-abcd-ef01-2345-6789abcdef01",
      "resource_name": "cache-prod-01",
      "resource_type": "ElastiCache",
      "region": "us-east-1",
      "instance_type": "cache.t3.micro",
      "count": 2,
      "environment": "prod",
      "availability_zone": null,
      "tags": {}
    }
  ],
  "errors": [
    {
      "row_index": 4,
      "data": {
        "resource_name": "bad@name!",
        "resource_type": "VM",
        "region": "us-west-2",
        "instance_type": "t2.micro",
        "count": -1,
        "environment": "dev"
      },
      "errors": [
        {
          "field": "resource_name",
          "message": "Must be alphanumeric with hyphens, underscores, or dots. Max 128 chars."
        },
        {
          "field": "count",
          "message": "Must be a positive integer, got '-1'."
        }
      ]
    }
  ]
}
```

#### Error Responses

| Status | Condition | `detail` |
|---|---|---|
| `404` | Session not found | `"Session '...' not found or expired."` |
| `409` | Session not in `awaiting_confirm` state | `"Session is not awaiting confirmation."` |

---

## 4. Data Schemas

### Ambiguity Object

Represents a single unresolved question that requires user input before the pipeline can continue.

| Field | Type | Description |
|---|---|---|
| `ambiguity_id` | `string` | UUID v4. Use this as the key in `resolutions` when submitting answers. |
| `type` | `string` | Always `"header"` in the current implementation |
| `field` | `string` | The canonical field this ambiguity concerns (e.g. `"tags"`, `"environment"`) |
| `row_indices` | `integer[]` | Rows affected. `-1` means the ambiguity is at the header level (all rows) |
| `current_value` | `string \| null` | The raw column name that triggered this ambiguity |
| `question` | `string` | Human-readable clarification question generated by the LLM |
| `options` | `string[]` | The set of valid answer strings. One of these must be used as the resolution value. |

**Example — tag inclusion question (Yes/No type):**

```json
{
  "ambiguity_id": "b7e2a1f3-9c4d-4e5b-8a6f-1234567890ab",
  "type": "header",
  "field": "tags",
  "row_indices": [-1],
  "current_value": "project",
  "question": "Should we include the column 'project' as a tag?",
  "options": ["Yes", "No"]
}
```

**Example — low-confidence mapping question:**

```json
{
  "ambiguity_id": "c8d3b2e4-1a2b-4c3d-9e8f-abcdef012345",
  "type": "header",
  "field": "environment",
  "row_indices": [-1],
  "current_value": "deployment_stage",
  "question": "The column 'deployment_stage' might represent the deployment environment (dev/staging/prod). Should it be mapped to 'environment'?",
  "options": ["environment", "ignore"]
}
```

### Validation Rules

The validator applies these rules to every row after header mapping:

| Field | Rule |
|---|---|
| `resource_name` | Required. Max 128 chars. Must match `^[a-zA-Z0-9\-_.]+$` (alphanumeric, hyphens, underscores, dots only). |
| `resource_type` | Required. Max 64 chars. |
| `region` | Required. Max 64 chars. |
| `instance_type` | Required. Max 64 chars. |
| `count` | Required. Must be a positive integer (`>= 1`). |
| `environment` | Required. Max 64 chars. |
| `availability_zone` | Optional. Max 64 chars if present. |
| `tags` | Optional. Parsed from `key=value,key=value` strings, or from non-native tag columns. |
| `resource_name` uniqueness | Duplicate `resource_name` values across rows produce an additional error on the second occurrence. |

### Tags Parsing

Tags can enter the system in two ways:

1. **Native tag columns** (`tags`, `labels`, `metadata`, `annotations`): The cell value is expected to be a comma-separated `key=value` string.
   - Input: `"env=prod,team=backend"`
   - Output: `{"env": "prod", "team": "backend"}`

2. **Non-native columns mapped to `tags`** (user-confirmed): The column name itself becomes the tag key, and the cell value becomes the tag value.
   - Column name: `project`, Cell value: `payments`
   - Output: `{"project": "payments"}`

Both forms are merged into a single `tags` dict.

---

## 5. End-to-End Example Walkthrough

This section shows the complete sequence of HTTP calls for a typical provisioning session.

**Scenario:** A Google Sheet has 8 resource rows. Most columns are recognisable, but there is a `project` column (mapped to `tags` by the LLM) and a `deployment_stage` column (low-confidence mapping to `environment`). Two rows have validation errors.

---

### Step 1 — Pre-scan the sheet

```http
POST /precheck
{
  "sheet_url": "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit"
}
```

**Response:**
```json
{
  "total_rows": 8,
  "columns": ["Resource Name", "VM Size", "Cloud Region", "Type", "Quantity", "deployment_stage", "AZ", "project"],
  "column_issues": [
    { "column": "AZ", "missing_count": 2, "missing_rows": [3, 7] }
  ],
  "duplicate_groups": []
}
```

> `AZ` is optional, so the user decides to proceed.

---

### Step 2 — Start the pipeline

```http
POST /sessions
{
  "sheet_url": "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit"
}
```

**Response `201`:**
```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "status": "needs_clarification",
  "header_mapping": {
    "Resource Name": "resource_name",
    "VM Size": "instance_type",
    "Cloud Region": "region",
    "Type": "resource_type",
    "Quantity": "count",
    "deployment_stage": "environment",
    "AZ": "availability_zone",
    "project": "tags"
  },
  "header_confidence": {
    "Resource Name": 1.0,
    "VM Size": 1.0,
    "Cloud Region": 1.0,
    "Type": 1.0,
    "Quantity": 1.0,
    "deployment_stage": 0.72,
    "AZ": 1.0,
    "project": 0.0
  },
  "ambiguities": [
    {
      "ambiguity_id": "b7e2a1f3-9c4d-4e5b-8a6f-1234567890ab",
      "type": "header",
      "field": "tags",
      "row_indices": [-1],
      "current_value": "project",
      "question": "Should we include the column 'project' as a tag?",
      "options": ["Yes", "No"]
    },
    {
      "ambiguity_id": "c8d3b2e4-1a2b-4c3d-9e8f-abcdef012345",
      "type": "header",
      "field": "environment",
      "row_indices": [-1],
      "current_value": "deployment_stage",
      "question": "The column 'deployment_stage' likely maps to the deployment environment (dev/staging/prod). Should it be mapped to 'environment'?",
      "options": ["environment", "ignore"]
    }
  ]
}
```

---

### Step 3 — Submit clarifications

```http
POST /sessions/a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678/clarifications
{
  "resolutions": {
    "b7e2a1f3-9c4d-4e5b-8a6f-1234567890ab": "Yes",
    "c8d3b2e4-1a2b-4c3d-9e8f-abcdef012345": "environment"
  }
}
```

**Response `200`:**
```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "status": "awaiting_confirm",
  "ambiguities": []
}
```

---

### Step 4 — Fetch the preview

```http
GET /sessions/a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678/preview
```

**Response `200`:**
```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "total_rows": 8,
  "valid_rows": 6,
  "invalid_rows": 2,
  "resources": [
    {
      "id": "f1e2d3c4-b5a6-7890-abcd-ef1234567890",
      "resource_name": "web-server-prod-01",
      "resource_type": "VM",
      "region": "us-east-1",
      "instance_type": "t3.medium",
      "count": 3,
      "environment": "prod",
      "availability_zone": "us-east-1a",
      "tags": { "project": "payments" }
    }
  ],
  "errors": [
    {
      "row_index": 4,
      "data": { "resource_name": "bad@name!", "resource_type": "VM", "region": "us-west-2", "instance_type": "t2.micro", "count": -1, "environment": "dev" },
      "errors": [
        { "field": "resource_name", "message": "Must be alphanumeric with hyphens, underscores, or dots. Max 128 chars." },
        { "field": "count", "message": "Must be a positive integer, got '-1'." }
      ]
    }
  ]
}
```

---

### Step 5 — Confirm and get final output

```http
POST /sessions/a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678/confirm
```

**Response `200`:**
```json
{
  "session_id": "a3f1c2d4-58e9-4b7a-9012-ab3cd4ef5678",
  "confirmed_at": "2025-06-21T10:30:00.123456+00:00",
  "total": 8,
  "provisioned": 6,
  "skipped": 2,
  "resources": [ /* 6 valid resource objects */ ],
  "errors": [ /* 2 error rows */ ]
}
```

> The final output JSON is exactly what gets downloaded by the user from the UI.

---

*This document is generated from the source code. For the live interactive API explorer, visit `http://localhost:8000/docs` when the backend is running.*
