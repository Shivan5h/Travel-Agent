"""Lightweight, latency-aware query rewriter for underspecified short queries."""

import logging

logger = logging.getLogger(__name__)

_GREETINGS = frozenset({"hi", "hello", "hey", "hola", "namaste", "help"})
_MIN_WORD_COUNT = 4
_MIN_CHAR_LENGTH = 20


def is_query_too_short(query: str) -> bool:
    """Return True when a non-greeting query is too short/underspecified."""
    stripped = query.strip()
    if not stripped:
        return False
    lowered = stripped.lower().rstrip("!.?")
    if lowered in _GREETINGS:
        return False

    words = stripped.split()
    return len(words) < _MIN_WORD_COUNT or len(stripped) < _MIN_CHAR_LENGTH


def rewrite_short_query(query: str) -> tuple[str, bool]:
    """Expand short queries under an explicit length condition without extra LLM latency.

    Args:
        query: Raw user message.

    Returns:
        Tuple of (effective_query, was_rewritten).
    """
    stripped = query.strip()
    if not is_query_too_short(stripped):
        return stripped, False

    lowered = stripped.lower()
    if any(kw in lowered for kw in ("budget", "cost", "price", "spend", "cheap")):
        rewritten = (
            f"Estimate a realistic travel budget and cost breakdown for: {stripped}. "
            "Include lodging, food, local transit, and practical money-saving tips."
        )
    elif any(kw in lowered for kw in ("itinerary", "plan", "days", "day", "schedule")):
        rewritten = (
            f"Create a structured day-by-day travel itinerary for: {stripped}. "
            "Include morning, afternoon, and evening suggestions plus transit tips."
        )
    else:
        rewritten = (
            f"Provide travel planning advice for: {stripped}. "
            "If this is a destination, cover best season, key areas, top highlights, "
            "and practical tips; if it is not travel-related, politely redirect."
        )

    logger.info(
        "Rewrote short query",
        extra={"original_length": len(stripped), "rewritten_length": len(rewritten)},
    )
    return rewritten, True
