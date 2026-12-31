"""Async Runner and CLI entry point for the Travel Concierge agent."""

import argparse
import asyncio
from dataclasses import dataclass
import logging
import os
from typing import Optional
import uuid

from dotenv import load_dotenv
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService, InMemorySessionService
from google.genai import types

from travel_concierge.agent import create_travel_concierge_agent
from travel_concierge.config import Settings, get_settings
from travel_concierge.logging_config import (
    configure_logging,
    request_id_var,
    session_id_var,
    user_id_var,
)
from travel_concierge.query_rewriter import rewrite_short_query

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TurnResult:
    """Result of a single agent turn."""

    reply: str
    was_rewritten: bool
    effective_query: str


def create_session_service(settings: Optional[Settings] = None) -> BaseSessionService:
    """Factory for session storage (MongoDB when MONGODB_URI is set, else InMemory)."""
    cfg = settings or get_settings()
    if cfg.mongodb_uri:
        try:
            from travel_concierge.storage.mongo import MongoSessionService

            logger.info("Using MongoSessionService for persistent sessions")
            return MongoSessionService(uri=cfg.mongodb_uri, db_name=cfg.mongodb_db_name)
        except Exception as exc:
            logger.warning(
                "MongoSessionService unavailable (%s); falling back to InMemorySessionService",
                exc,
            )
    return InMemorySessionService()


def _ensure_runtime_env(settings: Settings) -> None:
    """Validate required credentials and propagate `.env` values for google-genai."""
    if not settings.google_api_key:
        raise RuntimeError(
            "GOOGLE_API_KEY is not set. Copy .env.example to .env and add your Gemini API key."
        )
    os.environ.setdefault("GOOGLE_API_KEY", settings.google_api_key)
    os.environ.setdefault(
        "GOOGLE_GENAI_USE_VERTEXAI",
        "TRUE" if settings.google_genai_use_vertexai else "FALSE",
    )


async def run_turn(
    runner: Runner,
    user_id: str,
    session_id: str,
    prompt: str,
    extra_parts: Optional[list[types.Part]] = None,
) -> TurnResult:
    """Execute a single conversational turn and return the agent's final response."""
    req_id = f"req-{uuid.uuid4().hex[:12]}"
    req_token = request_id_var.set(req_id)
    sess_token = session_id_var.set(session_id)
    user_token = user_id_var.set(user_id)

    try:
        # Skip short-query rewriting when a file/media attachment provides context
        if extra_parts:
            effective_prompt, was_rewritten = prompt.strip(), False
        else:
            effective_prompt, was_rewritten = rewrite_short_query(prompt)
        logger.info(
            "Processing user turn",
            extra={
                "prompt_length": len(prompt),
                "was_rewritten": was_rewritten,
                "attachments": len(extra_parts or []),
            },
        )
        parts: list[types.Part] = [types.Part.from_text(text=effective_prompt)]
        if extra_parts:
            parts.extend(extra_parts)
        content = types.Content(role="user", parts=parts)

        final_parts: list[str] = []
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content,
        ):
            if event.is_final_response() and event.content and event.content.parts:
                for part in event.content.parts:
                    text = getattr(part, "text", None)
                    if text:
                        final_parts.append(text)

        reply = "\n".join(final_parts).strip()
        logger.info("Completed user turn", extra={"reply_length": len(reply)})
        return TurnResult(
            reply=reply,
            was_rewritten=was_rewritten,
            effective_query=effective_prompt,
        )
    finally:
        request_id_var.reset(req_token)
        session_id_var.reset(sess_token)
        user_id_var.reset(user_token)


async def async_main(
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    single_prompt: Optional[str] = None,
) -> None:
    """Initialize settings, session, and runner, then handle one prompt or interactive chat."""
    load_dotenv()
    settings = get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)
    _ensure_runtime_env(settings)

    active_user_id = user_id or settings.default_user_id
    active_session_id = session_id or f"sess-{uuid.uuid4().hex[:12]}"

    session_service = create_session_service(settings)
    await session_service.create_session(
        app_name=settings.app_name,
        user_id=active_user_id,
        session_id=active_session_id,
    )

    agent = create_travel_concierge_agent(settings)
    runner = Runner(
        agent=agent,
        app_name=settings.app_name,
        session_service=session_service,
    )

    if single_prompt:
        result = await run_turn(runner, active_user_id, active_session_id, single_prompt)
        print(result.reply)
        return

    print(f"Travel Concierge v1 ready (user={active_user_id}, session={active_session_id})")
    print("Type 'exit' or 'quit' to stop.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            print("Safe travels!")
            break

        result = await run_turn(runner, active_user_id, active_session_id, user_input)
        print(f"\nConcierge: {result.reply}\n")


def cli() -> None:
    """Synchronous CLI entrypoint."""
    parser = argparse.ArgumentParser(description="Run the Travel Concierge agent (v1).")
    parser.add_argument("--user-id", default=None, help="User ID for session tracking.")
    parser.add_argument("--session-id", default=None, help="Optional existing/custom session ID.")
    parser.add_argument("--prompt", default=None, help="Run a single prompt and exit.")
    args = parser.parse_args()

    asyncio.run(
        async_main(
            user_id=args.user_id,
            session_id=args.session_id,
            single_prompt=args.prompt,
        )
    )


if __name__ == "__main__":
    cli()
