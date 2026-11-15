"""Project scaffolding and local readiness commands; no model calls."""

import argparse
import json
from pathlib import Path

from .cli import add_runtime_options
from .config import settings
from .definitions import ROOT, toolset_names
from .doctor import diagnose
from .initializer import SetupError, apply_initialization, plan_initialization


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="Create an agent scaffold without overwriting files")
    init.add_argument("name")
    init.add_argument("--root", type=Path, default=ROOT)
    init.add_argument("--purpose", default="")
    init.add_argument("--project")
    init.add_argument("--user", default="local-user")
    init.add_argument("--agent")
    init.add_argument("--session", default="default")
    init.add_argument("--toolset", choices=toolset_names(), default="none")
    init.add_argument("--config-template")
    init.add_argument("--provider", choices=["demo", "openai", "claude"])
    init.add_argument("--model")
    init.add_argument("--store", choices=["none", "memory", "sqlite"])
    init.add_argument("--database")
    init.add_argument("--dry-run", action="store_true")
    doctor = sub.add_parser("doctor", help="Check local configuration without network access")
    add_runtime_options(doctor)
    doctor.add_argument("--root", type=Path, default=ROOT)
    doctor.add_argument("--include-dev", action="store_true")
    doctor.add_argument("--probe-writes", action="store_true")
    values = vars(parser.parse_args(argv))
    command = values.pop("command")
    root = values.pop("root")
    try:
        root = root.resolve()
        if command == "init":
            dry = values.pop("dry_run")
            overrides = {
                key: values.pop(key)
                for key in ("provider", "model", "store", "database")
                if values.get(key) is not None
            }
            # Remove unspecified optional overrides before passing init options.
            for key in ("provider", "model", "store", "database"):
                values.pop(key, None)
            plan = plan_initialization(root=root, overrides=overrides, **values)
            if not dry:
                apply_initialization(plan)
            result = {
                "status": "PLANNED" if dry else "CREATED",
                "files": [p.relative_to(root).as_posix() for p in plan],
                "notes": [
                    "No existing files were overwritten. Review the generated draft profile before live use.",
                    "Use the generated config.json with runtime doctor, then runtime execution.",
                ],
            }
            print(json.dumps(result, indent=2))
            return 0
        path = values.pop("config")
        include_dev, probe = values.pop("include_dev"), values.pop("probe_writes")
        try:
            c = settings(path, values)
        except (OSError, ValueError, RuntimeError):
            print(
                json.dumps(
                    {
                        "status": "NOT_READY",
                        "network_checked": False,
                        "write_probe": False,
                        "checks": [
                            {
                                "code": "CONFIG_INVALID_OR_UNREADABLE",
                                "status": "FAIL",
                                "detail": "Check JSON/config path, field names/types, and AGENT_* overrides. Values are not shown.",
                            }
                        ],
                        "notes": [
                            "No provider calls, storage initialization, or write probes were performed."
                        ],
                    },
                    indent=2,
                )
            )
            return 1
        result = diagnose(c, root=root, include_dev=include_dev, probe_writes=probe)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "READY" else 1
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        code = str(exc) if isinstance(exc, SetupError) else "INVALID_SETUP_OR_CONFIGURATION"
        print(
            json.dumps(
                {
                    "status": "ERROR",
                    "code": code,
                    "detail": "Check inputs, target files, declarations, and local permissions. No secret values or exception payloads are shown.",
                }
            ),
            flush=True,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
