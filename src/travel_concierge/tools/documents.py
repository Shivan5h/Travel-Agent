"""Document search tool backed by the DocumentStore abstraction."""

import logging

from travel_concierge.config import get_settings
from travel_concierge.logging_config import user_id_var
from travel_concierge.storage import get_document_store

logger = logging.getLogger(__name__)


def search_documents(query: str, top_k: int = 3) -> dict[str, object]:
    """Search local travel reference documents, saved uploads, and past trip summaries.

    Args:
        query: Search keywords or topic (e.g., "packing carry-on", "Kyoto budget", "previous trip").
        top_k: Maximum number of matching snippets to return (1 to 5).

    Returns:
        A dictionary containing matched document snippets and their titles.
    """
    active_user = user_id_var.get()
    logger.info(
        "Tool search_documents called",
        extra={"tool": "search_documents", "query": query},
    )
    settings = get_settings()
    store = get_document_store(settings)
    clamped_k = max(1, min(top_k, 5))
    matches = store.search(query=query, top_k=clamped_k, user_id=active_user)

    return {
        "query": query,
        "count": len(matches),
        "results": [
            {
                "doc_id": m.doc_id,
                "title": m.title,
                "score": m.score,
                "excerpt": m.excerpt,
            }
            for m in matches
        ],
    }
