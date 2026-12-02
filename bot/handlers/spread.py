import logging
from contextlib import suppress

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
from aiogram.utils.chat_action import ChatActionSender
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts
from bot.ai import AIClient, AIUnavailableError
from bot.config import BotSettings
from bot.services.spread import (
    QUESTION_MAX_LENGTH,
    QuestionProblem,
    ReadingsInProgress,
    check_question,
    draw_spread,
    interpret_spread,
    spread_album,
)

router = Router(name="spread")
logger = logging.getLogger(__name__)
_readings = ReadingsInProgress()


class SpreadStates(StatesGroup):
    # Kept in memory: after a restart of the bot the wait is simply forgotten.
    waiting_for_question = State()


_MENU_OR_COMMAND = F.text.in_(texts.MENU_BUTTONS) | F.text.startswith("/")


@router.message(SpreadStates.waiting_for_question, _MENU_OR_COMMAND)
async def cancel_on_menu_or_command(message: Message, state: FSMContext) -> None:
    """A menu button or a command instead of a question: stop waiting and let it through.

    The handlers below still see the old state for this message (aiogram reads it once
    per update), so they have to exclude menu buttons and commands themselves.
    """
    await state.clear()
    raise SkipHandler


@router.message(F.text == texts.BUTTON_SPREAD)
async def handle_spread(message: Message, state: FSMContext) -> None:
    if _readings.is_busy(message.chat.id):
        await message.answer(texts.SPREAD_BUSY)
        return
    await state.set_state(SpreadStates.waiting_for_question)
    await message.answer(texts.SPREAD_ASK_QUESTION)


@router.message(SpreadStates.waiting_for_question, F.text, ~_MENU_OR_COMMAND)
async def handle_question(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    settings: BotSettings,
    ai: AIClient,
) -> None:
    match check_question(message.text):
        case QuestionProblem.TOO_SHORT:
            await message.answer(texts.SPREAD_QUESTION_TOO_SHORT)
        case QuestionProblem.TOO_LONG:
            await message.answer(texts.SPREAD_QUESTION_TOO_LONG.format(limit=QUESTION_MAX_LENGTH))
        case None:
            # Before any await: two quick questions must not both get through.
            if not _readings.start(message.chat.id):
                await message.answer(texts.SPREAD_BUSY)
                return
            try:
                await state.clear()
                await _read_spread(message, session, settings, ai)
            finally:
                _readings.finish(message.chat.id)


async def _read_spread(
    message: Message, session: AsyncSession, settings: BotSettings, ai: AIClient
) -> None:
    """Draw the cards, ask the AI, send the album and the reading."""
    # Shown while the cards are read; deleted once the answer (or an error) is sent.
    waiting = await message.reply(texts.SPREAD_IN_PROGRESS)
    try:
        cards = await draw_spread(session, deck_code=settings.default_deck_code)
        if cards is None:
            await message.answer(texts.SOMETHING_WENT_WRONG)
            return
        # Nothing to write: end the transaction so that no database connection
        # is held while the AI thinks (up to a minute or more).
        await session.commit()

        try:
            # "typing…" in the chat, renewed every few seconds until the answer is ready.
            async with ChatActionSender.typing(bot=message.bot, chat_id=message.chat.id):
                reading = await interpret_spread(ai, message.text, cards)
        except AIUnavailableError:
            await message.answer(texts.SPREAD_AI_UNAVAILABLE)
            return

        # The cards go out only together with the reading, right before it.
        try:
            await message.answer_media_group(spread_album(cards))
        except TelegramBadRequest:
            # E.g. a broken picture in the deck: no reading without the cards.
            logger.exception("Could not send the spread album")
            await message.answer(texts.SOMETHING_WENT_WRONG)
            return
        for part in reading:
            await message.answer(part)
    finally:
        with suppress(TelegramBadRequest):  # already deleted by the user
            await waiting.delete()


@router.message(SpreadStates.waiting_for_question, ~F.text)
async def handle_not_text(message: Message) -> None:
    """A photo, sticker, voice message... while a question is awaited."""
    await message.answer(texts.SPREAD_TEXT_ONLY)
