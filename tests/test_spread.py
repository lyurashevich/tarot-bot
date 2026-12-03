import random
from datetime import datetime

import pytest
from aiogram import Bot, Dispatcher, F, Router
from aiogram.fsm.storage.base import StorageKey
from aiogram.types import Chat, Message, Update, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts
from bot.db.models import Card, Deck, DeckCardImage
from bot.handlers import spread
from bot.services.spread import (
    QuestionProblem,
    ReadingsInProgress,
    check_question,
    draw_spread,
    spread_album,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Что мне ждать от новой работы?", None),
        ("абвг", QuestionProblem.TOO_SHORT),
        ("абвгд", None),
        ("а" * 500, None),
        ("а" * 501, QuestionProblem.TOO_LONG),
        ("   абвг   ", QuestionProblem.TOO_SHORT),  # spaces around do not count
        ("  " + "а" * 500 + "\n", None),
        ("      ", QuestionProblem.TOO_SHORT),
    ],
    ids=["normal", "4", "5", "500", "501", "padded-4", "padded-500", "only-spaces"],
)
def test_check_question(text: str, expected: QuestionProblem | None) -> None:
    assert check_question(text) is expected


def test_question_without_upper_limit() -> None:
    assert check_question("а" * 2000, max_length=None) is None
    assert check_question("абвг", max_length=None) is QuestionProblem.TOO_SHORT


# --- routing while a question is awaited ------------------------------------


async def test_menu_button_cancels_waiting_and_reaches_its_handler() -> None:
    calls = []
    daily_card = Router(name="fake_daily_card")

    @daily_card.message(F.text == texts.BUTTON_DAILY_CARD)
    async def handle_daily_card(message: Message) -> None:
        calls.append(message.text)

    bot = Bot("42:TEST")  # never contacted: no handler here sends anything
    dispatcher = Dispatcher()
    dispatcher.include_router(spread.router)
    dispatcher.include_router(daily_card)
    key = StorageKey(bot_id=42, chat_id=1, user_id=1)
    await dispatcher.storage.set_state(key, spread.SpreadStates.waiting_for_question)
    message = Message(
        message_id=1,
        date=datetime.now(),
        chat=Chat(id=1, type="private"),
        from_user=User(id=1, is_bot=False, first_name="Лиза"),
        text=texts.BUTTON_DAILY_CARD,
    )
    try:
        await dispatcher.feed_update(bot, Update(update_id=1, message=message))
    finally:
        await bot.session.close()

    assert calls == [texts.BUTTON_DAILY_CARD]
    assert await dispatcher.storage.get_state(key) is None


# --- draw_spread --------------------------------------------------------------


async def _add_deck(session: AsyncSession, *, without: str | None = None) -> None:
    """A deck with pictures "<code>-up" / "<code>-down" for every card (except `without`)."""
    deck = Deck(code="test_deck", name="Тестовая")
    session.add(deck)
    await session.flush()
    for card in await session.scalars(select(Card)):
        if card.code != without:
            session.add(
                DeckCardImage(
                    deck_id=deck.id,
                    card_id=card.id,
                    file_id_upright=f"{card.code}-up",
                    file_id_reversed=f"{card.code}-down",
                )
            )
    await session.flush()


async def test_spread_has_three_different_cards_in_both_positions(
    session: AsyncSession,
) -> None:
    await _add_deck(session)
    rng = random.Random(7)
    seen_cards, seen_positions = set(), set()

    for _ in range(300):
        cards = await draw_spread(session, deck_code="test_deck", rng=rng)
        assert len(cards) == 3
        assert len({drawn.card.id for drawn in cards}) == 3
        seen_cards.update(drawn.card.id for drawn in cards)
        seen_positions.update(drawn.is_reversed for drawn in cards)

    assert len(seen_cards) > 70
    assert seen_positions == {False, True}


async def test_picture_matches_position(session: AsyncSession) -> None:
    await _add_deck(session)

    for seed in range(20):
        for drawn in await draw_spread(session, deck_code="test_deck", rng=random.Random(seed)):
            suffix = "down" if drawn.is_reversed else "up"
            assert drawn.file_id == f"{drawn.card.code}-{suffix}"


async def test_same_seed_gives_the_same_spread(session: AsyncSession) -> None:
    await _add_deck(session)

    first = await draw_spread(session, deck_code="test_deck", rng=random.Random(1))
    second = await draw_spread(session, deck_code="test_deck", rng=random.Random(1))

    assert first == second


async def test_missing_picture_gives_no_spread(session: AsyncSession) -> None:
    await _add_deck(session, without="major_00")
    rng = random.Random(3)

    results = [await draw_spread(session, deck_code="test_deck", rng=rng) for _ in range(200)]

    # The Fool is drawn sometimes; then there is no spread instead of a narrowed deck.
    assert None in results
    assert any(result is not None for result in results)


async def test_unknown_deck_gives_no_spread(session: AsyncSession) -> None:
    assert await draw_spread(session, deck_code="no_such_deck") is None


async def test_yes_no_spread_has_one_card_in_both_positions(session: AsyncSession) -> None:
    await _add_deck(session)
    rng = random.Random(11)

    spreads = [
        await draw_spread(session, deck_code="test_deck", size=1, rng=rng) for _ in range(50)
    ]

    assert all(len(cards) == 1 for cards in spreads)
    assert {cards[0].is_reversed for cards in spreads} == {False, True}


# --- spread_album -------------------------------------------------------------


async def test_album_shows_the_drawn_pictures_in_order(session: AsyncSession) -> None:
    await _add_deck(session)
    cards = await draw_spread(session, deck_code="test_deck", rng=random.Random(5))

    album = spread_album(cards)

    assert [photo.media for photo in album] == [drawn.file_id for drawn in cards]
    assert all(photo.caption is None for photo in album)


# --- one reading at a time ----------------------------------------------------


def test_second_reading_for_the_same_user_is_refused() -> None:
    readings = ReadingsInProgress()

    assert readings.start(1)
    assert readings.is_busy(1)
    assert not readings.start(1)
    assert readings.start(2)  # other users are not affected


def test_user_can_ask_again_after_the_reading() -> None:
    readings = ReadingsInProgress()
    readings.start(1)

    readings.finish(1)

    assert not readings.is_busy(1)
    assert readings.start(1)
