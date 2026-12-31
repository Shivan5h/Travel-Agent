"""Storage package exports and backend factory."""

import logging

from travel_concierge.config import Settings
from travel_concierge.storage.base import DocumentSnippet, DocumentStore
from travel_concierge.storage.local import LocalDocumentStore

logger = logging.getLogger(__name__)


def get_document_store(settings: Settings) -> DocumentStore:
    """Instantiate the configured DocumentStore backend."""
    use_mongo = settings.document_store_backend == "mongodb" or (
        settings.document_store_backend == "auto" and bool(settings.mongodb_uri)
    )
    if use_mongo:
        if not settings.mongodb_uri:
            raise ValueError("MONGODB_URI is required when document_store_backend='mongodb'.")
        try:
            from travel_concierge.storage.mongo import MongoDocumentStore

            return MongoDocumentStore(
                uri=settings.mongodb_uri,
                db_name=settings.mongodb_db_name,
            )
        except Exception as exc:
            logger.warning(
                "MongoDocumentStore unavailable (%s); falling back to LocalDocumentStore",
                exc,
            )

    return LocalDocumentStore(docs_dir=settings.local_docs_dir)


__all__ = ["DocumentSnippet", "DocumentStore", "LocalDocumentStore", "get_document_store"]
