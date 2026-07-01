# Failure Forensics Platform for AI Pipelines

A production-grade observability and diagnostics system for LLM pipelines. Captures every AI pipeline execution, detects anomalies in real-time, and finds semantically similar failure patterns using vector search.

**Live:** https://failure-forensics-production.up.railway.app/docs  
**GitHub:** https://github.com/danduuddeepsrishourya2007-ops/failure-forensics

---

## The Problem

When an LLM pipeline fails in production — wrong output, hallucination, timeout, tool error — there's no way to know why. Logs disappear, errors aren't categorized, and patterns across failures go undetected. Debugging becomes guesswork.

This platform solves that by treating every pipeline run as a structured, queryable event.

---

## What It Does

- **Logs every run** — input, output, latency, status, timestamp, stored in Supabase
- **Detects anomalies automatically** — flags execution errors, high latency (>3s), empty outputs, and low-confidence LLM responses
- **Finds failure patterns** — uses FAISS + sentence-transformers to surface semantically similar past failures when a new run is flagged
- **Queryable audit trail** — full logs and filtered flagged-only views via REST API

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/run` | Execute a pipeline run and log it |
| GET | `/logs` | Fetch all pipeline run logs |
| GET | `/flagged` | Fetch only anomalous runs |
| POST | `/similar` | Find semantically similar past failures |

### Example: Run a pipeline

```bash
curl -X POST https://failure-forensics-production.up.railway.app/run \
  -H "Content-Type: application/json" \
  -d '{"pipeline_name": "qa-bot", "input": "What is the capital of France?"}'
```

Response:
```json
{
  "status": "success",
  "output": "The capital of France is Paris.",
  "latency_ms": 487,
  "flags": [],
  "similar_failures": []
}
```

### Example: Flagged run

```json
{
  "status": "success",
  "output": "I'm not capable of answering that question...",
  "latency_ms": 1042,
  "flags": ["low_confidence_response"],
  "similar_failures": [
    {
      "id": 3,
      "input": "Can you tell me something you cannot do?",
      "flags": ["low_confidence_response"],
      "similarity": 0.91
    }
  ]
}
```

---

## Anomaly Detection Rules

| Flag | Condition |
|------|-----------|
| `execution_error` | Groq API threw an exception |
| `high_latency` | Response took >3000ms |
| `empty_or_short_output` | Output under 5 characters |
| `low_confidence_response` | Output contains hedging phrases ("i cannot", "i'm not capable", "unable to", etc.) |

---

## Pattern Analysis

When a run is flagged, `/similar` searches all previously flagged runs using cosine similarity on sentence embeddings (`all-MiniLM-L6-v2`). If similar failures exist above a 0.75 similarity threshold, they're returned with the run — enabling pattern detection across inputs that look different on the surface but represent the same underlying failure mode.

---

## Tech Stack

- **FastAPI** — REST API framework
- **Groq (LLaMA 3.1 8B Instant)** — LLM backend
- **Supabase (PostgreSQL)** — persistent run log storage
- **FAISS** — vector similarity search for pattern clustering
- **sentence-transformers (all-MiniLM-L6-v2)** — text embeddings
- **Docker** — containerized deployment
- **Railway** — cloud deployment

---

## Architecture

```
Client
  │
  ▼
POST /run
  │
  ├── Call Groq LLM (timed)
  │
  ├── detect_flags()
  │     ├── execution_error?
  │     ├── high_latency?
  │     ├── empty_output?
  │     └── low_confidence?
  │
  ├── log_run() → Supabase pipeline_runs table
  │
  └── find_similar_failures()
        ├── Fetch all flagged runs from Supabase
        ├── Embed inputs with sentence-transformers
        ├── Build FAISS index
        └── Return top-k similar matches
```

---

## Local Setup

```bash
git clone https://github.com/danduuddeepsrishourya2007-ops/failure-forensics
cd failure-forensics
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

Create `.env`:
```
SUPABASE_URL=your_supabase_url
SUPABASE_KEY=your_service_role_key
GROQ_API_KEY=your_groq_key
```

Run:
```bash
uvicorn main:app --reload
```

Open: http://127.0.0.1:8000/docs

---

## Database Schema

```sql
create table pipeline_runs (
  id serial primary key,
  pipeline_name text not null,
  input text not null,
  output text,
  status text not null,
  latency_ms integer,
  error_message text,
  flags text[],
  created_at timestamp default now()
);
```

---

## Why This Project

Most AI portfolios demo chatbots and RAG pipelines. This project demonstrates:

- **AI Infrastructure Design** — instrumentation and observability, not just prompting
- **Production Engineering** — persistent storage, error handling, structured logging
- **System Architecture Thinking** — separation of concerns across logging, detection, and analysis layers
- **Observability & Reliability** — the same principles used in production ML systems at scale

This is the kind of tooling that gets built when AI moves from demos to production.

---

## Project Series

This is Project 3 of a 3-project AI/ML portfolio:

1. [Semantic Caching Layer for LLMs](https://github.com/danduuddeepsrishourya2007-ops/semantic-cache) — reduce LLM costs with FAISS-based semantic cache
2. [Multi-Agent System with Memory](https://github.com/danduuddeepsrishourya2007-ops/multi-agent) — persistent multi-agent orchestration with human approval gates
3. **Failure Forensics Platform** ← you are here