"""Choosing the deck of the spreads: a list of decks, a preview, an 18+ confirmation."""

import html
import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InputMediaPhoto, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot import keyboards, texts
from bot.config import BotSettings
from bot.db.models import Deck, User
from bot.keyboards import AdultCallback, DeckCallback
from bot.services.deck import (
    choose_deck,
    confirm_adult,
    get_user_deck,
    list_decks,
    preview_file_ids,
)

router = Router(name="deck")
logger = logging.getLogger(__name__)


async def _deck_list(
    session: AsyncSession, user: User, settings: BotSettings
) -> tuple[str, InlineKeyboardMarkup]:
    current = await get_user_deck(session, user, settings.default_deck_code)
    if current is None:
        # Not even the default deck is there: just the list, without a current one.
        text, current_code = texts.DECK_CHOOSE, None
    else:
        text = texts.DECK_CURRENT.format(deck=html.escape(current.name, quote=False))
        current_code = current.code
    return text, keyboards.decks(await list_decks(session), current_code)


@router.message(F.text == texts.BUTTON_DECK)
async def handle_deck_menu(
    message: Message, session: AsyncSession, user: User, settings: BotSettings
) -> None:
    text, markup = await _deck_list(session, user, settings)
    await message.answer(text, reply_markup=markup)


@router.callback_query(DeckCallback.filter())
async def handle_deck_button(
    callback: CallbackQuery,
    callback_data: DeckCallback,
    session: AsyncSession,
    user: User,
    settings: BotSettings,
) -> None:
    deck = await _find_deck(session, callback_data.code)
    if deck is None:
        await callback.answer(texts.DECK_UNAVAILABLE, show_alert=True)
        return
    # Answered first: the button stops spinning even if updating the message fails.
    await callback.answer()
    if deck.is_adult and not user.adult_confirmed:
        name = html.escape(deck.name, quote=False)
        await _show(
            callback,
            texts.DECK_ADULT_CONFIRM.format(deck=name),
            keyboards.adult_confirmation(deck.code),
        )
        return
    await _choose(callback, session, user, settings, deck)


@router.callback_query(AdultCallback.filter())
async def handle_adult_button(
    callback: CallbackQuery,
    callback_data: AdultCallback,
    session: AsyncSession,
    user: User,
    settings: BotSettings,
) -> None:
    if not callback_data.confirmed:
        await callback.answer()
        text, markup = await _deck_list(session, user, settings)
        await _show(callback, text, markup)
        return
    deck = await _find_deck(session, callback_data.code)
    if deck is None:
        await callback.answer(texts.DECK_UNAVAILABLE, show_alert=True)
        return
    await callback.answer()
    await confirm_adult(session, user)
    await _choose(callback, session, user, settings, deck)


async def _find_deck(session: AsyncSession, code: str) -> Deck | None:
    """The deck if it can still be chosen (an old button may name a removed one)."""
    return next((deck for deck in await list_decks(session) if deck.code == code), None)


async def _choose(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: BotSettings,
    deck: Deck,
) -> None:
    """Make the deck the user's one, update the list and send a few of its cards.

    The deck that is already the user's one (a second tap) is not shown again.
    """
    current = await get_user_deck(session, user, settings.default_deck_code)
    is_new_choice = current is None or current.id != deck.id
    await choose_deck(session, user, deck)
    text, markup = await _deck_list(session, user, settings)
    await _show(callback, text, markup)
    if is_new_choice:
        await _send_preview(callback, session, deck)


async def _send_preview(callback: CallbackQuery, session: AsyncSession, deck: Deck) -> None:
    file_ids = await preview_file_ids(session, deck)
    if not file_ids or callback.bot is None:
        return
    caption = texts.DECK_CHOSEN.format(deck=html.escape(deck.name, quote=False))
    album = [
        InputMediaPhoto(media=file_id, caption=caption if index == 0 else None)
        for index, file_id in enumerate(file_ids)
    ]
    try:
        await callback.bot.send_media_group(callback.from_user.id, album)
    except TelegramBadRequest:
        # E.g. a broken picture in the deck: the deck is chosen anyway, the list shows it.
        logger.exception("Could not send the preview of deck %r", deck.code)


async def _show(callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    """Put the text into the message with the buttons, or send it anew if that is too old."""
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as error:
            # The same deck chosen again: the message already shows it.
            if "message is not modified" not in error.message:
                raise
    elif callback.bot is not None:
        # Telegram allows editing for 48 hours only.
        await callback.bot.send_message(callback.from_user.id, text, reply_markup=markup)
