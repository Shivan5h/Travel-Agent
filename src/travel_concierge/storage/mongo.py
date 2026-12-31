"""MongoDB-backed DocumentStore and Google ADK SessionService."""

import asyncio
from datetime import datetime, timezone
from functools import lru_cache
import logging
import re
from typing import Any, Optional
import uuid

from google.adk.events.event import Event
from google.adk.sessions.base_session_service import (
    BaseSessionService,
    GetSessionConfig,
    ListSessionsResponse,
)
from google.adk.sessions.session import Session
from pymongo import MongoClient

from travel_concierge.storage.base import DocumentSnippet
from travel_concierge.storage.local import _BUILTIN_NOTES

logger = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def _get_mongo_client(uri: str) -> MongoClient:
    """Reuse a single MongoClient per URI across serverless invocations."""
    return MongoClient(uri, serverSelectionTimeoutMS=5000)


class MongoDocumentStore:
    """Persistent DocumentStore backed by MongoDB (for Vercel / cloud deployments)."""

    def __init__(self, uri: str, db_name: str = "travel_concierge") -> None:
        client = _get_mongo_client(uri)
        self._col = client[db_name]["documents"]
        self._col.create_index([("user_id", 1), ("doc_id", 1)], unique=True)

    def upsert(
        self, doc_id: str, title: str, content: str, user_id: str = "anonymous"
    ) -> None:
        """Insert or update a user-scoped travel document."""
        self._col.update_one(
            {"user_id": user_id, "doc_id": doc_id},
            {
                "$set": {
                    "title": title,
                    "content": content.strip(),
                    "updated_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )

    def search(
        self, query: str, top_k: int = 3, user_id: str = "anonymous"
    ) -> list[DocumentSnippet]:
        """Score user + shared MongoDB documents by keyword overlap."""
        tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2}
        if not tokens:
            return []

        docs: list[tuple[str, str, str]] = []
        cursor = self._col.find(
            {"user_id": {"$in": [user_id, "__shared__"]}},
            {"doc_id": 1, "title": 1, "content": 1, "_id": 0},
        ).limit(100)
        for row in cursor:
            docs.append((row["doc_id"], row.get("title", row["doc_id"]), row.get("content", "")))

        if not docs:
            for doc_id, (title, body) in _BUILTIN_NOTES.items():
                docs.append((doc_id, title, body))

        scored: list[DocumentSnippet] = []
        for doc_id, title, content in docs:
            haystack = f"{title}\n{content}".lower()
            hits = sum(1 for token in tokens if token in haystack)
            if hits > 0:
                score = round(hits / len(tokens), 3)
                excerpt = content[:500] + ("..." if len(content) > 500 else "")
                scored.append(
                    DocumentSnippet(doc_id=doc_id, title=title, excerpt=excerpt, score=score)
                )

        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]


class MongoSessionService(BaseSessionService):
    """Persistent Google ADK BaseSessionService backed by MongoDB."""

    def __init__(self, uri: str, db_name: str = "travel_concierge") -> None:
        client = _get_mongo_client(uri)
        self._col = client[db_name]["sessions"]
        self._col.create_index(
            [("app_name", 1), ("user_id", 1), ("session_id", 1)], unique=True
        )

    def _create_sync(
        self,
        app_name: str,
        user_id: str,
        state: Optional[dict[str, Any]],
        session_id: Optional[str],
    ) -> Session:
        sid = session_id or f"sess-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).timestamp()
        session = Session(
            id=sid,
            app_name=app_name,
            user_id=user_id,
            state=state or {},
            events=[],
            last_update_time=now,
        )
        self._col.update_one(
            {"app_name": app_name, "user_id": user_id, "session_id": sid},
            {
                "$set": {
                    "data": session.model_dump(mode="json"),
                    "last_update_time": now,
                }
            },
            upsert=True,
        )
        return session

    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> Session:
        return await asyncio.to_thread(
            self._create_sync, app_name, user_id, state, session_id
        )

    def _get_sync(
        self,
        app_name: str,
        user_id: str,
        session_id: str,
        config: Optional[GetSessionConfig],
    ) -> Optional[Session]:
        doc = self._col.find_one(
            {"app_name": app_name, "user_id": user_id, "session_id": session_id},
            {"data": 1, "_id": 0},
        )
        if not doc or "data" not in doc:
            return None
        session = Session.model_validate(doc["data"])
        if config is not None:
            if config.after_timestamp is not None:
                session.events = [
                    e for e in session.events if e.timestamp >= config.after_timestamp
                ]
            if config.num_recent_events is not None:
                session.events = (
                    session.events[-config.num_recent_events :]
                    if config.num_recent_events > 0
                    else []
                )
        return session

    async def get_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
        config: GetSessionConfig | None = None,
    ) -> Session | None:
        return await asyncio.to_thread(
            self._get_sync, app_name, user_id, session_id, config
        )

    def _list_sync(self, app_name: str, user_id: Optional[str]) -> ListSessionsResponse:
        query: dict[str, Any] = {"app_name": app_name}
        if user_id is not None:
            query["user_id"] = user_id
        rows = self._col.find(query, {"data": 1, "_id": 0}).sort("last_update_time", 1)
        sessions: list[Session] = []
        for row in rows:
            s = Session.model_validate(row["data"])
            s.events = []
            s.state = {}
            sessions.append(s)
        return ListSessionsResponse(sessions=sessions)

    async def list_sessions(
        self, *, app_name: str, user_id: str | None = None
    ) -> ListSessionsResponse:
        return await asyncio.to_thread(self._list_sync, app_name, user_id)

    def _delete_sync(self, app_name: str, user_id: str, session_id: str) -> None:
        self._col.delete_one(
            {"app_name": app_name, "user_id": user_id, "session_id": session_id}
        )

    async def delete_session(
        self, *, app_name: str, user_id: str, session_id: str
    ) -> None:
        await asyncio.to_thread(self._delete_sync, app_name, user_id, session_id)

    def _save_sync(self, session: Session) -> None:
        self._col.update_one(
            {
                "app_name": session.app_name,
                "user_id": session.user_id,
                "session_id": session.id,
            },
            {
                "$set": {
                    "data": session.model_dump(mode="json"),
                    "last_update_time": session.last_update_time,
                }
            },
            upsert=True,
        )

    async def append_event(self, session: Session, event: Event) -> Event:
        saved = await super().append_event(session, event)
        if not event.partial:
            await asyncio.to_thread(self._save_sync, session)
        return saved
