"""FastAPI server and simple web UI for the Travel Concierge agent."""

from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
from typing import AsyncIterator, Optional
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from travel_concierge.agent import create_travel_concierge_agent
from travel_concierge.attachments import AttachmentError, build_attachment_part
from travel_concierge.config import Settings, get_settings
from travel_concierge.logging_config import (
    configure_logging,
    request_id_var,
    session_id_var,
    user_id_var,
)
from travel_concierge.main import _ensure_runtime_env, create_session_service, run_turn
from travel_concierge.query_rewriter import rewrite_short_query
from travel_concierge.storage import get_document_store
from travel_concierge.voice import AudioDecodeError, SpeechToText, get_stt_service
from travel_concierge.workflows import StructuredTripPlan, run_structured_trip_workflow

logger = logging.getLogger(__name__)

_UI_PATH = Path(__file__).parent / "static" / "index.html"
_MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB safety limit for push-to-talk uploads


class ChatRequest(BaseModel):
    """Incoming chat turn payload."""

    message: str = Field(..., min_length=1, max_length=4000)
    user_id: Optional[str] = Field(default=None, max_length=128)
    session_id: Optional[str] = Field(default=None, max_length=128)


class ChatResponse(BaseModel):
    """Outgoing chat turn payload."""

    reply: str
    user_id: str
    session_id: str
    was_rewritten: bool
    effective_query: str


class _AppState:
    settings: Settings
    session_service: BaseSessionService
    runner: Runner
    stt: Optional[SpeechToText] = None


_state = _AppState()


async def _ensure_session(user_id: Optional[str], session_id: Optional[str]) -> tuple[str, str]:
    """Resolve user/session IDs and create the ADK session if it does not exist."""
    active_user_id = (user_id or _state.settings.default_user_id).strip()
    active_session_id = (session_id or f"sess-{uuid.uuid4().hex[:12]}").strip()

    existing = await _state.session_service.get_session(
        app_name=_state.settings.app_name,
        user_id=active_user_id,
        session_id=active_session_id,
    )
    if existing is None:
        await _state.session_service.create_session(
            app_name=_state.settings.app_name,
            user_id=active_user_id,
            session_id=active_session_id,
        )
    return active_user_id, active_session_id


def _sse_event(event_name: str, data: dict[str, object]) -> str:
    """Format a single Server-Sent Event frame."""
    return f"event: {event_name}\ndata: {json.dumps(data)}\n\n"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize configuration, logging, session service, and ADK Runner once."""
    load_dotenv()
    settings = get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)
    _ensure_runtime_env(settings)

    session_service = create_session_service(settings)
    agent = create_travel_concierge_agent(settings)
    runner = Runner(
        agent=agent,
        app_name=settings.app_name,
        session_service=session_service,
    )

    _state.settings = settings
    _state.session_service = session_service
    _state.runner = runner
    _state.stt = get_stt_service(settings) if settings.voice_enabled else None
    logger.info("Travel Concierge FastAPI server initialized")
    yield


app = FastAPI(
    title="Travel Concierge API",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint for local dev and load balancers."""
    return {"status": "ok"}


@app.get("/capabilities")
async def capabilities() -> dict[str, bool]:
    """Report optional runtime capabilities (e.g. local Whisper STT)."""
    return {"server_stt": _state.stt is not None}


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Response:
    """Avoid noisy 404 logs from browser favicon requests."""
    return Response(status_code=204)


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    """Serve the simple Travel Concierge chat UI."""
    if not _UI_PATH.exists():
        raise HTTPException(status_code=500, detail="UI template not found.")
    return HTMLResponse(content=_UI_PATH.read_text(encoding="utf-8"))


class SummaryRequest(BaseModel):
    """Request payload to summarize the current session."""

    user_id: Optional[str] = Field(default=None, max_length=128)
    session_id: str = Field(..., min_length=1, max_length=128)


class SummaryResponse(BaseModel):
    """Structured chat summary response."""

    summary: str
    turn_count: int
    session_id: str


class StructuredPlanRequest(BaseModel):
    """Request payload for the Parallel Fan-Out + Evaluator-Optimizer workflow."""

    destination: str = Field(..., min_length=2, max_length=120)
    days: int = Field(default=3, ge=1, le=14)
    travelers: int = Field(default=1, ge=1, le=20)
    tier: str = Field(default="midrange")
    travel_month: Optional[str] = Field(default=None, max_length=40)
    interests: Optional[list[str]] = Field(default=None)
    max_budget_usd: Optional[float] = Field(default=None, gt=0)
    user_id: Optional[str] = Field(default=None, max_length=128)


@app.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest) -> ChatResponse:
    """Handle a single text chat turn with session creation and query rewriting."""
    active_user_id, active_session_id = await _ensure_session(
        payload.user_id, payload.session_id
    )
    try:
        result = await run_turn(
            runner=_state.runner,
            user_id=active_user_id,
            session_id=active_session_id,
            prompt=payload.message,
        )
    except genai_errors.APIError as exc:
        logger.warning("Gemini API error during /chat", extra={"status_code": exc.code})
        raise HTTPException(
            status_code=503,
            detail="The Gemini model is temporarily busy or unavailable. Please try again in a moment.",
        ) from exc
    return ChatResponse(
        reply=result.reply,
        user_id=active_user_id,
        session_id=active_session_id,
        was_rewritten=result.was_rewritten,
        effective_query=result.effective_query,
    )


@app.post("/chat/upload", response_model=ChatResponse)
async def chat_with_upload(
    message: str = Form(default="Analyze this attached travel file and help me plan."),
    file: UploadFile = File(...),
    user_id: Optional[str] = Form(default=None),
    session_id: Optional[str] = Form(default=None),
) -> ChatResponse:
    """Handle a chat turn with an attached photo, PDF, CSV, Excel, or short video."""
    active_user_id, active_session_id = await _ensure_session(user_id, session_id)
    raw_bytes = await file.read()
    try:
        attachment_part = build_attachment_part(
            data=raw_bytes,
            filename=file.filename or "upload",
            content_type=file.content_type or "",
        )
    except AttachmentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        result = await run_turn(
            runner=_state.runner,
            user_id=active_user_id,
            session_id=active_session_id,
            prompt=message,
            extra_parts=[attachment_part],
        )
    except genai_errors.APIError as exc:
        logger.warning("Gemini API error during /chat/upload", extra={"status_code": exc.code})
        raise HTTPException(
            status_code=503,
            detail="The Gemini model is temporarily busy or unavailable. Please try again in a moment.",
        ) from exc

    # Persist extracted attachment content + agent analysis into RAG store
    filename = file.filename or "upload"
    raw_text = getattr(attachment_part, "text", None) or ""
    rag_body = f"Prompt: {message}\n\n{raw_text}\n\nExtracted Summary:\n{result.reply}".strip()
    get_document_store(_state.settings).upsert(
        doc_id=f"upload_{active_session_id}_{filename}",
        title=f"Uploaded File: {filename}",
        content=rag_body,
        user_id=active_user_id,
    )

    return ChatResponse(
        reply=result.reply,
        user_id=active_user_id,
        session_id=active_session_id,
        was_rewritten=result.was_rewritten,
        effective_query=result.effective_query,
    )


@app.post("/session/summary", response_model=SummaryResponse)
async def summarize_session(payload: SummaryRequest) -> SummaryResponse:
    """Summarize the current in-memory session into a structured trip brief."""
    active_user_id = (payload.user_id or _state.settings.default_user_id).strip()
    session = await _state.session_service.get_session(
        app_name=_state.settings.app_name,
        user_id=active_user_id,
        session_id=payload.session_id.strip(),
    )
    if session is None or not session.events:
        return SummaryResponse(
            summary="### Trip Summary\n- No conversation history found for this session yet.",
            turn_count=0,
            session_id=payload.session_id,
        )

    lines: list[str] = []
    for ev in session.events:
        if not ev.content or not ev.content.parts:
            continue
        role = getattr(ev.content, "role", None) or getattr(ev, "author", "unknown")
        texts = [getattr(p, "text", "") for p in ev.content.parts if getattr(p, "text", None)]
        joined = " ".join(t.strip() for t in texts if t.strip())
        if joined:
            lines.append(f"{role}: {joined[:800]}")

    if not lines:
        return SummaryResponse(
            summary="### Trip Summary\n- No text turns to summarize yet.",
            turn_count=0,
            session_id=payload.session_id,
        )

    transcript = "\n".join(lines[-20:])
    client = genai.Client()
    prompt = (
        "Summarize this travel planning conversation into clean Markdown with sections:\n"
        "### Trip Summary\n"
        "- **Destination & Dates**\n"
        "- **Key Preferences & Decisions**\n"
        "- **Budget / Itinerary Highlights**\n"
        "- **Open Questions / Next Steps**\n\n"
        f"Conversation:\n{transcript}"
    )
    try:
        response = await client.aio.models.generate_content(
            model=_state.settings.gemini_model,
            contents=prompt,
        )
        summary_text = (response.text or "").strip() or "Could not generate summary."
    except genai_errors.APIError as exc:
        logger.warning("Gemini API error during /session/summary", extra={"status_code": exc.code})
        raise HTTPException(
            status_code=503,
            detail="The Gemini model is temporarily busy or unavailable. Please try again in a moment.",
        ) from exc

    # Persist session summary into RAG store for future-session memory
    get_document_store(_state.settings).upsert(
        doc_id=f"session_summary_{payload.session_id.strip()}",
        title=f"Previous Trip Summary ({payload.session_id.strip()})",
        content=summary_text,
        user_id=active_user_id,
    )

    return SummaryResponse(
        summary=summary_text,
        turn_count=len(lines),
        session_id=payload.session_id,
    )


@app.post("/plan/structured", response_model=StructuredTripPlan)
async def structured_plan(payload: StructuredPlanRequest) -> StructuredTripPlan:
    """Run Parallel Fan-Out -> Pydantic Structured Output -> Evaluator-Optimizer."""
    active_user_id = (payload.user_id or _state.settings.default_user_id).strip()
    req_id = f"req-{uuid.uuid4().hex[:12]}"
    req_token = request_id_var.set(req_id)
    user_token = user_id_var.set(active_user_id)
    try:
        return await run_structured_trip_workflow(
            settings=_state.settings,
            destination=payload.destination,
            days=payload.days,
            travelers=payload.travelers,
            tier=payload.tier,
            travel_month=payload.travel_month,
            interests=payload.interests,
            max_budget_usd=payload.max_budget_usd,
            user_id=active_user_id,
        )
    except genai_errors.APIError as exc:
        logger.warning("Gemini API error during /plan/structured", extra={"status_code": exc.code})
        raise HTTPException(
            status_code=503,
            detail="The Gemini model is temporarily busy or unavailable. Please try again in a moment.",
        ) from exc
    finally:
        request_id_var.reset(req_token)
        user_id_var.reset(user_token)


@app.post("/voice/chat")
async def voice_chat(
    audio: UploadFile = File(...),
    user_id: Optional[str] = Form(default=None),
    session_id: Optional[str] = Form(default=None),
    language: Optional[str] = Form(default=None),
) -> StreamingResponse:
    """Voice wrapper (STT -> text agent -> SSE stream) for push-to-talk + browser TTS."""
    if _state.stt is None:
        raise HTTPException(status_code=503, detail="Voice layer is disabled.")

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio upload.")
    if len(audio_bytes) > _MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio clip exceeds 10 MB limit.")

    active_user_id, active_session_id = await _ensure_session(user_id, session_id)
    req_id = f"req-{uuid.uuid4().hex[:12]}"
    req_token = request_id_var.set(req_id)
    sess_token = session_id_var.set(active_session_id)
    user_token = user_id_var.set(active_user_id)

    try:
        transcript = await _state.stt.transcribe(
            audio_bytes,
            filename=audio.filename or "audio.webm",
            language=language,
        )
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="faster-whisper is not installed. Run `uv pip install -e .` (or `pip install -e .`) and restart the server.",
        ) from exc
    except AudioDecodeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        request_id_var.reset(req_token)
        session_id_var.reset(sess_token)
        user_id_var.reset(user_token)

    if not transcript:
        raise HTTPException(status_code=422, detail="Could not transcribe any speech.")

    effective_query, was_rewritten = rewrite_short_query(transcript)

    async def event_stream() -> AsyncIterator[str]:
        r_tok = request_id_var.set(req_id)
        s_tok = session_id_var.set(active_session_id)
        u_tok = user_id_var.set(active_user_id)
        try:
            yield _sse_event(
                "transcript",
                {
                    "transcript": transcript,
                    "was_rewritten": was_rewritten,
                    "effective_query": effective_query,
                    "user_id": active_user_id,
                    "session_id": active_session_id,
                },
            )

            content = types.Content(
                role="user",
                parts=[types.Part.from_text(text=effective_query)],
            )
            final_parts: list[str] = []
            try:
                async for event in _state.runner.run_async(
                    user_id=active_user_id,
                    session_id=active_session_id,
                    new_message=content,
                ):
                    if event.is_final_response() and event.content and event.content.parts:
                        for part in event.content.parts:
                            text = getattr(part, "text", None)
                            if text:
                                final_parts.append(text)
                                yield _sse_event("chunk", {"text": text})
            except genai_errors.APIError as exc:
                logger.warning("Gemini API error during /voice/chat", extra={"status_code": exc.code})
                yield _sse_event(
                    "error",
                    {
                        "message": "The Gemini model is temporarily busy or unavailable. Please try again in a moment."
                    },
                )
                return

            reply = "\n".join(final_parts).strip()
            logger.info("Completed voice turn", extra={"reply_length": len(reply)})
            yield _sse_event(
                "done",
                {
                    "reply": reply,
                    "user_id": active_user_id,
                    "session_id": active_session_id,
                },
            )
        finally:
            request_id_var.reset(r_tok)
            session_id_var.reset(s_tok)
            user_id_var.reset(u_tok)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


def serve() -> None:
    """Start the FastAPI app with uvicorn."""
    import uvicorn

    uvicorn.run("travel_concierge.api:app", host="127.0.0.1", port=8000, reload=False)
