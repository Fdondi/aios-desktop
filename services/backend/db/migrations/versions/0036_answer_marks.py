"""answers from documents keep their mark

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-28 13:00:00.000000

``summaries.read_answers``: the answers a summary was made from, so it stays here once one of them
must. And the marks that were lost before this version, in a copy of a project made with a new
label. What cannot be matched any more counts as SECRET: it stays on this computer.
"""

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UNKNOWN = {"kind": "none", "used": False, "from_answers": 1, "level": "secret"}


def _meta(raw: str | None) -> dict[str, Any]:
    try:
        meta = json.loads(raw or "{}")
    except ValueError:
        return {}
    return meta if isinstance(meta, dict) else {}


def _set(bind: sa.Connection, message_id: str, meta: dict[str, Any]) -> None:
    bind.execute(
        sa.text("UPDATE messages SET knowledge = :k WHERE id = :i"),
        {"k": json.dumps(meta, separators=(",", ":")), "i": message_id},
    )


def _repair_copies(bind: sa.Connection) -> None:
    """Each answer of a copy gets the mark and the sources of the one it was copied from."""
    answers = sa.text(
        "SELECT m.id, m.position, m.created_at, m.content, m.knowledge, m.provider"
        " FROM messages m JOIN conversations c ON c.id = m.conversation_id"
        " WHERE c.project_id = :p AND m.role = 'assistant'"
    )
    copies = bind.execute(
        sa.text(
            "SELECT id, derived_from_project_id, created_at FROM projects"
            " WHERE classification_source = 'review' ORDER BY created_at"  # a copy of a copy last
        )
    ).all()
    for copy, original, made in copies:
        source = {(m[1], m[2], m[3]): m for m in bind.execute(answers, {"p": original}).all()}
        for m in bind.execute(answers, {"p": copy}).all():
            if m[4] is not None or m[2] >= made:  # marked, or written in the copy itself
                continue
            found = source.get((m[1], m[2], m[3]))
            if found is None:  # the original was deleted, or asked again since
                if m[5] == "local":
                    _set(bind, m[0], UNKNOWN)
            elif found[4] is not None:
                _set(bind, m[0], _meta(found[4]))
                bind.execute(
                    sa.text(
                        "INSERT INTO message_sources (message_id, doc_id, n, page, place, text)"
                        " SELECT :new, doc_id, n, page, place, text FROM message_sources"
                        " WHERE message_id = :old"
                    ),
                    {"new": m[0], "old": found[0]},
                )


def upgrade() -> None:
    with op.batch_alter_table("summaries") as batch:
        batch.add_column(sa.Column("read_answers", sa.Text(), nullable=True))
    bind = op.get_bind()
    _repair_copies(bind)


def downgrade() -> None:
    with op.batch_alter_table("summaries") as batch:
        batch.drop_column("read_answers")
