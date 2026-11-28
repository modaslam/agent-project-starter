"""Offline Studio quality gates, including OpenAPI and generated client drift."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .backend.app import create_app

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "studio/frontend"


def main() -> int:
    schema = create_app(serve_frontend=False).openapi()
    if schema != json.loads((FRONTEND / "openapi.json").read_text(encoding="utf-8")):
        print(
            "Studio schema drift: regenerate openapi.json and the TypeScript client.",
            file=sys.stderr,
        )
        return 1
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        print("Studio requires Node.js 24 and npm.", file=sys.stderr)
        return 1
    commands = [
        ([sys.executable, "-m", "unittest", "discover", "-s", "studio/tests", "-v"], ROOT),
        ([sys.executable, "-m", "pyright", "--project", "studio/pyrightconfig.json"], ROOT),
        ([npm, "run", "lint"], FRONTEND),
        ([npm, "run", "format:check"], FRONTEND),
        ([npm, "run", "openui:check"], FRONTEND),
        ([npm, "run", "test"], FRONTEND),
        ([npm, "run", "build"], FRONTEND),
    ]
    with tempfile.TemporaryDirectory() as folder:
        generated = Path(folder) / "generated.ts"
        cli = FRONTEND / "node_modules/openapi-typescript/bin/cli.js"
        node = shutil.which("node")
        if not node or not cli.is_file():
            print("Install Studio frontend dependencies with npm ci.", file=sys.stderr)
            return 1
        subprocess.run(
            [node, str(cli), "openapi.json", "-o", str(generated)], cwd=FRONTEND, check=True
        )
        if generated.read_text(encoding="utf-8") != (FRONTEND / "src/api/generated.ts").read_text(
            encoding="utf-8"
        ):
            print(
                "Generated Studio API types are stale. Run npm run api:generate.", file=sys.stderr
            )
            return 1
    for command, cwd in commands:
        subprocess.run(command, cwd=cwd, check=True)
    print("Studio checks passed. No model calls were made.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError, ValueError):
        raise SystemExit("Studio checks failed; see preceding output.") from None
