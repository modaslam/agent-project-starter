"""Local, read-only-by-default readiness checks; never instantiate model clients."""

import importlib.metadata
import os
import shutil
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, TypedDict

from .agent import instructions
from .config import PAID_PROVIDERS, Config
from .definitions import ROOT, get_definition, project_file
from .sessions import identifier, namespace


class Check(TypedDict):
    code: str
    status: Literal["PASS", "WARN", "FAIL"]
    detail: str


class Report(TypedDict):
    status: str
    network_checked: bool
    write_probe: bool
    checks: list[Check]
    notes: list[str]


def path_ready(path: Path, probe_writes: bool) -> tuple[bool, bool]:
    """Return (usable, parent_missing); optional probe never opens target for writing."""
    path = path.expanduser().absolute()
    if path.exists() and (not path.is_file() or not os.access(path, os.W_OK)):
        return False, False
    parent = path.parent
    missing = not parent.exists()
    while not parent.exists():
        if parent.is_symlink() or parent == parent.parent:
            return False, missing
        parent = parent.parent
    if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
        return False, missing
    if probe_writes:
        descriptor, name = tempfile.mkstemp(prefix=".agent-doctor-", dir=parent)
        try:
            os.write(descriptor, b"local readiness probe")
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
            Path(name).unlink(missing_ok=True)
    return True, missing


def diagnose(
    c: Config,
    *,
    root: Path = ROOT,
    environ: Mapping[str, str] | None = None,
    include_dev: bool = False,
    probe_writes: bool = False,
) -> Report:
    env = os.environ if environ is None else environ
    checks: list[Check] = []

    def add(code: str, status: Literal["PASS", "WARN", "FAIL"], detail: str) -> None:
        checks.append({"code": code, "status": status, "detail": detail})

    if (3, 11) <= sys.version_info[:2] <= (3, 15):
        add("PYTHON_SUPPORTED", "PASS", "Interpreter is within the supported Python range.")
    else:
        add("PYTHON_UNSUPPORTED", "FAIL", "Use Python 3.11–3.15 for this starter.")
    try:
        definition = get_definition(c["agent_definition"], root)
        context = instructions(
            c["skill"], c["instructions_file"] or definition.instructions_file, root=root
        )
        if len(context.encode()) >= c["max_context_bytes"]:
            add("CONTEXT_TOO_LARGE", "FAIL", "Instructions exceed the configured context guard.")
        else:
            add(
                "AGENT_CONTEXT_READY",
                "PASS",
                "Definition, selected skill, and instructions are readable.",
            )
        if c["provider"] == "demo" and definition.demo_factory is None:
            add(
                "DEMO_UNAVAILABLE",
                "FAIL",
                "This definition has no scripted demo; select an API provider.",
            )
        definition.tools.schemas()  # Metadata only: do not invoke handlers/factory.
        profile = project_file(root, definition.knowledge_file or "knowledge/project.md")
        if not profile.is_file():
            add(
                "PROFILE_MISSING",
                "WARN",
                "No project profile was found; document project facts before live use.",
            )
        else:
            content = profile.read_text(encoding="utf-8")
            if "Status: draft" in content or "Status: template" in content:
                add(
                    "PROFILE_NEEDS_REVIEW",
                    "WARN",
                    "The generated/template project profile needs review.",
                )
            else:
                add(
                    "PROFILE_PRESENT",
                    "PASS",
                    "Project profile is present; factual accuracy was not checked.",
                )
    except (OSError, ValueError, TypeError, RuntimeError):
        add(
            "AGENT_CONTEXT_INVALID",
            "FAIL",
            "Check the selected declaration, toolset, skill, and project-relative prompt path.",
        )
    if c["provider"] in PAID_PROVIDERS:
        variable = "OPENAI_API_KEY" if c["provider"] == "openai" else "ANTHROPIC_API_KEY"
        if env.get(variable, "").strip():
            add(
                "API_KEY_PRESENT",
                "PASS",
                "The selected provider credential is present; validity was not checked.",
            )
        else:
            add(
                "API_KEY_MISSING", "FAIL", "Set the selected provider API-key environment variable."
            )
    if c["provider"] == "ollama":
        add("OLLAMA_SELECTED", "PASS", "Local Ollama selected. Server access was not checked.")
    if c["provider"] != "demo":
        add(
            "MODEL_CONFIGURED" if c["model"] else "MODEL_MISSING",
            "PASS" if c["model"] else "FAIL",
            "Model identifier is configured; access was not checked."
            if c["model"]
            else "Set AGENT_MODEL or --model.",
        )
    else:
        add(
            "DEMO_SELECTED",
            "PASS",
            "Scripted offline provider selected; no API credential is needed.",
        )
    override_fields = [name for name in env if name.startswith("AGENT_")]
    if override_fields:
        add(
            "ENVIRONMENT_OVERRIDES",
            "WARN",
            "AGENT_* environment values may override the configuration file; values are not displayed.",
        )
    targets: list[tuple[str, Path]] = []
    if c["store"] != "none":
        try:
            namespace(c["project"], c["user"], c["agent"], "session")
            identifier(c["session"])
            add(
                "SCOPE_CONFIGURED",
                "PASS",
                "Storage scope identifiers are configured; they are not authentication.",
            )
        except ValueError:
            add(
                "SCOPE_MISSING",
                "FAIL",
                "Storage requires project, user, agent, and session identifiers.",
            )
        if c["ttl_seconds"] <= c["deadline"] + 60:
            add(
                "SESSION_TTL_TOO_SHORT",
                "FAIL",
                "Session retention must exceed deadline plus 60 seconds.",
            )
        if c["store"] == "memory":
            add(
                "MEMORY_STORE_EPHEMERAL",
                "WARN",
                "Process-local storage does not survive a CLI restart.",
            )
        elif c["database"]:
            database = Path(c["database"]).expanduser()
            targets.append(("DATABASE", database))
            if database.exists():
                try:
                    if not database.is_file():
                        raise ValueError()
                    with database.open("rb") as file:
                        header = file.read(16)
                    if header != b"SQLite format 3\0":
                        raise ValueError()
                    add(
                        "DATABASE_HEADER_READY",
                        "PASS",
                        "Existing file has a SQLite header; schema, records, and leases were not queried.",
                    )
                except (OSError, ValueError):
                    add(
                        "DATABASE_INVALID",
                        "FAIL",
                        "Existing database is unreadable or is not a SQLite file.",
                    )
            else:
                add(
                    "DATABASE_NOT_CREATED",
                    "WARN",
                    "SQLite file does not exist yet; a normal stored run will initialize it.",
                )
    else:
        add("STORAGE_DISABLED", "PASS", "Session persistence is disabled.")
    if c["log_backend"] in ("jsonl", "both") and c["log_file"]:
        targets.append(("LOG", Path(c["log_file"])))
    if c["metrics_backend"] == "prometheus_textfile" and c["metrics_file"]:
        targets.append(("METRICS", Path(c["metrics_file"])))
    seen: set[Path] = set()
    for label, path in targets:
        try:
            resolved = path.expanduser().resolve()
            if resolved in seen:
                add(
                    "OUTPUT_PATH_COLLISION",
                    "FAIL",
                    "Database/log/metrics destinations must be different files.",
                )
                continue
            seen.add(resolved)
            ready, missing = path_ready(path, probe_writes)
            add(
                label + "_PATH_READY" if ready else label + "_PATH_UNUSABLE",
                "PASS" if ready else "FAIL",
                "Local path permissions look usable; no target content was changed."
                if ready
                else "Check destination type and filesystem permissions.",
            )
            if missing:
                add(
                    label + "_PARENTS_MISSING",
                    "WARN",
                    "Parent directories do not exist; default checks do not create them.",
                )
        except (OSError, RuntimeError):
            add(
                label + "_PATH_UNUSABLE",
                "FAIL",
                "Filesystem access/probe failed; no exception payload is displayed.",
            )
    if include_dev:
        for package in (
            "PyYAML",
            "ruff",
            "pyright",
            "nodeenv",
            "typing-extensions",
            "types-PyYAML",
        ):
            try:
                importlib.metadata.version(package)
                add(
                    "DEV_PACKAGE_PRESENT",
                    "PASS",
                    package + " is installed; this check does not reverify distribution hashes.",
                )
            except importlib.metadata.PackageNotFoundError:
                add(
                    "DEV_PACKAGE_MISSING",
                    "FAIL",
                    package + " is missing; install requirements-dev.txt in this interpreter.",
                )
        add(
            "NODE_PRESENT" if shutil.which("node") else "NODE_MISSING",
            "PASS" if shutil.which("node") else "FAIL",
            "Node.js executable found; version was not executed."
            if shutil.which("node")
            else "Quality checks require Node.js on PATH; runtime execution does not.",
        )
        if sys.prefix == sys.base_prefix:
            add(
                "VENV_NOT_ACTIVE",
                "WARN",
                "This interpreter is not a virtual environment; check that this is intentional.",
            )
    return {
        "status": "NOT_READY" if any(row["status"] == "FAIL" for row in checks) else "READY",
        "network_checked": False,
        "write_probe": probe_writes,
        "checks": checks,
        "notes": [
            "Readiness is local only: API authentication, model access, billing, and network availability were not verified.",
            "Storage checks do not validate saved-session bindings, active leases, SQLite schemas, or secure deletion.",
            "Default mode does not create databases, directories, logs, or metrics. Write probes create and remove temporary files only.",
            "LLM judge configuration and quality are not checked here; use the separate evaluation command.",
        ],
    }
