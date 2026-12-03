"""one value per masking placeholder in a conversation

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-03 10:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A placeholder given twice in one conversation before this index (two requests at once)
    # keeps its first value; the later rows lose the placeholder and get a new one when next sent.
    op.execute(
        "UPDATE masking_values SET placeholder = NULL "
        "WHERE placeholder IS NOT NULL AND rowid NOT IN ("
        "SELECT MIN(rowid) FROM masking_values WHERE placeholder IS NOT NULL "
        "GROUP BY conversation_id, placeholder)"
    )
    with op.batch_alter_table("masking_values", schema=None) as batch_op:
        batch_op.create_index(
            "uq_masking_values_conversation_placeholder",
            ["conversation_id", "placeholder"],
            unique=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("masking_values", schema=None) as batch_op:
        batch_op.drop_index("uq_masking_values_conversation_placeholder")
