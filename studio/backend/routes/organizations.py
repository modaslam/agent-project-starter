"""HTTP endpoints for the local roles and teams catalog."""

from contextlib import AbstractContextManager

from fastapi import APIRouter, Request

from ..models import (
    OrganizationDelete,
    OrganizationIndex,
    OrganizationRoleEdit,
    OrganizationTeamEdit,
)
from ..organizations import Organizations
from ._shared import TokenGuard, local_access


def create_router(
    organizations: Organizations,
    require_token: TokenGuard,
    edits: AbstractContextManager[object],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/organizations")

    @router.get("", operation_id="getOrganizations")
    def get_organizations(request: Request) -> OrganizationIndex:
        require_token(request)
        with local_access(edits, "Unable to access local organizations"):
            return organizations.get()

    @router.post("/roles", operation_id="saveOrganizationRole")
    def save_organization_role(body: OrganizationRoleEdit, request: Request) -> OrganizationIndex:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to access local organizations"):
            return organizations.change(body)

    @router.post("/teams", operation_id="saveOrganizationTeam")
    def save_organization_team(body: OrganizationTeamEdit, request: Request) -> OrganizationIndex:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to access local organizations"):
            return organizations.change(body)

    @router.post("/delete", operation_id="deleteOrganizationEntry")
    def delete_organization_entry(body: OrganizationDelete, request: Request) -> OrganizationIndex:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to access local organizations"):
            return organizations.change(body)

    return router
