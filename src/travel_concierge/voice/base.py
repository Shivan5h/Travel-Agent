"""Abstract interface for Speech-to-Text providers."""

from typing import Optional, Protocol


class SpeechToText(Protocol):
    """Protocol for transcribing user audio into text."""

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        language: Optional[str] = None,
    ) -> str:
        """Transcribe raw audio bytes into plain text."""
        ...
