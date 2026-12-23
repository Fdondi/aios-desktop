"""chats.db access for documents and the answers a copy is saved from."""

from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from db import outbox
from db.models import (
    Conversation,
    Document,
    DocumentVersion,
    KnowledgeDoc,
    Message,
    MessageSource,
    WebSearch,
)

record_event = outbox.record


def conversation(session: Session, conversation_id: str) -> Conversation | None:
    return session.get(Conversation, conversation_id)


def message(session: Session, message_id: str) -> Message | None:
    return session.get(Message, message_id)


def document(session: Session, document_id: str) -> Document | None:
    return session.get(Document, document_id)


def for_conversation(session: Session, conversation_id: str) -> Sequence[Document]:
    return session.scalars(
        select(Document)
        .where(Document.conversation_id == conversation_id)
        .order_by(Document.created_at, Document.id)
    ).all()


def for_project(session: Session, project_id: str) -> Sequence[tuple[Document, Conversation]]:
    """Newest first, each with its conversation (F14)."""
    rows = session.execute(
        select(Document, Conversation)
        .join(Conversation, Conversation.id == Document.conversation_id)
        .where(Conversation.project_id == project_id)
        .order_by(Document.updated_at.desc(), Document.id)
    ).all()
    return [(d, c) for d, c in rows]


def versions(session: Session, document_id: str) -> Sequence[DocumentVersion]:
    return session.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.number)
    ).all()


def version(session: Session, document_id: str, number: int) -> DocumentVersion | None:
    return session.scalars(
        select(DocumentVersion).where(
            DocumentVersion.document_id == document_id, DocumentVersion.number == number
        )
    ).first()


def delete_document(session: Session, document: Document) -> None:
    """Its text and every version (R13, T19), and the lines of the conversation about it: the
    card and each "version 2" line carry its title, so they go, but for one line with no text
    that says a document was deleted. The person's own messages stay."""
    mark = f'"document_id":"{document.id}"'
    lines = session.scalars(
        select(Message).where(
            Message.conversation_id == document.conversation_id,
            Message.role == "assistant",
            Message.knowledge.contains(mark),
        )
    ).all()
    session.execute(delete(DocumentVersion).where(DocumentVersion.document_id == document.id))
    session.delete(document)
    session.flush()
    ordered = sorted(lines, key=lambda m: m.position)
    for line in ordered[:-1]:
        session.delete(line)
    if ordered:
        # One line stays where the document was, without its title (design: "Document deleted,
        # with its versions. Copies you saved are not touched.").
        last = ordered[-1]
        last.content = ""
        last.knowledge = '{"kind":"document_deleted"}'
    session.flush()


def library_sources(session: Session, message_id: str) -> list[tuple[str, int, str]]:
    """The library documents an answer was written from (B12): name, page and place, each once,
    in the order the answer cites them. From message_sources, never from the model."""
    rows = session.execute(
        select(KnowledgeDoc.name, MessageSource.page, MessageSource.place)
        .join(KnowledgeDoc, KnowledgeDoc.id == MessageSource.doc_id)
        .where(MessageSource.message_id == message_id)
        .order_by(MessageSource.n)
    ).all()
    return [(name, page, place) for name, page, place in rows]


def web_pages(session: Session, message_id: str) -> list[str]:
    """The web pages an answer used (B12), as web_searches keeps them (JSON lists)."""
    return list(
        session.scalars(select(WebSearch.pages).where(WebSearch.message_id == message_id)).all()
    )
