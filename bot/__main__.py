import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bot.ai import build_ai_client
from bot.bot_profile import update_bot_profile
from bot.config import (
    AISettings,
    BotSettings,
    SpeechSettings,
    get_bot_settings,
    get_database_settings,
)
from bot.db import create_engine, create_session_factory
from bot.handlers import build_router
from bot.middlewares import DbSessionMiddleware, UserMiddleware
from bot.services.deck import find_missing_content, is_daily_card_deck
from bot.services.speech import Transcriber

logger = logging.getLogger(__name__)


async def warn_about_missing_content(
    session_factory: async_sessionmaker[AsyncSession], settings: BotSettings
) -> None:
    daily_deck, spread_deck = settings.daily_card_deck_code, settings.default_deck_code
    async with session_factory() as session:
        missing = await find_missing_content(session, daily_deck)
        spread_images = (await find_missing_content(session, spread_deck)).images
        daily_deck_fits = await is_daily_card_deck(session, daily_deck)
    for deck_code, images in {daily_deck: missing.images, spread_deck: spread_images}.items():
        if images:
            logger.warning(
                "Deck %r lacks %d card images: run scripts/import_deck.py", deck_code, images
            )
    if not daily_deck_fits:
        logger.warning(
            "DAILY_CARD_DECK_CODE=%r is not a deck with the usual cards: "
            "the card of the day will not work",
            daily_deck,
        )
    if missing.descriptions:
        logger.warning(
            "%d card descriptions are missing: run scripts/generate_descriptions.py",
            missing.descriptions,
        )


async def main() -> None:
    settings = get_bot_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    engine = create_engine(get_database_settings().url)
    session_factory = create_session_factory(engine)
    ai = build_ai_client(AISettings())
    # Loaded before polling starts, so that the first voice message does not wait for it.
    transcriber = await asyncio.to_thread(Transcriber.load, SpeechSettings())

    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    # Workflow data: handlers can ask for `settings`, `ai` and `transcriber` as arguments.
    dispatcher = Dispatcher(settings=settings, ai=ai, transcriber=transcriber)
    # Outer middlewares run for every update, in this order: session first, then the user.
    dispatcher.update.outer_middleware(DbSessionMiddleware(session_factory))
    dispatcher.update.outer_middleware(UserMiddleware())
    dispatcher.include_router(build_router())

    try:
        await warn_about_missing_content(session_factory, settings)
        await update_bot_profile(bot)
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()
        await ai.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
