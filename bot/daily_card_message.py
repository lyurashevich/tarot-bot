"""The card-of-the-day message: a photo whose caption holds the description.

A description that does not fit into the caption limit is split between paragraphs,
and the rest is sent as a separate message.
"""

import html
from dataclasses import dataclass

from bot import texts
from bot.telegram_text import CAPTION_LIMIT, html_paragraphs, visible_length


@dataclass(frozen=True)
class DailyCardMessage:
    caption: str
    # The part of the description that did not fit into the caption.
    rest: str | None = None


def build_daily_card_message(
    card_name: str, is_reversed: bool, description: str
) -> DailyCardMessage:
    header = texts.daily_card_header(html.escape(card_name, quote=False), is_reversed)
    paragraphs = html_paragraphs(description)

    caption = header
    for index, paragraph in enumerate(paragraphs):
        candidate = f"{caption}\n\n{paragraph}"
        if visible_length(candidate) > CAPTION_LIMIT:
            return DailyCardMessage(caption=caption, rest="\n\n".join(paragraphs[index:]))
        caption = candidate
    return DailyCardMessage(caption=caption)
