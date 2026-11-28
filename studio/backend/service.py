"""Shared runtime adapters for read-only workspace discovery and doctor."""

import re
import time
from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, cast

from runtime.config import Config, settings
from runtime.definitions import (
    AgentDefinition,
    builtin_definition_names,
    get_definition,
    project_file,
    validate_name,
)
from runtime.doctor import diagnose
from runtime.environment import environment

from .models import AgentSummary, Readiness, ReadinessCheck, Workspace


class UnknownAgent(ValueError):
    pass


ARCHIVED_AGENTS = ".agent-state/studio-archived-agents"


def archived_names(root: Path) -> list[str]:
    folder = project_file(root, ARCHIVED_AGENTS)
    names: list[str] = []
    if folder.is_dir():
        for candidate in sorted(folder.iterdir()):
            try:
                name = validate_name(candidate.name)
                if candidate.is_dir() and not candidate.is_symlink():
                    names.append(name)
            except ValueError:
                continue
    return names


def agent_names(root: Path) -> dict[str, Literal["builtin", "project"]]:
    names: dict[str, Literal["builtin", "project"]] = {
        name: "builtin" for name in builtin_definition_names()
    }
    folder = project_file(root, "runtime/agents")
    if folder.is_dir():
        for candidate in sorted(folder.iterdir()):
            try:
                name = validate_name(candidate.name)
                if candidate.is_symlink() or not candidate.is_dir():
                    continue
                manifest = candidate / "definition.json"
                if manifest.exists() or manifest.is_symlink():
                    names.setdefault(name, "project")
            except ValueError:
                continue
    return names


def safe_label(value: str | None, env: Mapping[str, str]) -> str | None:
    """Display only identifier-shaped metadata, never raw config values/credentials."""
    if value is None or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", value):
        return None
    if any(
        secret and secret in value
        for secret in (env.get("OPENAI_API_KEY"), env.get("ANTHROPIC_API_KEY"))
    ):
        return None
    return value


def config_for(
    root: Path, name: str, source: Literal["builtin", "project"], env: Mapping[str, str]
) -> tuple[AgentDefinition, Config, str | None]:
    definition = get_definition(name, root)
    relative = f"runtime/agents/{name}/config.json"
    path = project_file(root, relative) if source == "project" else None
    if path is not None and path.exists():
        if not path.is_file() or path.stat().st_size > 65536:
            raise ValueError("Invalid agent configuration file")
    else:
        path = None
    # Selecting an agent explicitly overrides a global AGENT_AGENT_DEFINITION,
    # just as an explicit CLI flag would. Other environment overrides still apply.
    c = settings(path, {"agent_definition": name}, environ=env)
    # Doctor resolves output paths relative to CWD; normalize here against the
    # actual workspace even when the app was constructed from another directory.
    for key in ("database", "log_file", "metrics_file"):
        value = c[key]
        if value:
            c[key] = str(root / Path(value).expanduser())
    return definition, c, relative if path is not None else None


def summary(
    root: Path, name: str, source: Literal["builtin", "project"], env: Mapping[str, str] | None
) -> tuple[AgentSummary, Config | None]:
    if env is not None:
        try:
            definition, c, path = config_for(root, name, source, env)
            return AgentSummary(
                name=name,
                version=safe_label(definition.version, env),
                source=source,
                config_status="configured" if path else "default",
                provider=cast(Literal["demo", "openai", "claude"], c["provider"]),
                model=safe_label(c["model"], env),
                tool_count=len(definition.tools.schemas()),
                storage=cast(Literal["none", "memory", "sqlite"], c["store"]),
                config_file=path,
            ), c
        except (OSError, ValueError, TypeError, RuntimeError):
            pass
    return AgentSummary(name=name, source=source, config_status="invalid"), None


def load_environment(root: Path) -> dict[str, str] | None:
    try:
        return environment(root)
    except (OSError, ValueError):
        return None


def workspace(root: Path) -> Workspace:
    env = load_environment(root)
    return Workspace(
        name=root.name or "workspace",
        environment_status="ready" if env is not None else "invalid",
        agents=[summary(root, name, source, env)[0] for name, source in agent_names(root).items()],
        archived_agents=archived_names(root),
    )


def readiness(root: Path, name: str, *, include_dev: bool = False) -> Readiness:
    started = time.perf_counter()
    names = agent_names(root)
    if name not in names:
        raise UnknownAgent()
    env = load_environment(root)
    agent, c = summary(root, name, names[name], env)
    if c is None or env is None:
        return Readiness(
            agent=agent,
            status="NOT_READY",
            checks=[
                ReadinessCheck(
                    id="CONFIGURATION:1",
                    code="ENVIRONMENT_INVALID" if env is None else "CONFIG_INVALID",
                    status="FAIL",
                    detail="Review the local environment file or agent declaration/configuration. Values are not displayed.",
                )
            ],
            notes=["No provider calls or write probes were performed."],
            checked_at=datetime.now(timezone.utc).isoformat(),
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )
    report = diagnose(c, root=root, environ=env, include_dev=include_dev, probe_writes=False)
    occurrences: Counter[str] = Counter()
    checks = []
    for check in report["checks"]:
        code = check["code"]
        occurrences[code] += 1
        checks.append({**check, "id": f"{code}:{occurrences[code]}"})
    return Readiness.model_validate(
        {
            **report,
            "agent": agent,
            "checks": checks,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        }
    )
