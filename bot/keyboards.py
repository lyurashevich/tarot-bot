from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from bot import texts
from bot.db.models import Deck


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=texts.BUTTON_DAILY_CARD),
                KeyboardButton(text=texts.BUTTON_SPREAD),
            ],
            [
                KeyboardButton(text=texts.BUTTON_YES_NO),
                KeyboardButton(text=texts.BUTTON_SUBSCRIPTION),
            ],
            [KeyboardButton(text=texts.BUTTON_DECK)],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


class SubscriptionCallback(CallbackData, prefix="sub"):
    # The state to set, not a toggle: a button in an old message still does what it says.
    subscribe: bool


def subscription(is_subscribed: bool) -> InlineKeyboardMarkup:
    subscribe = not is_subscribed
    text = texts.BUTTON_SUBSCRIBE if subscribe else texts.BUTTON_UNSUBSCRIBE
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=text, callback_data=SubscriptionCallback(subscribe=subscribe).pack()
                )
            ]
        ]
    )


class DeckCallback(CallbackData, prefix="deck"):
    code: str


class AdultCallback(CallbackData, prefix="adult"):
    # The 18+ deck the answer is about; confirmed=False: back to the list of decks.
    code: str
    confirmed: bool


def decks(options: list[Deck], current_code: str | None) -> InlineKeyboardMarkup:
    """One deck per row, the current one with a check mark."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=texts.deck_button(
                        deck.name, is_current=deck.code == current_code, is_adult=deck.is_adult
                    ),
                    callback_data=DeckCallback(code=deck.code).pack(),
                )
            ]
            for deck in options
        ]
    )


def adult_confirmation(deck_code: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=texts.BUTTON_ADULT_YES,
                    callback_data=AdultCallback(code=deck_code, confirmed=True).pack(),
                ),
                InlineKeyboardButton(
                    text=texts.BUTTON_ADULT_CANCEL,
                    callback_data=AdultCallback(code=deck_code, confirmed=False).pack(),
                ),
            ]
        ]
    )
