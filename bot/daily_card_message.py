"""The card-of-the-day message: a photo whose caption holds the description.

A description that does not fit into the caption limit is split between paragraphs,
and the rest is sent as a separate message.
"""

import html
from dataclasses import dataclass

from bot import texts
from bot.telegram_text import fit_into_caption, html_paragraphs


@dataclass(frozen=True)
class DailyCardMessage:
    caption: str
    # The part of the description that did not fit into the caption.
    rest: str | None = None


def build_daily_card_message(
    card_name: str, is_reversed: bool, description: str
) -> DailyCardMessage:
    header = texts.daily_card_header(html.escape(card_name, quote=False), is_reversed)
    caption, rest = fit_into_caption(header, html_paragraphs(description))
    return DailyCardMessage(caption=caption, rest="\n\n".join(rest) or None)
