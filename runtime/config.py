"""Validated configuration: defaults < JSON file < AGENT_* environment < CLI."""

import copy
import json
import math
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, TypedDict, cast

from .ollama import local_model_name

PAID_PROVIDERS = ("openai", "claude")
PROVIDERS = ("demo", *PAID_PROVIDERS, "ollama")


class Config(TypedDict):
    agent_definition: str
    provider: str
    response_format: str
    model: str | None
    service: str
    skill: str | None
    instructions_file: str | None
    max_output_tokens: int
    request_timeout: float
    log_backend: str
    log_level: str
    log_file: str | None
    log_max_bytes: int
    log_backup_count: int
    metrics_backend: str
    metrics_file: str | None
    store: str
    database: str | None
    project: str | None
    user: str | None
    agent: str | None
    session: str | None
    ttl_seconds: int
    max_rounds: int
    max_calls: int
    deadline: float
    max_context_bytes: int
    enable_memory: bool
    recover_read_only: bool
    resume: bool
    action: str
    fact_id: str | None
    fact: str | None
    source: str | None
    memory_ids: list[str]


DEFAULTS: dict[str, Any] = dict(
    agent_definition="diagnostics",
    provider="demo",
    response_format="markdown",
    model=None,
    service="payment-api",
    skill=None,
    instructions_file=None,
    max_output_tokens=2048,
    request_timeout=30.0,
    log_backend="none",
    log_level="INFO",
    log_file=".agent-state/logs/agent.jsonl",
    log_max_bytes=1048576,
    log_backup_count=3,
    metrics_backend="none",
    metrics_file=".agent-state/metrics/agent.prom",
    store="none",
    database=".agent-state/state.sqlite3",
    project=None,
    user=None,
    agent=None,
    session=None,
    ttl_seconds=86400,
    max_rounds=3,
    max_calls=8,
    deadline=90.0,
    max_context_bytes=262144,
    enable_memory=False,
    recover_read_only=False,
    resume=False,
    action="run",
    fact_id=None,
    fact=None,
    source=None,
    memory_ids=[],
)
INTS = {
    "ttl_seconds",
    "max_rounds",
    "max_calls",
    "max_context_bytes",
    "max_output_tokens",
    "log_max_bytes",
    "log_backup_count",
}
BOOLS = {"enable_memory", "recover_read_only", "resume"}


def settings(
    path: str | Path | None = None,
    overrides: Mapping[str, Any] | None = None,
    environ: Mapping[str, str] | None = None,
) -> Config:
    # Dynamic JSON/environment values are validated below before this boundary
    # returns a typed configuration to the rest of the application.
    result: dict[str, Any] = copy.deepcopy(DEFAULTS)
    if path:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(value, dict) or set(value) - set(DEFAULTS):
            raise ValueError("Unknown configuration fields or non-object config")
        result.update(value)
    env = os.environ if environ is None else environ
    for key in DEFAULTS:
        name = "AGENT_" + key.upper()
        if name not in env:
            continue
        value = env[name]
        if key in BOOLS:
            if value.lower() not in ("true", "false"):
                raise ValueError(f"{name} must be true or false")
            value = value.lower() == "true"
        elif key in INTS:
            value = int(value)
        elif key in ("deadline", "request_timeout"):
            value = float(value)
        elif key == "memory_ids":
            value = json.loads(value)
        result[key] = value
    for key, value in (overrides or {}).items():
        if key not in DEFAULTS:
            raise ValueError("Unknown CLI configuration field")
        result[key] = value
    for key in INTS:
        minimum = 0 if key in ("max_rounds", "max_calls") else 1
        if type(result[key]) is not int or result[key] < minimum:
            raise ValueError(f"Invalid {key}")
    if (
        type(result["deadline"]) not in (int, float)
        or not math.isfinite(result["deadline"])
        or result["deadline"] <= 0
    ):
        raise ValueError("Invalid deadline")
    if (
        type(result["request_timeout"]) not in (int, float)
        or not math.isfinite(result["request_timeout"])
        or result["request_timeout"] <= 0
    ):
        raise ValueError("Invalid request_timeout")
    for key in BOOLS:
        if type(result[key]) is not bool:
            raise ValueError(f"{key} must be boolean")
    for key in set(DEFAULTS) - INTS - BOOLS - {"deadline", "request_timeout", "memory_ids"}:
        if result[key] is not None and (
            not isinstance(result[key], str) or not result[key].strip()
        ):
            raise ValueError(f"Invalid {key}")
    if not isinstance(result["memory_ids"], list) or not all(
        isinstance(v, str) and v.strip() for v in result["memory_ids"]
    ):
        raise ValueError("memory_ids must be a list of strings")
    if (
        result["log_backend"] not in ("none", "console", "jsonl", "both")
        or result["log_level"] not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
        or result["metrics_backend"] not in ("none", "prometheus_textfile")
    ):
        raise ValueError("Invalid telemetry backend or level")
    if result["log_backend"] in ("jsonl", "both") and not result["log_file"]:
        raise ValueError("File logging requires log_file")
    if result["metrics_backend"] == "prometheus_textfile" and not result["metrics_file"]:
        raise ValueError("Metrics export requires metrics_file")
    if result["provider"] not in PROVIDERS or result["store"] not in (
        "none",
        "memory",
        "sqlite",
    ):
        raise ValueError("Unknown provider or storage backend")
    if result["provider"] == "ollama" and result["model"] and not local_model_name(result["model"]):
        raise ValueError("Invalid local Ollama model identifier")
    if result["response_format"] not in ("markdown", "structured", "openui"):
        raise ValueError("Unknown response format")
    if result["action"] not in (
        "run",
        "inspect",
        "delete",
        "purge",
        "remember",
        "forget",
        "memories",
    ):
        raise ValueError("Unknown action")
    if result["store"] == "sqlite" and not result["database"]:
        raise ValueError("SQLite requires database")
    if result["store"] == "none" and (
        result["resume"] or result["action"] != "run" or result["memory_ids"]
    ):
        raise ValueError("This operation requires a storage backend")
    destinations = []
    if result["store"] == "sqlite":
        destinations.append(result["database"])
    if result["log_backend"] in ("jsonl", "both"):
        destinations.append(result["log_file"])
    if result["metrics_backend"] == "prometheus_textfile":
        destinations.append(result["metrics_file"])
    try:
        resolved = [Path(value).expanduser().resolve() for value in destinations]
    except RuntimeError as exc:
        raise ValueError("Invalid output path") from exc
    if len(set(resolved)) != len(resolved):
        raise ValueError("Database, log, and metrics destinations must differ")
    return cast(Config, result)
