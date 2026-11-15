"""Synthetic read-only diagnostic example, separate from orchestration."""

import json
from pathlib import Path
from typing import Any

from ..tools import InvalidArguments, Tool, ToolRegistry


def validate_service(arguments: object) -> dict[str, Any]:
    if not isinstance(arguments, dict) or set(arguments) != {"service_name"}:
        raise InvalidArguments()
    value = arguments["service_name"]
    if not isinstance(value, str) or not value.strip():
        raise InvalidArguments()
    return {"service_name": value}


def get_service_status(arguments: dict[str, Any]) -> dict[str, Any]:
    fixture = json.loads(
        (Path(__file__).resolve().parents[2] / "knowledge/examples/diagnostics.json").read_text(
            encoding="utf-8"
        )
    )
    if fixture.get("synthetic") is not True:
        raise ValueError("Tool fixture must remain synthetic")
    service = fixture["services"].get(arguments["service_name"])
    if service is None:
        return {"ok": False, "error": "SERVICE_NOT_FOUND"}
    return {"ok": True, "synthetic": True, "service": arguments["service_name"], "data": service}


REGISTRY = ToolRegistry(
    (
        Tool(
            name="get_service_status",
            description="Read synthetic offline diagnostic evidence for a named service; never returns live status.",
            schema={
                "type": "object",
                "properties": {"service_name": {"type": "string"}},
                "required": ["service_name"],
                "additionalProperties": False,
            },
            validate=validate_service,
            execute=get_service_status,
            read_only=True,
            idempotent=True,
        ),
    )
)
