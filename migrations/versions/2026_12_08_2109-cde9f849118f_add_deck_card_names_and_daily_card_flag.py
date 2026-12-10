"""add deck card names and daily card flag

Revision ID: cde9f849118f
Revises: 38085703fefc
Create Date: 2026-12-08 21:09:10.503289

Decks with their own card names (Дриада, Зеркало, Адепт Мечей...) keep them per image;
an empty name means the card's usual name. Such decks are used only in spreads,
not for the card of the day, whose descriptions are written for the usual cards.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "cde9f849118f"
down_revision: str | Sequence[str] | None = "38085703fefc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("deck_card_images", sa.Column("card_name", sa.String(), nullable=True))
    op.add_column(
        "decks",
        sa.Column("for_daily_card", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("decks", "for_daily_card")
    op.drop_column("deck_card_images", "card_name")
