"""Scoped local agent creation and optimistic single-file editing."""

import hashlib
import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from runtime.config import settings
from runtime.definitions import get_definition, project_file, toolset_names, validate_name
from runtime.environment import environment
from runtime.initializer import SetupError, apply_initialization, plan_initialization
from runtime.sessions import identifier, namespace

from .models import AgentCreate, AgentEditor, ConfigEdit, EditableSettings, InstructionsEdit
from .service import ARCHIVED_AGENTS, agent_names, safe_label


class ManagementError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def bounded(path: Path, limit: int = 65536) -> bytes:
    if not path.is_file():
        raise ManagementError("Required project file is missing or not a regular file", 409)
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ManagementError("File exceeds Studio editing limit", 409)
    return data


def revision(*parts: bytes) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(len(part).to_bytes(8, "big"))
        digest.update(part)
    return digest.hexdigest()


def reject_credentials(value: str, env: Mapping[str, str]) -> None:
    if any(
        secret and secret in value
        for secret in (env.get("OPENAI_API_KEY"), env.get("ANTHROPIC_API_KEY"))
    ):
        raise ManagementError(
            "Known provider credential found in editable content; remove it locally", 409
        )


def validate_model(model: str | None, env: Mapping[str, str]) -> None:
    if model is not None and (safe_label(model, env) is None or model.startswith(("sk-", "sk_"))):
        raise ManagementError("Enter a model identifier, not a credential or free-form value")


def validate_settings(raw: dict[str, Any], name: str) -> None:
    c = settings(overrides=raw, environ={})
    if c["agent_definition"] != name:
        raise ManagementError("Configuration must select its own agent definition", 409)
    if c["store"] != "none":
        namespace(c["project"], c["user"], c["agent"], "session")
        identifier(c["session"])
        if c["ttl_seconds"] <= c["deadline"] + 60:
            raise ManagementError("Session retention must exceed the deadline plus 60 seconds")
    elif c["enable_memory"]:
        raise ManagementError("Enable storage before enabling explicit memory")


def create_agent(root: Path, request: AgentCreate) -> str:
    env = environment(root)
    reject_credentials(request.name + "\n" + request.purpose, env)
    validate_model(request.model, env)
    if not request.purpose.strip() or request.toolset not in toolset_names():
        raise ManagementError("Enter a purpose and choose a registered toolset")
    if project_file(root, f"{ARCHIVED_AGENTS}/{validate_name(request.name)}").exists():
        raise ManagementError("Agent is archived; restore it or choose a different name", 409)
    try:
        plan = plan_initialization(
            request.name,
            root=root,
            purpose=request.purpose,
            toolset=request.toolset,
            overrides={"provider": request.provider, "model": request.model},
        )
        apply_initialization(plan)
    except SetupError as exc:
        if str(exc) in {
            "AGENT_TARGET_EXISTS",
            "AGENT_NAME_ALREADY_REGISTERED",
            "INITIALIZER_TARGET_EXISTS",
        }:
            raise ManagementError(
                "Agent or scaffold already exists; choose a new name", 409
            ) from None
        raise ManagementError(
            "Unable to initialize this agent; check local project and inputs"
        ) from None
    except FileExistsError:
        raise ManagementError("Agent or scaffold already exists; choose a new name", 409) from None
    return request.name


def paths(root: Path, name: str) -> tuple[Path, Path, Path]:
    source = agent_names(root).get(name)
    if source != "project":
        raise ManagementError(
            "Only project-generated agents can be edited", 404 if source is None else 409
        )
    folder = f"runtime/agents/{name}"
    return (
        project_file(root, folder + "/definition.json"),
        project_file(root, folder + "/config.json"),
        project_file(root, folder + "/instructions.md"),
    )


def snapshot(root: Path, name: str) -> tuple[AgentEditor, dict[str, Any], bytes, bytes]:
    manifest_path, config_path, prompt_path = paths(root, name)
    manifest = bounded(manifest_path)
    definition = get_definition(name, root)
    raw_bytes = bounded(config_path)
    raw = json.loads(raw_bytes)
    if not isinstance(raw, dict):
        raise ManagementError("Configuration must be a JSON object", 409)
    validate_settings(raw, name)
    env = environment(root)
    c = settings(overrides=raw, environ={})
    validate_model(c["model"], env)
    projected = EditableSettings.model_validate(
        {key: c[key] for key in EditableSettings.model_fields}
    )
    text, prompt_revision = None, None
    # Never expose arbitrary instruction paths or replace a CLI override.
    if (
        c["instructions_file"] is None
        and definition.instructions_file == f"runtime/agents/{name}/instructions.md"
        and "AGENT_INSTRUCTIONS_FILE" not in env
    ):
        prompt_bytes = bounded(prompt_path, 131072)
        text = prompt_bytes.decode("utf-8")
        if len(text) > 32768:
            raise ManagementError("Instructions exceed Studio editing limit", 409)
        reject_credentials(text, env)
        prompt_revision = revision(manifest, prompt_bytes)
    toolset = json.loads(manifest)["toolset"]
    editor = AgentEditor(
        name=name,
        toolset=toolset,
        settings=projected,
        config_revision=revision(manifest, raw_bytes),
        instructions=text,
        instructions_revision=prompt_revision,
        environment_overrides=sorted(key for key in c if "AGENT_" + key.upper() in env),
    )
    return editor, raw, manifest, raw_bytes


def atomic_replace(path: Path, content: bytes, expected: bytes) -> None:
    """Replace one file atomically; the caller holds the process edit lock."""
    mode = path.stat().st_mode & 0o777
    fd, temp_name = tempfile.mkstemp(prefix=".studio-", dir=path.parent)
    temporary = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        temporary.chmod(mode)
        if (
            path.is_symlink()
            or any(parent.is_symlink() for parent in path.parents)
            or bounded(path, 131072) != expected
        ):
            raise ManagementError("File changed outside Studio; reload before saving", 409)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save_config(root: Path, name: str, edit: ConfigEdit) -> AgentEditor:
    editor, raw, manifest, previous = snapshot(root, name)
    if editor.config_revision != edit.revision:
        raise ManagementError("Configuration changed; reload before saving", 409)
    env = environment(root)
    validate_model(edit.settings.model, env)
    updated = {**raw, **edit.settings.model_dump()}
    validate_settings(updated, name)
    manifest_path, config_path, _ = paths(root, name)
    if bounded(manifest_path) != manifest:
        raise ManagementError("Definition changed; reload before saving", 409)
    content = (json.dumps(updated, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(content) > 65536:
        raise ManagementError("Configuration exceeds Studio editing limit")
    atomic_replace(config_path, content, previous)
    return snapshot(root, name)[0]


def save_instructions(root: Path, name: str, edit: InstructionsEdit) -> AgentEditor:
    editor, _, manifest, config_bytes = snapshot(root, name)
    if editor.instructions_revision is None or editor.instructions_revision != edit.revision:
        raise ManagementError(
            "Instructions changed or use a custom path; reload before saving", 409
        )
    if not edit.instructions.strip() or "\0" in edit.instructions:
        raise ManagementError("Instructions must contain nonempty text")
    reject_credentials(edit.instructions, environment(root))
    manifest_path, config_path, prompt_path = paths(root, name)
    previous = bounded(prompt_path, 131072)
    if (
        revision(manifest, previous) != edit.revision
        or bounded(manifest_path) != manifest
        or bounded(config_path) != config_bytes
    ):
        raise ManagementError("Instructions changed; reload before saving", 409)
    content = edit.instructions.encode("utf-8")
    if len(content) > 131072:
        raise ManagementError("Instructions exceed Studio editing limit")
    atomic_replace(prompt_path, content, previous)
    return snapshot(root, name)[0]
