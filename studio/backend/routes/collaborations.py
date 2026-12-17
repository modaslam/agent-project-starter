"""HTTP endpoints for local collaboration sessions."""

from contextlib import AbstractContextManager, nullcontext

from fastapi import APIRouter, Request

from ..collaboration import Collaborations
from ..models import (
    CollaborationCreate,
    CollaborationDelete,
    CollaborationDetail,
    CollaborationIndex,
    CollaborationRun,
)
from ..playground import RunAccess
from ._shared import TokenGuard, local_access


def create_router(
    collaborations: Collaborations,
    require_token: TokenGuard,
    edits: AbstractContextManager[object],
    run_access: RunAccess,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/collaborations")

    @router.get(
        "",
        response_model=CollaborationIndex,
        operation_id="getCollaborations",
    )
    def get_collaborations(request: Request) -> CollaborationIndex:
        require_token(request)
        with local_access(edits, "Unable to read local collaborations"):
            return collaborations.list()

    @router.post(
        "",
        response_model=CollaborationDetail,
        status_code=201,
        operation_id="createCollaboration",
    )
    def create_collaboration(body: CollaborationCreate, request: Request) -> CollaborationDetail:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to create local collaboration"):
            return collaborations.create(body)

    @router.get(
        "/{ident}",
        response_model=CollaborationDetail,
        operation_id="getCollaboration",
    )
    def get_collaboration(ident: str, request: Request) -> CollaborationDetail:
        require_token(request)
        collaborations.playground.wait_settled(ident)
        with local_access(edits, "Unable to read local collaboration"):
            return collaborations.get(ident)

    @router.post(
        "/{ident}/contribute",
        response_model=CollaborationDetail,
        operation_id="contributeCollaboration",
    )
    def contribute_collaboration(
        ident: str, body: CollaborationRun, request: Request
    ) -> CollaborationDetail:
        require_token(request, mutation=True)
        # The service takes the workspace locks itself and releases them during inference.
        with local_access(nullcontext(), "Unable to save contribution; refresh before retrying"):
            return collaborations.contribute(ident, body, run_access)

    @router.post(
        "/{ident}/delete",
        response_model=CollaborationIndex,
        operation_id="deleteCollaboration",
    )
    def delete_collaboration(
        ident: str, body: CollaborationDelete, request: Request
    ) -> CollaborationIndex:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to delete local collaboration"):
            return collaborations.delete(ident, body)

    return router
