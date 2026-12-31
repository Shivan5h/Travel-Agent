"""Storage abstraction for travel documents.

Keeping document access behind a Protocol allows swapping the v1 local
filesystem store for an S3 + vector/search backend without changing tool code.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DocumentSnippet:
    """A matched travel document excerpt."""

    doc_id: str
    title: str
    excerpt: str
    score: float


class DocumentStore(Protocol):
    """Abstract interface for retrieving and storing travel reference documents."""

    def search(
        self, query: str, top_k: int = 3, user_id: str = "anonymous"
    ) -> list[DocumentSnippet]:
        """Return up to `top_k` snippets matching `query`."""
        ...

    def upsert(
        self, doc_id: str, title: str, content: str, user_id: str = "anonymous"
    ) -> None:
        """Persist or update a document for future RAG retrieval."""
        ...
