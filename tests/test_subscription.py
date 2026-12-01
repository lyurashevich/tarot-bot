from datetime import UTC, datetime, time

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot import keyboards, texts
from bot.db.models import User
from bot.keyboards import SubscriptionCallback
from bot.services.subscription import set_subscription
from bot.services.users import register_user

MORNING = datetime(2026, 11, 23, 6, 0, tzinfo=UTC)
EVENING = datetime(2026, 11, 23, 15, 0, tzinfo=UTC)


@pytest.fixture
async def user(session: AsyncSession) -> User:
    return await register_user(session, telegram_id=7_200_000_001, first_name="Лиза", username=None)


async def _stored(session: AsyncSession, user: User) -> User:
    session.expunge_all()  # read back from the database, not from the session cache
    return await session.scalar(select(User).where(User.id == user.id))


async def test_new_user_is_not_subscribed(session: AsyncSession, user: User) -> None:
    assert (user.is_subscribed, user.subscribed_at) == (False, None)


async def test_subscribe_stores_the_time(session: AsyncSession, user: User) -> None:
    await set_subscription(session, user, True, now=MORNING)

    stored = await _stored(session, user)
    assert (stored.is_subscribed, stored.subscribed_at) == (True, MORNING)


async def test_subscribing_again_keeps_the_first_time(session: AsyncSession, user: User) -> None:
    await set_subscription(session, user, True, now=MORNING)
    await set_subscription(session, user, True, now=EVENING)

    assert (await _stored(session, user)).subscribed_at == MORNING


async def test_unsubscribe_clears_the_time(session: AsyncSession, user: User) -> None:
    await set_subscription(session, user, True, now=MORNING)
    await set_subscription(session, user, False)

    stored = await _stored(session, user)
    assert (stored.is_subscribed, stored.subscribed_at) == (False, None)


async def test_database_rejects_subscription_without_time(
    session: AsyncSession, user: User
) -> None:
    user.is_subscribed = True
    with pytest.raises(IntegrityError):
        await session.flush()


@pytest.mark.parametrize("is_subscribed", [False, True])
def test_status_and_button_match(is_subscribed: bool) -> None:
    text = texts.subscription_status(is_subscribed, time(9, 0))
    [[button]] = keyboards.subscription(is_subscribed).inline_keyboard

    assert "в 9:00 по Минску" in text
    assert ("включена" in text) is is_subscribed
    assert button.text == (texts.BUTTON_UNSUBSCRIBE if is_subscribed else texts.BUTTON_SUBSCRIBE)
    # The button sets the opposite state.
    assert SubscriptionCallback.unpack(button.callback_data).subscribe is not is_subscribed
