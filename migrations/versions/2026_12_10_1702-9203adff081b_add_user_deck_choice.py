"""add user deck choice

Revision ID: 9203adff081b
Revises: cde9f849118f
Create Date: 2026-12-10 17:02:00.971777

Each user picks the deck of their spreads; an empty choice means the default deck.
Decks with explicit pictures (Manara) are marked 18+: the user confirms their age
once, before choosing such a deck for the first time.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9203adff081b"
down_revision: str | Sequence[str] | None = "cde9f849118f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "decks", sa.Column("is_adult", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    # Already imported by scripts/import_deck.py; new imports set the flag themselves.
    op.execute("UPDATE decks SET is_adult = true WHERE code = 'manara'")
    op.add_column("users", sa.Column("deck_id", sa.Integer(), nullable=True))
    op.add_column(
        "users",
        sa.Column("adult_confirmed", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_foreign_key(
        op.f("fk_users_deck_id_decks"), "users", "decks", ["deck_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("fk_users_deck_id_decks"), "users", type_="foreignkey")
    op.drop_column("users", "adult_confirmed")
    op.drop_column("users", "deck_id")
    op.drop_column("decks", "is_adult")
