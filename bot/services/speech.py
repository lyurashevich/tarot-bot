"""Speech recognition of voice messages, locally with faster-whisper."""

import asyncio
import logging
from collections.abc import Iterable
from typing import BinaryIO, Protocol

from faster_whisper import WhisperModel

from bot.config import SpeechSettings

logger = logging.getLogger(__name__)


class _Segment(Protocol):
    text: str


class _Model(Protocol):
    """The part of WhisperModel used here, so that tests can pass a fake one."""

    def transcribe(self, audio: BinaryIO, **kwargs) -> tuple[Iterable[_Segment], object]: ...


class Transcriber:
    """Turns a voice message into text.

    Recognition is CPU-heavy, so it runs in a separate thread (the bot keeps answering
    others meanwhile) and only one at a time: the next voice message waits its turn.
    """

    def __init__(self, model: _Model, language: str) -> None:
        self._model = model
        self._language = language
        self._lock = asyncio.Lock()

    @classmethod
    def load(cls, settings: SpeechSettings) -> Transcriber:
        """Load the model: several seconds, and a download on the very first run. Blocking."""
        logger.info("Loading Whisper model %r", settings.whisper_model)
        model = WhisperModel(
            settings.whisper_model,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
            cpu_threads=settings.whisper_cpu_threads,
        )
        return cls(model, settings.whisper_language)

    async def transcribe(self, audio: BinaryIO) -> str:
        """The recognized text; empty if nothing was said. Any audio format (OGG/Opus too)."""
        async with self._lock:
            return await asyncio.to_thread(self._transcribe, audio)

    def _transcribe(self, audio: BinaryIO) -> str:
        segments, _info = self._model.transcribe(
            audio,
            language=self._language,
            # Cuts silence out: fewer made-up words on pauses and quiet recordings.
            vad_filter=True,
        )
        # The segments are produced lazily: the actual work happens in this loop.
        return " ".join(segment.text.strip() for segment in segments).strip()
