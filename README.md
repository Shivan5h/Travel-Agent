# Travel Concierge (Initial Stage v1)

A clean, production-minded **Travel Concierge** agent built with **Google Agent Development Kit (ADK)** for Python and free-tier Gemini models (`gemini-3.8-flash` / `gemini-4-hydrogen`).

## Project Structure

```text
travel/
├── .env.example
├── .gitignore
├── pyproject.toml
├── README.md
└── src/
    └── travel_concierge/
        ├── __init__.py
        ├── agent.py              # Single LlmAgent ("travel_concierge") + ADK root_agent
        ├── api.py                # FastAPI server (/health, /, /chat)
        ├── config.py             # Pydantic Settings (env-driven, no hardcoded secrets)
        ├── logging_config.py     # Structured JSON/text logging with request/session/user IDs
        ├── main.py               # Async Runner + CLI entry point
        ├── prompts.py            # System instructions & travel-only guardrails
        ├── query_rewriter.py     # Deterministic short-query rewriter (if-condition)
        ├── static/
        │   └── index.html        # Minimal chat + push-to-talk UI served by FastAPI
        ├── storage/
        │   ├── __init__.py       # Storage backend factory
        │   ├── base.py           # DocumentStore Protocol
        │   └── local.py          # Local filesystem / built-in fallback store (v1)
        ├── tools/
        │   ├── __init__.py       # FunctionTool registrations
        │   ├── budget.py         # estimate_budget
        │   ├── documents.py      # search_documents (grounded local RAG)
        │   ├── itinerary.py      # create_itinerary
        │   └── research.py       # research_destination
        └── voice/
            ├── __init__.py       # STT factory
            ├── base.py           # SpeechToText Protocol
            └── whisper_stt.py    # faster-whisper local STT wrapper
        └── workflows/
            ├── __init__.py       # Workflow exports
            ├── schemas.py        # Pydantic StructuredTripPlan schemas
            └── trip_pipeline.py  # Parallel Fan-Out + Evaluator-Optimizer
```

## Quick Start

### 1. Install dependencies

Using `uv` (recommended):

```bash
uv venv
uv pip install -e ".[voice]"
```

*(Omit `[voice]` if you don't need local `faster-whisper` STT.)*

Or with `pip`:

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e .
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and set your Gemini API key:

```bash
cp .env.example .env
```

Edit `.env`:
- `GOOGLE_API_KEY`: Your Gemini API key from Google AI Studio.
- `GEMINI_MODEL`: Defaults to `gemini-3.8-flash` (or set `gemini-4-hydrogen`).
- `LOG_FORMAT`: `json` (default, CloudWatch-ready) or `text` (easier to read locally).

### 3. Run the agent

**FastAPI Web UI (recommended):**

```bash
travel-concierge-web
# or:
uvicorn travel_concierge.api:app --reload
```

Then open `http://127.0.0.1:8000` in your browser.

**Interactive CLI:**

```bash
travel-concierge
# or:
python -m travel_concierge.main
```

**Single prompt:**

```bash
python -m travel_concierge.main --user-id "alice" --prompt "Plan a 4-day midrange trip to Kyoto in October"
```

**Optional ADK Web UI:**

```bash
adk web src
```

*(Optionally add `.md` or `.txt` travel guides into `./data/travel_docs/` for `search_documents` to index automatically.)*

### 4. Deploy to Vercel

FastAPI runs natively on Vercel via [api/index.py](api/index.py) and [vercel.json](vercel.json):

1. Push the repo to GitHub and import it into Vercel (or run `vercel` CLI).
2. Add Environment Variables in Vercel Project Settings:
   - `GOOGLE_API_KEY`
   - `TAVILY_API_KEY`
   - `GEMINI_MODEL=gemini-3.5-flash-lite`
3. Vercel uses `requirements.txt` (without `faster-whisper` to stay under the 250 MB serverless limit). On Vercel, the **Talk** button automatically uses the browser's Web Speech API for English & Hindi voice input, and `/tmp/travel_docs` is used for temporary RAG storage.

---

## Agentic AI Patterns & Workflows in This Repo

This project combines **deterministic workflows** with a **constrained single `LlmAgent`**:

| Pattern | Where in Repo | Purpose |
| :--- | :--- | :--- |
| **Single-Agent Tool Use (ReAct)** | `src/travel_concierge/agent.py`, `tools/` | `LlmAgent` dynamically invokes `research_destination`, `create_itinerary`, `estimate_budget`, `search_documents`, and `search_web_travel` (Tavily). |
| **Deterministic Query Rewriting** | `src/travel_concierge/query_rewriter.py` | Explicit `if`-condition expands underspecified short queries (`< 4` words or `< 20` chars) with zero extra LLM latency. |
| **Agentic RAG + Persistent Memory** | `src/travel_concierge/storage/`, `tools/documents.py` | Indexes uploaded files & past trip summaries (`LocalDocumentStore` or `MongoDocumentStore`) for cross-session retrieval. |
| **Memory Compression (Summarization)** | `api.py` (`POST /session/summary`) | Compresses active session turns into a structured **Trip Summary** saved to the RAG store. |
| **Multimodal & Voice Wrapper** | `attachments.py`, `voice/`, `static/index.html` | Keeps STT/TTS (English + Hindi) and file parsing (Photo/PDF/CSV/Excel/Video) outside the text-only `LlmAgent`. |
| **Parallel Fan-Out (Workflow)** | `workflows/trip_pipeline.py` | Runs destination research, itinerary skeleton, budget estimate, Tavily live advisories, and RAG search concurrently via `asyncio.gather`. |
| **Structured Output (Pydantic)** | `workflows/schemas.py`, `api.py` (`POST /plan/structured`) | Enforces a validated `StructuredTripPlan` JSON schema using Gemini `response_schema`. |
| **Evaluator–Optimizer** | `workflows/trip_pipeline.py` (`evaluate_trip_plan`) | Verifies day-count completeness and `max_budget_usd` constraints, running a targeted repair pass if checks fail. |

Test the structured workflow via Swagger UI (`http://127.0.0.1:8000/docs` → `POST /plan/structured`).

---

## Architecture & Future Evolution (v2+)

This v1 layout intentionally avoids premature infrastructure while keeping clean seams for production scaling:

1. **User Login & Profiles**
   - `user_id` already flows through `Runner`, `InMemorySessionService`, and `logging_config.py` (`user_id_var`).
   - When adding Cognito/OIDC behind an API gateway, validate the JWT at the HTTP layer, extract `sub` as `user_id`, and pass it into `run_turn(...)`.
   - Swap `create_session_service()` in `main.py` from `InMemorySessionService` to `DatabaseSessionService` (RDS/Postgres) or a DynamoDB-backed `BaseSessionService` to persist user history and preferences across restarts.

2. **Document Storage on S3**
   - `tools/documents.py` depends only on the `DocumentStore` protocol (`storage/base.py`).
   - To move travel guides/PDFs to S3, add `storage/s3.py` implementing `DocumentStore.search()` (e.g., S3 + OpenSearch/Bedrock Knowledge Base or S3 Vectors) and register `"s3"` in `get_document_store(settings)`. Neither `agent.py` nor `tools/documents.py` needs to change.

3. **Deployment on AWS**
   - `config.py` uses `pydantic-settings`, so ECS/Fargate task definitions or Lambda environment variables + AWS Secrets Manager (`GOOGLE_API_KEY`) work with zero code changes.
   - `logging_config.py` emits single-line JSON with `request_id`, `session_id`, and `user_id` to `stderr`, ready for CloudWatch Logs Insights filtering and tracing.
   - `voice/base.py` (`SpeechToText` Protocol) decouples STT from the FastAPI route: locally it uses `faster-whisper` (`VOICE_ENABLED=true`, `WHISPER_MODEL=base`), and on AWS it can be swapped for Amazon Transcribe or a GPU-backed Whisper service without changing the agent or UI.
   - Browser `speechSynthesis` handles TTS with zero server cost; if needed later, server-side audio can be added behind a `TextToSpeech` protocol (e.g., Google Cloud TTS or Amazon Polly).



---

WEB APP LINK- https://travel-agent-mu-lake.vercel.app/
