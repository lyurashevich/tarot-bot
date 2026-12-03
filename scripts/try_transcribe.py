"""Recognize voice files with the real Whisper model and print the text and the time it took.

    uv run python -m scripts.try_transcribe voice.ogg
    uv run python -m scripts.try_transcribe a.ogg b.ogg --model medium   # another model

A voice message can be saved from Telegram Desktop ("Save as…").
Settings (WHISPER_*) are taken from .env; nothing is saved anywhere.
"""

import argparse
import asyncio
import logging
import time
from pathlib import Path

from bot.config import SpeechSettings
from bot.services.speech import Transcriber


async def run(args: argparse.Namespace) -> None:
    settings = SpeechSettings(whisper_model=args.model) if args.model else SpeechSettings()

    started = time.perf_counter()
    transcriber = Transcriber.load(settings)
    print(f"Модель {settings.whisper_model!r} загружена за {time.perf_counter() - started:.1f} с\n")

    for path in args.files:
        started = time.perf_counter()
        with path.open("rb") as audio:
            text = await transcriber.transcribe(audio)
        print(f"{path.name} ({time.perf_counter() - started:.1f} с):\n{text or '<пусто>'}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+", type=Path, help="audio files, e.g. voice.ogg")
    parser.add_argument("--model", help="Whisper model instead of WHISPER_MODEL")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
