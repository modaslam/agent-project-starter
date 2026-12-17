"""Scoped workspace bundle transfer endpoints."""

from contextlib import AbstractContextManager

from fastapi import APIRouter, Request

from ..bundles import Bundles
from ..models import (
    BundleApply,
    BundlePreview,
    BundleReceipt,
    BundleResume,
    BundleReview,
    BundleSelection,
    WorkspaceBundle,
)
from ._shared import TokenGuard, local_access


def create_router(
    bundles: Bundles, require_token: TokenGuard, edits: AbstractContextManager[object]
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/bundles")

    @router.post("/export", operation_id="exportWorkspaceBundle")
    def export_bundle(body: BundleSelection, request: Request) -> WorkspaceBundle:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to export the selected local assets"):
            return bundles.export(body)

    @router.post("/preview", operation_id="previewWorkspaceBundle")
    def preview_bundle(body: BundleReview, request: Request) -> BundlePreview:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to validate this workspace bundle"):
            return bundles.plan(body)[0]

    @router.post("/import", operation_id="importWorkspaceBundle")
    def import_bundle(body: BundleApply, request: Request) -> BundleReceipt:
        require_token(request, mutation=True)
        with local_access(
            edits, "Unable to complete the bundle import. Check for a pending import."
        ):
            return bundles.apply(body)

    @router.get("/pending", operation_id="getPendingWorkspaceBundle")
    def pending_bundle(request: Request) -> BundleReceipt | None:
        require_token(request)
        with local_access(edits, "Unable to read the local import journal"):
            return bundles.storage.pending()

    @router.post("/resume", operation_id="resumeWorkspaceBundle")
    def resume_bundle(body: BundleResume, request: Request) -> BundleReceipt:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to finish the pending bundle import"):
            return bundles.storage.resume(body.revision)

    @router.post("/discard", operation_id="discardWorkspaceBundle")
    def discard_bundle(body: BundleResume, request: Request) -> BundleReceipt:
        require_token(request, mutation=True)
        with local_access(edits, "Unable to discard the pending bundle import"):
            return bundles.storage.discard(body.revision)

    return router
