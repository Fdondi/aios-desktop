"""chats.db access for first-run state, the store identity and the backup being restored."""

from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from aios_backend.apps.setup.models import SINGLE_ROW, SetupState, StoreIdentity
from db import outbox
from db.base import utcnow
from db.models import Conversation, Project, Workspace
from db.sqlcipher import create_sqlcipher_engine

record_event = outbox.record


def store(session: Session) -> StoreIdentity | None:
    return session.get(StoreIdentity, SINGLE_ROW)


def save_store(session: Session, *, stream_id: str, signing_key_id: str, package_id: str) -> None:
    session.add(
        StoreIdentity(
            id=SINGLE_ROW, stream_id=stream_id, signing_key_id=signing_key_id, package_id=package_id
        )
    )
    session.flush()


def state(session: Session) -> SetupState:
    """The setup_state row, created (first run not done) the first time it is read."""
    row = session.get(SetupState, SINGLE_ROW)
    if row is None:
        # Another request may create it at the same moment (the window asks in parallel at start).
        session.execute(
            sqlite_insert(SetupState)
            .values(id=SINGLE_ROW, first_run_complete=False, restore_count=0)
            .on_conflict_do_nothing()
        )
        row = session.get(SetupState, SINGLE_ROW)
        assert row is not None
    return row


def first_run_done(session: Session) -> bool:
    """Read-only: whether first run finished (no row is created)."""
    row = session.get(SetupState, SINGLE_ROW)
    return bool(row and row.first_run_complete)


def set_first_run_complete(session: Session, default_project_id: str | None) -> None:
    row = state(session)
    if not row.first_run_complete:
        row.first_run_complete = True
        row.completed_at = utcnow()
    if default_project_id is not None:
        row.default_project_id = default_project_id
    session.flush()


def set_backup_location(session: Session, path: str | None) -> None:
    state(session).backup_location = path
    session.flush()


def mark_key_issued(session: Session) -> None:
    state(session).recovery_key_issued_at = utcnow()
    session.flush()


def mark_backed_up(session: Session, size_bytes: int) -> None:
    row = state(session)
    row.last_backup_at = utcnow()
    row.last_backup_size = size_bytes
    session.flush()


def conversation_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Conversation)) or 0


def mark_restored(session: Session) -> None:
    row = state(session)
    row.first_run_complete = True
    row.completed_at = row.completed_at or utcnow()
    row.last_restore_at = utcnow()
    row.restore_count += 1
    session.flush()


def first_project(session: Session) -> Project | None:
    return session.scalars(select(Project).order_by(Project.created_at).limit(1)).first()


def first_workspace(session: Session) -> Workspace | None:
    stmt = select(Workspace).order_by(Workspace.created_at, Workspace.id).limit(1)
    return session.scalars(stmt).first()


def project_count(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(Project)) or 0)


def add(session: Session, *rows: object) -> None:
    session.add_all(rows)
    session.flush()


def update_store(session: Session, *, signing_key_id: str, package_id: str) -> None:
    """After a restore: the writer's new signing key and the rewritten recovery.pkg."""
    identity = session.get(StoreIdentity, SINGLE_ROW)
    if identity is not None:
        identity.signing_key_id = signing_key_id
        identity.package_id = package_id


def backup_is_sound(path: Path, key_hex: str) -> bool:
    """SQLite's own integrity check on a backed-up chats.db (E-04: a damaged copy is refused)."""
    engine = create_sqlcipher_engine(path, lambda: key_hex)
    try:
        with engine.connect() as conn:
            return conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
    except Exception:
        return False
    finally:
        engine.dispose()


def backup_stream_id(path: Path, key_hex: str) -> str | None:
    """Open a backed-up chats.db with its key and read its evidence stream id.

    Raises if the key does not open the file. Backups made before migration 0003 keep the
    identity as JSON in the old ``preferences`` table.
    """
    engine = create_sqlcipher_engine(path, lambda: key_hex)
    try:
        with engine.connect() as conn:
            tables = set(
                conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).scalars()
            )
            if "store_identity" in tables:
                value = conn.execute(
                    text("SELECT stream_id FROM store_identity WHERE id = 1")
                ).scalar()
            elif "preferences" in tables:
                value = conn.execute(
                    text(
                        "SELECT json_extract(value, '$.stream_id') FROM preferences WHERE key = 'store'"
                    )
                ).scalar()
            else:
                value = None
    finally:
        engine.dispose()
    return value if isinstance(value, str) else None
