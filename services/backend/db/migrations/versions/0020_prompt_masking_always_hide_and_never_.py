"""prompt masking: always-hide and never-hide words per workspace, categories switched off,
and the local-model health check

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-02 16:02:41.502705
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from db.base import UTCDateTime

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "masking_terms",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("term", sa.String(length=200), nullable=False),
        sa.Column("created_at", UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_masking_terms_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_masking_terms")),
    )
    with op.batch_alter_table("masking_terms", schema=None) as batch_op:
        batch_op.create_index(
            "ix_masking_terms_workspace_kind", ["workspace_id", "kind"], unique=False
        )

    with op.batch_alter_table("settings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("masking_off", sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column("masking_health_check", sa.String(length=16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("settings", schema=None) as batch_op:
        batch_op.drop_column("masking_health_check")
        batch_op.drop_column("masking_off")

    with op.batch_alter_table("masking_terms", schema=None) as batch_op:
        batch_op.drop_index("ix_masking_terms_workspace_kind")

    op.drop_table("masking_terms")
