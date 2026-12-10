"""Decks with their own cards (Дриада, Зеркало...): names in spreads, no card of the day."""

import random

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.ai import Completion, Prompt
from bot.ai.prompts import SpreadCard, spread_prompt, yes_no_prompt
from bot.db.models import Arcana, Card, CardDescription, Deck, DeckCardImage
from bot.services.deck import get_card_content, is_daily_card_deck
from bot.services.spread import (
    DrawnSpreadCard,
    draw_spread,
    interpret_spread,
    interpret_yes_no,
)


class FakeAI:
    def __init__(self) -> None:
        self.prompts: list[Prompt] = []

    async def generate(self, prompt: Prompt) -> Completion:
        self.prompts.append(prompt)
        return Completion(text="Ответ.", provider="fake", model="fake-model")


# --- prompts --------------------------------------------------------------------


def test_prompts_name_the_deck_with_own_cards() -> None:
    card = SpreadCard("Дриада", is_reversed=False)

    for prompt in (
        spread_prompt("Что меня ждёт?", [card], deck_name="Таро русских сказок"),
        yes_no_prompt("Он напишет?", card, deck_name="Таро русских сказок"),
    ):
        assert "Колода: Таро русских сказок" in prompt.user
        assert "Дриада — прямое положение" in prompt.user
        assert "Не подгоняй карту под классическую" in prompt.system


def test_prompts_for_the_usual_deck_stay_as_they_were() -> None:
    card = SpreadCard("Звезда", is_reversed=False)

    for prompt in (spread_prompt("Что меня ждёт?", [card]), yes_no_prompt("Он напишет?", card)):
        assert "Колода" not in prompt.user
        assert "Колода" not in prompt.system


# --- readings -------------------------------------------------------------------


def _drawn(name: str, own_name: str | None = None, deck_name: str | None = None):
    card = Card(code="x", name_ru=name, arcana=Arcana.MAJOR, suit=None, number=0)
    return DrawnSpreadCard(card, False, "file", own_name=own_name, deck_name=deck_name)


async def test_spread_is_read_by_the_deck_names() -> None:
    ai = FakeAI()
    cards = [
        _drawn("Справедливость", "Дриада", "Таро русских сказок"),
        _drawn("Мир", "Шар", "Таро русских сказок"),
    ]

    await interpret_spread(ai, "Что меня ждёт?", cards)

    [prompt] = ai.prompts
    assert "1. Дриада — прямое" in prompt.user
    assert "2. Шар — прямое" in prompt.user
    assert "Справедливость" not in prompt.user
    assert "Колода: Таро русских сказок" in prompt.user


async def test_yes_no_shows_and_reads_the_deck_name() -> None:
    ai = FakeAI()

    answer = await interpret_yes_no(
        ai, "Он напишет?", _drawn("Колесо Фортуны", "Зеркало", "Таро Манара")
    )

    assert answer.caption.startswith("✨ <b>Зеркало</b>")
    assert "Выпавшая карта: Зеркало" in ai.prompts[0].user


async def test_usual_deck_reading_uses_the_usual_name() -> None:
    ai = FakeAI()

    answer = await interpret_yes_no(ai, "Он напишет?", _drawn("Звезда"))

    assert answer.caption.startswith("✨ <b>Звезда</b>")
    assert "Колода" not in ai.prompts[0].user


# --- database -------------------------------------------------------------------


async def _add_deck(
    session: AsyncSession, code: str, *, for_daily_card: bool, own_names: bool
) -> list[Card]:
    deck = Deck(code=code, name=f"Колода {code}", for_daily_card=for_daily_card)
    session.add(deck)
    await session.flush()
    cards = list(await session.scalars(select(Card)))
    for card in cards:
        session.add(
            DeckCardImage(
                deck_id=deck.id,
                card_id=card.id,
                file_id_upright=f"{card.code}-up",
                file_id_reversed=f"{card.code}-down",
                card_name=f"Своя {card.code}" if own_names else None,
            )
        )
    await session.flush()
    return cards


async def test_spread_from_a_deck_with_own_cards_carries_their_names(
    session: AsyncSession,
) -> None:
    await _add_deck(session, "own", for_daily_card=False, own_names=True)

    cards = await draw_spread(session, deck_code="own", rng=random.Random(1))

    assert all(drawn.name == f"Своя {drawn.card.code}" for drawn in cards)
    assert all(drawn.deck_name == "Колода own" for drawn in cards)


async def test_spread_from_the_usual_deck_has_no_deck_name(session: AsyncSession) -> None:
    await _add_deck(session, "usual", for_daily_card=True, own_names=False)

    cards = await draw_spread(session, deck_code="usual", rng=random.Random(1))

    assert all(drawn.name == drawn.card.name_ru for drawn in cards)
    assert all(drawn.deck_name is None for drawn in cards)


async def test_deck_with_own_cards_gives_no_card_of_the_day(session: AsyncSession) -> None:
    [card, *_] = await _add_deck(session, "own", for_daily_card=False, own_names=True)
    session.add(CardDescription(card_id=card.id, is_reversed=False, text="описание"))
    await session.flush()

    content = await get_card_content(session, deck_code="own", card_id=card.id, is_reversed=False)

    assert content is None
    assert not await is_daily_card_deck(session, "own")


async def test_usual_deck_is_fit_for_the_card_of_the_day(session: AsyncSession) -> None:
    await _add_deck(session, "usual", for_daily_card=True, own_names=False)

    assert await is_daily_card_deck(session, "usual")
    assert not await is_daily_card_deck(session, "no_such_deck")
