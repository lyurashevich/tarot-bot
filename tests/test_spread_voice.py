"""A spread question asked as a voice message."""

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from bot import texts
from bot.handlers import spread


class FakeTranscriber:
    def __init__(self, text: str = "", error: Exception | None = None) -> None:
        self.text = text
        self.error = error
        self.calls = 0

    async def transcribe(self, audio) -> str:
        self.calls += 1
        if self.error:
            raise self.error
        return self.text


def _voice_message(duration: int) -> MagicMock:
    message = MagicMock()
    message.chat.id = 1
    message.voice = SimpleNamespace(duration=duration, file_id="voice-1")
    message.answer = AsyncMock()
    message.reply = AsyncMock()
    # ChatActionSender sends "typing…" through the bot, the file is downloaded through it too.
    message.bot = AsyncMock()
    message.bot.download.return_value = io.BytesIO(b"ogg")
    return message


@pytest.fixture
def answered(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Questions passed on to the usual question check and reading."""
    questions = []

    async def fake_answer_question(message, question, *args, max_length) -> None:
        assert max_length is None  # not the 500 characters of a typed question
        questions.append(question)

    monkeypatch.setattr(spread, "_answer_question", fake_answer_question)
    return questions


_THREE_CARDS = {"kind": spread.SpreadKind.THREE_CARDS}


def _state(
    current: str | None = spread.SpreadStates.waiting_for_question.state,
    data_after: dict = _THREE_CARDS,
) -> AsyncMock:
    """The chat state: asked for a three-card spread; `current` and `data_after` are
    what it is after recognition."""
    state = AsyncMock()
    state.get_state.return_value = current
    state.get_data.side_effect = [_THREE_CARDS, data_after]
    return state


async def _send(
    message: MagicMock, transcriber: FakeTranscriber, state: AsyncMock | None = None
) -> None:
    await spread.handle_voice_question(
        message,
        state=state or _state(),
        session=AsyncMock(),
        settings=MagicMock(),
        ai=MagicMock(),
        transcriber=transcriber,
        user=MagicMock(),
    )


@pytest.mark.parametrize(
    ("duration", "reply"),
    [
        (1, texts.VOICE_TOO_SHORT),
        (61, texts.VOICE_TOO_LONG.format(limit=spread.VOICE_MAX_SECONDS)),
    ],
    ids=["too-short", "too-long"],
)
async def test_voice_of_wrong_length_is_not_downloaded(
    duration: int, reply: str, answered: list[str]
) -> None:
    message = _voice_message(duration)
    transcriber = FakeTranscriber("вопрос")

    await _send(message, transcriber)

    message.answer.assert_awaited_once_with(reply)
    message.bot.download.assert_not_awaited()
    assert transcriber.calls == 0
    assert answered == []


@pytest.mark.parametrize("duration", [2, 60])
async def test_voice_at_the_limits_is_recognized(duration: int, answered: list[str]) -> None:
    await _send(_voice_message(duration), FakeTranscriber("Что меня ждёт в работе?"))

    assert answered == ["Что меня ждёт в работе?"]


async def test_recognized_question_is_shown_and_answered(answered: list[str]) -> None:
    message = _voice_message(10)

    await _send(message, FakeTranscriber("Стоит ли менять работу?"))

    message.reply.assert_awaited_once_with("Твой вопрос: «Стоит ли менять работу?»")
    assert answered == ["Стоит ли менять работу?"]


@pytest.mark.parametrize(
    "transcriber",
    [FakeTranscriber("Стоит ли менять работу?"), FakeTranscriber("")],
    ids=["recognized", "nothing-said"],
)
async def test_voice_is_dropped_if_the_wait_was_cancelled_meanwhile(
    transcriber: FakeTranscriber, answered: list[str]
) -> None:
    # E.g. "Карта дня" pressed while the voice message was being recognized.
    message = _voice_message(10)

    await _send(message, transcriber, state=_state(None))

    message.answer.assert_not_awaited()
    message.reply.assert_not_awaited()
    assert answered == []


async def test_voice_is_dropped_if_another_spread_was_chosen_meanwhile(
    answered: list[str],
) -> None:
    # Asked for three cards, then "Да / Нет" pressed while the voice was being recognized:
    # the wait is there again, but for a question that has not been asked yet.
    message = _voice_message(10)
    state = _state(data_after={"kind": spread.SpreadKind.YES_NO})

    await _send(message, FakeTranscriber("Что меня ждёт в работе?"), state=state)

    message.answer.assert_not_awaited()
    message.reply.assert_not_awaited()
    assert answered == []


async def test_shown_question_is_escaped(answered: list[str]) -> None:
    message = _voice_message(10)

    await _send(message, FakeTranscriber("a < b & c"))

    message.reply.assert_awaited_once_with("Твой вопрос: «a &lt; b &amp; c»")
    assert answered == ["a < b & c"]  # the AI gets the text as it was said


async def test_long_spoken_question_is_not_cut_by_the_character_limit(
    answered: list[str],
) -> None:
    question = ("Что меня ждёт " * 60).strip()  # ~840 characters, a fast minute of speech

    await _send(_voice_message(60), FakeTranscriber(question))

    assert answered == [question]


@pytest.mark.parametrize(
    "transcriber",
    [
        FakeTranscriber(""),
        FakeTranscriber(error=ValueError("broken file")),
        FakeTranscriber("Продолжение следует. " * 100),  # Whisper stuck on one phrase
    ],
    ids=["nothing-said", "error", "repeated-phrase"],
)
async def test_unrecognized_voice_asks_to_try_again(
    transcriber: FakeTranscriber, answered: list[str]
) -> None:
    message = _voice_message(10)

    await _send(message, transcriber)

    message.answer.assert_awaited_once_with(texts.VOICE_NOT_RECOGNIZED)
    message.reply.assert_not_awaited()
    assert answered == []


async def test_voice_is_not_recognized_while_a_reading_is_in_progress(
    answered: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    readings = spread.ReadingsInProgress()
    readings.start(1)
    monkeypatch.setattr(spread, "_readings", readings)
    message = _voice_message(10)
    transcriber = FakeTranscriber("вопрос")

    await _send(message, transcriber)

    message.answer.assert_awaited_once_with(texts.SPREAD_BUSY)
    assert transcriber.calls == 0
    assert answered == []
