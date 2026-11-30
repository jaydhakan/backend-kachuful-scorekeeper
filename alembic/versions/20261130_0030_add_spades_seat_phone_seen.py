"""add spades seat phone seen

What and why: `spades_table_seats.phone_seen_at` is when the seat's phone last said it is at the
table (`POST /api/spades/tables/{id}/seen`). While it is recent, the stream's pings stop stamping
`last_seen_at`: a phone that lost its network keeps its stream "open" until TCP gives up, and must
not keep its seat from being timed out. Nullable, no backfill: older apps never send it.
Rollback: `alembic downgrade -1` drops the column; pings stamp the seat as before.

Revision ID: 0030
Revises: 0029
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "spades_table_seats", sa.Column("phone_seen_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("spades_table_seats", "phone_seen_at")
