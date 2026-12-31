"""Local filesystem & in-memory fallback DocumentStore for Initial Stage (v1)."""

import re
from pathlib import Path

from travel_concierge.storage.base import DocumentSnippet

_BUILTIN_NOTES: dict[str, tuple[str, str]] = {
    "packing_essentials": (
        "Packing & Airport Essentials",
        (
            "Keep prescriptions, chargers, a change of clothes, and travel documents in "
            "your carry-on. Use universal Type-C GaN adapters and download offline maps "
            "before departure."
        ),
    ),
    "budget_buffer_rule": (
        "Travel Budget Buffer Guideline",
        (
            "Add a 10-15% contingency buffer to daily budgets for local transit, tips, "
            "city taxes, and unexpected schedule changes. Book intercity rail 3-6 weeks "
            "ahead where dynamic pricing applies."
        ),
    ),
}


class LocalDocumentStore:
    """Simple keyword-scored document store backed by local `.md`/`.txt` files.

    Falls back to built-in travel notes when `docs_dir` has no files yet.
    """

    def __init__(self, docs_dir: Path) -> None:
        self._docs_dir = docs_dir

    @staticmethod
    def _safe_segment(value: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", value.strip())
        return cleaned[:80] or "anonymous"

    def _load_documents(self, user_id: str = "anonymous") -> list[tuple[str, str, str]]:
        docs: list[tuple[str, str, str]] = []
        search_dirs = [self._docs_dir, self._docs_dir / self._safe_segment(user_id)]
        for directory in search_dirs:
            if directory.exists() and directory.is_dir():
                for path in sorted(directory.iterdir()):
                    if path.is_file() and path.suffix.lower() in {".txt", ".md"}:
                        content = path.read_text(encoding="utf-8").strip()
                        if content:
                            title = path.stem.replace("_", " ").replace("-", " ").title()
                            docs.append((path.name, title, content))

        if not docs:
            for doc_id, (title, body) in _BUILTIN_NOTES.items():
                docs.append((doc_id, title, body))
        return docs

    def upsert(
        self, doc_id: str, title: str, content: str, user_id: str = "anonymous"
    ) -> None:
        """Write a markdown document into the user's local RAG folder."""
        user_dir = self._docs_dir / self._safe_segment(user_id)
        user_dir.mkdir(parents=True, exist_ok=True)
        safe_name = self._safe_segment(Path(doc_id).stem) + ".md"
        target = user_dir / safe_name
        body = f"# {title}\n\n{content.strip()}\n"
        target.write_text(body, encoding="utf-8")

    def search(
        self, query: str, top_k: int = 3, user_id: str = "anonymous"
    ) -> list[DocumentSnippet]:
        """Score documents by normalized keyword overlap against `query`."""
        tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2}
        if not tokens:
            return []

        scored: list[DocumentSnippet] = []
        for doc_id, title, content in self._load_documents(user_id=user_id):
            haystack = f"{title}\n{content}".lower()
            hits = sum(1 for token in tokens if token in haystack)
            if hits > 0:
                score = round(hits / len(tokens), 3)
                excerpt = content[:500] + ("..." if len(content) > 500 else "")
                scored.append(
                    DocumentSnippet(
                        doc_id=doc_id,
                        title=title,
                        excerpt=excerpt,
                        score=score,
                    )
                )

        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]
