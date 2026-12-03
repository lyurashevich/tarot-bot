"""Fitting AI text into Telegram's length limits.

Telegram counts the text without HTML tags, in UTF-16 code units. Long text is split
between paragraphs; each paragraph is converted to HTML separately, so a split never
cuts through a tag.
"""

import html
import re

from bot.ai.formatting import to_telegram_html

MESSAGE_LIMIT = 4096
CAPTION_LIMIT = 1024

_TAG = re.compile(r"<[^>]+>")
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


def visible_length(telegram_html: str) -> int:
    """Length as Telegram counts it: text without tags, in UTF-16 code units."""
    text = html.unescape(_TAG.sub("", telegram_html))
    return len(text.encode("utf-16-le")) // 2


def html_paragraphs(text: str) -> list[str]:
    """AI text as a list of Telegram HTML paragraphs."""
    return [
        to_telegram_html(paragraph)
        for paragraph in _PARAGRAPH_BREAK.split(text.strip())
        if paragraph.strip()
    ]


def fit_into_caption(header: str, paragraphs: list[str]) -> tuple[str, list[str]]:
    """A photo caption: the header and as many paragraphs as fit, plus the paragraphs left over.

    Split only between paragraphs, so the caption may stay shorter than the limit.
    """
    caption = header
    for index, paragraph in enumerate(paragraphs):
        candidate = f"{caption}\n\n{paragraph}"
        if visible_length(candidate) > CAPTION_LIMIT:
            return caption, paragraphs[index:]
        caption = candidate
    return caption, []


def split_into_messages(paragraphs: list[str], limit: int = MESSAGE_LIMIT) -> list[str]:
    """Pack paragraphs into as few messages as possible, each within `limit`."""
    messages: list[str] = []
    current = ""
    for paragraph in paragraphs:
        for piece in _split_long_paragraph(paragraph, limit):
            candidate = f"{current}\n\n{piece}" if current else piece
            if current and visible_length(candidate) > limit:
                messages.append(current)
                current = piece
            else:
                current = candidate
    if current:
        messages.append(current)
    return messages


def _split_long_paragraph(paragraph: str, limit: int) -> list[str]:
    """A paragraph longer than the limit (very unlikely) loses its markup and is cut
    between words."""
    if visible_length(paragraph) <= limit:
        return [paragraph]
    words = html.unescape(_TAG.sub("", paragraph)).split(" ")
    pieces: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}" if current else word
        if current and visible_length(html.escape(candidate, quote=False)) > limit:
            pieces.append(html.escape(current, quote=False))
            current = word
        else:
            current = candidate
    pieces.append(html.escape(current, quote=False))
    return pieces
