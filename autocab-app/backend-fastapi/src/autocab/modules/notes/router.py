"""/api/v1/notes: the sample resource of the starter. Thin: parse, check, call the service.

Read: any identified user; the detail adds ``can_edit`` (null when OpenFGA fails).
Create: ``writer`` on the app in OpenFGA (group team-aiops through authz/seed.yaml).
Change and delete: ``can_edit`` on the note (its owner, or a writer of the app). Admins
of the platform (AUTH_ADMIN_GROUPS) pass every check. The checks live in NoteService.
``/notes/stats`` is declared before ``/notes/{note_id}``.
"""

import uuid
from typing import Annotated

import aiops_postgres
from aiops_auth.authz import AuthzLike
from aiops_auth.fastapi import CurrentUser
from fastapi import APIRouter, Depends, Query, Request, Response

from autocab.core.deps import get_authz, get_resources
from autocab.core.problems import PROBLEM_RESPONSES, WRITE_PROBLEM_RESPONSES
from autocab.core.resources import Resources
from autocab.modules.notes.dto import (
    NoteCreate,
    NoteDetailOut,
    NoteOut,
    NotePage,
    NoteStats,
    NoteUpdate,
)
from autocab.modules.notes.repo import NoteRepository, PgNoteRepository
from autocab.modules.notes.service import NoteService

router = APIRouter(tags=["notes"], responses=PROBLEM_RESPONSES)


async def get_note_repo(
    resources: Annotated[Resources, Depends(get_resources)],
) -> NoteRepository:
    """The repository on the shared pool. Tests override this dependency with a fake.

    ``async def``: it only builds an object; the SQL runs later in the (sync) route, in
    the threadpool."""
    db = resources.db
    # A real check, not ``assert`` (python -O removes asserts).
    if not isinstance(db, aiops_postgres.Client):
        raise RuntimeError(f"Resources.db must be aiops_postgres.Client, got {type(db).__name__}")
    return PgNoteRepository(db)


async def get_note_service(
    repo: Annotated[NoteRepository, Depends(get_note_repo)],
    authz: Annotated[AuthzLike, Depends(get_authz)],
) -> NoteService:
    return NoteService(repo, authz)


Service = Annotated[NoteService, Depends(get_note_service)]


@router.get("/notes", operation_id="listNotes")
def list_notes(
    user: CurrentUser,
    service: Service,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query(max_length=500)] = None,
    q: Annotated[str | None, Query(max_length=200, description="Part of the title")] = None,
) -> NotePage:
    """Notes, newest first. Pass ``next_cursor`` back as ``cursor`` for the next page."""
    return service.list(limit=limit, cursor=cursor, q=q)


_STR = {"type": "string"}


@router.post(
    "/notes",
    operation_id="createNote",
    status_code=201,
    responses={
        201: {"headers": {"Location": {"description": "Path of the new note", "schema": _STR}}},
        **WRITE_PROBLEM_RESPONSES,
    },
)
def create_note(
    data: NoteCreate, user: CurrentUser, service: Service, request: Request, response: Response
) -> NoteOut:
    """Create a note (writer on the app). ``Location`` is the path of the new note."""
    note = service.create(user, data)
    # url_for adds the ROOT_PATH prefix; only the path is sent (no scheme or host).
    response.headers["Location"] = request.url_for("get_note", note_id=note.note_id).path
    return note


@router.get("/notes/stats", operation_id="getNoteStats")
def note_stats(user: CurrentUser, service: Service) -> NoteStats:
    """Counts for the dashboard."""
    return service.stats()


@router.get("/notes/{note_id}", operation_id="getNote")
def get_note(note_id: uuid.UUID, user: CurrentUser, service: Service) -> NoteDetailOut:
    """One note, with ``can_edit`` for the caller (null when OpenFGA did not answer)."""
    return service.get(user, note_id)


@router.patch("/notes/{note_id}", operation_id="updateNote", responses=WRITE_PROBLEM_RESPONSES)
def update_note(
    note_id: uuid.UUID, data: NoteUpdate, user: CurrentUser, service: Service
) -> NoteOut:
    """Change the title and/or the body (owner of the note, or writer). Last write wins."""
    # No If-Match / version check, by design for the sample. An app where two people edit
    # the same record adds a version column and answers 412 on a mismatch.
    return service.update(user, note_id, data)


@router.delete("/notes/{note_id}", operation_id="deleteNote", status_code=204)
def delete_note(note_id: uuid.UUID, user: CurrentUser, service: Service) -> Response:
    """Delete a note (owner of the note, or writer)."""
    service.delete(user, note_id)
    return Response(status_code=204)
