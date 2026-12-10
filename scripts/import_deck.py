"""One-off import of a deck's card images.

For every card the script:
1. finds its image file by name, as the deck's layout in scripts/deck_layouts.py says
   (major_arcana_fool.png, младший_аркан_желуди_01.jpg, ...);
2. scales it down and converts to JPEG, and makes a reversed (rotated 180°) copy;
3. posts both to the private storage channel, which gives their Telegram file_ids;
4. saves the file_ids, and the card's own name in this deck if it has one,
   to deck_card_images.

Nothing is written to disk. Running it again re-uploads the images and overwrites the rows.

    uv run python -m scripts.import_deck --deck rider_waite --source ~/Downloads/tarot
    uv run python -m scripts.import_deck --deck fairy_russian \\
        --source ~/Downloads/Fairy_Tarot_Russian_Version

    # Check file names and image processing only: no Telegram, no database.
    uv run python -m scripts.import_deck --deck manara --source ~/Downloads/Manara --dry-run

Decks: rider_waite, fairy_russian, illuminati, romantic, manara.
"""

import argparse
import asyncio
import io
from dataclasses import dataclass
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter
from aiogram.types import BufferedInputFile
from PIL import Image
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import DeckImportSettings, get_database_settings
from bot.db import create_engine, create_session_factory
from bot.db.models import Card, Deck, DeckCardImage
from scripts.deck_layouts import LAYOUTS, SUITS, DeckLayout

TARGET_HEIGHT = 1280  # Telegram does not show photos larger than this anyway.
JPEG_QUALITY = 90
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
# Telegram allows about 20 messages a minute in one channel; the script also
# waits whenever Telegram asks it to slow down.
DELAY_BETWEEN_MESSAGES = 3.0

EXPECTED_CODES = {f"major_{number:02d}" for number in range(22)} | {
    f"{suit}_{number:02d}" for suit in SUITS for number in range(1, 15)
}


class DeckImportError(Exception):
    """A problem with the source files; reported to the user without a traceback."""


@dataclass(frozen=True)
class SourceCard:
    path: Path
    # The card's name in this deck; None: the usual name.
    name: str | None


@dataclass(frozen=True)
class ProcessedImage:
    upright: bytes
    reversed: bytes


def find_card_files(source: Path, layout: DeckLayout) -> dict[str, SourceCard]:
    """Map every card code to its file. Fails if any card is missing or a file is unknown."""
    files: dict[str, SourceCard] = {}
    unknown: list[str] = []
    duplicates: list[str] = []
    for path in sorted(source.iterdir()):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        card = layout.files.get(path.stem)
        if card is None:
            unknown.append(path.name)
        elif card.code in files:
            duplicates.append(f"{files[card.code].path.name} / {path.name}")
        else:
            files[card.code] = SourceCard(path, card.name)

    problems = []
    if unknown:
        problems.append("Не удалось определить карту по имени файла: " + ", ".join(unknown))
    if duplicates:
        problems.append("Несколько файлов для одной карты: " + ", ".join(duplicates))
    if missing := sorted(EXPECTED_CODES - files.keys()):
        problems.append("Нет файлов для карт: " + ", ".join(missing))
    if problems:
        raise DeckImportError("\n".join(problems))
    return files


def process_image(path: Path) -> ProcessedImage:
    with Image.open(path) as image:
        image = image.convert("RGB")
        if image.height > TARGET_HEIGHT:
            width = round(image.width * TARGET_HEIGHT / image.height)
            image = image.resize((width, TARGET_HEIGHT), Image.Resampling.LANCZOS)
        return ProcessedImage(
            upright=_to_jpeg(image),
            reversed=_to_jpeg(image.rotate(180)),
        )


def _to_jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buffer.getvalue()


async def upload_photo(bot: Bot, chat_id: int, data: bytes, filename: str, caption: str) -> str:
    """Post a photo to the storage channel and return its file_id."""
    while True:
        try:
            message = await bot.send_photo(
                chat_id, BufferedInputFile(data, filename=filename), caption=caption
            )
        except TelegramRetryAfter as error:
            print(f"  Telegram просит подождать {error.retry_after} с…")
            await asyncio.sleep(error.retry_after)
            continue
        await asyncio.sleep(DELAY_BETWEEN_MESSAGES)
        # The last size is the largest one.
        return message.photo[-1].file_id


async def get_or_create_deck(
    session: AsyncSession, code: str, name: str, for_daily_card: bool
) -> Deck:
    deck = await session.scalar(select(Deck).where(Deck.code == code))
    if deck is None:
        deck = Deck(code=code, name=name, for_daily_card=for_daily_card)
        session.add(deck)
    else:
        deck.name = name
        deck.for_daily_card = for_daily_card
    await session.flush()
    return deck


async def save_image(
    session: AsyncSession,
    deck_id: int,
    card_id: int,
    upright: str,
    reversed_: str,
    card_name: str | None,
) -> None:
    statement = insert(DeckCardImage).values(
        deck_id=deck_id,
        card_id=card_id,
        file_id_upright=upright,
        file_id_reversed=reversed_,
        card_name=card_name,
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[DeckCardImage.deck_id, DeckCardImage.card_id],
            set_={
                "file_id_upright": statement.excluded.file_id_upright,
                "file_id_reversed": statement.excluded.file_id_reversed,
                "card_name": statement.excluded.card_name,
            },
        )
    )


def dry_run(files: dict[str, SourceCard]) -> None:
    total = 0
    for code, source in sorted(files.items()):
        processed = process_image(source.path)
        size = len(processed.upright) + len(processed.reversed)
        total += size
        name = source.name or ""
        print(
            f"{code:<14} {source.path.name:<40} {name:<24} {len(processed.upright) // 1024:>5} КБ"
        )
    print(f"Все {len(files)} карт в порядке, всего {total / 1024 / 1024:.1f} МБ (обе ориентации).")


async def run_import(files: dict[str, SourceCard], deck_code: str, layout: DeckLayout) -> None:
    settings = DeckImportSettings()
    engine = create_engine(get_database_settings().url)
    session_factory = create_session_factory(engine)
    bot = Bot(token=settings.bot_token.get_secret_value())
    try:
        async with session_factory() as session:
            cards = {card.code: card for card in await session.scalars(select(Card))}
            if missing := sorted(EXPECTED_CODES - cards.keys()):
                raise DeckImportError(
                    f"В базе нет карт: {', '.join(missing)}. Выполните: uv run alembic upgrade head"
                )
            deck = await get_or_create_deck(session, deck_code, layout.name, layout.for_daily_card)
            await session.commit()

            for index, (code, source) in enumerate(sorted(files.items()), start=1):
                card = cards[code]
                name = source.name or card.name_ru
                print(f"[{index}/{len(files)}] {name}")
                processed = process_image(source.path)
                upright = await upload_photo(
                    bot,
                    settings.storage_chat_id,
                    processed.upright,
                    f"{code}.jpg",
                    f"{layout.name}: {name} ({code})",
                )
                reversed_ = await upload_photo(
                    bot,
                    settings.storage_chat_id,
                    processed.reversed,
                    f"{code}_reversed.jpg",
                    f"{layout.name}: {name} ({code}), перевёрнутая",
                )
                # Commit card by card so an interrupted run keeps what it uploaded.
                await save_image(session, deck.id, card.id, upright, reversed_, source.name)
                await session.commit()
        print(f"Готово: колода «{layout.name}», {len(files)} карт.")
    finally:
        await bot.session.close()
        await engine.dispose()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import a deck's card images into Telegram.")
    parser.add_argument("--source", type=Path, required=True, help="folder with card images")
    parser.add_argument(
        "--deck",
        default="rider_waite",
        choices=sorted(LAYOUTS),
        help="deck code, see scripts/deck_layouts.py (default: rider_waite)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="only check file names and process images: no Telegram, no database",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    source = args.source.expanduser()
    if not source.is_dir():
        raise SystemExit(f"Папка не найдена: {source}")
    layout = LAYOUTS[args.deck]
    try:
        files = find_card_files(source, layout)
        if args.dry_run:
            dry_run(files)
        else:
            asyncio.run(run_import(files, args.deck, layout))
    except DeckImportError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
