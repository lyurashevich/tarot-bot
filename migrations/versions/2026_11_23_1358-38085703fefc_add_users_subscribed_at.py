"""add users subscribed_at

Revision ID: 38085703fefc
Revises: 78ade255195d
Create Date: 2026-11-23 13:58:54.727647

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "38085703fefc"
down_revision: str | Sequence[str] | None = "78ade255195d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("subscribed_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE users SET subscribed_at = now() WHERE is_subscribed")
    op.create_check_constraint(
        "subscribed_at_matches", "users", "is_subscribed = (subscribed_at IS NOT NULL)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("subscribed_at_matches", "users", type_="check")
    op.drop_column("users", "subscribed_at")
