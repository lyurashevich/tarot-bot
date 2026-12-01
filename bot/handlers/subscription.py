from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot import keyboards, texts
from bot.config import BotSettings
from bot.db.models import User
from bot.keyboards import SubscriptionCallback
from bot.services.subscription import set_subscription

router = Router(name="subscription")


@router.message(F.text == texts.BUTTON_SUBSCRIPTION)
async def handle_subscription_menu(message: Message, user: User, settings: BotSettings) -> None:
    await message.answer(
        texts.subscription_status(user.is_subscribed, settings.broadcast_time),
        reply_markup=keyboards.subscription(user.is_subscribed),
    )


@router.callback_query(SubscriptionCallback.filter())
async def handle_subscription_button(
    callback: CallbackQuery,
    callback_data: SubscriptionCallback,
    session: AsyncSession,
    user: User,
    settings: BotSettings,
) -> None:
    await set_subscription(session, user, callback_data.subscribe)

    text = texts.subscription_status(user.is_subscribed, settings.broadcast_time)
    markup = keyboards.subscription(user.is_subscribed)
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as error:
            # A double click: the message already shows this state.
            if "message is not modified" not in error.message:
                raise
    elif callback.bot is not None:
        # The message is too old to edit (Telegram allows 48 hours): send a new one.
        await callback.bot.send_message(callback.from_user.id, text, reply_markup=markup)
    await callback.answer()
