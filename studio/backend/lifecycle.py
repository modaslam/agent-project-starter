"""Scoped lifecycle operations for canonical generated agent scaffolds."""

import json
import os
from pathlib import Path
from typing import Any

from runtime.config import settings
from runtime.definitions import (
    builtin_definition_names,
    project_file,
    select_tools,
    toolset_names,
    validate_name,
)
from runtime.environment import environment
from runtime.initializer import apply_initialization, plan_initialization

from .management import (
    ManagementError,
    bounded,
    reject_credentials,
    revision,
    validate_model,
    validate_settings,
)
from .models import EditableSettings, LifecycleChange, LifecyclePreview
from .service import ARCHIVED_AGENTS
from .versions import DIRECTORY as VERSION_DIRECTORY

FILES = ("definition.json", "config.json", "instructions.md", "README.md")
DELETED_AGENTS = ".agent-state/studio-deleted-agents"


def folders(root: Path, name: str) -> tuple[Path, Path]:
    validate_name(name)
    if name in builtin_definition_names():
        raise ManagementError("Built-in agents cannot be changed", 409)
    return (
        project_file(root, f"runtime/agents/{name}"),
        project_file(root, f"{ARCHIVED_AGENTS}/{name}"),
    )


def contents(root: Path, folder: Path, name: str) -> dict[str, bytes]:
    if not folder.is_dir() or {p.name for p in folder.iterdir()} != set(FILES):
        raise ManagementError(
            "Only canonical four-file generated scaffolds can be managed; review custom files locally",
            409,
        )
    data = {
        f: bounded(project_file(root, (folder / f).relative_to(root).as_posix()), 131072)
        for f in FILES
    }
    manifest = json.loads(data["definition.json"])
    if (
        not isinstance(manifest, dict)
        or set(manifest) - {"tools"}
        != {"name", "version", "instructions_file", "toolset", "knowledge_file"}
        or manifest["name"] != name
        or manifest["instructions_file"] != f"runtime/agents/{name}/instructions.md"
        or manifest["knowledge_file"] != f"knowledge/projects/{name}.md"
        or not isinstance(manifest["version"], str)
        or not manifest["version"].strip()
        or len(manifest["version"]) > 64
        or not isinstance(manifest["toolset"], str)
        or manifest["toolset"] not in toolset_names()
    ):
        raise ManagementError("Agent declaration is not a canonical generated scaffold", 409)
    if "tools" in manifest:
        select_tools(manifest["tools"])
    return data


def duplication_settings(root: Path, name: str, data: dict[str, bytes]) -> dict[str, Any]:
    raw = json.loads(data["config.json"])
    if not isinstance(raw, dict):
        raise ManagementError("Agent configuration is invalid", 409)
    validate_settings(raw, name)
    config = settings(overrides=raw, environ={})
    if config["instructions_file"] or config["skill"]:
        raise ManagementError("Custom instructions and skill overrides cannot be duplicated", 409)
    text = data["instructions.md"].decode("utf-8")
    if not text.strip() or "\0" in text or len(text) > 32768:
        raise ManagementError("Agent instructions cannot be duplicated", 409)
    env = environment(root)
    reject_credentials(text, env)
    validate_model(config["model"], env)
    return EditableSettings.model_validate(
        {key: config[key] for key in EditableSettings.model_fields}
    ).model_dump()


def inspect(
    root: Path, name: str, active_run: bool
) -> tuple[LifecyclePreview, Path, dict[str, bytes]]:
    active, archived = folders(root, name)
    if active.exists() and archived.exists():
        raise ManagementError("Active and archived agent folders conflict; resolve locally", 409)
    folder = archived if archived.exists() else active
    if not folder.exists():
        raise ManagementError("Agent not found", 404)
    data = contents(root, folder, name)
    is_archived = folder == archived
    can_duplicate = True
    try:
        duplication_settings(root, name, data)
    except (OSError, ValueError, TypeError, RuntimeError):
        can_duplicate = False
    preview = LifecyclePreview(
        name=name,
        archived=is_archived,
        active_run=active_run,
        revision=revision(folder.relative_to(root).as_posix().encode(), *[data[f] for f in FILES]),
        files=[(folder / f).relative_to(root).as_posix() for f in FILES],
        preserved=[
            f"knowledge/projects/{name}.md",
            f".agent-state/studio-knowledge/{name}.json",
            f".agent-state/studio-vectors/{name}.sqlite3",
            f".agent-state/{name}/ (runtime state, logs and metrics)",
            "Run history and archived runs",
            "Evaluation reviews",
            "Conversation notebooks",
            "Agent version history",
            "Provider credentials and external data",
        ],
        can_duplicate=can_duplicate and not active_run,
    )
    return preview, folder, data


def move(
    root: Path, source: Path, destination: Path, expected: dict[str, bytes], name: str
) -> None:
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    project_file(root, destination.relative_to(root).as_posix())
    if destination.exists():
        raise ManagementError("Destination already exists; no files were overwritten", 409)
    if contents(root, source, name) != expected:
        raise ManagementError("Agent files changed; review the latest preview", 409)
    # Same-workspace atomic directory move, no copying or recursive traversal.
    os.rename(source, destination)


def change(root: Path, name: str, request: LifecycleChange, active_run: bool) -> str:
    preview, source, data = inspect(root, name, active_run)
    if preview.active_run:
        raise ManagementError("Wait for the agent's active Playground run to finish", 409)
    if request.revision != preview.revision:
        raise ManagementError("Agent files changed; review the latest preview", 409)
    active, archived = folders(root, name)
    if request.action == "duplicate":
        if not request.new_name:
            raise ManagementError("Enter a new agent name")
        target, target_archive = folders(root, request.new_name)
        if target.exists() or target_archive.exists():
            raise ManagementError("Agent already exists or is archived", 409)
        if any(
            project_file(root, path).exists()
            for path in (
                f".agent-state/{request.new_name}",
                f".agent-state/studio-knowledge/{request.new_name}.json",
                f".agent-state/studio-vectors/{request.new_name}.sqlite3",
                f"{VERSION_DIRECTORY}/{request.new_name}.sqlite3",
                f"{DELETED_AGENTS}/{request.new_name}",
            )
        ):
            raise ManagementError("Target name has preserved local data; choose a fresh name", 409)
        reject_credentials(request.new_name, environment(root))
        overrides = duplication_settings(root, name, data)
        manifest = json.loads(data["definition.json"])
        plan = plan_initialization(
            request.new_name,
            root=root,
            purpose=f"Duplicated from {name}; review before use.",
            toolset=manifest["toolset"],
            tools=manifest.get("tools"),
            overrides=overrides,
        )
        prompt = project_file(root, f"runtime/agents/{request.new_name}/instructions.md")
        plan[prompt] = data["instructions.md"]
        if contents(root, source, name) != data:
            raise ManagementError("Agent files changed; review the latest preview", 409)
        apply_initialization(plan)
        return request.new_name
    if request.action == "archive":
        if preview.archived:
            raise ManagementError("Agent is already archived", 409)
        move(root, active, archived, data, name)
    elif request.action == "restore":
        if not preview.archived:
            raise ManagementError("Agent is not archived", 409)
        move(root, archived, active, data, name)
    else:
        if request.confirmation != name:
            raise ManagementError("Enter the exact agent name to confirm deletion")
        staging = project_file(root, f"{DELETED_AGENTS}/{name}")
        move(root, source, staging, data, name)
        # Delete only the four previewed files. Unexpected content is never
        # traversed or removed, and failed cleanup leaves a local staging folder.
        try:
            for f in FILES:
                project_file(root, (staging / f).relative_to(root).as_posix()).unlink()
            staging.rmdir()
        except (OSError, ValueError):
            raise ManagementError(
                "Agent removed from catalog; cleanup incomplete in .agent-state/studio-deleted-agents",
                409,
            ) from None
    return name
