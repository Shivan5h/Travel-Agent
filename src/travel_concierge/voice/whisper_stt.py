"""Local Speech-to-Text implementation using faster-whisper."""

import asyncio
import io
import logging
from typing import Optional

from travel_concierge.config import Settings

logger = logging.getLogger(__name__)


class AudioDecodeError(ValueError):
    """Raised when uploaded audio cannot be decoded into speech frames."""


class FasterWhisperSTT:
    """Lazy-loaded faster-whisper STT wrapper.

    Runs CPU/GPU inference in a worker thread so the FastAPI event loop stays responsive.
    """

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self._model_size = model_size
        self._device = device
        self._compute_type = compute_type
        self._model: Optional[object] = None

    def _get_model(self) -> object:
        if self._model is None:
            from faster_whisper import WhisperModel

            logger.info(
                "Loading faster-whisper model",
                extra={
                    "model_size": self._model_size,
                    "device": self._device,
                    "compute_type": self._compute_type,
                },
            )
            self._model = WhisperModel(
                self._model_size,
                device=self._device,
                compute_type=self._compute_type,
            )
        return self._model

    def _transcribe_sync(self, audio_bytes: bytes, language: Optional[str] = None) -> str:
        model = self._get_model()
        audio_stream = io.BytesIO(audio_bytes)
        lang_code = language.split("-")[0].lower() if language and language != "auto" else None
        try:
            segments, _info = model.transcribe(
                audio_stream,
                beam_size=1,
                vad_filter=False,
                language=lang_code,
            )
            text = " ".join(segment.text.strip() for segment in segments if segment.text.strip())
            return text.strip()
        except Exception as exc:
            raise AudioDecodeError(
                "Could not decode audio clip. Please record for at least 1 second."
            ) from exc

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        language: Optional[str] = None,
    ) -> str:
        """Transcribe uploaded audio bytes asynchronously."""
        if not audio_bytes:
            return ""
        logger.info(
            "Transcribing audio",
            extra={"audio_bytes": len(audio_bytes), "source": filename, "language": language or "auto"},
        )
        return await asyncio.to_thread(self._transcribe_sync, audio_bytes, language)


def get_stt_service(settings: Settings) -> FasterWhisperSTT:
    """Create the configured STT service."""
    return FasterWhisperSTT(
        model_size=settings.whisper_model,
        device=settings.whisper_device,
        compute_type=settings.whisper_compute_type,
    )
