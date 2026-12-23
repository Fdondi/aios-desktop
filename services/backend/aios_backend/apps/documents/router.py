"""HTTP endpoints for documents and saved copies (Documents as output v1.0). Thin: validate, call
the service. Electron main shows the save window and passes the path the person picked (B14)."""

from fastapi import APIRouter, Response, status

from aios_backend.apps.documents import service
from aios_backend.apps.documents.schemas import (
    DocumentContentOut,
    DocumentOut,
    DocumentProgressOut,
    SaveCopyIn,
    SavedOut,
    SaveTargetOut,
)
from aios_backend.runtime import GenerationsDep
from db.session import DbSession

router = APIRouter(tags=["documents"])


@router.get("/conversations/{conversation_id}/documents", summary="The documents of a conversation")
def list_documents(conversation_id: str, session: DbSession) -> list[DocumentOut]:
    return service.list_for_conversation(session, conversation_id)


@router.get("/projects/{project_id}/documents", summary="A project's documents, newest first")
def project_documents(project_id: str, session: DbSession) -> list[DocumentOut]:
    return service.list_for_project(session, project_id)


@router.get("/documents/{document_id}", summary="A document card: name, type, length, versions")
def get_document(document_id: str, session: DbSession) -> DocumentOut:
    return service.get(session, document_id)


@router.get("/documents/{document_id}/content", summary="A version of a document, for its view")
def document_content(
    document_id: str, session: DbSession, version: int | None = None
) -> DocumentContentOut:
    return service.content(session, document_id, version)


@router.get("/documents/{document_id}/progress", summary="The part being written, and its text")
def document_progress(
    document_id: str, session: DbSession, generations: GenerationsDep
) -> DocumentProgressOut:
    return service.progress(session, generations.current(), document_id)


@router.get("/documents/{document_id}/save-target", summary="What the save window offers")
def document_save_target(document_id: str, session: DbSession) -> SaveTargetOut:
    return service.save_target(session, document_id)


@router.post("/documents/{document_id}/save", summary="Save a copy where the person chose")
def save_document(document_id: str, body: SaveCopyIn, session: DbSession) -> SavedOut:
    return service.save_copy(session, document_id, body)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document with every version; saved copies are not touched",
)
def delete_document(document_id: str, session: DbSession) -> Response:
    service.delete(session, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/messages/{message_id}/save-target", summary="What Save as offers for an answer")
def answer_save_target(message_id: str, session: DbSession) -> SaveTargetOut:
    return service.answer_target(session, message_id)


@router.post("/messages/{message_id}/save", summary="Save as: an answer as a file, with no AI")
def save_answer(message_id: str, body: SaveCopyIn, session: DbSession) -> SavedOut:
    return service.save_answer(session, message_id, body)
