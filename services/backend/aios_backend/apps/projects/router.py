"""HTTP endpoints for workspaces and projects (MVP 9.3). Thin: validate, call the service, return
a schema."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from aios_backend.apps.projects import service
from aios_backend.apps.projects.schemas import (
    CompanyAi,
    ExportIn,
    ExportOut,
    ImportIn,
    ImportOut,
    PackageRecordOut,
    ProjectCreate,
    ProjectOut,
    ProjectPatch,
    Reclassify,
    ReclassifyOut,
    WorkspaceCreate,
    WorkspaceCreated,
    WorkspaceOut,
    WorkspacePatch,
)
from aios_backend.deps import AppSettings
from db.session import DbSession

router = APIRouter(tags=["projects"])


# ------------------------------------------------------------------ workspaces
@router.get("/workspaces", summary="All workspaces, oldest first")
def list_workspaces(session: DbSession) -> list[WorkspaceOut]:
    return [WorkspaceOut.model_validate(w) for w in service.list_workspaces(session)]


@router.post(
    "/workspaces",
    status_code=status.HTTP_201_CREATED,
    summary="Create a workspace together with its first project",
)
def create_workspace(body: WorkspaceCreate, session: DbSession) -> WorkspaceCreated:
    return service.create_workspace(
        session, body.name, body.first_project_name, body.classification
    )


@router.patch("/workspaces/{workspace_id}", summary="Rename a workspace")
def rename_workspace(workspace_id: str, body: WorkspacePatch, session: DbSession) -> WorkspaceOut:
    return WorkspaceOut.model_validate(service.rename_workspace(session, workspace_id, body.name))


# ------------------------------------------------------------------ projects
@router.get(
    "/projects",
    summary="Projects, newest first: of one workspace, and optionally only archived or active",
)
def list_projects(
    session: DbSession,
    archived: bool | None = None,
    workspace_id: Annotated[str | None, Query(max_length=64)] = None,
) -> list[ProjectOut]:
    found = service.list_projects(session, archived, workspace_id)
    return [ProjectOut.model_validate(p) for p in found]


@router.post("/projects", status_code=status.HTTP_201_CREATED, summary="Create a project")
def create_project(body: ProjectCreate, session: DbSession) -> ProjectOut:
    return ProjectOut.model_validate(
        service.create_project(session, body.name, body.classification, body.workspace_id)
    )


@router.get("/projects/{project_id}", summary="One project")
def get_project(project_id: str, session: DbSession) -> ProjectOut:
    return ProjectOut.model_validate(service.get_project(session, project_id))


@router.patch("/projects/{project_id}", summary="Rename or archive a project")
def update_project(project_id: str, body: ProjectPatch, session: DbSession) -> ProjectOut:
    project = service.update_project(session, project_id, body.name, body.archived)
    return ProjectOut.model_validate(project)


@router.delete(
    "/projects/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a project and everything in it",
)
def delete_project(project_id: str, session: DbSession) -> None:
    service.delete_project(session, project_id)


@router.post(
    "/projects/{project_id}/reclassify",
    summary="Change classification; lowering creates a reviewed copy",
)
def reclassify(project_id: str, body: Reclassify, session: DbSession) -> ReclassifyOut:
    return service.reclassify(session, project_id, body.to)


@router.put("/projects/{project_id}/company-ai", summary="Use Company AI for new conversations")
def set_company_ai(
    project_id: str, body: CompanyAi, session: DbSession, settings: AppSettings
) -> ProjectOut:
    project = service.set_company_ai(session, settings, project_id, body.enabled, body.confirmed)
    return ProjectOut.model_validate(project)


@router.post("/projects/{project_id}/export", summary="Write a Project Package v1 file")
def export_project(project_id: str, body: ExportIn, session: DbSession) -> ExportOut:
    return service.export_project(session, project_id, body.path, body.confirmed)


@router.post(
    "/projects/import",
    status_code=status.HTTP_201_CREATED,
    summary="Import a Project Package v1 file (all or nothing)",
)
def import_project(body: ImportIn, session: DbSession) -> ImportOut:
    return service.import_project(session, body.path, body.workspace_id)


@router.get("/projects/{project_id}/packages", summary="Export and import history, newest first")
def package_history(project_id: str, session: DbSession) -> list[PackageRecordOut]:
    return service.package_history(session, project_id)
