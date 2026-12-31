"""Live web search tool powered by Tavily for currency rates and travel updates."""

import logging

from travel_concierge.config import get_settings

logger = logging.getLogger(__name__)


def search_web_travel(query: str, max_results: int = 5) -> dict[str, object]:
    """Search the live web via Tavily for current travel updates and exchange rates.

    Use this tool for:
    - Live currency exchange rates (e.g., "1 USD to INR exchange rate today").
    - Latest travel advisories, visa/entry updates, weather alerts, or current prices.

    Args:
        query: Specific web search query.
        max_results: Maximum number of results to return (1 to 8).

    Returns:
        A dictionary with an optional synthesized answer and source results.
    """
    settings = get_settings()
    if not settings.tavily_api_key:
        logger.warning("Tavily search skipped: TAVILY_API_KEY is not configured")
        return {
            "status": "unavailable",
            "query": query,
            "message": "Live web search is not configured (missing TAVILY_API_KEY).",
            "results": [],
        }

    try:
        from tavily import TavilyClient
    except ImportError:
        logger.warning("Tavily search skipped: tavily-python is not installed")
        return {
            "status": "unavailable",
            "query": query,
            "message": "tavily-python is not installed. Run `uv pip install -e .`.",
            "results": [],
        }

    clamped_k = max(1, min(max_results, 8))
    logger.info("Tool search_web_travel called", extra={"tool": "search_web_travel", "query": query})

    try:
        client = TavilyClient(api_key=settings.tavily_api_key)
        response = client.search(
            query=query,
            search_depth="basic",
            max_results=clamped_k,
            include_answer=True,
        )
    except Exception as exc:
        logger.warning("Tavily search failed", extra={"error": str(exc)})
        return {
            "status": "error",
            "query": query,
            "message": f"Live web search failed: {exc}",
            "results": [],
        }

    results = [
        {
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "snippet": (item.get("content") or "")[:500],
        }
        for item in response.get("results", [])
    ]
    return {
        "status": "ok",
        "query": query,
        "answer": response.get("answer") or "",
        "results": results,
    }
