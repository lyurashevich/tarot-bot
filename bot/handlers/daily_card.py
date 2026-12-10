from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot import clock, keyboards, texts
from bot.config import BotSettings
from bot.db.models import DailyCardSource, User
from bot.services.daily_card import IssueResult, issue_daily_card

router = Router(name="daily_card")


@router.message(F.text == texts.BUTTON_DAILY_CARD)
async def handle_daily_card(
    message: Message, session: AsyncSession, user: User, settings: BotSettings
) -> None:
    result = await issue_daily_card(
        session,
        message.bot,
        user=user,
        deck_code=settings.daily_card_deck_code,
        issue_date=clock.today(settings.timezone),
        source=DailyCardSource.MANUAL,
    )
    match result:
        case IssueResult.ALREADY_HAD:
            await message.answer(texts.DAILY_CARD_ALREADY_DRAWN, reply_markup=keyboards.main_menu())
        case IssueResult.NO_CONTENT:
            await message.answer(texts.SOMETHING_WENT_WRONG)
