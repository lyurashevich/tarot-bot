from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, String, false
from sqlalchemy.orm import Mapped, mapped_column

from bot.db.base import Base
from bot.db.models.mixins import TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "is_subscribed = (subscribed_at IS NOT NULL)", name="subscribed_at_matches"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Telegram ids do not fit into a 32-bit integer.
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    first_name: Mapped[str] = mapped_column(String)
    username: Mapped[str | None] = mapped_column(String)
    is_subscribed: Mapped[bool] = mapped_column(default=False, server_default=false())
    # When the current subscription started; empty when not subscribed. Someone who
    # subscribes after today's broadcast gets the first card tomorrow.
    subscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
