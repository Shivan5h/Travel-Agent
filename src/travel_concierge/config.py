"""Application configuration loaded from environment variables."""

from functools import lru_cache
import os
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_docs_dir() -> Path:
    if os.getenv("VERCEL"):
        return Path("/tmp/travel_docs")
    return Path("./data/travel_docs")


class Settings(BaseSettings):
    """Typed configuration for the Travel Concierge service.

    Values are loaded from environment variables and an optional `.env` file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM & Google ADK settings
    google_api_key: str = Field(
        default="",
        description="Gemini API key. Required at runtime; never hardcode.",
    )
    google_genai_use_vertexai: bool = Field(
        default=False,
        description="Use Vertex AI instead of Google AI Studio.",
    )
    gemini_model: str = Field(
        default="gemini-3.8-flash",
        description="Gemini model ID (e.g., gemini-3.8-flash or gemini-4-hydrogen).",
    )
    tavily_api_key: str = Field(
        default="",
        description="Optional Tavily API key for live web search & currency rates.",
    )

    # App & session settings
    app_name: str = Field(default="travel_concierge")
    default_user_id: str = Field(default="anonymous")

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(default="INFO")
    log_format: Literal["json", "text"] = Field(default="json")

    # Storage & session persistence (auto uses MongoDB if MONGODB_URI is set, else local)
    document_store_backend: Literal["auto", "local", "mongodb"] = Field(default="auto")
    local_docs_dir: Path = Field(default_factory=_default_docs_dir)
    mongodb_uri: str = Field(
        default="",
        validation_alias=AliasChoices("MONGODB_URI", "MONGO_URI"),
        description="Optional MongoDB connection URI for persistent sessions & RAG docs.",
    )
    mongodb_db_name: str = Field(
        default="travel_concierge",
        validation_alias=AliasChoices("MONGODB_DB_NAME", "MONGO_DB_NAME"),
    )

    # Voice layer settings (STT via faster-whisper; TTS via browser speechSynthesis)
    voice_enabled: bool = Field(default=True)
    whisper_model: str = Field(
        default="base",
        description="faster-whisper model size: tiny, base, small, medium.",
    )
    whisper_device: Literal["cpu", "cuda", "auto"] = Field(default="cpu")
    whisper_compute_type: Literal["int8", "float16", "float32"] = Field(default="int8")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
