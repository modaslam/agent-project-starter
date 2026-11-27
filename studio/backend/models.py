"""Versioned, explicitly projected browser contracts."""

from typing import Literal

from pydantic import BaseModel


class AgentSummary(BaseModel):
    name: str
    version: str | None = None
    source: Literal["builtin", "project"]
    config_status: Literal["default", "configured", "invalid"]
    provider: Literal["demo", "openai", "claude"] | None = None
    model: str | None = None
    tool_count: int | None = None
    storage: Literal["none", "memory", "sqlite"] | None = None
    config_file: str | None = None


class Workspace(BaseModel):
    name: str
    api_version: Literal["v1"] = "v1"
    mode: Literal["local-read-only"] = "local-read-only"
    agents: list[AgentSummary]
    environment_status: Literal["ready", "invalid"]


class ReadinessCheck(BaseModel):
    id: str
    code: str
    status: Literal["PASS", "WARN", "FAIL"]
    detail: str


class Readiness(BaseModel):
    agent: AgentSummary
    status: Literal["READY", "NOT_READY"]
    network_checked: Literal[False] = False
    write_probe: Literal[False] = False
    checks: list[ReadinessCheck]
    notes: list[str]


class Health(BaseModel):
    status: Literal["OK"] = "OK"
    api_version: Literal["v1"] = "v1"
