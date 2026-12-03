import asyncio
import io
import threading
import time
from dataclasses import dataclass

from bot.services.speech import Transcriber


@dataclass
class FakeSegment:
    text: str


class FakeModel:
    def __init__(self, texts: list[str], delay: float = 0) -> None:
        self.texts = texts
        self.delay = delay
        self.calls: list[dict] = []
        self.running = 0
        self.max_running = 0
        self._counter_lock = threading.Lock()

    def transcribe(self, audio, **kwargs):
        self.calls.append(kwargs)

        def segments():
            with self._counter_lock:
                self.running += 1
                self.max_running = max(self.max_running, self.running)
            time.sleep(self.delay)
            yield from (FakeSegment(text) for text in self.texts)
            with self._counter_lock:
                self.running -= 1

        return segments(), None


async def test_joins_segments_and_trims_spaces():
    transcriber = Transcriber(FakeModel([" Что меня ждёт", " в работе? "]), language="ru")
    assert await transcriber.transcribe(io.BytesIO()) == "Что меня ждёт в работе?"


async def test_nothing_said_gives_empty_text():
    transcriber = Transcriber(FakeModel([]), language="ru")
    assert await transcriber.transcribe(io.BytesIO()) == ""


async def test_passes_language_and_cuts_silence():
    model = FakeModel(["текст"])
    await Transcriber(model, language="ru").transcribe(io.BytesIO())
    assert model.calls == [{"language": "ru", "vad_filter": True}]


async def test_recognizes_one_voice_at_a_time():
    model = FakeModel(["текст"], delay=0.05)
    transcriber = Transcriber(model, language="ru")
    await asyncio.gather(*(transcriber.transcribe(io.BytesIO()) for _ in range(3)))
    assert model.max_running == 1
