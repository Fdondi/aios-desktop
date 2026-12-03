"""Prompt masking for one conversation (AIOS: hiding private details before they reach a cloud
AI model).

Only what goes to a linked cloud AI model is masked; the AI model on this computer and the company
server get the conversation as it is. Everything here happens on this computer:

* ``rules``: what is hidden in this conversation: Settings, the workspace's two lists, what the
  organisation fixed, the person's choices in this conversation ("Always send in this
  conversation", "Hide this") and what they send this time only. Perplexity gets a lighter rule:
  new names, companies and places go as they are, because hidden names break its web search; one
  the conversation already hides keeps its placeholder.
* ``table`` and ``remember``: a value keeps its placeholder for the whole conversation
  ([PERSON_1] stays Sara Bianchi), so Review shows exactly what is sent.
* ``record``: what each message looked like when it left ("What Claude received"): its text
  with placeholders, never the values, which stay in ``masking_values`` of the conversation.
* ``preview``: what would be sent, for the line under the message box, "Allow once" and Review.

The values are content: kept only in the encrypted chats.db with the conversation, never logged,
sent or written to evidence or Activity (counts only).
"""

import re
import uuid
from collections.abc import Callable, Iterable

from sqlalchemy.orm import Session

from aios_backend import linked_config as linked
from aios_backend import privacy
from aios_backend.apps.chat import repository as repo
from aios_backend.apps.chat.schemas import (
    MaskDetail,
    MaskMessage,
    MaskPlaceholder,
    MaskPreviewIn,
    MaskPreviewOut,
    MaskRecordOut,
    MaskSegment,
)
from aios_backend.errors import AppError, not_found
from aios_backend.privacy import rules as privacy_rules
from aios_backend.privacy.masker import Found, Masked
from aios_common.logging import get_logger, log_event
from db.models import Conversation, MaskingRecord, MaskingValue, Message

log = get_logger("chat.masking")

# A move shows at most this many messages in Review (the newest).
PREVIEW_MESSAGES = 200


class Masking:
    """How one request to a cloud model is masked: the rules, the conversation's placeholders,
    the person's new message (numbered first) and what to keep afterwards."""

    def __init__(
        self,
        rules: privacy.Policy,
        health: Callable[[list[dict[str, str]]], tuple[str, ...]] | None = None,
        table: dict[str, str] | None = None,
        first: str | None = None,
        remember: Callable[[Masked], None] | None = None,
    ) -> None:
        self.rules = rules
        self.health = health
        self.table = table or {}
        self.first = first
        self.remember = remember


def resource_of(
    conv: Conversation, resource_id: str | None = None, model_id: str | None = None
) -> str | None:
    if resource_id:
        return resource_id
    return linked.resource_for(model_id or conv.model_id)


def _same(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def rules(
    session: Session,
    conv: Conversation,
    *,
    resource_id: str | None = None,
    model_id: str | None = None,
    send_once: Iterable[str] = (),
) -> privacy.Policy:
    project = repo.get_project(session, conv.project_id)
    off, hide, allow, _mode = repo.masking_rules(session, project.workspace_id if project else None)
    values = repo.masking_values(session, conv.id)
    send = [v.value for v in values if v.choice == "send"]
    hidden = [v.value for v in values if v.choice == "hide"]
    light = (
        privacy_rules.LIGHT_RULE_OFF
        if resource_of(conv, resource_id, model_id) == "perplexity"
        else frozenset()
    )
    return privacy.policy(off, (*hide, *hidden), allow, (), (*send, *send_once), light_off=light)


def table(session: Session, conversation_id: str) -> dict[str, str]:
    return {
        v.placeholder: v.value
        for v in repo.masking_values(session, conversation_id)
        if v.placeholder
    }


def remember(session: Session, conversation_id: str, masked: Masked) -> None:
    """Keep the placeholders this request gave for the first time, with the conversation."""
    if not masked.new:
        return
    rows = repo.masking_values(session, conversation_id)
    for key, value in masked.new.items():
        category = key.rsplit("_", 1)[0]
        row = next((r for r in rows if r.placeholder is None and _same(r.value, value)), None)
        if row is not None:
            row.placeholder, row.category = key, category
            continue
        row = MaskingValue(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            value=value,
            category=category,
            placeholder=key,
        )
        repo.add_masking_value(session, row)
        rows.append(row)
    session.flush()


def for_request(
    session: Session,
    conv: Conversation,
    health: Callable[[list[dict[str, str]]], tuple[str, ...]] | None = None,
    *,
    first: str | None = None,
    send_once: Iterable[str] = (),
) -> Masking:
    return Masking(
        rules(session, conv, send_once=send_once),
        health,
        table(session, conv.id),
        first,
        lambda masked: remember(session, conv.id, masked),
    )


# ------------------------------------------------------------------ what each message looked like
def _distinct_keys(found: Iterable[Found]) -> list[str]:
    keys: list[str] = []
    for f in found:
        if f.key and f.key not in keys:
            keys.append(f.key)
    return keys


def record(
    session: Session, conv: Conversation, message_id: str, typed: str, masking: Masking
) -> None:
    """Keep what the person's message looked like when it went out: the text with placeholders
    and which placeholders it holds. Nothing is kept when nothing was hidden or sent as it is."""
    masked = privacy.mask(
        [{"role": "user", "content": typed}],
        masking.rules,
        instruct=False,
        table=table(session, conv.id),
        first=typed,
    )
    remember(session, conv.id, masked)
    keys = _distinct_keys(masked.found)
    sent = len({(f.category, f.value.casefold()) for f in masked.found if f.action == "sent"})
    existing = repo.masking_record(session, message_id)
    if not keys and not sent:
        if existing is not None:
            session.delete(existing)
        return
    repo.put_masking_record(
        session,
        MaskingRecord(
            message_id=message_id,
            conversation_id=conv.id,
            sent_text=masked.messages[0]["content"],
            placeholders=",".join(keys),
            sent_as_is=sent,
            model_id=conv.model_id,
        ),
    )
    log_event(log, "masking_recorded", hidden=len(keys), sent=sent)


def counts(session: Session, messages: list[Message]) -> dict[str, tuple[int, int]]:
    """Per message sent to a cloud model: (details hidden, details sent as they are)."""
    ids = [m.id for m in messages if m.role == "user"]
    return {
        r.message_id: (len([k for k in r.placeholders.split(",") if k]), r.sent_as_is)
        for r in repo.masking_records(session, ids)
    }


_KEY = re.compile(r"\[([A-Z_]+_\d+)\]")


def record_out(session: Session, conversation_id: str, message_id: str) -> MaskRecordOut:
    row = repo.masking_record(session, message_id)
    if row is None or row.conversation_id != conversation_id:
        raise not_found("masking_record")
    keys = [k for k in row.placeholders.split(",") if k]
    values = table(session, conversation_id)
    segments: list[MaskSegment] = []
    last = 0
    for m in _KEY.finditer(row.sent_text):
        if m.group(1) not in keys:
            continue
        if m.start() > last:
            segments.append(MaskSegment(text=row.sent_text[last : m.start()]))
        key = m.group(1)
        segments.append(
            MaskSegment(text=m.group(0), key=key, category=key.rsplit("_", 1)[0], action="hidden")
        )
        last = m.end()
    if last < len(row.sent_text):
        segments.append(MaskSegment(text=row.sent_text[last:]))
    rid = linked.resource_for(row.model_id) if row.model_id else None
    return MaskRecordOut(
        message_id=row.message_id,
        sent_at=row.created_at,
        model_id=row.model_id,
        model_name=linked.model_name(rid, row.model_id) if rid and row.model_id else row.model_id,
        text=segments,
        placeholders=[MaskPlaceholder(key=k, value=values[k]) for k in keys if k in values],
        hidden=len(keys),
        sent_as_is=row.sent_as_is,
    )


# ------------------------------------------------------------------ the person's choices
def set_choice(session: Session, conv: Conversation, value: str, choice: str | None) -> None:
    """ "Always send in this conversation" (``send``), "Hide this" (``hide``) or neither. The
    choice is kept with the conversation, so the person is not asked the same thing twice."""
    clean = value.strip()
    if not clean:
        raise AppError("masking_value_empty", 400)
    rows = [r for r in repo.masking_values(session, conv.id) if _same(r.value, clean)]
    fixed = privacy.policy().fixed
    if choice == "send" and (
        fixed("TERM", clean) or fixed("URL", clean) or any(fixed(r.category, r.value) for r in rows)
    ):
        raise AppError("masking_value_locked", 400)
    if rows:
        for r in rows:
            r.choice = choice
    elif choice is not None:
        repo.add_masking_value(
            session,
            MaskingValue(
                id=str(uuid.uuid4()),
                conversation_id=conv.id,
                value=clean,
                category="TERM" if choice == "hide" else "",
                choice=choice,
            ),
        )
    session.flush()
    log_event(log, "masking_choice", choice=choice or "none")


# ------------------------------------------------------------------ what would be sent
def _segments(text: str, found: list[Found]) -> list[MaskSegment]:
    out: list[MaskSegment] = []
    last = 0
    for f in sorted(found, key=lambda f: f.start):
        if f.start > last:
            out.append(MaskSegment(text=text[last : f.start]))
        shown = f"[{f.key}]" if f.key else f.value
        out.append(
            MaskSegment(
                text=shown, key=f.key, category=f.category, action=f.action, original=f.value
            )
        )
        last = f.end
    if last < len(text):
        out.append(MaskSegment(text=text[last:]))
    return out


def preview(session: Session, conv: Conversation, body: MaskPreviewIn) -> MaskPreviewOut:
    """What a send, an Ask again or a move would send to a cloud model, with every detail found.
    The real values are returned only to this computer's window, to show in Review."""
    empty = MaskPreviewOut(
        applies=False, messages=[], details=[], hidden=0, sent=0, counts={}, password=False
    )
    to_cloud = body.scope == "move" or conv.current_provider == "resource"
    if not to_cloud or not privacy_rules.ENABLED:
        return empty
    if body.scope == "send":
        messages = [{"role": "user", "content": body.text or ""}]
        first = body.text or ""
    elif body.scope == "regenerate":
        last = next(
            (m for m in reversed(list(repo.messages(session, conv.id))) if m.role == "user"), None
        )
        if last is None:
            return empty
        messages = [{"role": "user", "content": last.content}]
        first = last.content
    else:
        history = [m for m in repo.messages(session, conv.id) if m.role in ("user", "assistant")]
        messages = [{"role": m.role, "content": m.content} for m in history[-PREVIEW_MESSAGES:]]
        first = None
    policy = rules(
        session,
        conv,
        resource_id=body.resource_id if body.scope == "move" else None,
        model_id=body.model_id if body.scope == "move" else None,
        send_once=body.send_once,
    )
    try:
        masked = privacy.mask(
            messages, policy, instruct=False, table=table(session, conv.id), first=first
        )
    except Exception as exc:
        log_event(log, "masking_failed")
        raise AppError("masking_failed", 422) from exc
    choices = {
        v.value.strip().casefold(): v.choice
        for v in repo.masking_values(session, conv.id)
        if v.choice
    }
    details: list[MaskDetail] = []
    seen: set[tuple[str, str]] = set()
    for f in masked.found:
        if f.action == "age":
            continue
        mark = (f.category, f.value.strip().casefold())
        if mark in seen:
            continue
        seen.add(mark)
        choice = choices.get(mark[1])
        details.append(
            MaskDetail(
                value=f.value,
                category=f.category,
                key=f.key,
                action=f.action,
                locked=policy.fixed(f.category, f.value),
                always_send=choice == "send",
                hidden_by_you=choice == "hide",
            )
        )
    by_message: dict[int, list[Found]] = {}
    for f in masked.found:
        by_message.setdefault(f.message, []).append(f)
    return MaskPreviewOut(
        applies=True,
        messages=[
            MaskMessage(role=m["role"], segments=_segments(m["content"], by_message.get(i, [])))
            for i, m in enumerate(messages)
        ],
        details=details,
        hidden=len({f.key for f in masked.found if f.key}),
        sent=len({(f.category, f.value.casefold()) for f in masked.found if f.action == "sent"}),
        counts={k: v for k, v in sorted(masked.counts.items()) if k != "AGE"},
        password=any(f.category in privacy_rules.LOCKED for f in masked.found),
    )
