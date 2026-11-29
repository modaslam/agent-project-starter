"""Local environment defaults without executing shell code or mutating os.environ."""

import os
import re
from collections.abc import Mapping
from pathlib import Path

PROVIDER_KEYS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")
STUDIO_KEY_OVERRIDES = {key: f"STUDIO_USE_PROJECT_{key}" for key in PROVIDER_KEYS}


def provider_secrets(env: Mapping[str, str]) -> tuple[str, ...]:
    """Redact inherited keys even when Studio uses a project override."""
    return tuple(
        dict.fromkeys(
            value
            for source in (env, os.environ)
            for key in PROVIDER_KEYS
            if (value := source.get(key))
        )
    )


def environment(root: Path, exported: Mapping[str, str] | None = None) -> dict[str, str]:
    """Read project values, honoring explicitly selected Studio credential overrides."""
    from .config import DEFAULTS

    allowed = (
        set(PROVIDER_KEYS)
        | set(STUDIO_KEY_OVERRIDES.values())
        | {"AGENT_" + k.upper() for k in DEFAULTS}
    )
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
    effective = dict(values)
    effective.update(os.environ if exported is None else exported)
    for key, marker in STUDIO_KEY_OVERRIDES.items():
        # Only the project file can opt into this behavior.
        effective.pop(marker, None)
        if marker in values:
            if values[marker] != "1":
                raise ValueError("Invalid Studio credential setting")
            effective[marker] = "1"
            if key in values:
                effective[key] = values[key]
            else:
                effective.pop(key, None)
    return effective
