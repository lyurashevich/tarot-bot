"""Issuing the card of the day: at most one per user per day."""

import logging
import random
import secrets
from dataclasses import dataclass
from datetime import date
from enum import Enum

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot import keyboards
from bot.daily_card_message import build_daily_card_message
from bot.db.models import Card, DailyCard, DailyCardSource, User
from bot.services.deck import get_card_content

_random = secrets.SystemRandom()
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DrawnCard:
    card: Card
    is_reversed: bool
    # False: the user already had a card for that day, and this is that card.
    is_new: bool


async def draw_daily_card(
    session: AsyncSession,
    *,
    user_id: int,
    issue_date: date,
    source: DailyCardSource,
    rng: random.Random = _random,
) -> DrawnCard:
    """Pick a random card and position for the day, or return the one already issued.

    The new card is only flushed, not committed: the caller commits once the user has it.
    Two simultaneous requests are safe: the second waits on the (user_id, issue_date)
    unique key and then gets the card the first one issued.
    """
    card_ids = list(await session.scalars(select(Card.id).order_by(Card.id)))
    card_id = rng.choice(card_ids)
    is_reversed = rng.random() < 0.5

    inserted = await session.scalar(
        insert(DailyCard)
        .values(
            user_id=user_id,
            issue_date=issue_date,
            card_id=card_id,
            is_reversed=is_reversed,
            source=source,
        )
        .on_conflict_do_nothing(index_elements=[DailyCard.user_id, DailyCard.issue_date])
        .returning(DailyCard.id)
    )
    if inserted is not None:
        return DrawnCard(await session.get_one(Card, card_id), is_reversed, is_new=True)

    existing = await session.scalar(
        select(DailyCard).where(DailyCard.user_id == user_id, DailyCard.issue_date == issue_date)
    )
    return DrawnCard(
        await session.get_one(Card, existing.card_id), existing.is_reversed, is_new=False
    )


class IssueResult(Enum):
    SENT = "sent"
    # The user already had a card for that day: nothing is sent.
    ALREADY_HAD = "already_had"
    # The deck lacks the card's picture or description: nothing is sent or stored.
    NO_CONTENT = "no_content"


async def issue_daily_card(
    session: AsyncSession,
    bot: Bot,
    *,
    user: User,
    deck_code: str,
    issue_date: date,
    source: DailyCardSource,
    rng: random.Random = _random,
) -> IssueResult:
    """Draw the user's card of the day and send it to them: the same for the button and
    the broadcast.

    Telegram errors (e.g. the user blocked the bot) are not caught: the session is then
    left without a commit, so the card is not counted as issued.
    """
    drawn = await draw_daily_card(
        session, user_id=user.id, issue_date=issue_date, source=source, rng=rng
    )
    if not drawn.is_new:
        return IssueResult.ALREADY_HAD

    content = await get_card_content(
        session, deck_code=deck_code, card_id=drawn.card.id, is_reversed=drawn.is_reversed
    )
    if content is None:
        # Logged before the rollback: after it the card object can no longer be read.
        logger.error(
            "No image or description for %s (reversed=%s) in deck %r",
            drawn.card.code,
            drawn.is_reversed,
            deck_code,
        )
        await session.rollback()  # do not count a card the user never saw
        return IssueResult.NO_CONTENT

    message = build_daily_card_message(drawn.card.name_ru, drawn.is_reversed, content.description)
    # With the menu: so that users whose saved keyboard is old get the new buttons too
    # (the broadcast reaches them even if they never press /start again).
    await bot.send_photo(
        user.telegram_id,
        content.file_id,
        caption=message.caption,
        reply_markup=keyboards.main_menu(),
    )
    await session.commit()
    if message.rest:
        await bot.send_message(user.telegram_id, message.rest)
    return IssueResult.SENT
