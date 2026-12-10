import html
import logging
from contextlib import suppress
from enum import StrEnum

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
from aiogram.utils.chat_action import ChatActionSender
from sqlalchemy.ext.asyncio import AsyncSession

from bot import keyboards, texts
from bot.ai import AIClient, AIUnavailableError
from bot.config import BotSettings
from bot.db.models import User
from bot.services.deck import get_user_deck
from bot.services.speech import Transcriber
from bot.services.spread import (
    QUESTION_MAX_LENGTH,
    QuestionProblem,
    ReadingsInProgress,
    check_question,
    draw_spread,
    interpret_spread,
    interpret_yes_no,
    spread_album,
)

# A voice question is limited in seconds, not by the 500 characters of a typed one:
# a minute of speech is up to ~1000 characters, still a fine size for the AI.
VOICE_MIN_SECONDS = 2
VOICE_MAX_SECONDS = 60
# More than a minute of real speech can give: Whisper got stuck repeating a phrase.
VOICE_TEXT_MAX_LENGTH = 1500

router = Router(name="spread")
logger = logging.getLogger(__name__)
_readings = ReadingsInProgress()


class SpreadStates(StatesGroup):
    # Kept in memory: after a restart of the bot the wait is simply forgotten.
    # Which spread the question is for is kept in the state data under "kind".
    waiting_for_question = State()


class SpreadKind(StrEnum):
    THREE_CARDS = "three_cards"
    YES_NO = "yes_no"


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
    await _wait_for_question(message, state, SpreadKind.THREE_CARDS, texts.SPREAD_ASK_QUESTION)


@router.message(F.text == texts.BUTTON_YES_NO)
async def handle_yes_no(message: Message, state: FSMContext) -> None:
    await _wait_for_question(message, state, SpreadKind.YES_NO, texts.YES_NO_ASK_QUESTION)


async def _wait_for_question(
    message: Message, state: FSMContext, kind: SpreadKind, ask_text: str
) -> None:
    # One reading at a time, whatever the spread.
    if _readings.is_busy(message.chat.id):
        await message.answer(texts.SPREAD_BUSY)
        return
    # Data first: a question can never see the waiting state without its kind,
    # even with a storage where every call is a separate round trip.
    await state.set_data({"kind": kind})
    await state.set_state(SpreadStates.waiting_for_question)
    # With the menu: refreshes an old saved keyboard (e.g. one without «Колода»).
    await message.answer(ask_text, reply_markup=keyboards.main_menu())


@router.message(SpreadStates.waiting_for_question, F.text, ~_MENU_OR_COMMAND)
async def handle_question(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    settings: BotSettings,
    ai: AIClient,
    user: User,
) -> None:
    await _answer_question(message, message.text, state, session, settings, ai, user)


@router.message(SpreadStates.waiting_for_question, F.voice)
async def handle_voice_question(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    settings: BotSettings,
    ai: AIClient,
    transcriber: Transcriber,
    user: User,
) -> None:
    """A question as a voice message: recognize it, show the text, then as a typed question."""
    # Checked before downloading: Telegram tells the length of the voice message.
    duration = message.voice.duration
    if duration < VOICE_MIN_SECONDS:
        await message.answer(texts.VOICE_TOO_SHORT)
        return
    if duration > VOICE_MAX_SECONDS:
        await message.answer(texts.VOICE_TOO_LONG.format(limit=VOICE_MAX_SECONDS))
        return
    # Not worth recognizing a question that cannot be read now anyway.
    if _readings.is_busy(message.chat.id):
        await message.answer(texts.SPREAD_BUSY)
        return

    # Which spread the question is for, to make sure it is still the same after recognition.
    asked_for = await state.get_data()
    try:
        async with ChatActionSender.typing(bot=message.bot, chat_id=message.chat.id):
            audio = await message.bot.download(message.voice)
            question = await transcriber.transcribe(audio)
    except Exception:
        # Download or decoding failed (a broken file, Telegram unavailable...):
        # whatever the cause, the user can only try again or type the question.
        logger.exception("Could not recognize a voice message")
        question = ""
    # Recognition takes a while: meanwhile the user may have pressed a menu button
    # or sent a command, which cancelled the wait, or switched to another spread.
    # Then the voice question is dropped: it was asked for something else.
    if (
        await state.get_state() != SpreadStates.waiting_for_question.state
        or await state.get_data() != asked_for
    ):
        return
    if not question or len(question) > VOICE_TEXT_MAX_LENGTH:
        await message.answer(texts.VOICE_NOT_RECOGNIZED)
        return

    await message.reply(texts.VOICE_HEARD.format(question=html.escape(question)))
    await _answer_question(message, question, state, session, settings, ai, user, max_length=None)


async def _answer_question(
    message: Message,
    question: str,
    state: FSMContext,
    session: AsyncSession,
    settings: BotSettings,
    ai: AIClient,
    user: User,
    max_length: int | None = QUESTION_MAX_LENGTH,
) -> None:
    """Check the question (typed or recognized) and read the spread for it."""
    match check_question(question, max_length):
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
                kind = (await state.get_data()).get("kind", SpreadKind.THREE_CARDS)
                await state.clear()
                deck = await get_user_deck(session, user, settings.default_deck_code)
                deck_code = deck.code if deck else settings.default_deck_code
                if kind == SpreadKind.YES_NO:
                    await _read_yes_no(message, question, session, deck_code, ai)
                else:
                    await _read_spread(message, question, session, deck_code, ai)
            finally:
                _readings.finish(message.chat.id)


async def _read_spread(
    message: Message,
    question: str,
    session: AsyncSession,
    deck_code: str,
    ai: AIClient,
) -> None:
    """Draw the cards, ask the AI, send the album and the reading."""
    # Shown while the cards are read; deleted once the answer (or an error) is sent.
    waiting = await message.reply(texts.SPREAD_IN_PROGRESS)
    try:
        cards = await draw_spread(session, deck_code=deck_code)
        if cards is None:
            await message.answer(texts.SOMETHING_WENT_WRONG)
            return
        # Nothing to write: end the transaction so that no database connection
        # is held while the AI thinks (up to a minute or more).
        await session.commit()

        try:
            # "typing…" in the chat, renewed every few seconds until the answer is ready.
            async with ChatActionSender.typing(bot=message.bot, chat_id=message.chat.id):
                reading = await interpret_spread(ai, question, cards)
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


async def _read_yes_no(
    message: Message,
    question: str,
    session: AsyncSession,
    deck_code: str,
    ai: AIClient,
) -> None:
    """Draw one card, ask the AI, send the card with the answer in its caption."""
    # Shown while the card is read; deleted once the answer (or an error) is sent.
    waiting = await message.reply(texts.YES_NO_IN_PROGRESS)
    try:
        cards = await draw_spread(session, deck_code=deck_code, size=1)
        if cards is None:
            await message.answer(texts.SOMETHING_WENT_WRONG)
            return
        [drawn] = cards
        # Nothing to write: no database connection is held while the AI thinks.
        await session.commit()

        try:
            async with ChatActionSender.typing(bot=message.bot, chat_id=message.chat.id):
                answer = await interpret_yes_no(ai, question, drawn)
        except AIUnavailableError:
            await message.answer(texts.SPREAD_AI_UNAVAILABLE)
            return

        try:
            await message.answer_photo(drawn.file_id, caption=answer.caption)
        except TelegramBadRequest:
            # E.g. a broken picture in the deck: no answer without the card.
            logger.exception("Could not send the yes/no card")
            await message.answer(texts.SOMETHING_WENT_WRONG)
            return
        for part in answer.rest:
            await message.answer(part)
    finally:
        with suppress(TelegramBadRequest):  # already deleted by the user
            await waiting.delete()


@router.message(SpreadStates.waiting_for_question, ~F.text)
async def handle_not_text(message: Message) -> None:
    """A photo, sticker, video note... while a question is awaited."""
    await message.answer(texts.SPREAD_TEXT_ONLY)
