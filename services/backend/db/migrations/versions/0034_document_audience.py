"""document audience

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-17 15:10:00.000000

Documents as output v1.0, AIOS's own template (D9, B6): who a document is for ("for the board"),
from its plan. The view and the file put it under the title with the date.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("audience", sa.String(length=120), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_column("audience")
