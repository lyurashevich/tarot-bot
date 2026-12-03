from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from bot import texts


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
