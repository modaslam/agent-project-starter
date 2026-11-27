"""Local environment defaults without executing shell code or mutating os.environ."""

import os
import re
from collections.abc import Mapping
from pathlib import Path


def environment(root: Path, exported: Mapping[str, str] | None = None) -> dict[str, str]:
    """Read the project's .env; exported values (including empty strings) win."""
    from .config import DEFAULTS

    allowed = {"OPENAI_API_KEY", "ANTHROPIC_API_KEY"} | {"AGENT_" + k.upper() for k in DEFAULTS}
    path = root / ".env"
    values: dict[str, str] = {}
    if path.exists() or path.is_symlink():
        if path.is_symlink() or not path.is_file():
            raise ValueError("Invalid project .env file")
        with path.open("rb") as file:
            raw = file.read(65537)
        if len(raw) > 65536:
            raise ValueError("Project .env exceeds size limit")
        for line in raw.decode("utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = re.fullmatch(r"(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
            if not match:
                raise ValueError("Invalid .env assignment")
            key, value = match.groups()
            if key not in allowed:
                continue
            if key in values:
                raise ValueError("Duplicate .env assignment")
            if value.startswith(('"', "'")):
                quoted = re.fullmatch(r"(['\"])(.*?)\1\s*(?:#.*)?", value)
                if not quoted:
                    raise ValueError("Invalid quoted .env value")
                value = quoted.group(2)
            else:
                value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
            if "\x00" in value:
                raise ValueError("Invalid .env value")
            values[key] = value
    values.update(os.environ if exported is None else exported)
    return values
