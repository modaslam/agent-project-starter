"""Explicit application-owned tool registration; no config-driven code loading."""

import copy
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Payload = dict[str, Any]


class InvalidArguments(ValueError):
    pass


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: Payload
    validate: Callable[[object], Payload]
    execute: Callable[[Payload], Payload]
    read_only: bool = False
    idempotent: bool = False


class ToolRegistry:
    def __init__(self, tools: tuple[Tool, ...]):
        self._tools = {tool.name: tool for tool in tools}
        if len(self._tools) != len(tools):
            raise ValueError("Duplicate tool registration")

    def schemas(self) -> list[Payload]:
        return [
            dict(name=t.name, description=t.description, schema=copy.deepcopy(t.schema))
            for t in self._tools.values()
        ]

    def replay_safe_names(self) -> list[str]:
        return [t.name for t in self._tools.values() if t.read_only and t.idempotent]

    def registered(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def dispatch(self, name: str, arguments: object) -> Payload:
        if not isinstance(name, str):
            return {"ok": False, "error": "TOOL_NOT_ALLOWED"}
        tool = self._tools.get(name)
        if tool is None:
            return {"ok": False, "error": "TOOL_NOT_ALLOWED"}
        try:
            values = tool.validate(arguments)
        except InvalidArguments:
            return {"ok": False, "error": "INVALID_ARGUMENTS"}
        result = tool.execute(values)
        if not isinstance(result, dict) or type(result.get("ok")) is not bool:
            raise ValueError("Tool must return an object with boolean ok")
        return result
