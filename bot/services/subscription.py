"""Subscription to the daily card broadcast."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import User


async def set_subscription(
    session: AsyncSession, user: User, subscribed: bool, *, now: datetime | None = None
) -> None:
    """Turn the subscription on or off. Repeating the same choice changes nothing:
    in particular, subscribing again keeps the original subscription time."""
    if subscribed and not user.is_subscribed:
        user.is_subscribed = True
        user.subscribed_at = now or datetime.now(UTC)
    elif not subscribed and user.is_subscribed:
        user.is_subscribed = False
        user.subscribed_at = None
    await session.commit()
