"""Spreads that answer a question: three cards, and yes/no with one card."""

import html
import logging
import random
import secrets
from dataclasses import dataclass
from enum import Enum

from aiogram.types import InputMediaPhoto
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts
from bot.ai import AIClient
from bot.ai.prompts import SpreadCard, spread_prompt, yes_no_prompt
from bot.db.models import Card, Deck, DeckCardImage
from bot.telegram_text import fit_into_caption, html_paragraphs, split_into_messages

QUESTION_MIN_LENGTH = 5
QUESTION_MAX_LENGTH = 500


class QuestionProblem(Enum):
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"


def check_question(
    text: str, max_length: int | None = QUESTION_MAX_LENGTH
) -> QuestionProblem | None:
    """What is wrong with the question, if anything. Spaces around it do not count.

    `max_length=None`: no upper limit (a voice question is limited in seconds instead).
    """
    length = len(text.strip())
    if length < QUESTION_MIN_LENGTH:
        return QuestionProblem.TOO_SHORT
    if max_length is not None and length > max_length:
        return QuestionProblem.TOO_LONG
    return None


SPREAD_SIZE = 3

_random = secrets.SystemRandom()
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DrawnSpreadCard:
    card: Card
    is_reversed: bool
    # The card's picture in the deck, already in the right position.
    file_id: str
    # The card's name in a deck with its own cards (Дриада, Адепт Монет); None: usual name.
    own_name: str | None = None
    # Set for a deck with its own cards: the AI reads them in the light of the deck.
    deck_name: str | None = None

    @property
    def name(self) -> str:
        """The name the user sees and the AI reads."""
        return self.own_name or self.card.name_ru


async def draw_spread(
    session: AsyncSession,
    *,
    deck_code: str,
    size: int = SPREAD_SIZE,
    rng: random.Random = _random,
) -> list[DrawnSpreadCard] | None:
    """`size` different random cards, each upright or reversed 50/50, with their pictures.

    The order is the order they were drawn in (and the order of the photos).
    None if the deck lacks a picture for one of them: the deck is never silently
    narrowed down to the cards that do have pictures.
    """
    card_ids = list(await session.scalars(select(Card.id).order_by(Card.id)))
    drawn = [(card_id, rng.random() < 0.5) for card_id in rng.sample(card_ids, size)]

    rows = await session.execute(
        select(Card, DeckCardImage, Deck.name)
        .join(DeckCardImage, DeckCardImage.card_id == Card.id)
        .join(Deck, Deck.id == DeckCardImage.deck_id)
        .where(Deck.code == deck_code, Card.id.in_([card_id for card_id, _ in drawn]))
    )
    found = {card.id: (card, image, deck_name) for card, image, deck_name in rows}

    missing = [card_id for card_id, _ in drawn if card_id not in found]
    if missing:
        logger.error("Deck %r has no images for cards with ids %s", deck_code, missing)
        return None

    result = []
    for card_id, is_reversed in drawn:
        card, image, deck_name = found[card_id]
        result.append(
            DrawnSpreadCard(
                card,
                is_reversed,
                image.file_id_reversed if is_reversed else image.file_id_upright,
                own_name=image.card_name,
                deck_name=deck_name if image.card_name else None,
            )
        )
    return result


class ReadingsInProgress:
    """Who is waiting for a reading right now: one spread at a time per user.

    Kept in memory, like the question wait: a restart of the bot forgets it.
    """

    def __init__(self) -> None:
        self._user_ids: set[int] = set()

    def is_busy(self, user_id: int) -> bool:
        return user_id in self._user_ids

    def start(self, user_id: int) -> bool:
        """Mark the user as busy. False if a reading for them is already under way."""
        if user_id in self._user_ids:
            return False
        self._user_ids.add(user_id)
        return True

    def finish(self, user_id: int) -> None:
        self._user_ids.discard(user_id)


def spread_album(cards: list[DrawnSpreadCard]) -> list[InputMediaPhoto]:
    """The cards as one Telegram album, in the order they were drawn, without captions."""
    return [InputMediaPhoto(media=drawn.file_id) for drawn in cards]


def _own_deck_name(cards: list[DrawnSpreadCard]) -> str | None:
    """The deck's name if it has its own cards; all cards of a spread are from one deck."""
    return next((drawn.deck_name for drawn in cards if drawn.deck_name), None)


async def interpret_spread(ai: AIClient, question: str, cards: list[DrawnSpreadCard]) -> list[str]:
    """The AI's reading of the spread as Telegram HTML messages (usually just one).

    Raises AIUnavailableError when no AI provider answered.
    """
    spread_cards = [SpreadCard(name=drawn.name, is_reversed=drawn.is_reversed) for drawn in cards]
    prompt = spread_prompt(question, spread_cards, deck_name=_own_deck_name(cards))
    completion = await ai.generate(prompt)
    return split_into_messages(html_paragraphs(completion.text))


@dataclass(frozen=True)
class YesNoAnswer:
    """The yes/no answer as a photo of the card with a caption."""

    caption: str
    # Messages after the photo, if the answer did not fit into the caption (unlikely).
    rest: list[str]


async def interpret_yes_no(ai: AIClient, question: str, drawn: DrawnSpreadCard) -> YesNoAnswer:
    """The AI's short answer to a yes/no question by one card, as Telegram HTML.

    Raises AIUnavailableError when no AI provider answered.
    """
    card = SpreadCard(name=drawn.name, is_reversed=drawn.is_reversed)
    completion = await ai.generate(yes_no_prompt(question, card, deck_name=drawn.deck_name))
    header = texts.yes_no_header(html.escape(drawn.name, quote=False), drawn.is_reversed)
    caption, rest = fit_into_caption(header, html_paragraphs(completion.text))
    return YesNoAnswer(caption=caption, rest=split_into_messages(rest))
