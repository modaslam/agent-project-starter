"""Named, explicitly registered agent definitions selected by configuration."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .agents.diagnostics import REGISTRY
from .providers import DemoProvider, Provider, TextDemoProvider
from .tools import Tool, ToolRegistry
from .web_reader import REGISTRY as WEB_REGISTRY


@dataclass(frozen=True)
class AgentDefinition:
    name: str
    version: str
    instructions_file: str
    tools: ToolRegistry
    demo_factory: Callable[[str], Provider] | None = None
    knowledge_file: str | None = None


_DEFINITIONS: dict[str, AgentDefinition] = {}


def register(definition: AgentDefinition) -> None:
    if definition.name in _DEFINITIONS:
        raise ValueError("Duplicate agent definition")
    _DEFINITIONS[definition.name] = definition


ROOT = Path(__file__).resolve().parents[1]
_TOOLSETS: dict[str, tuple[ToolRegistry, Callable[[str], Provider] | None]] = {
    "none": (ToolRegistry(()), TextDemoProvider),
    "diagnostics": (REGISTRY, DemoProvider),
    "web-reading": (WEB_REGISTRY, TextDemoProvider),
}


def validate_name(name: str) -> str:
    if (
        not isinstance(name, str)
        or len(name) > 64
        or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
    ):
        raise ValueError("Agent names must use lowercase words separated by hyphens")
    if re.fullmatch(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])", name):
        raise ValueError("Agent name is reserved on Windows")
    return name


def toolset_names() -> tuple[str, ...]:
    return tuple(sorted(_TOOLSETS))


def tool_options() -> list[dict[str, str]]:
    return [
        {
            "ref": f"{preset}/{item['name']}",
            "name": item["name"],
            "description": item["description"],
        }
        for preset, (registry, _) in sorted(_TOOLSETS.items())
        for item in registry.schemas()
    ]


def select_tools(refs: list[str]) -> ToolRegistry:
    if not isinstance(refs, list) or len(refs) > 64:
        raise ValueError("Tool selections must be a list of up to 64 registered tools")
    selected: list[Tool] = []
    for ref in refs:
        if not isinstance(ref, str) or len(ref) > 128:
            raise ValueError("Invalid tool reference")
        preset, _, name = ref.partition("/")
        entry = _TOOLSETS.get(preset)
        tool = entry[0].registered(name) if entry else None
        if tool is None:
            raise ValueError("Select registered tools")
        selected.append(tool)
    return ToolRegistry(tuple(selected))


def builtin_definition_names() -> tuple[str, ...]:
    """Enumerate explicitly registered definitions without executing their factories."""
    return tuple(sorted(_DEFINITIONS))


def register_toolset(
    name: str, tools: ToolRegistry, demo_factory: Callable[[str], Provider] | None = None
) -> None:
    validate_name(name)
    if name in _TOOLSETS:
        raise ValueError("Duplicate toolset")
    _TOOLSETS[name] = (tools, demo_factory)


def project_file(root: Path, value: str) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError("Project file must use a relative path")
    # Reject platform-specific separators and traversal before interpreting paths.
    if "\\" in value or ":" in value or ".." in Path(value).parts:
        raise ValueError("Invalid project-relative file")
    root = root.resolve()
    path = root / value
    if not path.resolve().is_relative_to(root):
        raise ValueError("Project file escapes root")
    for component in [path, *path.parents]:
        if component == root:
            break
        if component.is_symlink():
            raise ValueError("Symlink inside project is unsupported")
    return path


def get_definition(name: str, root: Path = ROOT) -> AgentDefinition:
    if name in _DEFINITIONS:
        return _DEFINITIONS[name]
    validate_name(name)
    manifest = project_file(root, f"runtime/agents/{name}/definition.json")
    if not manifest.is_file():
        raise ValueError("Unknown agent definition")
    if manifest.stat().st_size > 65536:
        raise ValueError("Agent declaration is too large")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    required = {"name", "version", "instructions_file", "toolset", "knowledge_file"}
    if (
        not isinstance(data, dict)
        or set(data) - {"tools"} != required
        or not all(isinstance(data[k], str) and data[k].strip() for k in required)
    ):
        raise ValueError("Invalid declarative agent definition")
    if data["name"] != name or len(data["version"]) > 64 or data["toolset"] not in _TOOLSETS:
        raise ValueError("Invalid agent identity/version or unregistered toolset")
    project_file(root, data["instructions_file"])
    project_file(root, data["knowledge_file"])
    tools, demo_factory = _TOOLSETS[data["toolset"]]
    if "tools" in data:
        tools, demo_factory = select_tools(data["tools"]), TextDemoProvider
    return AgentDefinition(
        name,
        data["version"],
        data["instructions_file"],
        tools,
        demo_factory,
        data["knowledge_file"],
    )


register(AgentDefinition("diagnostics", "1", "runtime/agent.md", REGISTRY, DemoProvider))
register(AgentDefinition("text-assistant", "1", "runtime/agents/text.md", ToolRegistry(())))
