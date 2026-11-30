"""User-triggered webpage previews and local skill library endpoints."""

from contextlib import AbstractContextManager
from http.client import HTTPException as TransportError
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, Request

from runtime import web_reader
from runtime.environment import environment

from .. import skills
from ..management import ManagementError, reject_credentials
from ..models import (
    PublicUrl,
    SkillEdit,
    SkillEntry,
    SkillImportPreview,
    SkillSummary,
    WebPagePreview,
)
from ._shared import TokenGuard, local_access


def create_router(
    root: Path, require_token: TokenGuard, edits: AbstractContextManager[object]
) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    def preview_environment(url: str) -> dict[str, str]:
        try:
            env = environment(root)
        except (OSError, ValueError):
            raise ManagementError(
                "Check the local workspace environment before reading a URL", 409
            ) from None
        reject_credentials(unquote(url), env)
        return env

    @router.post("/web/preview", operation_id="previewWebPage")
    def preview_web(body: PublicUrl, request: Request) -> WebPagePreview:
        require_token(request, mutation=True)
        env = preview_environment(body.url)
        try:
            result = WebPagePreview.model_validate(web_reader.read_page(body.url))
        except (OSError, LookupError, ValueError, TransportError):
            raise ManagementError(
                "Could not read this public HTTPS page. Use its direct URL.", 422
            ) from None
        reject_credentials(result.title + "\n" + result.text, env)
        return result

    @router.get("/skills", operation_id="getSkills")
    def list_skills(request: Request) -> list[SkillSummary]:
        require_token(request)
        with local_access(edits, "Could not read the skill library"):
            return [summary for _, summary in skills.skill_paths(root).values()]

    @router.get("/skills/{name}", operation_id="getSkill")
    def read_skill(name: str, request: Request) -> SkillEntry:
        require_token(request)
        with local_access(edits, "Could not read the selected skill"):
            return skills.read(root, name)

    @router.post("/skills", operation_id="saveSkill")
    def save_skill(body: SkillEdit, request: Request) -> SkillEntry:
        require_token(request, mutation=True)
        with local_access(edits, "Could not save the skill. Check its name and text."):
            return skills.save(root, body)

    @router.post("/skills/import-preview", operation_id="previewSkillImport")
    def preview_skill(body: PublicUrl, request: Request) -> SkillImportPreview:
        require_token(request, mutation=True)
        env = preview_environment(body.url)
        try:
            text, _, truncated = web_reader.fetch(body.url, {"text/plain", "text/markdown"})
        except (OSError, LookupError, ValueError, TransportError):
            raise ManagementError("Use a direct public HTTPS URL to raw Markdown.", 422) from None
        text = text.removeprefix("\ufeff")
        if truncated or not text.strip() or len(text) > 16000 or "\0" in text:
            raise ManagementError("Choose a nonempty skill of up to 16,000 characters")
        reject_credentials(text, env)
        return SkillImportPreview(text=text)

    return router
