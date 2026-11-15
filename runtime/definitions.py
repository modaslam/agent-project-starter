"""Named, explicitly registered agent definitions selected by configuration."""

from collections.abc import Callable
from dataclasses import dataclass

from .agents.diagnostics import REGISTRY
from .providers import DemoProvider, Provider
from .tools import ToolRegistry


@dataclass(frozen=True)
class AgentDefinition:
    name: str
    version: str
    instructions_file: str
    tools: ToolRegistry
    demo_factory: Callable[[str], Provider] | None = None


_DEFINITIONS: dict[str, AgentDefinition] = {}


def register(definition: AgentDefinition) -> None:
    if definition.name in _DEFINITIONS:
        raise ValueError("Duplicate agent definition")
    _DEFINITIONS[definition.name] = definition


def get_definition(name: str) -> AgentDefinition:
    if name not in _DEFINITIONS:
        raise ValueError("Unknown agent definition; register it explicitly in Python")
    return _DEFINITIONS[name]


register(AgentDefinition("diagnostics", "1", "runtime/agent.md", REGISTRY, DemoProvider))
register(AgentDefinition("text-assistant", "1", "runtime/agents/text.md", ToolRegistry(())))
