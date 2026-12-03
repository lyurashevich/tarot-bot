"""The yes/no spread in the bot: asking for the question and sending the answer."""

from unittest.mock import AsyncMock, MagicMock, call

import pytest

from bot import texts
from bot.ai import AIUnavailableError
from bot.db.models import Arcana, Card
from bot.handlers import spread
from bot.handlers.spread import SpreadKind
from bot.services.spread import DrawnSpreadCard, ReadingsInProgress, YesNoAnswer


def _message() -> MagicMock:
    message = MagicMock()
    message.chat.id = 1
    message.answer = AsyncMock()
    message.answer_photo = AsyncMock()
    message.reply = AsyncMock()
    message.bot = AsyncMock()  # ChatActionSender sends "typing…" through it
    return message


@pytest.fixture(autouse=True)
def readings(monkeypatch: pytest.MonkeyPatch) -> ReadingsInProgress:
    """A fresh "one reading at a time" tracker for every test."""
    readings = ReadingsInProgress()
    monkeypatch.setattr(spread, "_readings", readings)
    return readings


# --- asking for the question --------------------------------------------------


async def test_yes_no_button_waits_for_a_yes_no_question() -> None:
    message, state = _message(), AsyncMock()

    await spread.handle_yes_no(message, state)

    # The kind is stored before the wait starts: a question never sees the wait without it.
    assert state.method_calls == [
        call.set_data({"kind": SpreadKind.YES_NO}),
        call.set_state(spread.SpreadStates.waiting_for_question),
    ]
    message.answer.assert_awaited_once_with(texts.YES_NO_ASK_QUESTION)


async def test_spread_button_waits_for_a_three_card_question() -> None:
    message, state = _message(), AsyncMock()

    await spread.handle_spread(message, state)

    state.set_data.assert_awaited_once_with({"kind": SpreadKind.THREE_CARDS})
    message.answer.assert_awaited_once_with(texts.SPREAD_ASK_QUESTION)


async def test_yes_no_is_refused_while_another_reading_is_in_progress(
    readings: ReadingsInProgress,
) -> None:
    readings.start(1)
    message, state = _message(), AsyncMock()

    await spread.handle_yes_no(message, state)

    message.answer.assert_awaited_once_with(texts.SPREAD_BUSY)
    state.set_state.assert_not_awaited()


# --- which spread the question goes to ----------------------------------------


@pytest.fixture
def read(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """(spread, question) for every reading started."""
    calls = []

    async def fake_read_spread(message, question, *args) -> None:
        calls.append(("three_cards", question))

    async def fake_read_yes_no(message, question, *args) -> None:
        calls.append(("yes_no", question))

    monkeypatch.setattr(spread, "_read_spread", fake_read_spread)
    monkeypatch.setattr(spread, "_read_yes_no", fake_read_yes_no)
    return calls


async def _answer(question: str, data: dict) -> AsyncMock:
    state = AsyncMock()
    state.get_data.return_value = data
    await spread._answer_question(_message(), question, state, AsyncMock(), MagicMock(), None)
    return state


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"kind": SpreadKind.YES_NO}, "yes_no"),
        ({"kind": SpreadKind.THREE_CARDS}, "three_cards"),
        ({}, "three_cards"),  # a wait set before the yes/no spread existed
    ],
    ids=["yes-no", "three-cards", "no-kind"],
)
async def test_question_goes_to_the_spread_it_was_asked_for(
    data: dict, expected: str, read: list[tuple[str, str]]
) -> None:
    state = await _answer("Стоит ли менять работу?", data)

    assert read == [(expected, "Стоит ли менять работу?")]
    state.clear.assert_awaited_once()


async def test_too_short_yes_no_question_is_not_read(read: list[tuple[str, str]]) -> None:
    await _answer("да?", {"kind": SpreadKind.YES_NO})

    assert read == []


# --- sending the answer -------------------------------------------------------


def _drawn() -> DrawnSpreadCard:
    card = Card(code="major_17", name_ru="Звезда", arcana=Arcana.MAJOR, suit=None, number=17)
    return DrawnSpreadCard(card=card, is_reversed=False, file_id="star-up")


def _patch_reading(monkeypatch: pytest.MonkeyPatch, answer: YesNoAnswer | Exception) -> list[int]:
    """Fake drawing and AI; returns the sizes of the spreads drawn."""
    sizes = []

    async def fake_draw_spread(session, *, deck_code, size):
        sizes.append(size)
        return [_drawn()]

    async def fake_interpret_yes_no(ai, question, drawn):
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(spread, "draw_spread", fake_draw_spread)
    monkeypatch.setattr(spread, "interpret_yes_no", fake_interpret_yes_no)
    return sizes


async def _read_yes_no(message: MagicMock) -> None:
    await spread._read_yes_no(message, "вопрос", AsyncMock(), MagicMock(), None)


async def test_one_card_is_sent_with_the_answer_in_its_caption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sizes = _patch_reading(monkeypatch, YesNoAnswer(caption="✨ Звезда\n\nДа.", rest=["Ещё."]))
    message = _message()

    await _read_yes_no(message)

    assert sizes == [1]
    message.reply.assert_awaited_once_with(texts.YES_NO_IN_PROGRESS)
    message.answer_photo.assert_awaited_once_with("star-up", caption="✨ Звезда\n\nДа.")
    message.answer.assert_awaited_once_with("Ещё.")
    message.reply.return_value.delete.assert_awaited_once()  # "Вопрос принят…" removed


async def test_no_card_without_the_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_reading(monkeypatch, AIUnavailableError("no provider answered"))
    message = _message()

    await _read_yes_no(message)

    message.answer_photo.assert_not_awaited()
    message.answer.assert_awaited_once_with(texts.SPREAD_AI_UNAVAILABLE)
    message.reply.return_value.delete.assert_awaited_once()
