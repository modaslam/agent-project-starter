#!/usr/bin/env python3
"""Run pinned offline quality gates; never invoke providers or modify files."""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    if shutil.which("node") is None:
        print("Pyright requires Node.js on PATH. See docs/QUALITY.md.", file=sys.stderr)
        return 1
    checks = [
        [sys.executable, "-m", "ruff", "check", "."],
        [sys.executable, "-m", "ruff", "format", "--check", "."],
        [sys.executable, "-m", "pyright"],
    ]
    for command in checks:
        if subprocess.run(command, cwd=ROOT).returncode:
            return 1
    print("Lint, formatting, and type checks passed. Run project.py check for regression tests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
