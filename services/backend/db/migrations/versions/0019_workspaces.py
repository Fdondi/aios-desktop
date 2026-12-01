"""workspaces

Every project now belongs to a workspace. Projects that already exist move into one workspace,
"My Workspace", which the person can rename. An empty store gets no workspace here: first run makes
the first one together with the default project.

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-30 18:00:00.000000
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

from db.base import UTCDateTime

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FIRST_WORKSPACE = "My Workspace"


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
    )
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))

    conn = op.get_bind()
    if conn.execute(sa.text("SELECT count(*) FROM projects")).scalar():
        workspace_id = str(uuid.uuid4())
        # The same text format as db.base.UTCDateTime writes.
        now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")
        conn.execute(
            sa.text(
                "INSERT INTO workspaces (id, name, created_at, updated_at) VALUES (:id, :name, :t, :t)"
            ),
            {"id": workspace_id, "name": FIRST_WORKSPACE, "t": now},
        )
        conn.execute(sa.text("UPDATE projects SET workspace_id = :id"), {"id": workspace_id})

    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch_op.create_index(
            batch_op.f("ix_projects_workspace_id"), ["workspace_id"], unique=False
        )
        batch_op.create_foreign_key(
            batch_op.f("fk_projects_workspace_id_workspaces"),
            "workspaces",
            ["workspace_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.drop_constraint(
            batch_op.f("fk_projects_workspace_id_workspaces"), type_="foreignkey"
        )
        batch_op.drop_index(batch_op.f("ix_projects_workspace_id"))
        batch_op.drop_column("workspace_id")
    op.drop_table("workspaces")
