"""Card images and pre-generated descriptions."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Card, CardDescription, Deck, DeckCardImage, User


@dataclass(frozen=True)
class CardContent:
    file_id: str
    description: str


async def get_card_content(
    session: AsyncSession, *, deck_code: str, card_id: int, is_reversed: bool
) -> CardContent | None:
    """The card's image in the deck and its description; None if either is missing.

    None too for a deck with its own cards (Дриада...): the descriptions do not fit them.
    """
    file_id_column = (
        DeckCardImage.file_id_reversed if is_reversed else DeckCardImage.file_id_upright
    )
    row = (
        await session.execute(
            select(file_id_column, CardDescription.text)
            .select_from(DeckCardImage)
            .join(Deck, Deck.id == DeckCardImage.deck_id)
            .join(
                CardDescription,
                (CardDescription.card_id == DeckCardImage.card_id)
                & (CardDescription.is_reversed == is_reversed),
            )
            .where(Deck.code == deck_code, Deck.for_daily_card, DeckCardImage.card_id == card_id)
        )
    ).first()
    return CardContent(file_id=row[0], description=row[1]) if row else None


@dataclass(frozen=True)
class MissingContent:
    images: int
    descriptions: int


async def find_missing_content(session: AsyncSession, deck_code: str) -> MissingContent:
    """How many card images (in the deck) and descriptions are missing."""
    cards = await session.scalar(select(func.count()).select_from(Card))
    images = await session.scalar(
        select(func.count())
        .select_from(DeckCardImage)
        .join(Deck, Deck.id == DeckCardImage.deck_id)
        .where(Deck.code == deck_code)
    )
    descriptions = await session.scalar(select(func.count()).select_from(CardDescription))
    return MissingContent(images=cards - images, descriptions=cards * 2 - descriptions)


async def is_daily_card_deck(session: AsyncSession, deck_code: str) -> bool:
    """Whether the deck exists and has the usual cards, fit for the card of the day."""
    return bool(await session.scalar(select(Deck.for_daily_card).where(Deck.code == deck_code)))


# The deck preview: a major, a court card and a minor, upright.
PREVIEW_CARD_CODES = ("major_00", "cups_13", "major_19")


def _complete_decks():
    """Decks with a picture for every card: only they are offered, so a spread never breaks."""
    cards = select(func.count()).select_from(Card).scalar_subquery()
    return (
        select(Deck)
        .join(DeckCardImage, DeckCardImage.deck_id == Deck.id)
        .group_by(Deck.id)
        .having(func.count(DeckCardImage.card_id) == cards)
    )


async def list_decks(session: AsyncSession) -> list[Deck]:
    """The decks a user can choose."""
    return list(await session.scalars(_complete_decks().order_by(Deck.id)))


async def get_user_deck(session: AsyncSession, user: User, default_code: str) -> Deck | None:
    """The deck of the user's spreads: the chosen one or else the default one.

    A chosen deck that has lost pictures since (a failed re-import) is skipped:
    with the default deck the user's spreads keep working.
    """
    if user.deck_id is not None:
        deck = await session.scalar(_complete_decks().where(Deck.id == user.deck_id))
        if deck is not None:
            return deck
    return await session.scalar(select(Deck).where(Deck.code == default_code))


async def choose_deck(session: AsyncSession, user: User, deck: Deck) -> None:
    """Make the deck the user's one. An 18+ deck needs the user's confirmation first."""
    if deck.is_adult and not user.adult_confirmed:
        raise ValueError(f"Deck {deck.code!r} is 18+ and the user has not confirmed the age")
    user.deck_id = deck.id
    await session.commit()


async def confirm_adult(session: AsyncSession, user: User) -> None:
    user.adult_confirmed = True
    await session.commit()


async def preview_file_ids(session: AsyncSession, deck: Deck) -> list[str]:
    """Pictures of PREVIEW_CARD_CODES in the deck, in that order (as many as it has)."""
    rows = await session.execute(
        select(Card.code, DeckCardImage.file_id_upright)
        .join(DeckCardImage, DeckCardImage.card_id == Card.id)
        .where(DeckCardImage.deck_id == deck.id, Card.code.in_(PREVIEW_CARD_CODES))
    )
    by_code = {code: file_id for code, file_id in rows}
    return [by_code[code] for code in PREVIEW_CARD_CODES if code in by_code]
