"""Choosing the deck of the spreads: which decks, whose deck, 18+, the deck screen."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot import keyboards, texts
from bot.db.models import Card, Deck, DeckCardImage, User
from bot.handlers import deck as deck_handlers
from bot.keyboards import AdultCallback, DeckCallback
from bot.services.deck import (
    PREVIEW_CARD_CODES,
    choose_deck,
    get_user_deck,
    list_decks,
    preview_file_ids,
)
from bot.services.users import register_user


async def _add_deck(
    session: AsyncSession, code: str, *, is_adult: bool = False, complete: bool = True
) -> Deck:
    deck = Deck(code=code, name=f"Колода {code}", is_adult=is_adult)
    session.add(deck)
    await session.flush()
    cards = list(await session.scalars(select(Card).order_by(Card.id)))
    for card in cards if complete else cards[:-1]:
        session.add(
            DeckCardImage(
                deck_id=deck.id,
                card_id=card.id,
                file_id_upright=f"{code}:{card.code}",
                file_id_reversed=f"{code}:{card.code}:r",
            )
        )
    await session.flush()
    return deck


@pytest.fixture
async def user(session: AsyncSession) -> User:
    return await register_user(session, telegram_id=7_300_000_001, first_name="Лиза", username=None)


# --- service ----------------------------------------------------------------------


async def test_only_complete_decks_can_be_chosen(session: AsyncSession) -> None:
    usual = await _add_deck(session, "usual")
    await _add_deck(session, "broken", complete=False)
    adult = await _add_deck(session, "adult", is_adult=True)

    assert [deck.code for deck in await list_decks(session)] == [usual.code, adult.code]


async def test_user_without_a_choice_gets_the_default_deck(
    session: AsyncSession, user: User
) -> None:
    await _add_deck(session, "usual")

    assert (await get_user_deck(session, user, "usual")).code == "usual"


async def test_chosen_deck_is_the_users_one(session: AsyncSession, user: User) -> None:
    await _add_deck(session, "usual")
    fairy = await _add_deck(session, "fairy")

    await choose_deck(session, user, fairy)

    session.expunge_all()
    stored = await session.get(User, user.id)
    assert (await get_user_deck(session, stored, "usual")).code == "fairy"


async def test_removed_deck_falls_back_to_the_default(session: AsyncSession, user: User) -> None:
    await _add_deck(session, "usual")
    fairy = await _add_deck(session, "fairy")
    await choose_deck(session, user, fairy)

    await session.delete(fairy)
    await session.flush()
    await session.refresh(user)

    assert user.deck_id is None
    assert (await get_user_deck(session, user, "usual")).code == "usual"


async def test_adult_deck_needs_the_confirmation(session: AsyncSession, user: User) -> None:
    adult = await _add_deck(session, "adult", is_adult=True)

    with pytest.raises(ValueError):
        await choose_deck(session, user, adult)
    assert user.deck_id is None

    user.adult_confirmed = True
    await choose_deck(session, user, adult)
    assert user.deck_id == adult.id


async def test_preview_shows_the_fixed_cards_upright(session: AsyncSession) -> None:
    fairy = await _add_deck(session, "fairy")

    assert await preview_file_ids(session, fairy) == [
        f"fairy:{code}" for code in PREVIEW_CARD_CODES
    ]


def test_deck_buttons_mark_the_current_and_adult_decks() -> None:
    options = [
        Deck(code="usual", name="Райдер–Уэйт", is_adult=False),
        Deck(code="adult", name="Манара", is_adult=True),
    ]

    rows = keyboards.decks(options, current_code="usual").inline_keyboard

    assert [row[0].text for row in rows] == ["✓ Райдер–Уэйт", "Манара 🔞"]
    assert DeckCallback.unpack(rows[1][0].callback_data).code == "adult"


def test_main_menu_has_the_deck_button() -> None:
    buttons = [button.text for row in keyboards.main_menu().keyboard for button in row]

    assert texts.BUTTON_DECK in buttons
    assert texts.BUTTON_DECK in texts.MENU_BUTTONS


# --- handlers ---------------------------------------------------------------------


def _callback() -> MagicMock:
    callback = MagicMock()
    callback.answer = AsyncMock()
    callback.from_user.id = 7_300_000_001
    callback.bot.send_media_group = AsyncMock()
    callback.bot.send_message = AsyncMock()
    # Not an aiogram Message: the handler sends a new message instead of editing.
    callback.message = None
    return callback


@pytest.fixture
def settings() -> MagicMock:
    settings = MagicMock()
    settings.default_deck_code = "usual"
    return settings


async def test_choosing_a_deck_sends_its_preview(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "usual")
    await _add_deck(session, "fairy")
    callback = _callback()

    await deck_handlers.handle_deck_button(
        callback, DeckCallback(code="fairy"), session, user, settings
    )

    assert (await get_user_deck(session, user, "usual")).code == "fairy"
    [(chat_id, album), _] = callback.bot.send_media_group.await_args
    assert chat_id == user.telegram_id
    assert [photo.media for photo in album] == [f"fairy:{code}" for code in PREVIEW_CARD_CODES]
    assert "Колода fairy" in album[0].caption
    callback.answer.assert_awaited()


async def test_adult_deck_asks_for_the_age_first(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "usual")
    await _add_deck(session, "adult", is_adult=True)
    callback = _callback()

    await deck_handlers.handle_deck_button(
        callback, DeckCallback(code="adult"), session, user, settings
    )

    assert user.deck_id is None
    callback.bot.send_media_group.assert_not_awaited()
    [_, text], kwargs = callback.bot.send_message.await_args
    assert "18" in text
    [[yes, cancel]] = kwargs["reply_markup"].inline_keyboard
    assert AdultCallback.unpack(yes.callback_data) == AdultCallback(code="adult", confirmed=True)
    assert AdultCallback.unpack(cancel.callback_data).confirmed is False


async def test_confirming_the_age_chooses_the_deck_and_is_remembered(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "usual")
    adult = await _add_deck(session, "adult", is_adult=True)

    await deck_handlers.handle_adult_button(
        _callback(), AdultCallback(code="adult", confirmed=True), session, user, settings
    )
    assert (user.adult_confirmed, user.deck_id) == (True, adult.id)

    # Back to another deck and then again to the 18+ one: no second question.
    await deck_handlers.handle_deck_button(
        _callback(), DeckCallback(code="usual"), session, user, settings
    )
    callback = _callback()
    await deck_handlers.handle_deck_button(
        callback, DeckCallback(code="adult"), session, user, settings
    )
    assert user.deck_id == adult.id
    callback.bot.send_media_group.assert_awaited_once()


async def test_cancel_keeps_the_deck_and_shows_the_list(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "usual")
    await _add_deck(session, "adult", is_adult=True)
    callback = _callback()

    await deck_handlers.handle_adult_button(
        callback, AdultCallback(code="adult", confirmed=False), session, user, settings
    )

    assert (user.adult_confirmed, user.deck_id) == (False, None)
    [_, text], _ = callback.bot.send_message.await_args
    assert "Колода usual" in text


async def test_unknown_deck_is_refused(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "usual")
    callback = _callback()

    await deck_handlers.handle_deck_button(
        callback, DeckCallback(code="gone"), session, user, settings
    )

    assert user.deck_id is None
    callback.answer.assert_awaited_once_with(texts.DECK_UNAVAILABLE, show_alert=True)


async def test_chosen_deck_that_lost_pictures_falls_back_to_the_default(
    session: AsyncSession, user: User
) -> None:
    await _add_deck(session, "usual")
    fairy = await _add_deck(session, "fairy")
    await choose_deck(session, user, fairy)

    image = await session.scalar(select(DeckCardImage).where(DeckCardImage.deck_id == fairy.id))
    await session.delete(image)
    await session.flush()

    assert (await get_user_deck(session, user, "usual")).code == "usual"


async def test_second_tap_on_the_current_deck_sends_no_preview(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "usual")
    await _add_deck(session, "fairy")
    await deck_handlers.handle_deck_button(
        _callback(), DeckCallback(code="fairy"), session, user, settings
    )
    callback = _callback()

    await deck_handlers.handle_deck_button(
        callback, DeckCallback(code="fairy"), session, user, settings
    )

    callback.bot.send_media_group.assert_not_awaited()
    callback.answer.assert_awaited_once_with()


async def test_broken_preview_keeps_the_choice(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "usual")
    fairy = await _add_deck(session, "fairy")
    callback = _callback()
    callback.bot.send_media_group.side_effect = TelegramBadRequest(
        method=MagicMock(), message="wrong file identifier"
    )

    await deck_handlers.handle_deck_button(
        callback, DeckCallback(code="fairy"), session, user, settings
    )

    assert user.deck_id == fairy.id
    callback.answer.assert_awaited_once_with()


async def test_button_stops_spinning_even_if_the_message_cannot_be_updated(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "usual")
    callback = _callback()
    callback.bot.send_message.side_effect = TelegramBadRequest(
        method=MagicMock(), message="chat not found"
    )

    with pytest.raises(TelegramBadRequest):
        await deck_handlers.handle_deck_button(
            callback, DeckCallback(code="usual"), session, user, settings
        )

    callback.answer.assert_awaited_once_with()


async def test_without_the_default_deck_the_screen_just_offers_the_list(
    session: AsyncSession, user: User, settings: MagicMock
) -> None:
    await _add_deck(session, "fairy")
    settings.default_deck_code = "no_such_deck"
    message = MagicMock()
    message.answer = AsyncMock()

    await deck_handlers.handle_deck_menu(message, session, user, settings)

    [text], kwargs = message.answer.await_args
    assert text == texts.DECK_CHOOSE
    [[button]] = kwargs["reply_markup"].inline_keyboard
    assert button.text == "Колода fairy"
